from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from fuel_planner.preprocessing.artifacts import check_destinations, json_bytes, write_atomic
from fuel_planner.preprocessing.normalizer import NORMALIZATION_VERSION, normalize_csv


class Command(BaseCommand):
    help = "Audit a fuel-price CSV and write a report with counts and quarantined source lines."

    def add_arguments(self, parser):
        parser.add_argument("--input", required=True, type=Path)
        parser.add_argument("--output", required=True, type=Path)

    def handle(self, *args, **options):
        source, output = Path(options["input"]), Path(options["output"])
        try:
            check_destinations(source, output)
            catalog = normalize_csv(source)
            write_atomic(output, json_bytes({
                "normalization_version": NORMALIZATION_VERSION,
                "source_sha256": catalog.source_sha256,
                "counts": catalog.counts,
                "source_metrics": catalog.source_metrics,
                "quarantine": catalog.quarantine,
                "source_lines_by_opis_id": {str(key): lines for key, lines in catalog.source_lines.items()},
            }))
        except (OSError, ValueError) as error:
            raise CommandError(str(error)) from error
        self.stdout.write(f"Audited {catalog.counts['rows']} rows. Report written to {output}.")
