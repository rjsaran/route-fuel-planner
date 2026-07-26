# Spotter Task 01 — Route & Fuel Stop API

A Django + DRF API that takes a start/end location in the US and returns the
driving route, cost-optimal fuel stops along the way (500-mile vehicle
range), and the total fuel cost (10 mpg). Routing/geocoding uses
OpenRouteService + OpenStreetMap Nominatim (both free); fuel prices come
from the provided CSV.

## Stack

- Python 3.12, Django 6.0, Django REST Framework
- PostgreSQL + PostGIS (fuel-station proximity search)

## Prerequisites

- Python 3.12+, pip/venv
- PostgreSQL with the **PostGIS extension** available
  - Homebrew's `postgis` bottle only supports `postgresql@17`/`@18`. If
    you're on an older version, run a separate `@17`+ instance rather than
    upgrading in place.
  - GeoDjango also needs `gdal`, `geos`, `proj` (`brew install gdal geos
    proj` on macOS).

## Setup

```bash
git clone <repo-url> && cd spotter-task-01
python3.12 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
createdb spotter_task
cp .env.example .env   # edit: DB_*, DJANGO_SECRET_KEY, ORS_API_KEY (free: openrouteservice.org/dev/#/signup)
python manage.py migrate
python manage.py load_fuel_prices          # loads the provided CSV (~8,150 stations)
python manage.py geocode_fuel_stations     # required - see note below
python manage.py runserver
```

**Geocoding note:** stations need coordinates before the API can find any
fuel stops. A full run (~3,900 city/state pairs against Nominatim,
rate-limited to 1/sec) takes about an hour, is resumable, and can be
backgrounded: `nohup python manage.py geocode_fuel_stations > geocode.log
2>&1 &`. For a quick smoke test instead, pass `--limit 50` and try routes
near whichever cities got geocoded.

The API is now live at `http://localhost:8000/api/route/`, with a small map
UI at `http://localhost:8000/`.

## API

`POST /api/route/`

```json
{ "start": "Los Angeles, CA", "end": "New York, NY" }
```

Optional field: `search_radius_miles` (default 5) — how far off the route
to search for stations.

Response:

```json
{
  "start": "Denver, CO",
  "end": "Kansas City, MO",
  "route_polyline": [[39.7392, -104.9855], "...", [39.1001, -94.5785]],
  "route_summary": {
    "route_distance_miles": 602.48,
    "vehicle_range_miles": 500,
    "miles_per_gallon": 10,
    "fuel_stops_count": 1,
    "total_fuel_cost": 36.24,
    "total_gallons_purchased": 12.2,
    "estimated_total_gallons": 60.2
  },
  "fuel_stops": [
    {
      "stop_number": 1,
      "station": {
        "name": "PWI #574", "address": "I-70, EXIT 193/US-40",
        "city": "Bunker Hill", "state": "KS",
        "lat": 38.8758445, "lon": -98.7039655, "price_per_gallon": 2.959
      },
      "distance_from_start": 369.5,
      "gallons_purchased": 12.2,
      "cost": 36.24,
      "remaining_range_before_stop": 130.5,
      "remaining_range_after_refuel": 253.0
    }
  ],
  "nearby_stations": [
    {
      "station": {
        "name": "CIRCLE K #2744095", "address": "I-25, EXIT 215",
        "city": "Denver", "state": "CO",
        "lat": 39.7392364, "lon": -104.984862, "price_per_gallon": 3.299
      },
      "distance_from_start": 0.0
    }
  ]
}
```

`nearby_stations` lists every station found near the route (not just the
ones chosen as stops) — handy for plotting all the options on a map.

Errors: `400` invalid input / location can't be geocoded, `502` routing
provider unavailable, `422` no fuel station within range for some stretch
of the route.

## How it works

- **1 routing call + 2 geocoding calls** per request
  (`RoutingService`, `routing/services/routing.py`).
- **`FuelStationService`** (`routing/services/fuel_station.py`) finds every
  station within `search_radius_miles` of the route with a single PostGIS
  query — no per-station Python loop.
- **`FuelOptimizerService`** (`routing/services/fuel_optimizer.py`) picks
  which stations to actually stop at, using the classic "gas station
  problem" policy: drive to the first cheaper station within reach, buying
  just enough fuel to get there, or fill up fully if nothing cheaper is
  ahead. A small reserve (20 miles) is always kept in the tank so the
  vehicle never plans to arrive anywhere running on empty.

## Map UI

`GET /` — a small Leaflet page to visualize a route, its chosen fuel stops,
and every nearby station on a dark map. A convenience for demoing the API,
not part of the core deliverable.

## Fuel price data

`routing/data/fuel_stations.csv` is the provided station price list, loaded
via `load_fuel_prices` and geocoded via `geocode_fuel_stations` (see Setup
above).
