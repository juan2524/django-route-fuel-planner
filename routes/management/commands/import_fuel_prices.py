import csv
import hashlib
import io
import time
from decimal import Decimal

import requests
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from routes.models import FuelStation


class Command(BaseCommand):
    help = "Import the assessment fuel price CSV and optionally geocode stations."

    def add_arguments(self, parser):
        parser.add_argument("csv_path")
        parser.add_argument("--geocode", action="store_true", help="Batch geocode stations with missing coordinates.")
        parser.add_argument(
            "--fallback-nominatim",
            action="store_true",
            help="Use slower Nominatim lookups for records not matched by Census batch geocoding.",
        )
        parser.add_argument("--limit", type=int, default=None, help="Limit imported rows for quick testing.")
        parser.add_argument("--sleep", type=float, default=1.0, help="Delay between fallback Nominatim geocoding calls.")

    def handle(self, *args, **options):
        imported = 0
        updated = 0

        try:
            with open(options["csv_path"], newline="", encoding="utf-8-sig") as file:
                reader = csv.DictReader(file)
                for row in reader:
                    if options["limit"] and imported >= options["limit"]:
                        break
                    station, created = self._upsert(row)
                    imported += 1
                    updated += 0 if created else 1

        except FileNotFoundError as exc:
            raise CommandError(f"CSV file not found: {options['csv_path']}") from exc

        geocoded = 0
        fallback_geocoded = 0
        if options["geocode"]:
            geocoded = self._batch_geocode_missing()
            if options["fallback_nominatim"]:
                fallback_geocoded = self._fallback_geocode_missing(options["sleep"])

        self.stdout.write(self.style.SUCCESS(f"Imported {imported} rows ({updated} updates)."))
        if options["geocode"]:
            self.stdout.write(self.style.SUCCESS(f"Geocoded {geocoded} rows with Census batch geocoder."))
        if options["fallback_nominatim"]:
            self.stdout.write(self.style.SUCCESS(f"Geocoded {fallback_geocoded} rows with Nominatim fallback."))

    def _upsert(self, row):
        normalized = {key: value.strip() for key, value in row.items()}
        row_hash = hashlib.sha256("|".join(normalized.values()).encode("utf-8")).hexdigest()

        return FuelStation.objects.update_or_create(
            source_row_hash=row_hash,
            defaults={
                "opis_truckstop_id": int(normalized["OPIS Truckstop ID"]),
                "truckstop_name": normalized["Truckstop Name"],
                "address": normalized["Address"],
                "city": normalized["City"],
                "state": normalized["State"],
                "rack_id": int(normalized["Rack ID"]),
                "retail_price": Decimal(normalized["Retail Price"]).quantize(Decimal("0.0001")),
            },
        )

    def _batch_geocode_missing(self):
        stations = list(FuelStation.objects.filter(latitude__isnull=True, longitude__isnull=True))
        if not stations:
            return 0

        content = io.StringIO()
        writer = csv.writer(content, lineterminator="\n")
        for station in stations:
            writer.writerow([station.id, station.address, station.city, station.state, ""])

        response = requests.post(
            f"{settings.ROUTE_OPTIMIZER['CENSUS_GEOCODER_BASE_URL'].rstrip('/')}/locations/addressbatch",
            data={"benchmark": "Public_AR_Current"},
            files={"addressFile": ("fuel-stations.csv", content.getvalue(), "text/csv")},
            timeout=settings.ROUTE_OPTIMIZER["HTTP_TIMEOUT_SECONDS"],
        )
        response.raise_for_status()

        matched = 0
        rows = csv.reader(io.StringIO(response.text))
        for row in rows:
            if len(row) < 6 or row[2].strip().upper() != "MATCH":
                continue
            try:
                lon_text, lat_text = row[5].split(",", maxsplit=1)
                station = FuelStation.objects.get(id=int(row[0]))
            except (ValueError, FuelStation.DoesNotExist):
                continue
            station.longitude = float(lon_text)
            station.latitude = float(lat_text)
            station.save(update_fields=["latitude", "longitude"])
            matched += 1

        return matched

    def _fallback_geocode_missing(self, sleep_seconds):
        matched = 0
        city_cache = {}
        stations = FuelStation.objects.filter(latitude__isnull=True, longitude__isnull=True)
        for station in stations.iterator(chunk_size=100):
            if self._geocode_station_with_nominatim(station, city_cache):
                matched += 1
            time.sleep(sleep_seconds)
        return matched

    def _geocode_station_with_nominatim(self, station, city_cache):
        city_key = (station.city.lower(), station.state.lower())
        queries = [
            f"{station.truckstop_name}, {station.address}, {station.city}, {station.state}, USA",
            f"{station.truckstop_name}, {station.city}, {station.state}, USA",
            f"{station.address}, {station.city}, {station.state}, USA",
        ]

        for query in queries:
            point = self._nominatim_point(query)
            if point:
                self._save_point(station, point)
                return True
            time.sleep(0.1)

        if city_key not in city_cache:
            city_cache[city_key] = self._nominatim_point(f"{station.city}, {station.state}, USA")

        point = city_cache[city_key]
        if not point:
            self.stderr.write(f"No geocode match for {station.truckstop_name}, {station.city}, {station.state}")
            return False

        self._save_point(station, point)
        return True

    def _nominatim_point(self, query):
        response = requests.get(
            f"{settings.ROUTE_OPTIMIZER['NOMINATIM_BASE_URL'].rstrip('/')}/search",
            params={"q": query, "format": "jsonv2", "limit": 1, "countrycodes": "us"},
            headers={"User-Agent": "fuel-route-assessment-import/1.0"},
            timeout=settings.ROUTE_OPTIMIZER["HTTP_TIMEOUT_SECONDS"],
        )
        response.raise_for_status()
        payload = response.json()
        if not payload:
            return None
        return float(payload[0]["lat"]), float(payload[0]["lon"])

    def _save_point(self, station, point):
        station.latitude = point[0]
        station.longitude = point[1]
        station.save(update_fields=["latitude", "longitude"])
