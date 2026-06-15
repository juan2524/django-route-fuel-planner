from dataclasses import dataclass


@dataclass(frozen=True)
class CandidateStation:
    id: int
    name: str
    address: str
    city: str
    state: str
    retail_price: float
    lat: float
    lon: float
    route_mile: float
    route_offset_miles: float


@dataclass(frozen=True)
class FuelPlan:
    stops: list[CandidateStation]
    total_cost: float
    gallons: float
    reachable: bool


def optimize_fuel_stops(
    candidates: list[CandidateStation],
    total_route_miles: float,
    mpg: float,
    max_range_miles: float,
) -> FuelPlan:
    ordered = _dedupe_by_station_and_mile(candidates)
    nodes = [None, *ordered, None]
    miles = [0.0, *[station.route_mile for station in ordered], total_route_miles]
    count = len(nodes)

    costs = [float("inf")] * count
    previous = [-1] * count
    costs[0] = 0.0

    for i in range(count):
        if costs[i] == float("inf"):
            continue
        for j in range(i + 1, count):
            segment_miles = miles[j] - miles[i]
            if segment_miles > max_range_miles:
                break
            if segment_miles < 0:
                continue
            source_price = _source_price(nodes, i, j, ordered)
            segment_cost = (segment_miles / mpg) * source_price
            if costs[i] + segment_cost < costs[j]:
                costs[j] = costs[i] + segment_cost
                previous[j] = i

    if costs[-1] == float("inf"):
        return FuelPlan(stops=[], total_cost=0.0, gallons=round(total_route_miles / mpg, 2), reachable=False)

    path_indexes = []
    cursor = count - 1
    while cursor > 0:
        path_indexes.append(cursor)
        cursor = previous[cursor]
    path_indexes.reverse()

    stops = [nodes[index] for index in path_indexes if nodes[index] is not None]
    return FuelPlan(
        stops=stops,
        total_cost=round(costs[-1], 2),
        gallons=round(total_route_miles / mpg, 2),
        reachable=True,
    )


def _source_price(
    nodes: list[CandidateStation | None],
    index: int,
    destination_index: int,
    stations: list[CandidateStation],
) -> float:
    if nodes[index] is not None:
        return nodes[index].retail_price
    destination = nodes[destination_index]
    if destination is not None:
        return destination.retail_price
    return min((station.retail_price for station in stations), default=0.0)


def _dedupe_by_station_and_mile(candidates: list[CandidateStation]) -> list[CandidateStation]:
    best_by_key: dict[tuple[int, int], CandidateStation] = {}
    for station in candidates:
        key = (station.id, round(station.route_mile))
        current = best_by_key.get(key)
        if current is None or station.retail_price < current.retail_price:
            best_by_key[key] = station
    return sorted(best_by_key.values(), key=lambda station: (station.route_mile, station.retail_price))
