from fuel_planner.domain.route import Coordinate
from fuel_planner.domain.stations import StationCatalogSnapshot, StationRecord
from fuel_planner.models import FuelStation


def load_accepted_stations() -> StationCatalogSnapshot:
    rows = FuelStation.objects.filter(
        country="US",
        geocoding_status=FuelStation.GeocodingStatus.ACCEPTED,
        latitude__isnull=False,
        longitude__isnull=False,
        effective_price__gt=0,
    ).order_by("opis_id")
    stations = []
    versions = set()
    for row in rows.iterator():
        versions.add(row.dataset_version)
        stations.append(StationRecord(
            opis_id=row.opis_id, name=row.name, address=row.address, city=row.city, state=row.state,
            price_usd_per_gal=row.effective_price, coordinate=Coordinate(row.longitude, row.latitude),
            source_url=row.geocoding_metadata.get("source_url"),
        ))
    if len(versions) > 1:
        raise ValueError("Accepted stations belong to more than one catalog version.")
    return StationCatalogSnapshot(next(iter(versions), None), tuple(stations))
