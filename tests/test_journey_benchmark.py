import json
from io import StringIO
from pathlib import Path

import pytest
from django.core.cache import cache
from django.core.management import call_command
from django.core.management.base import CommandError


FIXTURES = Path(__file__).parent / "fixtures" / "geoapify"


def _route_report(tmp_path):
    calls = [
        {
            "path": "/v1/geocode/search", "options": {"text": text}, "status": 200,
            "body": json.loads((FIXTURES / filename).read_text()),
        }
        for text, filename in (
            ("Chicago, IL, USA", "geocode-chicago.json"),
            ("Milwaukee, WI, USA", "geocode-milwaukee.json"),
        )
    ]
    calls.append({
        "path": "/v1/routing", "status": 200,
        "body": json.loads((FIXTURES / "chicago-milwaukee.json").read_text()),
    })
    report = tmp_path / "route.json"
    report.write_text(json.dumps({"calls": calls}))
    return report


@pytest.mark.integration
@pytest.mark.django_db
def test_cold_and_warm_samples_replay_without_clearing_redis(tmp_path):
    report = _route_report(tmp_path)
    output = tmp_path / "benchmark.json"
    sentinel = "test-benchmark-preserves-unrelated-cache"
    cache.set(sentinel, "keep", timeout=30)
    try:
        call_command("benchmark_journeys", fixture=report, output=output, iterations=3, stdout=StringIO())
        assert cache.get(sentinel) == "keep"
    finally:
        cache.delete(sentinel)
    measured = json.loads(output.read_text())
    assert measured["network"] == "offline_replay"
    assert measured["fresh_worker"]["external_calls"] == 3
    assert measured["cold_cache"]["request_count"] == measured["warm_cache"]["request_count"] == 3
    assert measured["cold_cache"]["external_calls_per_request"] == [3, 3, 3]
    assert measured["warm_cache"]["external_calls_per_request"] == [0, 0, 0]
    assert measured["warm_cache"]["station_stops"] == 0
    assert measured["cold_cache"]["p95_ms"] >= measured["cold_cache"]["p50_ms"] >= 0


def test_invalid_fixture_does_not_write_benchmark(tmp_path):
    report = tmp_path / "route.json"
    report.write_text('{"calls":[]}')
    output = tmp_path / "benchmark.json"
    with pytest.raises(CommandError, match="two geocodes and one route"):
        call_command("benchmark_journeys", fixture=report, output=output)
    assert not output.exists()
