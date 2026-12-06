import atexit
from functools import cache
from threading import Lock

import httpx
from django.conf import settings
from django.core.cache import caches
from django.db import DatabaseError

from fuel_planner.providers.geoapify import GeoapifyProvider
from fuel_planner.providers.provider_cache import CachedProvider
from fuel_planner.repositories.station_catalog import load_accepted_stations
from fuel_planner.services.journey_planning import CatalogUnavailable, ExternalCallBudget, JourneyPlanningService
from fuel_planner.spatial.route_search import StationSearch


_client_lock = Lock()
_catalog_lock = Lock()


@cache
def _http_client():
    client = httpx.Client(
        timeout=httpx.Timeout(connect=3, read=10, write=5, pool=2),
        limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
    )
    atexit.register(client.close)
    return client


@cache
def _station_search():
    try:
        snapshot = load_accepted_stations()
    except (DatabaseError, ValueError):
        raise CatalogUnavailable("The verified station catalog is unavailable.") from None
    if not snapshot.stations:
        raise CatalogUnavailable("The verified station catalog is unavailable.")
    return StationSearch(snapshot)


def _load_search():
    with _catalog_lock:
        return _station_search()


def build_journey_service():
    budget = ExternalCallBudget()
    with _client_lock:
        client = _http_client()
    geoapify = GeoapifyProvider(client, settings.GEOAPIFY_API_KEY, before_request=budget.take)
    provider = CachedProvider(
        geoapify, caches["default"], settings.GEOCODE_CACHE_TTL_SECONDS, settings.ROUTE_CACHE_TTL_SECONDS,
    )
    return JourneyPlanningService(provider, provider, _load_search, budget)
