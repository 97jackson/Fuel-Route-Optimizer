import random
from decimal import Decimal as D

import pytest

from fuel_planner.domain.entities import FuelStopCandidate, VehicleConfig
from fuel_planner.domain.optimizer import CoverageError, optimize


def metres(miles):
    return D(miles) * D("1609.344")


def station(identifier, miles, price, occurrence="0"):
    return FuelStopCandidate(identifier, occurrence, metres(miles), D(price))


@pytest.mark.parametrize(("miles", "consumed", "remaining"), [(0, 0, 50), (300, 30, 20), (500, 50, 0)])
def test_starting_fuel_covers_trip(miles, consumed, remaining):
    plan = optimize([], metres(miles))
    assert plan.distance_m == metres(miles)
    assert plan.stops == ()
    assert (plan.consumed_gal, plan.final_gal, plan.purchased_gal, plan.raw_cost) == (
        consumed, remaining, 0, 0,
    )


def test_design_example_selects_only_two_purchases():
    plan = optimize([
        station(1, 150, "3.80"), station(2, 400, "3.10"),
        station(3, 550, "3.60"), station(4, 800, "2.90"),
    ], metres(1100))

    assert [(s.candidate.opis_id, s.purchase_gal) for s in plan.stops] == [(2, 30), (4, 30)]
    assert [s.leg_distance_m for s in plan.stops] == [metres(400), metres(400)]
    assert [(s.arrival_gal, s.departure_gal) for s in plan.stops] == [(10, 40), (0, 30)]
    assert plan.raw_cost == 180
    assert plan.consumed_gal == 110
    assert plan.purchased_gal == 60
    assert plan.final_gal == 0


def test_first_cheaper_reachable_can_beat_cheapest_reachable():
    plan = optimize([
        station(10, 400, 2), station(20, 0, 4), station(30, 100, 3),
    ], metres(600), VehicleConfig(initial_fuel_gal=D(0)))

    assert [s.purchase_gal for s in plan.stops] == [10, 30, 20]
    assert plan.raw_cost == 170


def test_finish_with_reserve_and_purchase_only_at_eligible_stops():
    vehicle = VehicleConfig(D(50), D(10), D(12), D(2))
    plan = optimize([
        station(1, 100, "3.00733333"), station(2, 100, "3.00733333"),
        station(3, "125.5", 1),
    ], metres("125.5"), vehicle)
    stop, = plan.stops
    assert stop.candidate.opis_id == 1
    assert stop.arrival_gal == plan.final_gal == 2
    assert stop.purchase_gal == D("2.55")
    assert plan.raw_cost == D("7.6686999915")


@pytest.mark.parametrize("candidates", [[], [station(1, "500.1", 1)]])
def test_virtual_destination_cannot_fix_an_unreachable_leg(candidates):
    with pytest.raises(CoverageError) as failure:
        optimize(candidates, metres("500.1"))
    assert failure.value.to_position_m == metres("500.1")
    assert failure.value.available_range_m == metres(500)


def test_exact_range_across_fractional_legs_with_repeated_station_identity():
    vehicle = VehicleConfig(D(2), D(3), D(2), D(0))
    candidates = [station(1, 1, 8), station(1, 2, 8, "1"), station(1, 6, 2, "2")]
    plan = optimize(candidates, metres(12), vehicle)

    stop, = plan.stops
    assert stop.candidate.occurrence_id == "2"
    assert (stop.arrival_gal, stop.purchase_gal, plan.final_gal) == (0, 2, 0)
    with pytest.raises(CoverageError):
        optimize(candidates, metres("12.000000000001"), vehicle)


@pytest.mark.parametrize("vehicle", [
    VehicleConfig(capacity_gal=D(0)),
    VehicleConfig(initial_fuel_gal=D(51)),
    VehicleConfig(reserve_gal=D(50)),
    VehicleConfig(initial_fuel_gal=D(1), reserve_gal=D(2)),
    VehicleConfig(efficiency_mpg=D("NaN")),
])
def test_rejects_invalid_vehicles(vehicle):
    with pytest.raises(ValueError):
        optimize([], metres(100), vehicle)


@pytest.mark.parametrize(("candidates", "distance"), [
    ([], D("-1")),
    ([], D("Infinity")),
    ([station(1, -1, 1)], metres(100)),
    ([station(1, 101, 1)], metres(100)),
    ([station(1, 0, 0)], metres(100)),
    ([station(1, 0, "NaN")], metres(100)),
    ([station(1, 0, 1), station(1, 50, 2)], metres(100)),
])
def test_rejects_invalid_route_inputs(candidates, distance):
    with pytest.raises(ValueError):
        optimize(candidates, distance)


def exhaustive_cost(stations, destination, capacity, initial, reserve):
    """Enumerate integral tank states on routes with one fuel unit per mile."""
    costs = {initial: 0}
    previous = 0
    for position, price in sorted(stations) + [(destination, None)]:
        next_costs = {}
        for fuel, cost in costs.items():
            arrival = fuel - (position - previous)
            if arrival < reserve:
                continue
            purchases = range(capacity - arrival + 1) if price is not None else [0]
            for purchase in purchases:
                departure = arrival + purchase
                total = cost + purchase * (price or 0)
                if departure not in next_costs or total < next_costs[departure]:
                    next_costs[departure] = total
        costs, previous = next_costs, position
    return min(costs.values(), default=None)


def test_greedy_agrees_with_independent_exhaustive_solver():
    rng = random.Random(913)
    for _ in range(400):
        distance = rng.randint(1, 16)
        capacity = rng.randint(1, 7)
        reserve = rng.randrange(capacity)
        initial = rng.randint(reserve, capacity)
        offers = [(rng.randrange(distance), rng.randint(1, 8)) for _ in range(rng.randrange(9))]
        expected = exhaustive_cost(offers, distance, capacity, initial, reserve)
        candidates = [station(i, pos, price) for i, (pos, price) in enumerate(offers, 1)]
        vehicle = VehicleConfig(D(capacity), D(1), D(initial), D(reserve))
        if expected is None:
            with pytest.raises(CoverageError):
                optimize(candidates, metres(distance), vehicle)
            continue

        plan = optimize(candidates, metres(distance), vehicle)
        assert plan.raw_cost == expected
        assert plan.final_gal == initial + plan.purchased_gal - plan.consumed_gal
        assert reserve <= plan.final_gal <= capacity
        assert list(plan.stops) == sorted(plan.stops, key=lambda s: s.candidate.route_position_m)
        assert all(
            reserve <= s.arrival_gal < s.departure_gal <= capacity and s.purchase_gal > 0
            for s in plan.stops
        )
        assert plan.raw_cost == sum(s.unrounded_cost for s in plan.stops)
