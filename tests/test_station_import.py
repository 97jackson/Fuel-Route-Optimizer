import hashlib
import json

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError

from fuel_planner.models import FuelPriceObservation, FuelStation


pytestmark = [pytest.mark.integration, pytest.mark.django_db]


def artifact(tmp_path, ids, version="a" * 64):
    path = tmp_path / "enriched.jsonl"
    records = [{
        "opis_id": identifier, "rack_id": 4, "name": f"Example #{identifier}",
        "aliases": [f"Example #{identifier}"], "address": "Sample road", "city": "Sample",
        "state": "VA", "country": "US", "effective_price": "3.400000000000",
        "latitude": 36, "longitude": -80, "geocoding_status": "ACCEPTED",
        "geocoding_provider": "operator_listing",
        "geocoding_metadata": {"source_url": "https://example.com/store", "reviewed_on": "2026-12-06"},
        "price_observations": [
            {"observed_price": "3.2", "occurrence_count": 2},
            {"observed_price": "3.6", "occurrence_count": 1},
        ],
    } for identifier in ids]
    records.append({"opis_id": 999, "geocoding_status": "PENDING"})
    content = "".join(json.dumps(row) + "\n" for row in records).encode()
    path.write_bytes(content)
    path.with_suffix(".manifest.json").write_text(json.dumps({
        "scope": "partial_enrichment", "enrichment_version": 1,
        "catalog_sha256": hashlib.sha256(content).hexdigest(),
        "input_catalog_sha256": version, "accepted_stations": len(ids),
        "catalog_stations": len(records),
    }))
    return path


def test_repeat_and_partial_import_preserve_station_identity(tmp_path):
    path = artifact(tmp_path, [1, 2])
    call_command("import_fuel_stations", input=path)
    station = FuelStation.objects.get(opis_id=1)
    assert station.dataset_version == "a" * 64
    assert station.price_observations.count() == 2
    call_command("import_fuel_stations", input=artifact(tmp_path, [1]))
    assert FuelStation.objects.get(opis_id=1).pk == station.pk
    assert FuelStation.objects.count() == 2
    assert FuelPriceObservation.objects.count() == 4


def test_mismatched_hash_leaves_database_empty(tmp_path):
    path = artifact(tmp_path, [1])
    path.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises(CommandError, match="hash"):
        call_command("import_fuel_stations", input=path)
    assert FuelStation.objects.count() == 0


def test_partial_import_refuses_to_mix_source_versions(tmp_path):
    call_command("import_fuel_stations", input=artifact(tmp_path, [1]))
    with pytest.raises(CommandError, match="version"):
        call_command("import_fuel_stations", input=artifact(tmp_path, [2], "b" * 64))
    assert list(FuelStation.objects.values_list("opis_id", flat=True)) == [1]


def test_write_failure_rolls_back_stations_and_observations(tmp_path, monkeypatch):
    call_command("import_fuel_stations", input=artifact(tmp_path, [1]))

    def fail(*args, **kwargs):
        raise IntegrityError("simulated write failure")

    monkeypatch.setattr(FuelPriceObservation.objects, "bulk_create", fail)
    with pytest.raises(CommandError):
        call_command("import_fuel_stations", input=artifact(tmp_path, [1, 2]))
    assert list(FuelStation.objects.values_list("opis_id", flat=True)) == [1]
    assert FuelPriceObservation.objects.count() == 2
