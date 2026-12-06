from decimal import Decimal as D

import pytest
from pyproj import Geod

from fuel_planner.domain.route import Coordinate, Route, RouteLeg, RouteStep
from fuel_planner.domain.stations import StationCatalogSnapshot, StationRecord
from fuel_planner.spatial.route_search import StationSearch


GEOD = Geod(ellps="WGS84")
ORIGIN = Coordinate(-95, 40)


def move(origin, bearing, metres):
    lon, lat, _ = GEOD.fwd(origin.lon, origin.lat, bearing, metres)
    return Coordinate(lon, lat)


def route(points, distance, steps=None):
    total = D(distance)
    leg = RouteLeg(tuple(points), steps or (RouteStep(0, len(points) - 1, total),), total)
    return Route(points[0], points[-1], (leg,), total, None, ("US",), "provider_us", (), "test", "LineString")


def search(*locations):
    stations = tuple(
        StationRecord(index, f"Station {index}", "Sample address", "Sample", "KS", D("3.25"), point)
        for index, point in enumerate(locations, 1)
    )
    return StationSearch(StationCatalogSnapshot("test", stations))


def test_two_mile_boundary_is_inclusive():
    road = route([ORIGIN, move(ORIGIN, 0, 12_000)], 18_000)
    finder = search(
        ORIGIN, move(ORIGIN, 180, 3_000), move(ORIGIN, 180, 3_218.688),
        move(ORIGIN, 180, 3_218.689),
    )
    hits = finder.find(road)
    assert [hit.station.opis_id for hit in hits] == [1, 2, 3]
    assert float(hits[-1].offset_m) == pytest.approx(3218.688, abs=0.000001)


def test_position_uses_provider_step_distances_and_keeps_distinct_stations():
    points = [move(ORIGIN, 0, metres) for metres in (0, 10_000, 20_000)]
    steps = (RouteStep(0, 1, D(50_000)), RouteStep(1, 2, D(90_000)))
    midpoint = move(ORIGIN, 0, 15_000)
    matches = search(midpoint, midpoint).find(route(points, 140_000, steps))
    assert [match.station.opis_id for match in matches] == [1, 2]
    assert all(float(match.route_position_m) == pytest.approx(95_000, abs=0.01) for match in matches)


def test_leaving_and_returning_to_corridor_creates_two_occurrences():
    distant = move(ORIGIN, 0, 20_000)
    road = route([ORIGIN, ORIGIN, distant, ORIGIN], 40_000)
    matches = search(ORIGIN).find(road)
    assert [(item.occurrence_id, item.route_position_m) for item in matches] == [
        ("1:0", D(0)), ("1:1", D(40_000)),
    ]


@pytest.mark.parametrize(("origin", "bearing"), [
    (Coordinate(-123, 48), 90), (Coordinate(-95, 31), 0), (Coordinate(-72, 43), 270),
])
def test_spatial_index_agrees_with_full_scan(monkeypatch, origin, bearing):
    road = route([origin, move(origin, bearing, 31_000)], 32_000)
    stations = [
        move(move(origin, bearing, along), bearing + 90, offset)
        for along in (0, 8_000, 23_000, 31_000)
        for offset in (-12_000, -3_190, 0, 3_190, 12_000)
    ]
    finder = search(*stations)
    indexed = finder.find(road)
    monkeypatch.setattr(finder, "_candidate_indexes", lambda *_: range(len(stations)))
    assert indexed == finder.find(road)
    assert len(indexed) == 12
