from dataclasses import dataclass
from decimal import Decimal

from fuel_planner.domain.entities import FuelStopCandidate
from fuel_planner.domain.route import Coordinate


@dataclass(frozen=True)
class StationRecord:
    opis_id: int
    name: str
    address: str
    city: str
    state: str
    price_usd_per_gal: Decimal
    coordinate: Coordinate
    source_url: str | None = None


@dataclass(frozen=True)
class StationCatalogSnapshot:
    dataset_version: str | None
    stations: tuple[StationRecord, ...]


@dataclass(frozen=True)
class StationMatch:
    station: StationRecord
    occurrence_id: str
    route_position_m: Decimal
    offset_m: Decimal
    projected_coordinate: Coordinate

    def fuel_candidate(self) -> FuelStopCandidate:
        return FuelStopCandidate(
            self.station.opis_id, self.occurrence_id, self.route_position_m, self.station.price_usd_per_gal,
        )
