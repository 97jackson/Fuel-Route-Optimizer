import json
from decimal import Decimal
from pathlib import Path

import httpx
import pytest

from fuel_planner.domain.route import Coordinate
from fuel_planner.providers.geoapify import GeoapifyRoutingProvider, RouteProviderError


@pytest.fixture
def saved_route():
    path = Path(__file__).parent / "fixtures/geoapify/chicago-milwaukee.json"
    return json.loads(path.read_text())


def request_route(handler):
    with httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True) as client:
        provider = GeoapifyRoutingProvider(client, "test-key")
        return provider.route(Coordinate(-87.62, 41.88), Coordinate(-87.91, 43.04))


def test_route_from_saved_response(saved_route):
    calls = []

    def handle(request):
        calls.append(request)
        return httpx.Response(200, json=saved_route)

    route = request_route(handle)
    assert len(calls) == 1
    assert calls[0].url.host == "api.geoapify.com"
    assert calls[0].url.path == "/v1/routing"
    assert dict(calls[0].url.params) == {
        "apiKey": "test-key", "waypoints": "41.88,-87.62|43.04,-87.91",
        "mode": "drive", "units": "metric", "format": "geojson", "details": "admin_areas",
    }
    assert route.distance_m == Decimal("149782")
    assert route.duration_s == Decimal("5684.455")
    assert len(route.legs[0].points) == 1395
    assert route.legs[0].steps[-1].to_index == 1394
    lon, lat = saved_route["features"][0]["geometry"]["coordinates"][0][0]
    assert route.snapped_origin == Coordinate(lon, lat)
    assert route.origin == Coordinate(-87.62, 41.88)
    assert route.countries == ("US",)
    assert "OpenStreetMap contributors" in route.attribution


@pytest.mark.parametrize(("status", "code"), [
    (302, "PROVIDER_UNAVAILABLE"),
    (429, "PROVIDER_RATE_LIMITED"),
    (503, "PROVIDER_UNAVAILABLE"),
])
def test_request_errors_are_safe_and_do_not_retry(status, code):
    calls = []

    def handle(request):
        calls.append(request)
        return httpx.Response(
            status, headers={"Location": "/other"}, text="secret example response",
        )

    with pytest.raises(RouteProviderError) as error:
        request_route(handle)
    assert len(calls) == 1
    assert error.value.code == code
    assert "test-key" not in str(error.value)
    assert "secret example response" not in str(error.value)


def test_timeout_returns_safe_error():
    def handle(request):
        raise httpx.ReadTimeout(str(request.url), request=request)

    with pytest.raises(RouteProviderError) as error:
        request_route(handle)
    assert error.value.code == "PROVIDER_TIMEOUT"
    assert "test-key" not in str(error.value)


def test_empty_route_collection_means_no_route():
    with pytest.raises(RouteProviderError) as error:
        request_route(lambda _: httpx.Response(200, json={"type": "FeatureCollection", "features": []}))
    assert error.value.code == "ROUTE_NOT_FOUND"


@pytest.mark.parametrize("problem", ["missing_points", "bad_step", "bad_units", "distance_mismatch"])
def test_rejects_malformed_routes(saved_route, problem):
    feature = saved_route["features"][0]
    properties = feature["properties"]
    if problem == "missing_points":
        feature["geometry"]["coordinates"] = [[]]
    elif problem == "bad_step":
        properties["legs"][0]["steps"][0]["to_index"] = 999999
    elif problem == "bad_units":
        properties["distance_units"] = "miles"
    else:
        properties["legs"][0]["steps"][0]["distance"] *= 2
    with pytest.raises(RouteProviderError) as error:
        request_route(lambda _: httpx.Response(200, json=saved_route))
    assert error.value.code == "INVALID_PROVIDER_RESPONSE"


def test_rejects_a_known_international_crossing(saved_route):
    saved_route["features"][0]["properties"]["country_code"] = ["us", "ca"]
    with pytest.raises(RouteProviderError) as error:
        request_route(lambda _: httpx.Response(200, json=saved_route))
    assert error.value.code == "UNSUPPORTED_REGION"


def test_route_without_region_metadata_records_uncertainty(saved_route):
    properties = saved_route["features"][0]["properties"]
    del properties["country_code"], properties["admin_areas"]
    route = request_route(lambda _: httpx.Response(200, json=saved_route))
    assert route.region_validation == "unverified"
