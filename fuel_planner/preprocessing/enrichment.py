import json
import re
from datetime import date
from hashlib import sha256
from urllib.parse import urlsplit

from fuel_planner.domain.route import Coordinate
from fuel_planner.preprocessing.normalizer import FuelDataError
from fuel_planner.regions import US_STATES


def _apply_review(station, entry):
    identifier = entry["opis_id"]
    store_number = entry["store_number"]
    aliases = [station["name"], *station["aliases"]]
    store_numbers = {number.lstrip("0") for name in aliases for number in re.findall(r"#\s*([0-9]+)", name)}
    if (
        not isinstance(store_number, str) or not re.fullmatch(r"[0-9]+", store_number)
        or store_number.lstrip("0") not in store_numbers
        or station["city"].casefold() != entry["city"].strip().casefold()
        or station["state"] != entry["state"] or entry["state"] not in US_STATES
        or station["country"] != "US" or station["geocoding_status"] != "PENDING"
    ):
        raise FuelDataError(f"Reviewed identity does not match pending US station {identifier}.")

    lon, lat = entry["longitude"], entry["latitude"]
    if type(lon) not in (int, float) or type(lat) not in (int, float):
        raise FuelDataError(f"Coordinates must be numeric for station {identifier}.")
    coordinate = Coordinate(lon, lat)
    url = urlsplit(entry["source_url"])
    if url.scheme != "https" or not url.hostname or url.username or url.password or url.query or url.fragment:
        raise FuelDataError(f"A public HTTPS source URL is required for station {identifier}.")
    reviewed_on = date.fromisoformat(entry["reviewed_on"])
    return {
        **station,
        "latitude": coordinate.lat,
        "longitude": coordinate.lon,
        "geocoding_status": "ACCEPTED",
        "geocoding_provider": "operator_listing",
        "geocoding_metadata": {
            "source_url": entry["source_url"],
            "store_number": store_number,
            "reviewed_on": reviewed_on.isoformat(),
        },
    }


def apply_coordinate_review(content: bytes, review: dict) -> tuple[list[dict], int]:
    """Apply manually corroborated operator coordinates to the matching normalized snapshot."""
    if review["catalog_sha256"] != sha256(content).hexdigest():
        raise FuelDataError("Coordinate review hash does not match the normalized catalog.")
    stations = {}
    for line in content.splitlines():
        station = json.loads(line)
        identifier = station["opis_id"]
        if type(identifier) is not int or identifier in stations:
            raise FuelDataError("Normalized catalog contains an invalid or repeated OPIS ID.")
        if station["geocoding_status"] != "PENDING":
            raise FuelDataError("Coordinate reviews must be applied to a fresh normalized catalog.")
        stations[identifier] = station

    reviewed = set()
    for entry in review["stations"]:
        identifier = entry["opis_id"]
        if type(identifier) is not int or identifier not in stations or identifier in reviewed:
            raise FuelDataError("Coordinate review contains an unknown or repeated OPIS ID.")
        stations[identifier] = _apply_review(stations[identifier], entry)
        reviewed.add(identifier)
    if not reviewed:
        raise FuelDataError("The coordinate review contains no station evidence.")
    return list(stations.values()), len(reviewed)
