import requests
from django.views.generic import TemplateView
from rest_framework.response import Response
from rest_framework.views import APIView

from .serializers import RouteRequestSerializer, RouteResponseSerializer
from .services import FuelOptimizerService, NoFuelStationInRangeError, RoutingService
from .services.fuel_station import SEARCH_RADIUS_MILES

VEHICLE_RANGE_MILES = 500
VEHICLE_MILES_PER_GALLON = 10


class MapView(TemplateView):
    """Serves the Leaflet map page for visualizing a route and its fuel stops."""

    template_name = "routing/map.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["vehicle_range_miles"] = VEHICLE_RANGE_MILES
        context["mpg"] = VEHICLE_MILES_PER_GALLON
        context["search_radius_miles"] = SEARCH_RADIUS_MILES
        return context


class RouteView(APIView):
    """Returns the route between two locations plus cost-optimal fuel stops along it."""

    def post(self, request):
        serializer = RouteRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        start_location = serializer.validated_data["start"]
        end_location = serializer.validated_data["end"]
        search_radius_miles = serializer.validated_data.get("search_radius_miles")

        try:
            route = RoutingService.get_route(start_location, end_location)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=400)
        except RuntimeError as exc:
            return Response({"detail": str(exc)}, status=502)
        except requests.RequestException:
            return Response(
                {"detail": "Routing provider is unavailable. Please try again."},
                status=502,
            )

        try:
            fuel_plan = FuelOptimizerService().get_fuel_stops(
                route["geometry"],
                route["distance_miles"],
                VEHICLE_RANGE_MILES,
                VEHICLE_MILES_PER_GALLON,
                search_radius_miles=search_radius_miles,
            )
        except NoFuelStationInRangeError as exc:
            return Response({"detail": str(exc)}, status=422)

        response_data = {
            "start": start_location,
            "end": end_location,
            "route_summary": {
                "route_distance_miles": route["distance_miles"],
                "vehicle_range_miles": fuel_plan["vehicle_range_miles"],
                "miles_per_gallon": fuel_plan["mpg"],
                "fuel_stops_count": len(fuel_plan["fuel_stops"]),
                "total_fuel_cost": fuel_plan["total_fuel_cost"],
                "total_gallons_purchased": fuel_plan["total_gallons_purchased"],
                "estimated_total_gallons": round(
                    route["distance_miles"] / VEHICLE_MILES_PER_GALLON, 1
                ),
            },
            "fuel_stops": fuel_plan["fuel_stops"],
            "nearby_stations": fuel_plan["nearby_stations"],
            "route_polyline": route["geometry"],
        }
        response_serializer = RouteResponseSerializer(response_data)
        return Response(response_serializer.data, status=200)
