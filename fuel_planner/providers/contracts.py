from typing import Protocol

from fuel_planner.domain.route import Coordinate, ResolvedLocation, Route


class ProviderError(RuntimeError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


class GeocodingProvider(Protocol):
    def resolve(self, text: str) -> ResolvedLocation: ...


class RoutingProvider(Protocol):
    def route(self, origin: Coordinate, destination: Coordinate) -> Route: ...
