from .fuel_station import SEARCH_RADIUS_MILES, FuelStationService

# Never plan to arrive anywhere with less range than this left in the tank.
RESERVE_RANGE_MILES = 20.0


class NoFuelStationInRangeError(Exception):
    """Raised when a stretch of the route has no fuel station within the vehicle's range."""


class FuelOptimizerService:
    """Chooses cost-optimal fuel stops along a route.

    Uses `FuelStationService` to find candidate stations near the route
    (a pure spatial lookup), then owns all decision-making about which ones
    to actually use: deduping stations found more than once, and picking
    which to stop at and how much fuel to buy there.
    """

    def __init__(self, fuel_station_service: FuelStationService | None = None):
        self.fuel_station_service = fuel_station_service or FuelStationService()

    def get_fuel_stops(
        self,
        route,
        total_distance: float,
        vehicle_range: float,
        mileage: float,
        search_radius_miles: float | None = None,
        reserve_range_miles: float | None = None,
    ):
        """Choose fuel stops along `route` and cost them out.

        `route` is `RoutingService.get_route()`'s "geometry" (a list of
        (lat, lon) points). `total_distance`/`vehicle_range` are in miles,
        `mileage` in miles/gallon. `search_radius_miles`/`reserve_range_miles`
        fall back to `SEARCH_RADIUS_MILES`/`RESERVE_RANGE_MILES` if omitted.

        Assumes a full tank at the start. At every stop, looks at everything
        reachable without dipping into the reserve (`vehicle_range -
        reserve_range_miles` miles):

        - if the destination is reachable, drive straight there, buying only
          enough fuel to finish (plus the reserve);
        - otherwise, if a reachable station is cheaper than the current one,
          drive to the *first* (nearest) such station, buying only enough to
          reach it with the reserve intact;
        - otherwise, fill all the way to `vehicle_range` and drive to the
          cheapest station in reach.

        Also returns "nearby_stations": every deduped candidate near the
        route, not just the ones chosen as stops - useful for a map.

        Raises NoFuelStationInRangeError if a stretch of the route has no
        station within reach.
        """
        search_radius_miles = (
            search_radius_miles
            if search_radius_miles is not None
            else SEARCH_RADIUS_MILES
        )
        reserve_range_miles = (
            reserve_range_miles
            if reserve_range_miles is not None
            else RESERVE_RANGE_MILES
        )
        effective_range = vehicle_range - reserve_range_miles
        candidate_stations = self._dedupe(
            self.fuel_station_service.get_stations_along_route(
                route, search_radius_miles
            )
        )

        fuel_stops = []
        total_cost = 0.0
        total_gallons_purchased = 0.0

        current_position = 0.0
        # Price of the fuel currently in the tank (free, at the start).
        current_price = 0.0
        # Miles of range currently in the tank.
        current_tank_range = vehicle_range
        # The last-appended stop, whose purchase is decided next iteration.
        pending_stop = None
        # candidate_stations before this index are behind us and no longer relevant.
        start_index = 0

        while True:
            window_end = current_position + effective_range

            if total_distance <= window_end:
                # Destination is reachable - head straight there.
                next_station = None
                next_position = total_distance
            else:
                next_station = self._find_next_station(
                    candidate_stations, start_index, window_end, current_price
                )
                if next_station is None:
                    raise NoFuelStationInRangeError(
                        f"No fuel station found within {effective_range} miles (vehicle_range "
                        f"{vehicle_range} minus reserve {reserve_range_miles}) of mile "
                        f"{current_position:.1f} of the route."
                    )
                next_position = next_station["position"]

            distance_to_next = next_position - current_position
            buy_just_enough = (
                next_station is None or next_station["price"] < current_price
            )
            target_tank_range, gallons = self._refuel(
                current_tank_range,
                distance_to_next,
                vehicle_range,
                reserve_range_miles,
                mileage,
                buy_just_enough,
            )

            if pending_stop is not None:
                cost = gallons * current_price
                total_cost += cost
                total_gallons_purchased += gallons
                pending_stop["gallons_purchased"] = round(gallons, 1)
                pending_stop["cost"] = round(cost, 2)
                pending_stop["remaining_range_after_refuel"] = round(
                    target_tank_range, 1
                )

            if next_station is None:
                break  # destination reached, no more purchases needed

            pending_stop = {
                "stop_number": len(fuel_stops) + 1,
                "station": self._station_info(next_station),
                "distance_from_start": round(next_position, 1),
                "remaining_range_before_stop": round(
                    target_tank_range - distance_to_next, 1
                ),
            }
            fuel_stops.append(pending_stop)

            current_position = next_position
            current_price = next_station["price"]
            current_tank_range = target_tank_range - distance_to_next
            start_index = self._advance_start_index(
                candidate_stations, start_index, current_position
            )

        return {
            "vehicle_range_miles": vehicle_range,
            "mpg": mileage,
            "fuel_stops": fuel_stops,
            "nearby_stations": [
                {
                    "station": self._station_info(candidate),
                    "distance_from_start": round(candidate["position"], 1),
                }
                for candidate in candidate_stations
            ],
            "total_fuel_cost": round(total_cost, 2),
            "total_gallons_purchased": round(total_gallons_purchased, 1),
        }

    @staticmethod
    def _find_next_station(candidate_stations, start_index, window_end, price):
        """Which station to head to next, out of everything reachable on a
        full tank (`candidate_stations[start_index:]` up to `window_end`):
        the first one (in position order) cheaper than `price`, since
        nothing farther out can be a better deal than "closer and cheaper";
        otherwise the cheapest station in the window overall, so the caller
        fills up fully there. Returns None if the window has no stations.
        """
        cheapest_overall = None
        i = start_index

        while (
            i < len(candidate_stations)
            and candidate_stations[i]["position"] <= window_end
        ):
            candidate = candidate_stations[i]
            if candidate["price"] < price:
                return candidate

            if (
                cheapest_overall is None
                or candidate["price"] < cheapest_overall["price"]
                or (
                    candidate["price"] == cheapest_overall["price"]
                    and candidate["position"] > cheapest_overall["position"]
                )
            ):
                cheapest_overall = candidate

            i += 1

        return cheapest_overall

    @staticmethod
    def _refuel(
        current_tank_range,
        distance_to_next,
        vehicle_range,
        reserve_range_miles,
        mileage,
        buy_just_enough,
    ):
        """How much range/fuel to buy right now: just enough to cover
        `distance_to_next` plus the reserve if `buy_just_enough`, otherwise
        a full tank. Never buys less than what's already in the tank.
        """
        fill_to = (
            distance_to_next + reserve_range_miles if buy_just_enough else vehicle_range
        )
        target_tank_range = max(current_tank_range, fill_to)
        gallons = (target_tank_range - current_tank_range) / mileage
        return target_tank_range, gallons

    @staticmethod
    def _station_info(station):
        """The station-identifying fields shared by a fuel stop and a nearby-station entry."""
        return {
            "name": station["name"],
            "address": station["address"],
            "city": station["city"],
            "state": station["state"],
            "lat": station["lat"],
            "lon": station["lon"],
            "price_per_gallon": station["price"],
        }

    @staticmethod
    def _advance_start_index(candidate_stations, start_index, current_position):
        """Fast forward past candidates now behind `current_position` - they're
        never reachable again, so future scans don't need to look at them.
        """
        while (
            start_index < len(candidate_stations)
            and candidate_stations[start_index]["position"] <= current_position
        ):
            start_index += 1
        return start_index

    @staticmethod
    def _dedupe(candidate_stations):
        """The CSV (and so the DB) can have more than one row for the same
        physical station - different rack IDs/price entries under the same
        `opis_truckstop_id` (see the fuel prices data notes in the README).
        Keep only the cheapest row per station id.

        Example: opis_truckstop_id (105) have 6 rows with different fuel prices
        """
        cheapest_by_station = {}
        for candidate in candidate_stations:
            existing = cheapest_by_station.get(candidate["station_id"])
            if existing is None or candidate["price"] < existing["price"]:
                cheapest_by_station[candidate["station_id"]] = candidate

        return sorted(cheapest_by_station.values(), key=lambda c: c["position"])
