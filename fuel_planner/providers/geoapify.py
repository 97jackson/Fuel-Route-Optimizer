from decimal import Decimal

import httpx

from fuel_planner.domain.route import Coordinate, ResolvedLocation, Route, RouteLeg, RouteStep
from fuel_planner.providers.contracts import ProviderError
from fuel_planner.regions import US_STATES


ROUTING_URL = "https://api.geoapify.com/v1/routing"
GEOCODING_URL = "https://api.geoapify.com/v1/geocode/search"
ATTRIBUTION = ("Geoapify", "OpenStreetMap contributors")
UNSUPPORTED_SUBDIVISIONS = frozenset({"AK", "HI", "PR", "GU", "VI", "AS", "MP", "UM"})
ENDPOINT_TYPES = frozenset({
    "amenity", "building", "street", "suburb", "district", "postcode", "city", "locality",
})
MIN_ADDRESS_CONFIDENCE = Decimal("0.95")


# Keep the original routing error import available to callers.
RouteProviderError = ProviderError


class GeoapifyProvider:
    def __init__(self, client: httpx.Client, api_key: str, *, before_request=None):
        self.client = client
        self.api_key = api_key
        self.before_request = before_request

    def route(self, origin: Coordinate, destination: Coordinate) -> Route:
        data = self._get_json(ROUTING_URL, {
            "waypoints": f"{origin.lat},{origin.lon}|{destination.lat},{destination.lon}",
            "mode": "drive",
            "units": "metric",
            "format": "geojson",
            "details": "admin_areas",
        })
        try:
            return _parse_route(data, origin, destination)
        except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
            raise ProviderError("INVALID_PROVIDER_RESPONSE", "The routing response is invalid.") from None

    def resolve(self, text: str) -> ResolvedLocation:
        if not isinstance(text, str) or not 1 <= len(text.strip()) <= 256:
            raise ProviderError("INVALID_LOCATION", "Enter a location between 1 and 256 characters.")
        text = text.strip()
        data = self._get_json(GEOCODING_URL, {"text": text, "format": "json", "limit": 5, "lang": "en"})
        try:
            return _parse_location(data, text)
        except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
            raise ProviderError("INVALID_PROVIDER_RESPONSE", "The geocoding response is invalid.") from None

    def _get_json(self, url: str, params: dict):
        if not self.api_key.strip():
            raise ProviderError("PROVIDER_UNAVAILABLE", "Geoapify is not configured.")

        if self.before_request is not None:
            self.before_request()
        try:
            response = self.client.get(url, params={**params, "apiKey": self.api_key}, follow_redirects=False)
        except httpx.TimeoutException:
            raise ProviderError("PROVIDER_TIMEOUT", "The Geoapify request timed out.") from None
        except httpx.RequestError:
            raise ProviderError("PROVIDER_UNAVAILABLE", "Geoapify is unavailable.") from None

        if response.status_code == 429:
            raise ProviderError("PROVIDER_RATE_LIMITED", "Geoapify rate limited the request.")
        if response.status_code != 200:
            raise ProviderError("PROVIDER_UNAVAILABLE", "Geoapify returned an error.")

        try:
            return response.json(parse_float=Decimal)
        except ValueError:
            raise ProviderError("INVALID_PROVIDER_RESPONSE", "Geoapify returned invalid JSON.") from None


GeoapifyRoutingProvider = GeoapifyProvider


def _coordinate(lon, lat) -> Coordinate:
    if type(lon) not in (int, Decimal) or type(lat) not in (int, Decimal):
        raise ValueError("Expected numeric coordinates.")
    return Coordinate(float(lon), float(lat))


def _parse_location(data, text: str) -> ResolvedLocation:
    results = data["results"]
    if not isinstance(results, list):
        raise ValueError("Expected a list of geocoding results.")

    matches = {}
    for item in results:
        rank = item.get("rank") or {}
        confidence = _number(rank.get("confidence", 0))
        if confidence > 1:
            raise ValueError("Invalid geocoding confidence.")
        if (
            confidence < MIN_ADDRESS_CONFIDENCE
            or rank.get("match_type") != "full_match"
            or item.get("result_type") not in ENDPOINT_TYPES
        ):
            continue

        coordinate = _coordinate(item["lon"], item["lat"])
        label, country = item["formatted"], item["country_code"]
        state, place_id = item.get("state_code"), item.get("place_id")
        if not isinstance(label, str) or not label.strip():
            raise ValueError("Expected a location label.")
        if not isinstance(country, str) or len(country) != 2 or not country.isalpha():
            raise ValueError("Expected a two-letter country code.")
        if (state is not None and not isinstance(state, str)) or (
            place_id is not None and not isinstance(place_id, str)
        ):
            raise ValueError("Invalid geocoding location identity.")
        country = country.upper()
        state = state.upper() if state else None
        identity = (coordinate, country, state)
        matches.setdefault(identity, ResolvedLocation(text, label, coordinate, country, state, place_id))

    if not matches:
        raise ProviderError("INVALID_LOCATION", "No confident match was found. Include a city and state.")
    if len(matches) > 1:
        raise ProviderError("INVALID_LOCATION", "More than one location matched. Please add more detail.")

    location = next(iter(matches.values()))
    if location.country_code != "US" or location.state_code in UNSUPPORTED_SUBDIVISIONS:
        raise ProviderError("UNSUPPORTED_REGION", "The location is outside the contiguous United States.")
    if location.state_code not in US_STATES and location.state_code != "DC":
        raise ProviderError("INVALID_LOCATION", "The location's US state could not be verified.")
    return location


