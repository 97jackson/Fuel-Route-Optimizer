from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
from math import ceil, cos, radians

from pyproj import CRS, Geod, Transformer
from pyproj.enums import TransformDirection
from shapely.geometry import LineString, Point, box
from shapely.strtree import STRtree

from fuel_planner.domain.route import Coordinate, Route
from fuel_planner.domain.stations import StationCatalogSnapshot, StationMatch


CORRIDOR_RADIUS_M = Decimal("3218.688")
ROUND_OFF_M = 0.000001
MAX_SEGMENT_M = 2000
GEOD = Geod(ellps="WGS84")
ORIGIN = Point(0, 0)


@dataclass(frozen=True)
class Segment:
    start: Coordinate
    end: Coordinate
    length_m: float
    road_start_m: Decimal
    road_end_m: Decimal


@dataclass
class Encounter:
    last_segment: int
    nearest: StationMatch


def _edges(points):
    for start, end in zip(points, points[1:]):
        bearing, _, length = GEOD.inv(start.lon, start.lat, end.lon, end.lat)
        if not length:
            continue
        parts = ceil(length / MAX_SEGMENT_M)
        previous = start
        for part in range(1, parts):
            lon, lat, _ = GEOD.fwd(start.lon, start.lat, bearing, length * part / parts)
            point = Coordinate(lon, lat)
            yield previous, point, length / parts
            previous = point
        yield previous, end, length / parts


def _segments(route: Route):
    total_legs = sum(leg.distance_m for leg in route.legs)
    if total_legs <= 0:
        raise ValueError("Route geometry has no positive leg distance.")
    legs_before = Decimal(0)
    for leg in route.legs:
        leg_start = route.distance_m * legs_before / total_legs
        legs_before += leg.distance_m
        leg_end = route.distance_m * legs_before / total_legs
        total_steps = sum(step.distance_m for step in leg.steps)
        if total_steps <= 0:
            raise ValueError("Route leg has no positive step distance.")

        steps_before = Decimal(0)
        for step in leg.steps:
            step_start = leg_start + (leg_end - leg_start) * steps_before / total_steps
            steps_before += step.distance_m
            step_end = leg_start + (leg_end - leg_start) * steps_before / total_steps
            edges = list(_edges(leg.points[step.from_index:step.to_index + 1]))
            if not edges:
                if step.distance_m:
                    raise ValueError("Positive route step has no usable geometry.")
                continue
            lengths = [Decimal(str(length)) for _, _, length in edges]
            total = sum(lengths)
            before = Decimal(0)
            for (start, end, length), weight in zip(edges, lengths, strict=True):
                road_start = step_start + (step_end - step_start) * before / total
                before += weight
                road_end = step_start + (step_end - step_start) * before / total
                yield Segment(start, end, length, road_start, road_end)


def _station_transform(point: Coordinate) -> Transformer:
    local = CRS.from_proj4(f"+proj=aeqd +lat_0={point.lat} +lon_0={point.lon} +ellps=WGS84 +units=m")
    return Transformer.from_crs("EPSG:4326", local, always_xy=True)


def _nearest(segment: Segment, transform: Transformer):
    start = transform.transform(segment.start.lon, segment.start.lat)
    end = transform.transform(segment.end.lon, segment.end.lat)
    line = LineString([start, end])
    fraction = line.project(ORIGIN, normalized=True)
    nearest = line.interpolate(fraction, normalized=True)
    return fraction, nearest, ORIGIN.distance(nearest)


class StationSearch:
    """Use one index for a station snapshot and reuse it across routes."""

    def __init__(self, snapshot: StationCatalogSnapshot):
        self.snapshot = snapshot
        self.index = STRtree([Point(s.coordinate.lon, s.coordinate.lat) for s in snapshot.stations])

    def _candidate_indexes(self, segment: Segment, radius: float):
        # The whole subsegment is within its geodesic length of its start.
        # Use a conservative lower bound on metres per degree to form a wider box.
        lat_pad = (segment.length_m + radius + ROUND_OFF_M) / 110_000
        lon, lat = segment.start.lon, segment.start.lat
        max_lat = abs(lat) + lat_pad
        if max_lat >= 80:
            return range(len(self.snapshot.stations))
        lon_pad = lat_pad / cos(radians(max_lat))
        if lon - lon_pad <= -180 or lon + lon_pad >= 180:
            return range(len(self.snapshot.stations))
        return self.index.query(box(lon - lon_pad, lat - lat_pad, lon + lon_pad, lat + lat_pad))

    def find(self, route: Route, radius_m: Decimal = CORRIDOR_RADIUS_M) -> tuple[StationMatch, ...]:
        if not radius_m.is_finite() or radius_m <= 0:
            raise ValueError("Corridor radius must be finite and positive.")
        if not route.distance_m or not self.snapshot.stations:
            return ()

        radius = float(radius_m)
        transforms = {}
        encounters = defaultdict(list)
        for segment_index, segment in enumerate(_segments(route)):
            for index in self._candidate_indexes(segment, radius):
                station = self.snapshot.stations[index]
                if index not in transforms:
                    transforms[index] = _station_transform(station.coordinate)
                transform = transforms[index]
                fraction, nearest, offset = _nearest(segment, transform)
                if offset > radius + ROUND_OFF_M:
                    continue

                runs = encounters[index]
                previous = runs[-1] if runs and runs[-1].last_segment == segment_index - 1 else None
                if previous is not None:
                    previous.last_segment = segment_index
                    if offset >= float(previous.nearest.offset_m):
                        continue

                position = segment.road_start_m + (
                    segment.road_end_m - segment.road_start_m
                ) * Decimal(str(fraction))
                lon, lat = transform.transform(nearest.x, nearest.y, direction=TransformDirection.INVERSE)
                occurrence = len(runs) - 1 if previous is not None else len(runs)
                match = StationMatch(
                    station, f"{station.opis_id}:{occurrence}", position, Decimal(str(offset)),
                    Coordinate(lon, lat),
                )
                if previous is None:
                    runs.append(Encounter(segment_index, match))
                else:
                    previous.nearest = match

        return tuple(sorted(
            (encounter.nearest for runs in encounters.values() for encounter in runs),
            key=lambda match: (
                match.route_position_m, match.station.price_usd_per_gal,
                match.station.opis_id, match.occurrence_id,
            ),
        ))
