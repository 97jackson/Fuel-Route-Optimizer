import csv
import hashlib
import io
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal, InvalidOperation, localcontext
from pathlib import Path

from fuel_planner.regions import COUNTRY_BY_REGION, US_STATES


CSV_HEADER = (
    "OPIS Truckstop ID", "Truckstop Name", "Address", "City", "State",
    "Rack ID", "Retail Price",
)
NORMALIZATION_VERSION = 1
BIGINT_MAX = 2**63 - 1
PRICE_LIMIT = Decimal("100000000")
PRICE_SCALE = Decimal("0.000000000001")


class FuelDataError(ValueError):
    pass


@dataclass(frozen=True)
class SourceRow:
    line: int
    cells: tuple[str, ...]


@dataclass
class Catalog:
    source_sha256: str
    records: list[dict]
    counts: dict
    quarantine: list[dict]
    source_lines: dict[int, list[int]]
    source_metrics: dict


def _numeric_id(value):
    digits = value.strip()
    if not digits.isascii() or not digits.isdecimal():
        return None
    significant = digits.lstrip("0") or "0"
    if len(significant) > 19:
        return None
    identifier = int(significant)
    return identifier if identifier <= BIGINT_MAX else None


def _price(value):
    try:
        price = Decimal(value.strip())
    except InvalidOperation:
        return None
    if not price.is_finite() or not 0 < price < PRICE_LIMIT:
        return None
    with localcontext() as context:
        context.prec = 40
        exact_scale = price.quantize(PRICE_SCALE)
    return exact_scale if exact_scale == price else None


def _search_text(value):
    return " ".join(value.split())


def _read_rows(content):
    text = io.StringIO(content.decode("utf-8-sig"), newline="")
    reader = csv.reader(text, strict=True)
    try:
        if tuple(next(reader, ())) != CSV_HEADER:
            raise FuelDataError("CSV header does not match the expected columns and order.")
        rows = []
        while True:
            line = reader.line_num + 1
            cells = next(reader, None)
            if cells is None:
                return rows
            rows.append(SourceRow(line, tuple(cells)))
    except csv.Error as error:
        raise FuelDataError(f"Malformed CSV at line {reader.line_num}.") from error


def _reject(quarantine, row, opis_id, reason):
    quarantine.append({"line": row.line, "opis_id": opis_id, "reason": reason})


def _normalize_group(opis_id, rows, quarantine):
    identities = []
    malformed = {}
    for row in rows:
        if len(row.cells) != len(CSV_HEADER):
            malformed[row.line] = "invalid_row_width"
            continue
        _, name, address, city, region, rack, _ = row.cells
        region = region.strip().upper()
        rack_id = _numeric_id(rack)
        address, city = _search_text(address), _search_text(city)
        if region not in COUNTRY_BY_REGION:
            malformed[row.line] = "unknown_region"
        elif not (name.strip() and address and city) or rack_id is None:
            malformed[row.line] = "invalid_station_identity"
        else:
            key = (address.casefold(), city.casefold(), region, rack_id)
            identities.append((key, (address, city, region, rack_id)))

    if malformed or len({key for key, _ in identities}) != 1:
        reason = "invalid_station_identity" if malformed else "conflicting_identity"
        for row in rows:
            _reject(quarantine, row, opis_id, malformed.get(row.line, reason))
        return None

    observations = Counter()
    aliases = set()
    for row in rows:
        aliases.add(row.cells[1].strip())
        value = _price(row.cells[6])
        if value is None:
            _reject(quarantine, row, opis_id, "invalid_price")
        else:
            observations[value] += 1
    if not observations:
        return None

    address, city, region, rack_id = min(display for _, display in identities)
    with localcontext() as context:
        context.prec = 40
        mean = (sum(observations) / len(observations)).quantize(
            PRICE_SCALE, rounding=ROUND_HALF_EVEN,
        )
    return {
        "opis_id": opis_id,
        "name": _search_text(min(aliases, key=lambda name: (-len(name), name))),
        "aliases": sorted(aliases),
        "address": address,
        "city": city,
        "state": region,
        "country": COUNTRY_BY_REGION[region],
        "rack_id": rack_id,
        "effective_price": format(mean, "f"),
        "geocoding_status": "PENDING",
        "price_observations": [
            {"observed_price": format(price, "f").rstrip("0").rstrip("."),
             "occurrence_count": observations[price]}
            for price in sorted(observations)
        ],
    }


def _source_metrics(rows, groups):
    exact_rows = Counter(row.cells for row in rows)
    us_rows = [
        row for row in rows
        if len(row.cells) == len(CSV_HEADER) and row.cells[4].strip().upper() in US_STATES
    ]
    address_counts = {}
    for label, normalize in (
        ("exact", lambda value: value),
        ("trim_casefold", lambda value: value.strip().casefold()),
        ("collapse_casefold", lambda value: _search_text(value).casefold()),
    ):
        by_address = defaultdict(set)
        for row in us_rows:
            identifier = _numeric_id(row.cells[0])
            if identifier is not None:
                by_address[tuple(map(normalize, row.cells[2:5]))].add(identifier)
        address_counts[label] = sum(len(ids) > 1 for ids in by_address.values())
    us_ids = {_numeric_id(row.cells[0]) for row in us_rows}
    price_conflicts = set()
    name_conflicts = 0
    for identifier, group in groups.items():
        complete = [row.cells for row in group if len(row.cells) == len(CSV_HEADER)]
        names = {cells[1] for cells in complete}
        prices = {value for cells in complete if (value := _price(cells[6])) is not None}
        name_conflicts += len(names) > 1
        if len(prices) > 1:
            price_conflicts.add(identifier)
    return {
        "distinct_opis_ids": len(groups),
        "repeated_opis_ids": sum(len(group) > 1 for group in groups.values()),
        "additional_exact_duplicate_rows": sum(count - 1 for count in exact_rows.values()),
        "ids_with_multiple_raw_names": name_conflicts,
        "ids_with_multiple_prices": len(price_conflicts),
        "us_ids_with_multiple_prices": len(price_conflicts & us_ids),
        "us_shared_address_groups": address_counts,
        "us_exit_style_ids": len({
            identifier for row in us_rows
            if re.search(r"\bEXIT\b", row.cells[2], re.IGNORECASE)
            and (identifier := _numeric_id(row.cells[0])) is not None
        }),
    }


def normalize_csv(path: Path) -> Catalog:
    raw = path.read_bytes()
    rows = _read_rows(raw)
    groups = defaultdict(list)
    quarantine = []
    for row in rows:
        opis_id = _numeric_id(row.cells[0]) if row.cells else None
        if opis_id is None:
            _reject(quarantine, row, None, "invalid_opis_id")
        else:
            groups[opis_id].append(row)

    records = []
    for opis_id, group in sorted(groups.items()):
        record = _normalize_group(opis_id, group, quarantine)
        if record is not None:
            records.append(record)

    return Catalog(
        source_sha256=hashlib.sha256(raw).hexdigest(),
        records=records,
        counts={
            "rows": len(rows),
            "stations": len(records),
            "stations_by_country": dict(Counter(r["country"] for r in records)),
            "distinct_price_observations": sum(len(r["price_observations"]) for r in records),
            "quarantined_rows": len(quarantine),
            "excluded_station_groups": len(groups) - len(records),
        },
        quarantine=sorted(quarantine, key=lambda entry: entry["line"]),
        source_lines={opis_id: [row.line for row in group] for opis_id, group in sorted(groups.items())},
        source_metrics=_source_metrics(rows, groups),
    )
