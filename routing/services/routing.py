import requests
from django.conf import settings

NOMINATIM_BASE_URL = "https://nominatim.openstreetmap.org/search"
ORS_DIRECTIONS_URL = "https://api.openrouteservice.org/v2/directions"
USER_AGENT = "spotter-task-01/1.0 (saran.ramjeet@gmail.com)"
METERS_PER_MILE = 1609.344


class RoutingService:
    """Wrapper around free third-party geocoding/routing APIs."""

    @staticmethod
    def geocode_location(location: str, country_codes="us"):
        """Geocode a free-text location (e.g. 'Chicago, IL') to (lat, lon).

        Uses OpenStreetMap's Nominatim API (free, no API key). Returns None
        if no match is found. `country_codes` restricts results (e.g. "us",
        "ca") to avoid false matches for ambiguous place names; pass None to
        search without a country restriction.
        """
        params = {"q": location, "format": "json", "limit": 1}
        if country_codes:
            params["countrycodes"] = country_codes

        response = requests.get(
            NOMINATIM_BASE_URL,
            params=params,
            headers={"User-Agent": USER_AGENT},
            timeout=10,
        )
        response.raise_for_status()
        results = response.json()
        if not results:
            return None
        return float(results[0]["lat"]), float(results[0]["lon"])

    @staticmethod
    def get_route(start: str, end: str, profile="driving-car"):
        """Get the driving route between two free-text locations.

        Geocodes both locations, then fetches the route from OpenRouteService's
        Directions API (one call). Returns a dict with the resolved start/end
        coordinates, the driving distance in miles, duration in seconds, and
        the route geometry as a list of (lat, lon) points.

        Raises ValueError if either location can't be geocoded, or
        RuntimeError if no route is found between them.
        """
        start_coords = RoutingService.geocode_location(start)

        end_coords = RoutingService.geocode_location(end)

        if start_coords is None:
            raise ValueError(f"Could not geocode start location: {start!r}")
        if end_coords is None:
            raise ValueError(f"Could not geocode end location: {end!r}")

        start_lat, start_lon = start_coords
        end_lat, end_lon = end_coords

        response = requests.post(
            f"{ORS_DIRECTIONS_URL}/{profile}/geojson",
            json={"coordinates": [[start_lon, start_lat], [end_lon, end_lat]]},
            headers={
                "Authorization": settings.ORS_API_KEY,
                "Content-Type": "application/json; charset=utf-8",
            },
            timeout=15,
        )
        response.raise_for_status()
        data = response.json()

        features = data.get("features")
        if not features:
            raise RuntimeError(f"No route found between {start!r} and {end!r}")

        feature = features[0]
        summary = feature["properties"]["summary"]
        geometry = [(lat, lon) for lon, lat in feature["geometry"]["coordinates"]]

        return {
            "start": {"query": start, "lat": start_lat, "lon": start_lon},
            "end": {"query": end, "lat": end_lat, "lon": end_lon},
            "distance_miles": summary["distance"] / METERS_PER_MILE,
            "duration_seconds": summary["duration"],
            "geometry": geometry,
        }
