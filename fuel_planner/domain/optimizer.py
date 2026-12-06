from collections.abc import Sequence
from decimal import Decimal, localcontext

from fuel_planner.domain.entities import FuelPlan, FuelStop, FuelStopCandidate, VehicleConfig


METRES_PER_MILE = Decimal("1609.344")
ZERO = Decimal(0)


class CoverageError(ValueError):
    def __init__(self, from_position_m: Decimal, to_position_m: Decimal, available_range_m: Decimal):
        super().__init__("The available stations cannot cover a leg of the fixed route.")
        self.from_position_m = from_position_m
        self.to_position_m = to_position_m
        self.available_range_m = available_range_m
        self.candidate_count: int | None = None
        self.catalog_count: int | None = None


def _validate_vehicle(vehicle: VehicleConfig) -> None:
    capacity, efficiency = vehicle.capacity_gal, vehicle.efficiency_mpg
    initial, reserve = vehicle.initial_fuel_gal, vehicle.reserve_gal
    if not all(value.is_finite() for value in (capacity, efficiency, initial, reserve)):
        raise ValueError("Vehicle parameters must be finite.")
    if not (ZERO <= reserve <= initial <= capacity and reserve < capacity and efficiency > ZERO):
        raise ValueError("Invalid vehicle capacity, efficiency, starting fuel or reserve.")


def _selling_stations(
    candidates: Sequence[FuelStopCandidate], distance_m: Decimal,
) -> list[FuelStopCandidate]:
    if not distance_m.is_finite() or distance_m < ZERO:
        raise ValueError("Route distance must be finite and nonnegative.")

    seen = set()
    stations = []
    for candidate in candidates:
        position = candidate.route_position_m
        price = candidate.price_usd_per_gal
        if not position.is_finite() or not ZERO <= position <= distance_m:
            raise ValueError("Station position must be on the route.")
        if not price.is_finite() or price <= ZERO:
            raise ValueError("Station price must be finite and positive.")
        identity = (candidate.opis_id, candidate.occurrence_id)
        if identity in seen:
            raise ValueError("Each station occurrence must be unique.")
        seen.add(identity)
        if position < distance_m:
            stations.append(candidate)

    return sorted(stations, key=lambda stop: (
        stop.route_position_m, stop.price_usd_per_gal, stop.opis_id, stop.occurrence_id,
    ))


def _target_range(
    stations: list[FuelStopCandidate], index: int, distance_m: Decimal, full_range_m: Decimal,
) -> Decimal:
    current = stations[index]
    for next_index in range(index + 1, len(stations)):
        later = stations[next_index]
        gap = later.route_position_m - current.route_position_m
        if gap > full_range_m:
            break
        if later.price_usd_per_gal < current.price_usd_per_gal:
            return gap
    return min(full_range_m, distance_m - current.route_position_m)


def _travel(position: Decimal, destination: Decimal, available_range_m: Decimal) -> Decimal:
    gap = destination - position
    if gap > available_range_m:
        raise CoverageError(position, destination, available_range_m)
    return available_range_m - gap


def optimize(
    candidates: Sequence[FuelStopCandidate],
    distance_m: Decimal,
    vehicle: VehicleConfig = VehicleConfig(),
) -> FuelPlan:
    """Minimize additional fuel expenditure on a fixed path with continuous purchases."""
    _validate_vehicle(vehicle)
    stations = _selling_stations(candidates, distance_m)

    # Track usable fuel in equivalent metres above reserve so division rounding
    # does not accumulate across legs or affect exact range comparisons.
    with localcontext() as context:
        context.prec = 40
        metres_per_gallon = METRES_PER_MILE * vehicle.efficiency_mpg
        reserve = vehicle.reserve_gal
        available = (vehicle.initial_fuel_gal - reserve) * metres_per_gallon
        consumed = distance_m / metres_per_gallon
        if available >= distance_m:
            final = reserve + (available - distance_m) / metres_per_gallon
            return FuelPlan((), distance_m, consumed, ZERO, final, ZERO)

        full_range = (vehicle.capacity_gal - reserve) * metres_per_gallon
        previous = last_stop = ZERO
        purchased_range = ZERO
        stops = []
        for index, candidate in enumerate(stations):
            position = candidate.route_position_m
            available = _travel(previous, position, available)
            target = _target_range(stations, index, distance_m, full_range)
            if target > available:
                additional = target - available
                purchase = additional / metres_per_gallon
                stops.append(FuelStop(
                    candidate=candidate,
                    leg_distance_m=position - last_stop,
                    arrival_gal=reserve + available / metres_per_gallon,
                    purchase_gal=purchase,
                    departure_gal=reserve + target / metres_per_gallon,
                    unrounded_cost=purchase * candidate.price_usd_per_gal,
                ))
                available = target
                purchased_range += additional
                last_stop = position
            previous = position

        available = _travel(previous, distance_m, available)
        return FuelPlan(
            stops=tuple(stops),
            distance_m=distance_m,
            consumed_gal=consumed,
            purchased_gal=purchased_range / metres_per_gallon,
            final_gal=reserve + available / metres_per_gallon,
            raw_cost=sum((stop.unrounded_cost for stop in stops), ZERO),
        )
