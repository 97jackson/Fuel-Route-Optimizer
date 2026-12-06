from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from fuel_planner.preprocessing.artifacts import check_destinations, json_bytes, write_atomic
from fuel_planner.preprocessing.normalizer import NORMALIZATION_VERSION, normalize_csv


class Command(BaseCommand):
    help = "Normalize a fuel-price CSV into a station catalog and integrity manifest."

    def add_arguments(self, parser):
        parser.add_argument("--input", required=True, type=Path)
        parser.add_argument("--output", required=True, type=Path)

    def handle(self, *args, **options):
        source, output = Path(options["input"]), Path(options["output"])
        manifest = output.with_suffix(".manifest.json")
        try:
            check_destinations(source, output, manifest)
            catalog = normalize_csv(source)
            content = b"".join(map(json_bytes, catalog.records))
            write_atomic(output, content)
            write_atomic(manifest, json_bytes({
                "normalization_version": NORMALIZATION_VERSION,
                "scope": "full_source",
                "geocoder_policy_version": None,
                "created_at": datetime.now(UTC).isoformat(),
                "source_sha256": catalog.source_sha256,
                "catalog_sha256": sha256(content).hexdigest(),
                "counts": catalog.counts,
            }))
        except (OSError, ValueError) as error:
            raise CommandError(str(error)) from error
        self.stdout.write(f"Normalized {catalog.counts['stations']} stations into {output}.")
