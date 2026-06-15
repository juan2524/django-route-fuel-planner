from dataclasses import dataclass
from math import asin, cos, radians, sin, sqrt

EARTH_RADIUS_MILES = 3958.7613


@dataclass(frozen=True)
class Point:
    lat: float
    lon: float


def haversine_miles(a: Point, b: Point) -> float:
    lat1, lon1, lat2, lon2 = map(radians, [a.lat, a.lon, b.lat, b.lon])
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    h = sin(dlat / 2) ** 2 + cos(lat1) * cos(lat2) * sin(dlon / 2) ** 2
    return 2 * EARTH_RADIUS_MILES * asin(sqrt(h))


def cumulative_distances(points: list[Point]) -> list[float]:
    distances = [0.0]
    for previous, current in zip(points, points[1:]):
        distances.append(distances[-1] + haversine_miles(previous, current))
    return distances


def project_to_polyline(point: Point, route: list[Point], cumulative: list[float]) -> tuple[float, float]:
    best_distance = float("inf")
    best_mile = 0.0

    for index, (a, b) in enumerate(zip(route, route[1:])):
        projected, fraction = _project_to_segment(point, a, b)
        distance = haversine_miles(point, projected)
        if distance < best_distance:
            segment_miles = haversine_miles(a, b)
            best_distance = distance
            best_mile = cumulative[index] + segment_miles * fraction

    return best_mile, best_distance


def _project_to_segment(point: Point, a: Point, b: Point) -> tuple[Point, float]:
    lat_scale = 69.0
    lon_scale = 69.0 * cos(radians((a.lat + b.lat) / 2))

    px = point.lon * lon_scale
    py = point.lat * lat_scale
    ax = a.lon * lon_scale
    ay = a.lat * lat_scale
    bx = b.lon * lon_scale
    by = b.lat * lat_scale

    dx = bx - ax
    dy = by - ay
    if dx == 0 and dy == 0:
        return a, 0.0

    fraction = ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)
    fraction = max(0.0, min(1.0, fraction))

    return Point(lat=a.lat + (b.lat - a.lat) * fraction, lon=a.lon + (b.lon - a.lon) * fraction), fraction
