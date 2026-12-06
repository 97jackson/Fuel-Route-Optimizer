from decimal import Decimal

import pytest
from django.db import IntegrityError, connection, transaction


pytestmark = [pytest.mark.integration, pytest.mark.django_db]


@pytest.fixture
def station_attrs():
    return {
        "opis_id": 20, "rack_id": 4, "name": "ACME",
        "address": "I-8 EXIT 7", "city": "Mesa", "state": "AZ", "country": "US",
        "effective_price": Decimal("3.424000000000"), "dataset_version": "test",
    }


def test_station_and_price_observations_round_trip(station_attrs):
    from fuel_planner.models import FuelPriceObservation, FuelStation

    station = FuelStation.objects.create(**station_attrs)
    exact = Decimal("3.00733333")
    FuelPriceObservation.objects.create(station=station, observed_price=exact, occurrence_count=2)
    assert station.geocoding_status == "PENDING"
    assert station.price_observations.get().observed_price == exact
    with pytest.raises(IntegrityError), transaction.atomic():
        FuelPriceObservation.objects.create(
            station=station, observed_price=exact, occurrence_count=1,
        )
    with pytest.raises(IntegrityError), transaction.atomic():
        FuelPriceObservation.objects.create(
            station=station, observed_price=Decimal("3.20"), occurrence_count=0,
        )
    with pytest.raises(IntegrityError), transaction.atomic():
        FuelStation.objects.create(**station_attrs)


@pytest.mark.parametrize("invalid", [
    {"effective_price": Decimal("-1")},
    {"geocoding_status": "ACCEPTED"},
    {"latitude": 33.42},
    {"latitude": float("inf"), "longitude": -111.82},
    {"state": "ON", "country": "CA", "geocoding_status": "ACCEPTED",
     "latitude": 43.7, "longitude": -79.4},
    {"state": "ON", "country": "US"},
])
def test_database_rejects_invalid_stations(station_attrs, invalid):
    from fuel_planner.models import FuelStation

    with pytest.raises(IntegrityError), transaction.atomic():
        FuelStation.objects.create(**(station_attrs | invalid))


def test_postgresql_rejects_nonfinite_price_on_direct_write(station_attrs):
    from fuel_planner.models import FuelStation

    station = FuelStation.objects.create(**station_attrs)
    with pytest.raises(IntegrityError), transaction.atomic(), connection.cursor() as cursor:
        cursor.execute(
            "UPDATE fuel_planner_fuelstation SET effective_price = %s WHERE id = %s",
            [Decimal("NaN"), station.pk],
        )
