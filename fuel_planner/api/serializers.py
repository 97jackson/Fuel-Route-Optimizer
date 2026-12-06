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


def _location(location):
    return {
        "input_text": location.input_text,
        "label": location.label,
        "coordinate": _coordinate(location.coordinate),
        "country_code": location.country_code,
        "state_code": location.state_code,
    }


def _route(result):
    route = result.route
    if route is None:
        return {
            "geometry": {"type": "Point", "coordinates": _coordinate(result.origin.coordinate)},
            "distance_miles": "0.000", "duration_seconds": None, "provider": None,
            "region_validation": "not_applicable", "attribution": [],
        }
    lines = [[_coordinate(point) for point in leg.points] for leg in route.legs]
    return {
        "geometry": {
            "type": route.geometry_type, "coordinates": lines[0] if route.geometry_type == "LineString" else lines,
        },
        "distance_miles": miles(route.distance_m),
        "duration_seconds": float(route.duration_s) if route.duration_s is not None else None,
        "provider": route.provider,
        "region_validation": route.region_validation,
        "attribution": list(route.attribution),
    }


def _stop(stop, match, cost):
    station = match.station
    return {
        "opis_id": station.opis_id, "occurrence_id": match.occurrence_id, "name": station.name,
        "address": station.address, "city": station.city, "state": station.state,
        "coordinate": _coordinate(station.coordinate),
        "projected_coordinate": _coordinate(match.projected_coordinate),
        "route_position_miles": miles(match.route_position_m), "offset_miles": miles(match.offset_m),
        "inbound_leg_miles": miles(stop.leg_distance_m),
        "arrival_fuel_gallons": f"{stop.arrival_gal:.6f}",
        "purchase_gallons": f"{stop.purchase_gal:.6f}",
        "departure_fuel_gallons": f"{stop.departure_gal:.6f}",
        "price_usd_per_gallon": f"{station.price_usd_per_gal:.12f}",
        "purchase_cost_usd": str(cost),
    }


def journey_response(result, request_id):
    base, estimated, vehicle = result.base_plan, result.estimated_plan, result.vehicle
    matches = {(match.station.opis_id, match.occurrence_id): match for match in result.matches}
    costs = [_cents(stop.unrounded_cost) for stop in estimated.stops]
    stops = [
        _stop(stop, matches[(stop.candidate.opis_id, stop.candidate.occurrence_id)], cost)
        for stop, cost in zip(estimated.stops, costs, strict=True)
    ]
    total = _cents(estimated.raw_cost)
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
    return {
        "request_id": request_id,
        "origin": _location(result.origin), "destination": _location(result.destination),
        "route": _route(result),
        "vehicle": {
            "capacity_gallons": f"{vehicle.capacity_gal:.6f}", "efficiency_mpg": str(vehicle.efficiency_mpg),
            "initial_fuel_gallons": f"{vehicle.initial_fuel_gal:.6f}", "reserve_gallons": f"{vehicle.reserve_gal:.6f}",
            "maximum_range_miles": f"{(vehicle.capacity_gal - vehicle.reserve_gal) * vehicle.efficiency_mpg:.3f}",
        },
        "fuel_stops": stops,
        "summary": {
            "base_distance_miles": miles(base.distance_m),
            "estimated_detour_miles": miles(estimated.distance_m - base.distance_m),
            "estimated_total_distance_miles": miles(estimated.distance_m),
            "estimated_fuel_consumed_gallons": f"{estimated.consumed_gal:.6f}",
            "fuel_purchased_gallons": f"{estimated.purchased_gal:.6f}",
            "remaining_fuel_gallons": f"{estimated.final_gal:.6f}",
            "selected_stop_count": len(stops),
            "base_model_minimum_purchase_cost_usd": str(_cents(base.raw_cost)),
            "estimated_total_purchase_cost_usd": str(total),
            "rounding_adjustment_usd": f"{total - sum(costs):.2f}",
        },
        "assumptions": {
            "optimization_scope": "fixed_route", "initial_fuel_cost_included": False, "partial_refuelling": True,
            "price_unit": "USD_per_US_gallon_assumed", "fuel_type": "unspecified", "price_timestamp": None,
            "corridor_radius_miles": "2.000", "detour_model": "twice_geometric_offset",
            "detour_aware_global_optimality": False,
        },
        "warnings": warnings,
        "dataset": {
            "version": result.dataset_version, "accepted_us_stations": result.accepted_stations,
            "total_us_stations": None,
        },
        "diagnostics": {
            "external_calls": result.external_calls, "provider_cache_hits": result.cache_hits,
            "planning_ms": result.elapsed_ms,
        },
    }
