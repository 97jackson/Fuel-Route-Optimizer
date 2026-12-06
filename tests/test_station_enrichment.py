import hashlib
import json

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError


def inputs(tmp_path):
    catalog = tmp_path / "normalized.jsonl"
    records = [
        {"opis_id": 1, "name": "Example #10", "aliases": ["Example #10"], "city": "Sample",
         "state": "VA", "country": "US", "effective_price": "3.75", "geocoding_status": "PENDING"},
        {"opis_id": 2, "name": "Example #20", "aliases": ["Example #20"], "city": "Sample",
         "state": "VA", "country": "US", "effective_price": "3.50", "geocoding_status": "PENDING"},
    ]
    content = "".join(json.dumps(row) + "\n" for row in records).encode()
    catalog.write_bytes(content)
    review = {
        "catalog_sha256": hashlib.sha256(content).hexdigest(),
        "stations": [{
            "opis_id": 1, "store_number": "10", "city": "Sample", "state": "VA",
            "latitude": 35.0, "longitude": -80.0, "source_url": "https://example.com/store/10",
            "reviewed_on": "2026-12-06",
        }],
    }
    return catalog, review


def run(tmp_path, catalog, review):
    evidence = tmp_path / "review.json"
    evidence.write_text(json.dumps(review))
    output = tmp_path / "enriched.jsonl"
    call_command("enrich_station_coordinates", input=catalog, verified=evidence, output=output)
    return output


def test_only_reviewed_station_is_accepted(tmp_path):
    catalog, review = inputs(tmp_path)
    output = run(tmp_path, catalog, review)
    station, other = [json.loads(line) for line in output.read_text().splitlines()]
    assert station["geocoding_status"] == "ACCEPTED"
    assert (station["latitude"], station["longitude"]) == (35, -80)
    assert station["effective_price"] == "3.75"
    assert station["geocoding_metadata"]["source_url"] == "https://example.com/store/10"
    assert other["geocoding_status"] == "PENDING"
    assert "latitude" not in other
    manifest = json.loads(output.with_suffix(".manifest.json").read_text())
    assert (manifest["scope"], manifest["accepted_stations"], manifest["catalog_stations"]) == (
        "partial_enrichment", 1, 2,
    )
    assert manifest["catalog_sha256"] == hashlib.sha256(output.read_bytes()).hexdigest()


@pytest.mark.parametrize(("key", "bad_value"), [
    ("store_number", "20"), ("city", "Other city"), ("state", "FL"),
    ("longitude", -181), ("latitude", float("nan")), ("source_url", "missing"),
    ("reviewed_on", "unknown"), ("opis_id", 99),
])
def test_invalid_review_never_writes_catalog(tmp_path, key, bad_value):
    catalog, review = inputs(tmp_path)
    review["stations"][0][key] = bad_value
    with pytest.raises(CommandError):
        run(tmp_path, catalog, review)
    assert not (tmp_path / "enriched.jsonl").exists()


def test_rejects_stale_review(tmp_path):
    catalog, review = inputs(tmp_path)
    catalog.write_bytes(catalog.read_bytes() + b"\n")
    with pytest.raises(CommandError, match="hash"):
        run(tmp_path, catalog, review)
