from rest_framework import serializers


class RouteRequestSerializer(serializers.Serializer):
    """Input contract for the route/fuel-stop endpoint."""

    start = serializers.CharField(help_text="Start location, e.g. 'Los Angeles, CA'")
    end = serializers.CharField(help_text="End location, e.g. 'New York, NY'")
    search_radius_miles = serializers.FloatField(
        required=False,
        allow_null=True,
        min_value=0.1,
        help_text="How far off the route to search for fuel stations, in miles.",
    )


class StationSerializer(serializers.Serializer):
    """The fuel station located at a stop."""

    name = serializers.CharField()
    address = serializers.CharField()
    city = serializers.CharField()
    state = serializers.CharField()
    lat = serializers.FloatField()
    lon = serializers.FloatField()
    price_per_gallon = serializers.FloatField()


class FuelStopSerializer(serializers.Serializer):
    """A single recommended fuel stop along the route."""

    stop_number = serializers.IntegerField()
    station = StationSerializer()
    distance_from_start = serializers.FloatField()
    gallons_purchased = serializers.FloatField()
    cost = serializers.FloatField(
        help_text="gallons_purchased * price_per_gallon for this stop."
    )
    remaining_range_before_stop = serializers.FloatField(
        help_text="Miles of range left in the tank on arrival, before refueling."
    )
    remaining_range_after_refuel = serializers.FloatField(
        help_text="Miles of range in the tank after refueling here, before departing."
    )


class NearbyStationSerializer(serializers.Serializer):
    """A fuel station found near the route, whether or not it was chosen as a stop."""

    station = StationSerializer()
    distance_from_start = serializers.FloatField()


class TripSummarySerializer(serializers.Serializer):
    """Trip-level totals and the vehicle assumptions they were computed with."""

    route_distance_miles = serializers.FloatField(
        help_text="Driving distance between start and end."
    )
    vehicle_range_miles = serializers.FloatField()
    miles_per_gallon = serializers.FloatField()
    fuel_stops_count = serializers.IntegerField()
    total_fuel_cost = serializers.FloatField()
    total_gallons_purchased = serializers.FloatField(
        help_text="Sum of every stop's gallons_purchased."
    )
    estimated_total_gallons = serializers.FloatField(
        help_text="route_distance_miles / miles_per_gallon - fuel the whole trip burns, including "
        "the tank the vehicle already started with."
    )


class RouteResponseSerializer(serializers.Serializer):
    """Output contract for the route/fuel-stop endpoint: a trip summary plus its fuel stops."""

    start = serializers.CharField()
    end = serializers.CharField()
    route_polyline = serializers.ListField(
        child=serializers.ListField(child=serializers.FloatField()),
        help_text="Route polyline as a list of [lat, lon] points, start to end.",
    )
    route_summary = TripSummarySerializer()
    fuel_stops = FuelStopSerializer(many=True)
    nearby_stations = NearbyStationSerializer(
        many=True,
        help_text="Every deduped station found near the route, not just the ones chosen as stops.",
    )
