from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from time import perf_counter

from fuel_planner.domain.entities import FuelPlan, VehicleConfig
from fuel_planner.domain.optimizer import METRES_PER_MILE, CoverageError, optimize
from fuel_planner.domain.route import ResolvedLocation, Route
from fuel_planner.domain.stations import StationMatch
from fuel_planner.providers.contracts import GeocodingProvider, ProviderError, RoutingProvider
from fuel_planner.spatial.detour_estimator import estimate_detours
from fuel_planner.spatial.route_search import StationSearch


class ExternalCallBudget:
    def __init__(self, maximum=3):
        self.maximum = maximum
        self.attempted = 0

    def take(self):
        if self.attempted >= self.maximum:
            raise ProviderError("EXTERNAL_CALL_BUDGET_EXCEEDED", "The external call limit was reached.")
        self.attempted += 1


class CatalogUnavailable(ValueError):
    pass


@dataclass(frozen=True)
class JourneyResult:
    origin: ResolvedLocation
    destination: ResolvedLocation
    route: Route | None
    vehicle: VehicleConfig
    matches: tuple[StationMatch, ...]
    base_plan: FuelPlan
    estimated_plan: FuelPlan
    dataset_version: str | None
    accepted_stations: int | None
    external_calls: int
    cache_hits: int
    elapsed_ms: float


class JourneyPlanningService:
    def __init__(
        self, geocoder: GeocodingProvider, router: RoutingProvider,
        load_search: Callable[[], StationSearch], budget: ExternalCallBudget,
        vehicle: VehicleConfig = VehicleConfig(),
    ):
        self.geocoder = geocoder
        self.router = router
        self.load_search = load_search
        self.budget = budget
        self.vehicle = vehicle

    def plan(self, start: str, destination: str) -> JourneyResult:
        started = perf_counter()
        origin = self.geocoder.resolve(start)
        end = origin if start == destination else self.geocoder.resolve(destination)
        route = None if origin.coordinate == end.coordinate else self.router.route(origin.coordinate, end.coordinate)
        distance = route.distance_m if route is not None else Decimal(0)
        starting_range = (
            (self.vehicle.initial_fuel_gal - self.vehicle.reserve_gal)
            * self.vehicle.efficiency_mpg * METRES_PER_MILE
        )

        matches = ()
        version = accepted = None
        if route is not None and distance > starting_range:
            search = self.load_search()
            version = search.snapshot.dataset_version
            accepted = len(search.snapshot.stations)
            if accepted == 0:
                raise CatalogUnavailable("The verified station catalog is unavailable.")
            matches = tuple(search.find(route))
        try:
            base = optimize([match.fuel_candidate() for match in matches], distance, self.vehicle)
        except CoverageError as error:
            error.candidate_count = len(matches)
            error.catalog_count = accepted
            raise
        estimated = estimate_detours(base, matches, self.vehicle)
        cache_hits = getattr(self.geocoder, "hits", 0)
        return JourneyResult(
            origin, end, route, self.vehicle, matches, base, estimated, version, accepted,
            self.budget.attempted, cache_hits if isinstance(cache_hits, int) else 0,
            round((perf_counter() - started) * 1000, 3),
        )
