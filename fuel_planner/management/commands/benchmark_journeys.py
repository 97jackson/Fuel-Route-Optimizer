import json
import platform
import resource
from contextlib import ExitStack
from hashlib import sha256
from importlib.metadata import version
from math import ceil
from pathlib import Path
from time import perf_counter
from unittest.mock import patch
from uuid import uuid4

import httpx
from django.core.cache import cache, caches
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.test import Client, override_settings
from django.test.utils import CaptureQueriesContext
from redis.exceptions import RedisError

from fuel_planner.api import views
from fuel_planner.preprocessing.artifacts import check_destinations, json_bytes, write_atomic
from fuel_planner.providers.geoapify import GeoapifyProvider
from fuel_planner.providers.provider_cache import CachedProvider
from fuel_planner.repositories.station_catalog import load_accepted_stations
from fuel_planner.services import journey_planning
from fuel_planner.spatial.route_search import StationSearch


def _recorded_responses(content):
    locations = {}
    routes = []
    for call in json.loads(content)["calls"]:
        if call["status"] != 200:
            raise CommandError("The fixture contains a failed provider request.")
        if call["path"] == "/v1/geocode/search":
            locations[call["options"]["text"]] = call["body"]
        elif call["path"] == "/v1/routing":
            routes.append(call["body"])
        else:
            raise CommandError("The fixture contains an unexpected provider endpoint.")
    if len(locations) != 2 or len(routes) != 1:
        raise CommandError("Use a fixture with two geocodes and one route.")
    return locations, routes[0]


class BenchmarkCache:
    def __init__(self):
        self.prefix = f"journey-benchmark:{uuid4().hex}"
        self.sample = ""
        self.written = set()

    def get(self, key):
        return cache.get(f"{self.prefix}:{self.sample}:{key}")

    def set(self, key, value, timeout):
        key = f"{self.prefix}:{self.sample}:{key}"
        cache.set(key, value, timeout=timeout)
        self.written.add(key)

    def cleanup(self):
        if self.written:
            cache.delete_many(self.written)


def _percentile(values, fraction):
    return round(sorted(values)[ceil(fraction * len(values)) - 1], 3)


def _summarize(samples):
    elapsed = [sample["request_ms"] for sample in samples]
    stage_names = {name for sample in samples for name in sample["stages_ms"]}
    return {
        "request_count": len(samples),
        "p50_ms": _percentile(elapsed, 0.5),
        "p95_ms": _percentile(elapsed, 0.95),
        "external_calls_per_request": [sample["external_calls"] for sample in samples],
        "db_queries_per_request": [sample["db_queries"] for sample in samples],
        "station_stops": samples[0]["station_stops"],
        "stage_p50_ms": {
            name: _percentile([sample["stages_ms"].get(name, 0) for sample in samples], 0.5)
            for name in sorted(stage_names)
        },
    }


