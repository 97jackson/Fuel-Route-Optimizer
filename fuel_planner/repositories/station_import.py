import json
import re
from decimal import ROUND_HALF_EVEN, Decimal, localcontext
from hashlib import sha256
from pathlib import Path

from django.db import connection, transaction

from fuel_planner.domain.route import Coordinate
from fuel_planner.models import FuelPriceObservation, FuelStation
from fuel_planner.preprocessing.normalizer import PRICE_SCALE, FuelDataError
from fuel_planner.regions import US_STATES


STATION_FIELDS = (
    "name", "aliases", "address", "city", "state", "country", "rack_id", "effective_price",
    "latitude", "longitude", "geocoding_status", "geocoding_provider", "geocoding_metadata",
)


def _prepare_station(row, version):
    if row["country"] != "US" or row["state"] not in US_STATES:
        raise FuelDataError("An accepted station must be in a supported US state.")
    if not isinstance(row["aliases"], list) or not all(
        isinstance(name, str) and name.strip() for name in row["aliases"]
    ):
        raise FuelDataError("Station aliases must be a list of names.")
    for field in ("name", "address", "city", "geocoding_provider"):
        if not isinstance(row[field], str) or not row[field].strip():
            raise FuelDataError(f"Station {field} must be nonempty.")
    metadata = row["geocoding_metadata"]
    if not isinstance(metadata, dict) or not metadata:
        raise FuelDataError("An accepted station requires coordinate provenance.")
    for field in ("longitude", "latitude"):
        if type(row[field]) not in (int, float):
            raise FuelDataError("Station coordinates must be numeric.")
    Coordinate(row["longitude"], row["latitude"])

    station = FuelStation(
        opis_id=row["opis_id"], dataset_version=version,
        **{field: row[field] for field in STATION_FIELDS},
    )
    station.full_clean(validate_unique=False, validate_constraints=False)
    observations = {}
    for item in row["price_observations"]:
        price, count = item["observed_price"], item["occurrence_count"]
        if not isinstance(price, str) or type(count) is not int or count < 1:
            raise FuelDataError("A price observation needs a decimal string and a positive count.")
        observation = FuelPriceObservation(observed_price=price, occurrence_count=count)
        observation.full_clean(exclude=["station"], validate_unique=False, validate_constraints=False)
        if observation.observed_price <= 0 or observation.observed_price in observations:
            raise FuelDataError("Observed prices must be positive and distinct.")
        observations[observation.observed_price] = observation
    if not observations:
        raise FuelDataError("An accepted station requires price observations.")
    with localcontext() as context:
        context.prec = 40
        expected = (sum(observations) / len(observations)).quantize(PRICE_SCALE, rounding=ROUND_HALF_EVEN)
    if station.effective_price != expected:
        raise FuelDataError("Effective price does not match the mean of the observed prices.")
    return station, list(observations.values())


def read_station_import(path: Path):
    manifest = json.loads(path.with_suffix(".manifest.json").read_text(encoding="utf-8"))
    if manifest["scope"] != "partial_enrichment" or manifest["enrichment_version"] != 1:
        raise FuelDataError("Expected a version 1 partial-enrichment artifact.")
    content = path.read_bytes()
    if sha256(content).hexdigest() != manifest["catalog_sha256"]:
        raise FuelDataError("The enriched catalog hash does not match its manifest.")
    version = manifest["input_catalog_sha256"]
    if not isinstance(version, str) or not re.fullmatch(r"[a-f0-9]{64}", version):
        raise FuelDataError("Expected a normalized catalog version hash.")

    seen = set()
    prepared = []
    for line in content.splitlines():
        row = json.loads(line)
        identifier = row["opis_id"]
        if type(identifier) is not int or identifier in seen:
            raise FuelDataError("The catalog contains an invalid or repeated OPIS ID.")
        seen.add(identifier)
        if row["geocoding_status"] == "ACCEPTED":
            if not isinstance(row["effective_price"], str) or type(row["rack_id"]) is not int:
                raise FuelDataError("Station price and rack ID have invalid types.")
            prepared.append(_prepare_station(row, version))
        elif row["geocoding_status"] not in FuelStation.GeocodingStatus.values:
            raise FuelDataError("The catalog contains an unknown geocoding status.")

    if len(seen) != manifest["catalog_stations"] or len(prepared) != manifest["accepted_stations"]:
        raise FuelDataError("Station counts do not match the manifest.")
    if not prepared:
        raise FuelDataError("The catalog contains no accepted stations.")
    return version, prepared


@transaction.atomic
def save_station_import(version, prepared):
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", ["fuel-route-optimizer:station-import"])
    if FuelStation.objects.exclude(dataset_version=version).exists():
        raise FuelDataError("A partial import cannot mix normalized catalog versions.")

    stations = FuelStation.objects.bulk_create(
        [station for station, _ in prepared], batch_size=500, update_conflicts=True,
        unique_fields=["opis_id"], update_fields=[*STATION_FIELDS, "dataset_version"],
    )
    FuelPriceObservation.objects.filter(station__in=stations).delete()
    observations = []
    for station, (_, prices) in zip(stations, prepared, strict=True):
        for price in prices:
            price.station = station
            observations.append(price)
    FuelPriceObservation.objects.bulk_create(observations, batch_size=500)
    return len(stations), len(observations)
