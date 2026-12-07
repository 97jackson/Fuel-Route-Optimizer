import json
import logging
import re
from decimal import Decimal as D
from pathlib import Path
from unittest.mock import Mock

import httpx
import pytest
from django.core.cache.backends.locmem import LocMemCache
from redis.exceptions import ConnectionError
from rest_framework.test import APIClient

from fuel_planner.domain.optimizer import METRES_PER_MILE
from fuel_planner.domain.route import Coordinate, ResolvedLocation, Route, RouteLeg, RouteStep
from fuel_planner.domain.stations import StationCatalogSnapshot, StationMatch, StationRecord
from fuel_planner.providers.contracts import ProviderError
from fuel_planner.providers.geoapify import GeoapifyProvider
from fuel_planner.providers.provider_cache import CachedProvider
from fuel_planner.services.journey_planning import ExternalCallBudget, JourneyPlanningService


URL = "/api/v1/journeys/optimize/"
BODY = {"start": "Chicago, IL", "destination": "Milwaukee, WI"}


def fixture(name):
    return json.loads((Path(__file__).parent / "fixtures/geoapify" / f"{name}.json").read_text())


@pytest.fixture
def journey_logs(monkeypatch, caplog):
    monkeypatch.setattr(logging.getLogger("fuel_planner"), "propagate", True)
    return caplog


def test_cold_and_warm_route_requests_reuse_only_provider_results(monkeypatch, journey_logs):
    requests = []

    def handle(request):
        requests.append(request)
        fixture_name = "chicago-milwaukee" if request.url.path.endswith("/routing") else (
            "geocode-chicago" if request.url.params["text"] == BODY["start"] else "geocode-milwaukee"
        )
        return httpx.Response(200, json=fixture(fixture_name))

    cache = LocMemCache("journey-api-test", {})
    cache.clear()
    search = Mock(side_effect=AssertionError("Short trips should skip the catalog"))
    with httpx.Client(transport=httpx.MockTransport(handle)) as upstream:
        def service():
            budget = ExternalCallBudget()
            adapter = GeoapifyProvider(upstream, "test-key", before_request=budget.take)
            provider = CachedProvider(adapter, cache)
            return JourneyPlanningService(provider, provider, search, budget)

        monkeypatch.setattr("fuel_planner.api.views.build_journey_service", service)
        client = APIClient()
        cold = client.post(URL, BODY, format="json")
        warm = client.post(URL, BODY, format="json")
        same = client.post(URL, {"start": BODY["start"], "destination": BODY["start"]}, format="json")

    assert cold.status_code == warm.status_code == same.status_code == 200
    assert len(requests) == 3
    payload = cold.json()
    assert set(payload) == {"request_id", "origin", "destination", "route", "fuel_stops", "summary"}
    assert isinstance(payload["origin"], str) and isinstance(payload["destination"], str)
    assert payload["fuel_stops"] == []
    assert set(payload["route"]) == {"geometry", "distance_miles", "duration_seconds"}
    assert payload["route"]["geometry"]["type"] == "MultiLineString"
    assert same.json()["route"]["geometry"]["type"] == "Point"
    assert same.json()["route"]["distance_miles"] == "0.000"
    cold_log = next(message for message in journey_logs.messages if payload["request_id"] in message)
    warm_log = next(message for message in journey_logs.messages if warm.json()["request_id"] in message)
    assert re.match(r"\[\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d{3} UTC\] INFO  Journey planned \(HTTP 200\)", cold_log)
    assert "3 calls, 0 cache hits" in cold_log
    assert "0 calls, 3 cache hits" in warm_log
    assert re.search(r" ms\n\Z", cold_log)
    assert re.search(r" ms\n\Z", warm_log)
    assert "Skipped (no refuelling needed)" in cold_log
    assert "provider_us" in cold_log
    planning_ms = float(re.search(r"Planning time\s+([\d.]+) ms", cold_log)[1])
    response_ms = float(re.search(r"Response time\s+([\d.]+) ms", cold_log)[1])
    assert response_ms >= planning_ms >= 0
    search.assert_not_called()


@pytest.mark.parametrize("body", [
    {"start": True, "destination": "Milwaukee"},
    {"start": 42, "destination": "Milwaukee"},
    {"start": "  ", "destination": "Milwaukee"},
    {"start": "Chicago", "destination": None},
    {"start": "x" * 257, "destination": "Milwaukee"},
    {"start": "Chicago", "dest": "Milwaukee"},
    {**BODY, "extra": 1},
    ["Chicago", "Milwaukee"],
])
def test_invalid_requests_stop_before_building_the_service(monkeypatch, body):
    build = Mock()
    monkeypatch.setattr("fuel_planner.api.views.build_journey_service", build)
    response = APIClient().post(URL, body, format="json")
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
    assert response.json()["request_id"]
    build.assert_not_called()


