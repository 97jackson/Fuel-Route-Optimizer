from decimal import Decimal

from django.db import models
from django.db.models import Q

from fuel_planner.regions import CANADIAN_REGIONS, US_STATES


class FuelStation(models.Model):
    class GeocodingStatus(models.TextChoices):
        PENDING = "PENDING", "Pending"
        ACCEPTED = "ACCEPTED", "Accepted"
        UNCERTAIN = "UNCERTAIN", "Uncertain"
        UNRESOLVED = "UNRESOLVED", "Unresolved"

    opis_id = models.PositiveBigIntegerField(unique=True)
    name = models.TextField()
    aliases = models.JSONField(default=list)
    address = models.TextField()
    city = models.TextField()
    state = models.CharField(max_length=2)
    country = models.CharField(max_length=2)
    rack_id = models.PositiveBigIntegerField()
    effective_price = models.DecimalField(max_digits=20, decimal_places=12)
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    geocoding_status = models.CharField(
        max_length=10, choices=GeocodingStatus, default=GeocodingStatus.PENDING,
    )
    geocoding_provider = models.CharField(max_length=64, blank=True)
    geocoding_metadata = models.JSONField(default=dict, blank=True)
    geocoded_at = models.DateTimeField(null=True, blank=True)
    dataset_version = models.CharField(max_length=128)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(effective_price__gt=0, effective_price__lt=Decimal("100000000")),
                name="station_effective_price_finite_positive",
            ),
            models.CheckConstraint(
                condition=(
                    Q(country="US", state__in=sorted(US_STATES))
                    | Q(country="CA", state__in=sorted(CANADIAN_REGIONS))
                ),
                name="station_country_and_region_agree",
            ),
            models.CheckConstraint(
                condition=Q(geocoding_status__in=["PENDING", "ACCEPTED", "UNCERTAIN", "UNRESOLVED"]),
                name="station_has_valid_geocoding_status",
            ),
            models.CheckConstraint(
                condition=(
                    Q(latitude__isnull=True, longitude__isnull=True)
                    | Q(
                        latitude__isnull=False, longitude__isnull=False,
                        latitude__gte=-90, latitude__lte=90,
                        longitude__gte=-180, longitude__lte=180,
                    )
                ),
                name="station_coordinate_pair_in_bounds",
            ),
            models.CheckConstraint(
                condition=(
                    ~Q(geocoding_status="ACCEPTED")
                    | Q(country="US", latitude__isnull=False, longitude__isnull=False)
                ),
                name="station_accepted_requires_us_coordinates",
            ),
        ]


class FuelPriceObservation(models.Model):
    station = models.ForeignKey(
        FuelStation, on_delete=models.CASCADE, related_name="price_observations",
    )
    observed_price = models.DecimalField(max_digits=20, decimal_places=12)
    occurrence_count = models.PositiveIntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["station", "observed_price"], name="station_price_observed_once",
            ),
            models.CheckConstraint(
                condition=Q(observed_price__gt=0, observed_price__lt=Decimal("100000000")),
                name="station_observed_price_finite_positive",
            ),
            models.CheckConstraint(
                condition=Q(occurrence_count__gte=1), name="station_price_observation_has_rows",
            ),
        ]
