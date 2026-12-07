from decimal import ROUND_HALF_UP, Decimal

from rest_framework import serializers

from fuel_planner.domain.optimizer import METRES_PER_MILE


class LocationField(serializers.CharField):
    def to_internal_value(self, data):
        if not isinstance(data, str):
            raise serializers.ValidationError("Enter a location as text.")
        return super().to_internal_value(data)


class JourneyRequestSerializer(serializers.Serializer):
    start = LocationField(max_length=256)
    destination = LocationField(max_length=256)

    def to_internal_value(self, data):
        if isinstance(data, dict) and set(data) - set(self.fields):
            raise serializers.ValidationError({"non_field_errors": ["Only start and destination are accepted."]})
        return super().to_internal_value(data)


def miles(metres):
    return f"{metres / METRES_PER_MILE:.3f}"


def _cents(value):
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _coordinate(point):
    return [point.lon, point.lat]


def _route(result):
    route = result.route
    if route is None:
        return {
            "geometry": {"type": "Point", "coordinates": _coordinate(result.origin.coordinate)},
            "distance_miles": "0.000", "duration_seconds": None,
        }
    lines = [[_coordinate(point) for point in leg.points] for leg in route.legs]
    return {
        "geometry": {
            "type": route.geometry_type, "coordinates": lines[0] if route.geometry_type == "LineString" else lines,
        },
        "distance_miles": miles(route.distance_m),
        "duration_seconds": float(route.duration_s) if route.duration_s is not None else None,
    }


def _stop(stop, match, cost):
    station = match.station
    return {
        "name": station.name,
        "address": station.address, "city": station.city, "state": station.state,
        "coordinate": _coordinate(station.coordinate),
        "route_position_miles": miles(match.route_position_m),
        "purchase_gallons": f"{stop.purchase_gal:.6f}",
        "price_usd_per_gallon": f"{station.price_usd_per_gal:.12f}",
        "purchase_cost_usd": str(cost),
    }


def journey_response(result, request_id):
    estimated = result.estimated_plan
    matches = {(match.station.opis_id, match.occurrence_id): match for match in result.matches}
    costs = [_cents(stop.unrounded_cost) for stop in estimated.stops]
    stops = [
        _stop(stop, matches[(stop.candidate.opis_id, stop.candidate.occurrence_id)], cost)
        for stop, cost in zip(estimated.stops, costs, strict=True)
    ]
    total = _cents(estimated.raw_cost)
    summary = {
        "estimated_total_distance_miles": miles(estimated.distance_m),
        "estimated_fuel_used_gallons": f"{estimated.consumed_gal:.6f}",
        "fuel_purchased_gallons": f"{estimated.purchased_gal:.6f}",
        "estimated_fuel_purchase_cost_usd": str(total),
    }
    adjustment = total - sum(costs)
    if adjustment:
        summary["rounding_adjustment_usd"] = f"{adjustment:.2f}"
    warnings = []
    if stops:
        warnings.extend([
            {"code": "ESTIMATED_DETOURS", "message": "Station access and detour mileage are estimated."},
            {"code": "ESTIMATED_PRICES", "message": "Fuel prices use undated CSV observations."},
        ])
    if result.accepted_stations is not None:
        warnings.append({"code": "PARTIAL_CATALOG", "message": "The verified station catalog covers a subset of the dataset."})
    if result.route is not None and result.route.region_validation == "unverified":
        warnings.append({"code": "REGION_UNVERIFIED", "message": "The provider did not verify the route's countries."})
    response = {
        "request_id": request_id,
        "origin": result.origin.label, "destination": result.destination.label,
        "route": _route(result),
        "fuel_stops": stops,
        "summary": summary,
    }
    if warnings:
        response["warnings"] = warnings
    return response
