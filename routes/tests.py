from django.test import SimpleTestCase

from .optimizer import CandidateStation, optimize_fuel_stops


class FuelOptimizerTests(SimpleTestCase):
    def test_chooses_cheaper_reachable_station(self):
        stations = [
            self.station(1, 100, 4.00),
            self.station(2, 300, 3.00),
            self.station(3, 620, 4.50),
            self.station(4, 760, 3.50),
        ]

        plan = optimize_fuel_stops(stations, total_route_miles=900, mpg=10, max_range_miles=500)

        self.assertTrue(plan.reachable)
        self.assertEqual([stop.id for stop in plan.stops], [2, 4])
        self.assertEqual(plan.gallons, 90)
        self.assertGreater(plan.total_cost, 0)

    def test_reports_unreachable_when_gap_exceeds_range(self):
        stations = [self.station(1, 100, 3.00)]

        plan = optimize_fuel_stops(stations, total_route_miles=900, mpg=10, max_range_miles=500)

        self.assertFalse(plan.reachable)
        self.assertEqual(plan.stops, [])

    def station(self, id, route_mile, price):
        return CandidateStation(
            id=id,
            name=f"Station {id}",
            address="I-80",
            city="Test",
            state="CO",
            retail_price=price,
            lat=40.0,
            lon=-100.0,
            route_mile=route_mile,
            route_offset_miles=1.0,
        )
