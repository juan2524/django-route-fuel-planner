# Fuel Route Optimizer API

Django API for the backend assessment. It accepts a start and finish location in the USA, gets a driving route from a free routing API, finds cost-effective fuel stops from the provided CSV, and returns the route, fuel stops, and estimated fuel cost for a vehicle with a 500 mile range and 10 MPG.

The current official Django download page lists Django 6.0.6 as the latest official version, so this project pins `Django==6.0.6`.

## Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python manage.py migrate
```

## Load Fuel Stations

The CSV does not contain latitude/longitude, so stations must be geocoded once and cached in SQLite before fast route requests can use them. The import command first uses the free U.S. Census batch geocoder, which supports up to 10,000 records per batch. You can add the slower Nominatim fallback for records Census cannot match.

```powershell
python manage.py import_fuel_prices fuel-prices-for-be-assessment.csv --geocode --fallback-nominatim
```

For a quick offline smoke test without geocoding, import rows without coordinates:

```powershell
python manage.py import_fuel_prices fuel-prices-for-be-assessment.csv
```

## Run

```powershell
python manage.py runserver
```

## API

`POST /api/routes/optimize/`

```json
{
  "start": "Chicago, IL",
  "finish": "Denver, CO"
}
```

You may also pass explicit coordinates to avoid geocoding calls:

```json
{
  "start": {"lat": 41.8781, "lon": -87.6298},
  "finish": {"lat": 39.7392, "lon": -104.9903}
}
```

Response includes:

- route distance and encoded geometry from OSRM
- selected fuel stops
- gallons estimate at 10 MPG
- total fuel cost
- metadata showing the external map/geocoding calls used

## Design Notes

- Routing uses the free public OSRM demo server.
- Geocoding uses Nominatim only when the caller sends text locations, and during the one-time station import when `--geocode` is supplied.
- The request path filters cached stations to those near the route, projects them onto the route distance, then uses dynamic programming to minimize segment fuel cost while respecting the 500 mile maximum range.
- The optimizer intentionally lives outside the Django view so it can be tested quickly.
