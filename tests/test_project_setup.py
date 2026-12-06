from decimal import Decimal
from uuid import uuid4

import pytest
from django.core.cache import caches
from django.db import connection
from django.test import Client


def test_health_check_reports_process_status():
    response = Client().get("/health/")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.integration
@pytest.mark.django_db
def test_postgresql_returns_numeric_values_as_decimals():
    assert connection.vendor == "postgresql"

    with connection.cursor() as cursor:
        cursor.execute("SELECT CAST(%s AS numeric(20, 12))", ["3.00733333"])
        assert cursor.fetchone() == (Decimal("3.007333330000"),)


@pytest.mark.integration
def test_redis_cache_round_trips_a_value():
    cache = caches["default"]
    key = f"test:setup:{uuid4()}"

    try:
        cache.set(key, {"ready": True}, timeout=30)
        assert cache.get(key) == {"ready": True}
    finally:
        cache.delete(key)
