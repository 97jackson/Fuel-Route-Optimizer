import hashlib
import json
import logging
from dataclasses import replace
from decimal import Decimal
from pickle import PickleError

from redis.exceptions import RedisError

from fuel_planner.domain.route import ResolvedLocation, Route
from fuel_planner.regions import US_STATES


logger = logging.getLogger(__name__)
CACHE_ERRORS = (RedisError, OSError, PickleError, EOFError, AttributeError, ImportError)


def _key(namespace, value):
    content = json.dumps(value, separators=(",", ":"), ensure_ascii=False).encode()
    return f"{namespace}:{hashlib.sha256(content).hexdigest()}"


class CachedProvider:
    def __init__(self, provider, cache, location_ttl=604800, route_ttl=86400):
        self.provider = provider
        self.cache = cache
        self.location_ttl = location_ttl
        self.route_ttl = route_ttl
        self.hits = 0

    def _get(self, key):
        try:
            return self.cache.get(key)
        except CACHE_ERRORS:
            logger.warning("Provider cache read failed.")
            return None

    def _set(self, key, value, ttl):
        try:
            self.cache.set(key, value, timeout=ttl)
        except CACHE_ERRORS:
            logger.warning("Provider cache write failed.")

    def resolve(self, text):
        key = _key("geocode:v1:geoapify:us", " ".join(text.split()).casefold())
        cached = self._get(key)
        if (
            isinstance(cached, ResolvedLocation) and cached.country_code == "US"
            and (cached.state_code in US_STATES or cached.state_code == "DC")
        ):
            self.hits += 1
            return replace(cached, input_text=text)
        result = self.provider.resolve(text)
        self._set(key, result, self.location_ttl)
        return result

    def route(self, origin, destination):
        key = _key("route:v1:geoapify:drive:metric:admin_areas", [
            origin.lon, origin.lat, destination.lon, destination.lat,
        ])
        cached = self._get(key)
        if (
            isinstance(cached, Route) and cached.origin == origin and cached.destination == destination
            and cached.legs and isinstance(cached.distance_m, Decimal)
            and cached.distance_m.is_finite() and cached.distance_m > 0
        ):
            self.hits += 1
            return cached
        result = self.provider.route(origin, destination)
        self._set(key, result, self.route_ttl)
        return result
