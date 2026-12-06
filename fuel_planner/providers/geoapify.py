from decimal import Decimal

import httpx

from fuel_planner.domain.route import Coordinate, Route, RouteLeg, RouteStep


ROUTING_URL = "https://api.geoapify.com/v1/routing"
ATTRIBUTION = ("Geoapify", "OpenStreetMap contributors")
UNSUPPORTED_SUBDIVISIONS = frozenset({"AK", "HI", "PR", "GU", "VI", "AS", "MP", "UM"})


class RouteProviderError(RuntimeError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


class GeoapifyRoutingProvider:
    def __init__(self, client: httpx.Client, api_key: str):
        self.client = client
        self.api_key = api_key

    def route(self, origin: Coordinate, destination: Coordinate) -> Route:
        if not self.api_key.strip():
            raise RouteProviderError("PROVIDER_UNAVAILABLE", "Geoapify is not configured.")

        try:
            response = self.client.get(
                ROUTING_URL,
                params={
                    "apiKey": self.api_key,
                    "waypoints": f"{origin.lat},{origin.lon}|{destination.lat},{destination.lon}",
                    "mode": "drive",
                    "units": "metric",
                    "format": "geojson",
                    "details": "admin_areas",
                },
                follow_redirects=False,
            )
        except httpx.TimeoutException:
            raise RouteProviderError("PROVIDER_TIMEOUT", "The routing request timed out.") from None
        except httpx.RequestError:
            raise RouteProviderError("PROVIDER_UNAVAILABLE", "The routing service is unavailable.") from None

        if response.status_code == 429:
            raise RouteProviderError("PROVIDER_RATE_LIMITED", "The routing service rate limited the request.")
        if response.status_code != 200:
            raise RouteProviderError("PROVIDER_UNAVAILABLE", "The routing service returned an error.")

        try:
            return _parse_route(response.json(parse_float=Decimal), origin, destination)
        except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
            raise RouteProviderError("INVALID_PROVIDER_RESPONSE", "The routing response is invalid.") from None


def _number(value, *, positive=False) -> Decimal:
    if type(value) not in (int, Decimal):
        raise ValueError("Expected a JSON number.")
    number = Decimal(value)
    if not number.is_finite() or number < 0 or (positive and number == 0):
        raise ValueError("Invalid distance or duration.")
    return number


def _leg(line, payload) -> RouteLeg:
    points = []
    for lon, lat in line:
        if type(lon) not in (int, Decimal) or type(lat) not in (int, Decimal):
            raise ValueError("Expected numeric coordinates.")
        points.append(Coordinate(float(lon), float(lat)))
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
    return RouteLeg(tuple(points), tuple(steps), distance)


def _countries(properties) -> tuple[str, ...]:
    countries = properties.get("country_code", [])
    if not isinstance(countries, list):
        raise ValueError("Expected a list of country codes.")
    countries = list(countries)
    for area in properties.get("admin_areas", []):
        if area["country_code"]:
            countries.append(area["country_code"])
        if (area.get("state_code") or "").upper() in UNSUPPORTED_SUBDIVISIONS:
            raise RouteProviderError("UNSUPPORTED_REGION", "The route leaves the contiguous United States.")
    if any(not isinstance(code, str) or len(code) != 2 for code in countries):
        raise ValueError("Invalid country code.")
    result = tuple(sorted({code.upper() for code in countries}))
    if any(code != "US" for code in result):
        raise RouteProviderError("UNSUPPORTED_REGION", "The route leaves the contiguous United States.")
    return result


def _parse_route(data, origin: Coordinate, destination: Coordinate) -> Route:
    features = data["features"]
    if data["type"] != "FeatureCollection" or not isinstance(features, list):
        raise ValueError("Expected a GeoJSON feature collection.")
    if not features:
        raise RouteProviderError("ROUTE_NOT_FOUND", "Geoapify found no driving route.")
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