def _number(value, *, positive=False) -> Decimal:
    if type(value) not in (int, Decimal):
        raise ValueError("Expected a JSON number.")
    number = Decimal(value)
    if not number.is_finite() or number < 0 or (positive and number == 0):
        raise ValueError("Invalid distance or duration.")
    return number


def _leg(line, payload) -> RouteLeg:
    points = tuple(_coordinate(lon, lat) for lon, lat in line)
    if len(points) < 2 or all(point == points[0] for point in points[1:]):
        raise ValueError("Route leg has no usable geometry.")

    steps = []
    last_index = 0
    for item in payload["steps"]:
        start, end = item["from_index"], item["to_index"]
        if type(start) is not int or type(end) is not int or not start == last_index <= end < len(points):
            raise ValueError("Step indexes must be contiguous and within the leg.")
        distance = _number(item["distance"])
        if distance > 0 and start == end:
            raise ValueError("A positive-distance step needs geometry.")
        steps.append(RouteStep(start, end, distance))
        last_index = end
    if last_index != len(points) - 1:
        raise ValueError("Steps do not cover the leg geometry.")

    distance = _number(payload["distance"], positive=True)
    # Metric fixtures include whole-metre step rounding. Allow up to one metre per step.
    if abs(sum(step.distance_m for step in steps) - distance) > len(steps):
        raise ValueError("Step distances do not reconcile with the leg.")
    return RouteLeg(points, tuple(steps), distance)


def _countries(properties) -> tuple[str, ...]:
    countries = properties.get("country_code", [])
    if not isinstance(countries, list):
        raise ValueError("Expected a list of country codes.")
    countries = list(countries)
    for area in properties.get("admin_areas", []):
        if area["country_code"]:
            countries.append(area["country_code"])
        if (area.get("state_code") or "").upper() in UNSUPPORTED_SUBDIVISIONS:
            raise ProviderError("UNSUPPORTED_REGION", "The route leaves the contiguous United States.")
    if any(not isinstance(code, str) or len(code) != 2 for code in countries):
        raise ValueError("Invalid country code.")
    result = tuple(sorted({code.upper() for code in countries}))
    if any(code != "US" for code in result):
        raise ProviderError("UNSUPPORTED_REGION", "The route leaves the contiguous United States.")
    return result


def _parse_route(data, origin: Coordinate, destination: Coordinate) -> Route:
    features = data["features"]
    if data["type"] != "FeatureCollection" or not isinstance(features, list):
        raise ValueError("Expected a GeoJSON feature collection.")
    if not features:
        raise ProviderError("ROUTE_NOT_FOUND", "Geoapify found no driving route.")
    if len(features) != 1:
        raise ValueError("Expected one route feature.")

    feature = features[0]
    properties = feature["properties"]
    geometry = feature["geometry"]
    geometry_type = geometry["type"]
    if feature["type"] != "Feature" or geometry_type not in ("LineString", "MultiLineString"):
        raise ValueError("Expected a line geometry.")
    if properties["distance_units"].lower() != "meters":
        raise ValueError("Expected metric route distances.")

    lines = geometry["coordinates"]
    if geometry_type == "LineString":
        lines = [lines]
    legs = tuple(_leg(line, payload) for line, payload in zip(lines, properties["legs"], strict=True))
    if not legs or any(a.points[-1] != b.points[0] for a, b in zip(legs, legs[1:])):
        raise ValueError("Route legs must connect in order.")

    distance = _number(properties["distance"], positive=True)
    if abs(sum(leg.distance_m for leg in legs) - distance) > len(legs):
        raise ValueError("Leg distances do not reconcile with the route.")
    time = properties.get("time")
    countries = _countries(properties)
    return Route(
        origin=origin,
        destination=destination,
        legs=legs,
        distance_m=distance,
        duration_s=_number(time) if time is not None else None,
        countries=countries,
        region_validation="provider_us" if countries else "unverified",
        attribution=ATTRIBUTION,
        provider="geoapify",
        geometry_type=geometry_type,
    )
