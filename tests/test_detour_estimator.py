from decimal import Decimal as D

import pytest

from fuel_planner.domain.entities import FuelPlan, FuelStop
from fuel_planner.domain.optimizer import METRES_PER_MILE, optimize
from fuel_planner.domain.route import Coordinate
from fuel_planner.domain.stations import StationMatch, StationRecord
from fuel_planner.spatial.detour_estimator import DetourValidationError, estimate_detours


POINT = Coordinate(-95, 40)


def metres(value):
    return D(str(value)) * METRES_PER_MILE


def match(identifier, position, price, offset):
    station = StationRecord(identifier, f"Station {identifier}", "Sample", "Sample", "KS", D(price), POINT)
    return StationMatch(station, str(identifier), metres(position), metres(offset), POINT)


def plan_for(matches, distance):
    return optimize([item.fuel_candidate() for item in matches], metres(distance))


def test_detours_adjust_each_leg_and_ignore_unselected_station():
    matches = [match(1, 400, "3.10", 1), match(2, 550, "3.60", 2), match(3, 800, "2.90", "0.5")]
    base = plan_for(matches, 1100)
    estimated = estimate_detours(base, matches)

    assert base.raw_cost == 180
    assert estimated.distance_m == metres(1103)
    assert [stop.leg_distance_m for stop in estimated.stops] == [metres(401), metres("401.5")]
    assert estimated.distance_m - estimated.stops[-1].candidate.route_position_m == metres("300.5")
    assert [stop.purchase_gal for stop in estimated.stops] == [D("30.25"), D("30.05")]
    assert estimated.consumed_gal == D("110.3")
    assert estimated.purchased_gal == D("60.3")
    assert estimated.final_gal == 0
    assert estimated.raw_cost == D("180.92")


def test_known_valid_alternative_does_not_hide_selected_itinerary_failure():
    matches = [match(1, 450, "4", 0), match(2, 500, "3", 1)]
    base = plan_for(matches, 700)
    assert [stop.candidate.opis_id for stop in base.stops] == [2]
    with pytest.raises(DetourValidationError, match="selected") as error:
        estimate_detours(base, matches)
    assert error.value.gap.to_position_m == metres(501)
    alternative = plan_for(matches[:1], 700)
    assert estimate_detours(alternative, matches[:1]).final_gal == 0


def test_no_purchase_plan_has_no_detours():
    matches = [match(1, 150, "3", 2)]
    base = plan_for(matches, 300)
    assert estimate_detours(base, matches) == base


def test_removes_a_visit_that_no_longer_has_a_purchase():
    first, second = match(1, 300, "3", 1), match(2, 500, "4", 2)
    # A feasible input itinerary that deliberately splits purchases across two stations.
    base = FuelPlan((
        FuelStop(first.fuel_candidate(), metres(300), D(20), D(5), D(25), D(15)),
        FuelStop(second.fuel_candidate(), metres(200), D(5), D(5), D(10), D(20)),
    ), metres(600), D(60), D(10), D(0), D(35))

    estimated = estimate_detours(base, [first, second])
    assert estimated.distance_m == metres(602)
    assert len(estimated.stops) == 1
    assert estimated.stops[0].candidate.opis_id == 1
    assert estimated.purchased_gal == D("10.2")


def test_selected_station_must_match_its_route_projection():
    base = plan_for([match(1, 400, "3", 1)], 650)
    with pytest.raises(ValueError, match="route match"):
        estimate_detours(base, [match(1, 350, "3", 1)])
