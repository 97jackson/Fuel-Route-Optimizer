import json
from hashlib import sha256
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from fuel_planner.preprocessing.artifacts import check_destinations, json_bytes, write_atomic
from fuel_planner.preprocessing.enrichment import apply_coordinate_review


class Command(BaseCommand):
    help = "Apply independently reviewed station coordinates to a normalized catalog."

    def add_arguments(self, parser):
        parser.add_argument("--input", required=True, type=Path)
        parser.add_argument("--verified", required=True, type=Path)
        parser.add_argument("--output", required=True, type=Path)

    def handle(self, *args, **options):
        source, evidence, output = (Path(options[key]) for key in ("input", "verified", "output"))
        manifest = output.with_suffix(".manifest.json")
        try:
            check_destinations(source, output, manifest)
            check_destinations(evidence, output, manifest)
            raw_catalog = source.read_bytes()
            raw_evidence = evidence.read_bytes()
            records, accepted = apply_coordinate_review(raw_catalog, json.loads(raw_evidence))
            content = b"".join(map(json_bytes, records))
            write_atomic(output, content)
            write_atomic(manifest, json_bytes({
                "scope": "partial_enrichment",
                "enrichment_version": 1,
                "input_catalog_sha256": sha256(raw_catalog).hexdigest(),
                "evidence_sha256": sha256(raw_evidence).hexdigest(),
                "catalog_sha256": sha256(content).hexdigest(),
                "catalog_stations": len(records),
                "accepted_stations": accepted,
            }))
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            raise CommandError(f"Unable to enrich catalog. {error}") from error
        self.stdout.write(f"Applied coordinates to {accepted} of {len(records)} stations.")
