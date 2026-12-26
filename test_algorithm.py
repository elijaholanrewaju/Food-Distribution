import unittest

from algorithm import (
    Allocation,
    Pantry,
    Supplier,
    haversine_km,
    redistribute_surplus,
)


class RedistributionAlgorithmTests(unittest.TestCase):
    def test_allocates_priority_and_nearest_supplier(self):
        suppliers = [
            Supplier("depot", 30, 40.72, -74.01, categories=frozenset({"produce"})),
            Supplier("restaurant", 15, 40.71, -74.00, categories=frozenset({"produce"})),
        ]
        pantries = [
            Pantry("lower-demand", 5, 40.71, -74.00, priority=1),
            Pantry("urgent", 20, 40.72, -74.01, priority=5),
        ]

        allocations = redistribute_surplus(suppliers, pantries)

        self.assertGreater(allocations[0].quantity, 0)
        self.assertEqual(allocations[0].pantry_id, "urgent")
        self.assertLessEqual(
            sum(
                allocation.quantity
                for allocation in allocations
                if allocation.pantry_id == "urgent"
            ),
            20,
        )

    def test_respects_maximum_distance(self):
        suppliers = [Supplier("far", 10, 51.5, -0.12)]
        pantries = [Pantry("local", 10, 40.7, -74.0)]

        allocations = redistribute_surplus(
            suppliers,
            pantries,
            max_distance_km=100,
        )

        self.assertEqual(allocations, [])

    def test_supports_dictionary_inputs_and_partial_delivery(self):
        allocations = redistribute_surplus(
            [{"id": "source", "quantity": 7, "location": [0, 0]}],
            [{"id": "pantry", "demand": 10, "location": [0.1, 0.1]}],
        )

        self.assertEqual(len(allocations), 1)
        self.assertEqual(allocations[0].supplier_id, "source")
        self.assertEqual(allocations[0].pantry_id, "pantry")
        self.assertEqual(allocations[0].quantity, 7.0)

    def test_haversine_returns_zero_for_same_point(self):
        self.assertEqual(haversine_km(1, 1, 1, 1), 0)

    def test_accepts_generator_inputs(self):
        suppliers = (item for item in [Supplier("source", 5, 0, 0)])
        pantries = (item for item in [Pantry("pantry", 5, 0, 0)])

        allocations = redistribute_surplus(suppliers, pantries)

        self.assertEqual(len(allocations), 1)


if __name__ == "__main__":
    unittest.main()
