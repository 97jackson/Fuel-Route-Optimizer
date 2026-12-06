from dataclasses import dataclass
from decimal import Decimal
from math import isfinite


@dataclass(frozen=True)
class Coordinate:
    lon: float
    lat: float

    def __post_init__(self):
        if not (
            isfinite(self.lon) and -180 <= self.lon <= 180
            and isfinite(self.lat) and -90 <= self.lat <= 90
        ):
            raise ValueError("Invalid longitude or latitude.")


@dataclass(frozen=True)
class ResolvedLocation:
    input_text: str
    label: str
    coordinate: Coordinate
    country_code: str
    state_code: str | None
    place_id: str | None = None


@dataclass(frozen=True)
class RouteStep:
    from_index: int
    to_index: int
    distance_m: Decimal


@dataclass(frozen=True)
class RouteLeg:
    points: tuple[Coordinate, ...]
    steps: tuple[RouteStep, ...]
    distance_m: Decimal


@dataclass(frozen=True)
class Route:
    origin: Coordinate
    destination: Coordinate
    legs: tuple[RouteLeg, ...]
    distance_m: Decimal
    duration_s: Decimal | None
    countries: tuple[str, ...]
    region_validation: str
    attribution: tuple[str, ...]
    provider: str
    geometry_type: str

    @property
    def snapped_origin(self) -> Coordinate:
        return self.legs[0].points[0]

    @property
    def snapped_destination(self) -> Coordinate:
        return self.legs[-1].points[-1]
