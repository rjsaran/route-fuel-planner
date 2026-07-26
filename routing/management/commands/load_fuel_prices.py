import csv
from decimal import Decimal

from django.conf import settings
from django.core.management.base import BaseCommand

from routing.models import FuelStation

DEFAULT_CSV_PATH = settings.BASE_DIR / "routing" / "data" / "fuel_stations.csv"
BATCH_SIZE = 1000


class Command(BaseCommand):
    help = "Load fuel station prices from the reference CSV into the database."

    def add_arguments(self, parser):
        parser.add_argument(
            "--file",
            default=str(DEFAULT_CSV_PATH),
            help=f"Path to the fuel prices CSV (default: {DEFAULT_CSV_PATH})",
        )
        parser.add_argument(
            "--append",
            action="store_true",
            help="Append to existing rows instead of clearing the table first.",
        )

    def handle(self, *args, **options):
        csv_path = options["file"]
        append = options["append"]

        if not append:
            deleted, _ = FuelStation.objects.all().delete()
            self.stdout.write(f"Cleared {deleted} existing fuel station rows.")

        stations = []
        with open(csv_path, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                stations.append(
                    FuelStation(
                        opis_truckstop_id=int(row["OPIS Truckstop ID"]),
                        name=row["Truckstop Name"].strip(),
                        address=row["Address"].strip(),
                        city=row["City"].strip(),
                        state=row["State"].strip(),
                        rack_id=int(row["Rack ID"]),
                        retail_price=Decimal(row["Retail Price"]),
                    )
                )

        FuelStation.objects.bulk_create(stations, batch_size=BATCH_SIZE)
        self.stdout.write(
            self.style.SUCCESS(
                f"Loaded {len(stations)} fuel station rows from {csv_path}."
            )
        )
