from typing import Protocol

from fuel_planner.domain.route import Coordinate, Route


class RoutingProvider(Protocol):
    def route(self, origin: Coordinate, destination: Coordinate) -> Route: ...
