from decimal import Decimal

import pytest

from fuel_planner.models import FuelStation
from fuel_planner.repositories.station_catalog import load_accepted_stations


@pytest.mark.integration
@pytest.mark.django_db
def test_catalog_loads_only_accepted_stations():
    values = dict(
        name="Sample", address="Sample road", city="Sample", state="VA", country="US",
        rack_id=1, effective_price=Decimal("3.10"), latitude=37, longitude=-77,
        dataset_version="verified-test",
    )
    FuelStation.objects.create(opis_id=1, geocoding_status="ACCEPTED", **values)
    FuelStation.objects.create(opis_id=2, geocoding_status="PENDING", **values)
    snapshot = load_accepted_stations()
    assert snapshot.dataset_version == "verified-test"
    station, = snapshot.stations
    assert station.opis_id == 1
    assert station.coordinate.lon == -77
    assert station.price_usd_per_gal == Decimal("3.10")
