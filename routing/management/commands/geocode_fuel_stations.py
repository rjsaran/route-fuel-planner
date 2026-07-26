import time

from django.contrib.gis.geos import Point
from django.core.management.base import BaseCommand

from routing.models import FuelStation
from routing.services import RoutingService

RATE_LIMIT_SECONDS = 1.0  # Nominatim usage policy: max 1 request/second

CANADIAN_PROVINCES = {
    "AB",
    "BC",
    "MB",
    "NB",
    "NL",
    "NS",
    "NT",
    "NU",
    "ON",
    "PE",
    "QC",
    "SK",
    "YT",
}


class Command(BaseCommand):
    help = (
        "Geocode fuel stations by city/state and store latitude/longitude, "
        "using RoutingService.geocode_location. Resumable: only ungeocoded "
        "city/state pairs are queried on each run."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--limit",
            type=int,
            default=None,
            help="Max number of city/state pairs to geocode this run.",
        )

    def handle(self, *args, **options):
        limit = options["limit"]

        pending = (
            FuelStation.objects.filter(latitude__isnull=True)
            .values_list("city", "state")
            .distinct()
            .order_by("state", "city")
        )
        if limit:
            pending = pending[:limit]
        pending = list(pending)

        total = len(pending)
        self.stdout.write(f"{total} city/state pairs need geocoding.")

        geocoded = 0
        failed = 0
        for i, (city, state) in enumerate(pending, start=1):
            if state in CANADIAN_PROVINCES:
                country_codes, country_label = "ca", "Canada"
            else:
                country_codes, country_label = "us", "USA"

            try:
                coords = RoutingService.geocode_location(
                    f"{city}, {state}, {country_label}", country_codes=country_codes
                )
            except Exception as exc:  # noqa: BLE001
                coords = None
                self.stdout.write(
                    self.style.WARNING(f"[{i}/{total}] {city}, {state} -> error: {exc}")
                )

            if coords:
                lat, lon = coords
                updated = FuelStation.objects.filter(
                    city=city, state=state, latitude__isnull=True
                ).update(
                    latitude=lat, longitude=lon, location=Point(lon, lat, srid=4326)
                )
                geocoded += 1
                self.stdout.write(
                    f"[{i}/{total}] {city}, {state} -> {lat}, {lon} ({updated} rows)"
                )
            else:
                failed += 1
                self.stdout.write(
                    self.style.WARNING(f"[{i}/{total}] {city}, {state} -> not found")
                )

            time.sleep(RATE_LIMIT_SECONDS)

        self.stdout.write(
            self.style.SUCCESS(
                f"Done. Geocoded {geocoded} city/state pairs, {failed} failed."
            )
        )
