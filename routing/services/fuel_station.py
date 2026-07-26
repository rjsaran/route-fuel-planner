from django.contrib.gis.db.models import GeometryField
from django.contrib.gis.db.models.functions import GeoFunc
from django.contrib.gis.geos import LineString
from django.contrib.gis.measure import D
from django.db.models import FloatField
from django.db.models.functions import Cast

from routing.models import FuelStation

from .geo import haversine_distance

SEARCH_RADIUS_MILES = 5.0  # find stations within this many miles of the route


class LineLocatePoint(GeoFunc):
    """ST_LineLocatePoint(line, point): fraction (0-1) of the way along
    `line` that `point`'s nearest point sits. Needs plain `geometry` inputs
    (not `geography`) - PostGIS doesn't define a geography variant.
    """

    function = "ST_LineLocatePoint"
    output_field = FloatField()


class FuelStationService:
    """Finds fuel stations near a given route.

    A single query: every station within `SEARCH_RADIUS_MILES` of the
    route's full polyline (as a PostGIS LineString), with PostGIS computing
    its position along the route. Purely a spatial lookup - it does not
    decide which of the matches to actually use; that selection (deduping,
    choosing the cheapest, etc.) is FuelOptimizerService's job.
    """

    def get_stations_along_route(
        self, route: list[list[float]], search_radius_miles: float = SEARCH_RADIUS_MILES
    ):
        """Return every fuel station within `search_radius_miles` of `route`,
        each tagged with its approximate distance along the route (in
        miles, key "position").

        `route` is a list of (lat, lon) points describing the driving route
        (RoutingService.get_route()'s "geometry"). Returned list is sorted
        by distance along the route.
        """
        total_distance = self._cumulative_distances(route)[-1]
        route_line = LineString([(lon, lat) for lat, lon in route], srid=4326)

        route_stations = (
            FuelStation.objects.filter(
                location__isnull=False,
                location__dwithin=(route_line, D(mi=search_radius_miles)),
            )
            .annotate(location_geom=Cast("location", GeometryField(srid=4326)))
            .annotate(fraction=LineLocatePoint(route_line, "location_geom"))
            .values(
                "opis_truckstop_id",
                "name",
                "address",
                "city",
                "state",
                "latitude",
                "longitude",
                "retail_price",
                "fraction",
            )
        )

        stations = [
            {
                "station_id": station["opis_truckstop_id"],
                "name": station["name"],
                "address": station["address"],
                "city": station["city"],
                "state": station["state"],
                "lat": station["latitude"],
                "lon": station["longitude"],
                "price": float(station["retail_price"]),
                "position": station["fraction"] * total_distance,
            }
            for station in route_stations
        ]

        return sorted(stations, key=lambda c: c["position"])

    @staticmethod
    def _cumulative_distances(route: list[list[float]]):
        cumulative = [0.0]
        for i in range(1, len(route)):
            lat1, lon1 = route[i - 1][0], route[i - 1][1]
            lat2, lon2 = route[i][0], route[i][1]
            cumulative.append(
                cumulative[-1] + haversine_distance(lat1, lon1, lat2, lon2)
            )

        return cumulative
