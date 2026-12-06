from collections.abc import Sequence
from dataclasses import replace
from decimal import Decimal, localcontext

from fuel_planner.domain.entities import FuelPlan, VehicleConfig
from fuel_planner.domain.optimizer import CoverageError, optimize
from fuel_planner.domain.stations import StationMatch


class DetourValidationError(ValueError):
    def __init__(self, gap: CoverageError):
        super().__init__("The selected fuel stops are unreachable after adding estimated detours.")
        self.gap = gap


def estimate_detours(
    base_plan: FuelPlan,
    route_matches: Sequence[StationMatch],
    vehicle: VehicleConfig = VehicleConfig(),
) -> FuelPlan:
    """Recalculate fuel for the selected stations with geometric round-trip offsets."""
    if not base_plan.stops:
        return base_plan

    matches_by_id = {(match.station.opis_id, match.occurrence_id): match for match in route_matches}
    visits = []
    for stop in base_plan.stops:
        candidate = stop.candidate
        match = matches_by_id.get((candidate.opis_id, candidate.occurrence_id))
        if match is None or match.fuel_candidate() != candidate:
            raise ValueError("Each selected stop requires its original route match.")
        if not match.offset_m.is_finite() or match.offset_m < 0:
            raise ValueError("Station offset must be finite and nonnegative.")
        visits.append(match)

    with localcontext() as context:
        context.prec = 40
        while True:
            extra = Decimal(0)
            adjusted = []
            for match in visits:
                # Previous visits contributed their round trips. This station
                # contributes only its inbound offset to its own route position.
                adjusted.append(replace(
                    match.fuel_candidate(),
                    route_position_m=match.route_position_m + extra + match.offset_m,
                ))
                extra += 2 * match.offset_m

            try:
                plan = optimize(adjusted, base_plan.distance_m + extra, vehicle)
            except CoverageError as gap:
                raise DetourValidationError(gap) from gap
            if len(plan.stops) == len(visits):
                return plan

            purchased_at = {(stop.candidate.opis_id, stop.candidate.occurrence_id) for stop in plan.stops}
            visits = [match for match in visits if (match.station.opis_id, match.occurrence_id) in purchased_at]
