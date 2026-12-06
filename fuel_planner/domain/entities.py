from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class VehicleConfig:
    capacity_gal: Decimal = Decimal("50")
    efficiency_mpg: Decimal = Decimal("10")
    initial_fuel_gal: Decimal = Decimal("50")
    reserve_gal: Decimal = Decimal("0")


@dataclass(frozen=True)
class FuelStopCandidate:
    opis_id: int
    occurrence_id: str
    route_position_m: Decimal
    price_usd_per_gal: Decimal


@dataclass(frozen=True)
class FuelStop:
    candidate: FuelStopCandidate
    leg_distance_m: Decimal
    arrival_gal: Decimal
    purchase_gal: Decimal
    departure_gal: Decimal
    unrounded_cost: Decimal


@dataclass(frozen=True)
class FuelPlan:
    stops: tuple[FuelStop, ...]
    distance_m: Decimal
    consumed_gal: Decimal
    purchased_gal: Decimal
    final_gal: Decimal
    raw_cost: Decimal