def fixture_service(monkeypatch, distance, locations):
    start, end = Coordinate(-95, 40), Coordinate(-96, 42)
    route_m = D(distance) * METRES_PER_MILE
    route = Route(
        start, end, (RouteLeg((start, end), (RouteStep(0, 1, route_m),), route_m),),
        route_m, None, ("US",), "provider_us", (), "test", "LineString",
    )
    provider = Mock()
    provider.resolve.side_effect = [
        ResolvedLocation("Chicago, IL", "Chicago", start, "US", "IL"),
        ResolvedLocation("Milwaukee, WI", "Milwaukee", end, "US", "WI"),
    ]
    provider.route.return_value = route
    matches = []
    for station_id, position, price, offset in locations:
        station = StationRecord(station_id, "Sample", "Sample address", "Sample", "IL", D(price), start)
        matches.append(StationMatch(station, str(station_id), D(position) * METRES_PER_MILE,
                                    D(offset) * METRES_PER_MILE, start))
    search = Mock()
    search.snapshot = StationCatalogSnapshot("test-version", tuple(match.station for match in matches))
    search.find.return_value = matches
    service = JourneyPlanningService(provider, provider, lambda: search, ExternalCallBudget())
    monkeypatch.setattr("fuel_planner.api.views.build_journey_service", lambda: service)


def test_successful_journey_includes_detour_purchases_and_rounding(monkeypatch, journey_logs):
    fixture_service(monkeypatch, 1100, [(1, 400, "3.10", "1"), (2, 800, "2.90", "0.5")])
    response = APIClient().post(URL, BODY, format="json")
    assert response.status_code == 200
    payload = response.json()
    assert payload["route"]["distance_miles"] == "1100.000"
    assert payload["summary"]["estimated_total_distance_miles"] == "1103.000"
    assert payload["summary"]["estimated_fuel_purchase_cost_usd"] == "180.92"
    assert payload["summary"]["rounding_adjustment_usd"] == "-0.01"
    assert [s["purchase_cost_usd"] for s in payload["fuel_stops"]] == ["93.78", "87.15"]
    assert set(payload["fuel_stops"][0]) == {
        "name", "address", "city", "state", "coordinate", "route_position_miles",
        "price_usd_per_gallon", "purchase_gallons", "purchase_cost_usd",
    }
    assert {warning["code"] for warning in payload["warnings"]} == {
        "PARTIAL_CATALOG", "ESTIMATED_DETOURS", "ESTIMATED_PRICES",
    }
    log = next(message for message in journey_logs.messages if payload["request_id"] in message)
    assert "2 verified stations (version test-version)" in log


@pytest.mark.parametrize(("locations", "code"), [
    ([(1, 510, "3.00", "0")], "INSUFFICIENT_FUEL_STATION_COVERAGE"),
    ([(1, 500, "3.00", "1")], "FUEL_PLAN_VALIDATION_FAILED"),
    ([], "STATION_CATALOG_NOT_READY"),
])
def test_fuel_failures_have_distinct_codes(monkeypatch, locations, code):
    fixture_service(monkeypatch, 650, locations)
    response = APIClient().post(URL, BODY, format="json")
    assert response.status_code == (503 if not locations else 422)
    assert response.json()["error"]["code"] == code


def test_provider_failure_is_returned_as_a_safe_error(monkeypatch, journey_logs):
    provider = Mock()
    provider.resolve.side_effect = ProviderError("PROVIDER_TIMEOUT", "The Geoapify request timed out.")
    service = JourneyPlanningService(provider, provider, Mock(), ExternalCallBudget())
    monkeypatch.setattr("fuel_planner.api.views.build_journey_service", lambda: service)
    response = APIClient().post(URL, BODY, format="json")
    assert response.status_code == 504
    assert response.json()["error"]["code"] == "PROVIDER_TIMEOUT"
    log = next(message for message in journey_logs.messages if response.json()["request_id"] in message)
    assert "Journey failed (HTTP 504)" in log
    assert "The Geoapify request timed out." in log
    assert re.search(r"Response time\s+[\d.]+ ms", log)


def test_cache_failure_falls_back_without_extra_requests(monkeypatch):
    cache = Mock()
    cache.get.side_effect = ConnectionError("private configuration")
    cache.set.side_effect = ConnectionError("private configuration")
    responses = iter(["geocode-chicago", "geocode-milwaukee", "chicago-milwaukee"])
    requests = []

    def handle(request):
        requests.append(request)
        return httpx.Response(200, json=fixture(next(responses)))

    with httpx.Client(transport=httpx.MockTransport(handle)) as upstream:
        budget = ExternalCallBudget()
        adapter = GeoapifyProvider(upstream, "test-key", before_request=budget.take)
        provider = CachedProvider(adapter, cache)
        service = JourneyPlanningService(provider, provider, Mock(), budget)
        monkeypatch.setattr("fuel_planner.api.views.build_journey_service", lambda: service)
        response = APIClient().post(URL, BODY, format="json")

    assert response.status_code == 200
    assert len(requests) == 3
    assert b"private configuration" not in response.content


def test_budget_blocks_attempt_at_http_boundary():
    handler = Mock(return_value=httpx.Response(200, json=fixture("geocode-chicago")))
    budget = ExternalCallBudget(maximum=1)
    with httpx.Client(transport=httpx.MockTransport(handler)) as upstream:
        provider = GeoapifyProvider(upstream, "test-key", before_request=budget.take)
        provider.resolve("Chicago, IL")
        with pytest.raises(ProviderError) as error:
            provider.resolve("Milwaukee, WI")

    assert error.value.code == "EXTERNAL_CALL_BUDGET_EXCEEDED"
    assert handler.call_count == budget.attempted == 1