def _benchmark(locations, route, iterations):
    calls = 0

    def replay(request):
        nonlocal calls
        calls += 1
        if request.url.path == "/v1/geocode/search":
            payload = locations.get(request.url.params.get("text"))
        elif request.url.path == "/v1/routing":
            payload = route
        else:
            payload = None
        if payload is None:
            raise CommandError("The benchmark made a request that is missing from the fixture.")
        return httpx.Response(200, json=payload)

    stages = {}
    snapshot = search = None
    isolated = BenchmarkCache()

    def timed(name, function):
        def run(*args, **kwargs):
            started = perf_counter()
            result = function(*args, **kwargs)
            stages[name] = stages.get(name, 0) + (perf_counter() - started) * 1000
            return result
        return run

    def load_search():
        nonlocal snapshot, search
        if search is None:
            snapshot = timed("catalog_load", load_accepted_stations)()
            search = timed("index_build", StationSearch)(snapshot)
        return search

    with httpx.Client(transport=httpx.MockTransport(replay)) as upstream, ExitStack() as stack:
        def service():
            budget = journey_planning.ExternalCallBudget()
            adapter = GeoapifyProvider(upstream, "benchmark-fixture", before_request=budget.take)
            provider = CachedProvider(adapter, isolated, location_ttl=120, route_ttl=120)
            return journey_planning.JourneyPlanningService(provider, provider, load_search, budget)

        stack.enter_context(override_settings(ALLOWED_HOSTS=["testserver"]))
        for owner, attr, label in (
            (CachedProvider, "resolve", "geocoding"),
            (CachedProvider, "route", "routing"),
            (StationSearch, "find", "station_search"),
            (journey_planning, "optimize", "optimizer"),
            (journey_planning, "estimate_detours", "detour_validation"),
            (views, "journey_response", "response_mapping"),
        ):
            stack.enter_context(patch.object(owner, attr, timed(label, getattr(owner, attr))))
        stack.enter_context(patch.object(views, "build_journey_service", service))
        client = Client()
        start, destination = locations

        def sample(namespace, expected_calls):
            isolated.sample = namespace
            stages.clear()
            before = calls
            with CaptureQueriesContext(connection) as queries:
                started = perf_counter()
                response = client.post(
                    "/api/v1/journeys/optimize/",
                    {"start": start, "destination": destination}, content_type="application/json",
                )
                elapsed_ms = (perf_counter() - started) * 1000
            payload = response.json()
            if response.status_code != 200:
                raise CommandError(f"Benchmark journey failed: {payload['error']['code']}.")
            external_calls = calls - before
            if external_calls != expected_calls:
                raise CommandError("Unexpected transport call count. Check Redis availability and fixture inputs.")
            return {
                "request_ms": round(elapsed_ms, 3),
                "external_calls": external_calls,
                "db_queries": len(queries),
                "station_stops": len(payload["fuel_stops"]),
                "stages_ms": {key: round(value, 3) for key, value in stages.items()},
            }

        try:
            fresh = sample("first", 3)
            for i in range(3):
                sample(f"warmup-{i}", 3)
            cold = [sample(f"cold-{i}", 3) for i in range(iterations)]
            sample("warm", 3)
            warm = [sample("warm", 0) for _ in range(iterations)]
        finally:
            isolated.cleanup()

    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    backend = type(caches["default"])
    return {
        "network": "offline_replay",
        "worker": "single process, Django test client",
        "platform": platform.platform(),
        "python_version": platform.python_version(),
        "dependencies": {package: version(package) for package in ("Django", "httpx", "redis", "Shapely", "pyproj")},
        "cache_backend": f"{backend.__module__}.{backend.__name__}",
        "percentiles": "nearest rank",
        "process_peak_rss_bytes": rss if platform.system() == "Darwin" else rss * 1024,
        "dataset_version": snapshot.dataset_version if snapshot else None,
        "accepted_stations": len(snapshot.stations) if snapshot else None,
        "fresh_worker": fresh,
        "cold_cache": _summarize(cold),
        "warm_cache": _summarize(warm),
    }


class Command(BaseCommand):
    help = "Measure cold and warm journey requests using a saved provider response report."

    def add_arguments(self, parser):
        parser.add_argument("--fixture", required=True, type=Path)
        parser.add_argument("--output", required=True, type=Path)
        parser.add_argument("--iterations", type=int, default=30)

    def handle(self, *args, **options):
        fixture, output = Path(options["fixture"]), Path(options["output"])
        count = options["iterations"]
        if not 1 <= count <= 300:
            raise CommandError("Choose 1 to 300 benchmark iterations per condition.")
        try:
            check_destinations(fixture, output)
            raw = fixture.read_bytes()
            locations, route = _recorded_responses(raw)
            report = _benchmark(locations, route, count)
            report["fixture_sha256"] = sha256(raw).hexdigest()
            write_atomic(output, json_bytes(report))
        except RedisError:
            raise CommandError("The benchmark could not reach Redis.") from None
        except (KeyError, TypeError, OSError, ValueError) as error:
            raise CommandError(f"Could not run the benchmark. {error}") from error
        self.stdout.write(f"Recorded {count} cold and {count} warm requests in {output}.")
