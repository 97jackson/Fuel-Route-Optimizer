import csv
import hashlib
import json
from io import StringIO

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError


HEADER = [
    "OPIS Truckstop ID", "Truckstop Name", "Address", "City", "State",
    "Rack ID", "Retail Price",
]


def write_csv(tmp_path, rows, name="fuel.csv", header=HEADER):
    path = tmp_path / name
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(header)
        writer.writerows(rows)
    return path


def test_normalize_groups_by_id_and_keeps_distinct_prices(tmp_path):
    rows = [
        [20, "ACME", "I-8 EXIT 7", " Mesa ", "AZ", 4, "3.399"],
        [20, "ACME STORE #20", "I-8  EXIT 7", "Mesa", "AZ", 4, "3.3990"],
        [20, "ACME STORE #20", "I-8  EXIT 7", "Mesa", "AZ", 4, "3.3990"],
        [20, "ACME STORE #20", "I-8 EXIT 7", "Mesa", "AZ", 4, "3.449"],
        [21, "ANOTHER STOP", "I-8 EXIT 7", "Mesa", "AZ", 5, "3.00733333"],
        [22, "CANADIAN STOP", "HIGHWAY 1", "Calgary", "AB", 6, "4"],
    ]
    source = write_csv(tmp_path, rows)
    output = tmp_path / "curated" / "stations.jsonl"
    call_command("normalize_fuel_data", input=source, output=output, stdout=StringIO())
    original = output.read_bytes()
    records = [json.loads(line) for line in original.splitlines()]

    assert [r["opis_id"] for r in records] == [20, 21, 22]
    assert records[0]["name"] == "ACME STORE #20"
    assert records[0]["aliases"] == ["ACME", "ACME STORE #20"]
    assert records[0]["city"] == "Mesa"
    assert records[0]["address"] == records[1]["address"] == "I-8 EXIT 7"
    assert records[0]["effective_price"] == "3.424000000000"
    assert records[0]["price_observations"] == [
        {"observed_price": "3.399", "occurrence_count": 3},
        {"observed_price": "3.449", "occurrence_count": 1},
    ]
    assert records[1]["price_observations"][0]["observed_price"] == "3.00733333"
    assert records[2]["country"] == "CA"
    assert all(r["geocoding_status"] == "PENDING" for r in records)
    audit = tmp_path / "audit.json"
    call_command("audit_fuel_data", input=source, output=audit, stdout=StringIO())
    metrics = json.loads(audit.read_text())["source_metrics"]
    assert metrics["additional_exact_duplicate_rows"] == 1
    assert metrics["ids_with_multiple_prices"] == 1
    assert metrics["us_ids_with_multiple_prices"] == 1
    assert metrics["us_shared_address_groups"]["collapse_casefold"] == 1
    manifest = json.loads(output.with_suffix(".manifest.json").read_text())
    assert manifest["source_sha256"] == hashlib.sha256(source.read_bytes()).hexdigest()
    assert manifest["catalog_sha256"] == hashlib.sha256(original).hexdigest()
    assert manifest["counts"]["stations_by_country"] == {"CA": 1, "US": 2}

    reversed_source = write_csv(tmp_path, reversed(rows), "reversed.csv")
    call_command("normalize_fuel_data", input=reversed_source, output=output, stdout=StringIO())
    assert output.read_bytes() == original


def test_audit_reports_line_numbers_and_quarantines_unsafe_records(tmp_path):
    source = write_csv(tmp_path, [
        [1, "A", "100 MAIN", "LA", "CA", 1, "3.10"],
        [1, "A", "100 MAIN", "LA", "CA", 1, "NaN"],
        [2, "B", "100 MAIN", "LA", "CA", 1, "3.11"],
        [2, "B", "101 MAIN", "LA", "CA", 1, "3.12"],
        [3, "C", "100 MAIN", "LA", "ZZ", 1, "3.13"],
        [4, "D", "100 MAIN", "LA", "CA", 1, "-1"],
        [5, "E", "100 MAIN", "LA", "CA", 1, "3.14"],
        [5, "E", "100 MAIN", "LA", "CA", 1],
        [6, "F", "100 MAIN", "LA", "CA", 1, "3.00000000000001"],
        ["?", "G", "100 MAIN", "LA", "CA", 1, "3.15"],
    ])
    output = tmp_path / "audit.json"
    call_command("audit_fuel_data", input=source, output=output, stdout=StringIO())
    report = json.loads(output.read_text())
    assert report["counts"]["rows"] == 10
    assert report["counts"]["stations_by_country"] == {"US": 1}
    assert report["counts"]["quarantined_rows"] == 9
    reasons = {entry["line"]: entry["reason"] for entry in report["quarantine"]}
    assert reasons == {
        3: "invalid_price", 4: "conflicting_identity", 5: "conflicting_identity",
        6: "unknown_region", 7: "invalid_price", 8: "invalid_station_identity",
        9: "invalid_row_width", 10: "invalid_price", 11: "invalid_opis_id",
    }


def test_rejects_wrong_header_without_overwriting_output(tmp_path):
    source = write_csv(tmp_path, [], header=HEADER[::-1])
    output = tmp_path / "stations.jsonl"
    output.write_text("prior output")
    with pytest.raises(CommandError, match="header"):
        call_command("normalize_fuel_data", input=source, output=output)
    assert output.read_text() == "prior output"


def test_audit_rejects_output_pointing_to_source(tmp_path):
    source = write_csv(tmp_path, [])
    original = source.read_bytes()

    with pytest.raises(CommandError, match="input file"):
        call_command("audit_fuel_data", input=source, output=source)

    assert source.read_bytes() == original
