import json
from pathlib import Path

import httpx
import pytest

from fuel_planner.domain.route import Coordinate
from fuel_planner.providers.contracts import ProviderError
from fuel_planner.providers.geoapify import GeoapifyProvider


def recorded_response(name):
    path = Path(__file__).parent / "fixtures" / "geoapify" / f"{name}.json"
    return json.loads(path.read_text(encoding="utf-8"))


def resolve(payload, text):
    with httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(200, json=payload))) as client:
        return GeoapifyProvider(client, "test-key").resolve(text)


def test_resolves_text_and_passes_coordinates_to_routing():
    calls = []
    responses = iter(["geocode-chicago", "geocode-milwaukee", "chicago-milwaukee"])

    def handle(request):
        calls.append(request)
        return httpx.Response(200, json=recorded_response(next(responses)))

    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        provider = GeoapifyProvider(client, "test-key")
        first = provider.resolve("  Chicago, IL, USA  ")
        second = provider.resolve("Milwaukee, WI, USA")
        route = provider.route(first.coordinate, second.coordinate)

    assert first.input_text == "Chicago, IL, USA"
    assert first.label == "Chicago, IL, United States of America"
    assert first.coordinate == Coordinate(-87.6244212, 41.8755616)
    assert (first.country_code, first.state_code) == ("US", "IL")
    assert first.place_id
    assert route.distance_m == 149782
    assert [call.url.path for call in calls] == [
        "/v1/geocode/search", "/v1/geocode/search", "/v1/routing",
    ]
    assert dict(calls[0].url.params) == {
        "text": "Chicago, IL, USA", "format": "json", "limit": "5", "lang": "en",
        "apiKey": "test-key",
    }


def test_springfield_requires_more_detail():
    with pytest.raises(ProviderError, match="more detail") as error:
        resolve(recorded_response("geocode-springfield"), "Springfield, USA")
    assert error.value.code == "INVALID_LOCATION"


@pytest.mark.parametrize("response", ["geocode-unknown", None])
def test_low_confidence_and_empty_results_are_unresolved(response):
    payload = recorded_response(response) if response else {"results": []}
    with pytest.raises(ProviderError) as error:
        resolve(payload, "qzxqv-spot-check nonexistent location 999999")
    assert error.value.code == "INVALID_LOCATION"


def test_duplicate_rows_for_same_coordinates_are_one_match():
    payload = recorded_response("geocode-chicago")
    payload["results"] *= 2
    assert resolve(payload, "Chicago, IL").state_code == "IL"


def test_unique_foreign_result_is_unsupported():
    payload = recorded_response("geocode-chicago")
    payload["results"][0]["country_code"] = "CA"
    with pytest.raises(ProviderError) as error:
        resolve(payload, "Chicago")
    assert error.value.code == "UNSUPPORTED_REGION"


def test_coarser_match_cannot_replace_requested_address():
    payload = recorded_response("geocode-chicago")
    payload["results"][0]["rank"]["match_type"] = "match_by_city_or_disrict"
    with pytest.raises(ProviderError) as error:
        resolve(payload, "Missing building, Chicago, IL")
    assert error.value.code == "INVALID_LOCATION"


def test_malformed_high_confidence_coordinate_is_a_provider_error():
    payload = recorded_response("geocode-chicago")
    payload["results"][0]["lat"] = 91
    with pytest.raises(ProviderError) as error:
        resolve(payload, "Chicago")
    assert error.value.code == "INVALID_PROVIDER_RESPONSE"


@pytest.mark.parametrize("value", [" ", None, "A" * 257])
def test_invalid_input_makes_no_upstream_request(value):
    def handle(_):
        pytest.fail("Invalid input made an HTTP request.")

    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        with pytest.raises(ProviderError) as error:
            GeoapifyProvider(client, "test-key").resolve(value)
    assert error.value.code == "INVALID_LOCATION"


def test_geocoding_rate_limit_is_a_safe_error():
    def handle(_):
        return httpx.Response(429, text="test-key must stay out of error messages")

    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        with pytest.raises(ProviderError) as error:
            GeoapifyProvider(client, "test-key").resolve("Chicago, IL")
    assert error.value.code == "PROVIDER_RATE_LIMITED"
    assert "test-key" not in str(error.value)
