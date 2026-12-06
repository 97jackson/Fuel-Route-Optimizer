from pathlib import Path

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError

from fuel_planner.repositories.station_import import read_station_import, save_station_import


class Command(BaseCommand):
    help = "Import accepted stations from a verified partial catalog into PostgreSQL."

    def add_arguments(self, parser):
        parser.add_argument("--input", required=True, type=Path)

    def handle(self, *args, **options):
        try:
            version, prepared = read_station_import(Path(options["input"]))
            stations, observations = save_station_import(version, prepared)
        except DatabaseError:
            raise CommandError("The PostgreSQL station import failed and was rolled back.") from None
        except (OSError, ValueError, KeyError, TypeError, ValidationError) as error:
            raise CommandError(f"Invalid station catalog. {error}") from error
        self.stdout.write(f"Imported {stations} accepted stations and {observations} price observations.")
