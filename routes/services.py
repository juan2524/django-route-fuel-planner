from __future__ import annotations

from dataclasses import asdict
from typing import Any

import requests
from django.conf import settings

from .geo import Point, cumulative_distances, project_to_polyline
from .models import FuelStation
from .optimizer import CandidateStation, optimize_fuel_stops


class RouteOptimizationError(Exception):
    pass


class MapClient:
    def __init__(self):
        config = settings.ROUTE_OPTIMIZER
        self.osrm_base_url = config["OSRM_BASE_URL"].rstrip("/")
        self.nominatim_base_url = config["NOMINATIM_BASE_URL"].rstrip("/")
        self.timeout = config["HTTP_TIMEOUT_SECONDS"]
        self.calls: list[str] = []

    def resolve_location(self, location: str | dict[str, float]) -> Point:
        if isinstance(location, dict):
            return Point(lat=float(location["lat"]), lon=float(location["lon"]))

        response = requests.get(
            f"{self.nominatim_base_url}/search",
            params={"q": location, "format": "jsonv2", "limit": 1, "countrycodes": "us"},
            headers={"User-Agent": "fuel-route-assessment/1.0"},
            timeout=self.timeout,
        )
        self.calls.append("nominatim:search")
        response.raise_for_status()
        payload = response.json()
        if not payload:
            raise RouteOptimizationError(f"Could not geocode location: {location}")
        return Point(lat=float(payload[0]["lat"]), lon=float(payload[0]["lon"]))

    def route(self, start: Point, finish: Point) -> dict[str, Any]:
        response = requests.get(
            f"{self.osrm_base_url}/route/v1/driving/{start.lon},{start.lat};{finish.lon},{finish.lat}",
            params={"overview": "full", "geometries": "geojson", "steps": "false"},
            timeout=self.timeout,
        )
        self.calls.append("osrm:route")
        response.raise_for_status()
        payload = response.json()
        if payload.get("code") != "Ok" or not payload.get("routes"):
            raise RouteOptimizationError("Routing API did not return a usable route.")
        return payload["routes"][0]


def optimize_route(start: str | dict[str, float], finish: str | dict[str, float]) -> dict[str, Any]:
    config = settings.ROUTE_OPTIMIZER
    client = MapClient()
    start_point = client.resolve_location(start)
    finish_point = client.resolve_location(finish)
    route_payload = client.route(start_point, finish_point)

    geometry = route_payload["geometry"]
    route_points = [Point(lat=lat, lon=lon) for lon, lat in geometry["coordinates"]]
    if len(route_points) < 2:
        raise RouteOptimizationError("Route geometry is too short.")

    api_distance_miles = route_payload["distance"] / 1609.344
    cumulative = cumulative_distances(route_points)
    candidates = _candidate_stations(route_points, cumulative, config["ROUTE_CORRIDOR_MILES"])
    candidates = candidates[: config["MAX_STATIONS_FOR_OPTIMIZER"]]

    plan = optimize_fuel_stops(
        candidates=candidates,
        total_route_miles=api_distance_miles,
        mpg=config["MPG"],
        max_range_miles=config["MAX_RANGE_MILES"],
    )
    if not plan.reachable:
        raise RouteOptimizationError(
            "No feasible fuel plan found. Import geocoded stations or widen ROUTE_CORRIDOR_MILES."
        )

    return {
        "route": {
            "distance_miles": round(api_distance_miles, 2),
            "duration_minutes": round(route_payload["duration"] / 60, 1),
            "geometry": geometry,
        },
        "fuel": {
            "mpg": config["MPG"],
            "max_range_miles": config["MAX_RANGE_MILES"],
            "estimated_gallons": plan.gallons,
            "estimated_total_cost_usd": plan.total_cost,
            "stops": [_serialize_station(station) for station in plan.stops],
        },
        "metadata": {
            "external_calls": client.calls,
            "candidate_station_count": len(candidates),
            "route_corridor_miles": config["ROUTE_CORRIDOR_MILES"],
        },
    }


def _candidate_stations(route_points: list[Point], cumulative: list[float], corridor_miles: float) -> list[CandidateStation]:
    stations = FuelStation.objects.exclude(latitude__isnull=True).exclude(longitude__isnull=True)
    candidates = []

    for station in stations.iterator(chunk_size=1000):
        point = Point(lat=station.latitude, lon=station.longitude)
        route_mile, offset = project_to_polyline(point, route_points, cumulative)
        if offset <= corridor_miles:
            candidates.append(
                CandidateStation(
                    id=station.id,
                    name=station.truckstop_name,
                    address=station.address,
                    city=station.city,
                    state=station.state,
                    retail_price=float(station.retail_price),
                    lat=station.latitude,
                    lon=station.longitude,
                    route_mile=route_mile,
                    route_offset_miles=offset,
                )
            )

    return sorted(candidates, key=lambda station: (station.route_mile, station.retail_price))


def _serialize_station(station: CandidateStation) -> dict[str, Any]:
    data = asdict(station)
    data["retail_price"] = round(data["retail_price"], 4)
    data["route_mile"] = round(data["route_mile"], 2)
    data["route_offset_miles"] = round(data["route_offset_miles"], 2)
    return data
