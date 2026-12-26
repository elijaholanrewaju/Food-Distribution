import tempfile
import sqlite3
import unittest
from pathlib import Path

from workflow import FoodRecoverySystem


class FoodRecoveryWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.system = FoodRecoverySystem(Path(self.temp_dir.name) / "test.sqlite3")

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_posts_stored_surplus_matches_need_and_tracks_redirection(self):
        source_id = self.system.add_source("Community Cafe", "cafe", 40.7, -74.0)
        pantry_id = self.system.add_pantry("Neighborhood Pantry", 40.71, -74.0, 3)
        surplus_id = self.system.post_surplus(
            source_id, 12, "produce", 8, "refrigerated", "Walk-in cooler", "sealed bins"
        )
        self.system.add_need(pantry_id, 10, "produce")

        allocations = self.system.match(max_distance_km=5)

        self.assertEqual(len(allocations), 1)
        allocation_id = allocations[0]["id"]
        self.assertEqual(allocations[0]["quantity"], 10)
        self.assertEqual(allocations[0]["status"], "assigned")
        surplus = self.system.list_surplus()[0]
        self.assertEqual(surplus["id"], surplus_id)
        self.assertEqual(surplus["available"], 2)
        self.assertEqual(surplus["storage_type"], "refrigerated")
        self.assertEqual(surplus["storage_location"], "Walk-in cooler")

        self.system.update_allocation_status(allocation_id, "picked_up")
        self.system.update_allocation_status(allocation_id, "delivered")

        self.assertEqual(self.system.list_allocations()[0]["status"], "delivered")

    def test_match_does_not_duplicate_food_or_need_on_repeated_runs(self):
        source_id = self.system.add_source("Restaurant", "restaurant", 0, 0)
        pantry_id = self.system.add_pantry("Pantry", 0, 0)
        self.system.post_surplus(source_id, 5, "bread", 12, "ambient", "Shelf")
        self.system.add_need(pantry_id, 5, "bread")

        first = self.system.match()
        second = self.system.match()

        self.assertEqual(len(first), 1)
        self.assertEqual(second, [])
        self.assertEqual(len(self.system.list_allocations()), 1)

    def test_rejects_skipping_pickup_status(self):
        source_id = self.system.add_source("Restaurant", "restaurant", 0, 0)
        pantry_id = self.system.add_pantry("Pantry", 0, 0)
        self.system.post_surplus(source_id, 5, "bread", 12, "ambient", "Shelf")
        self.system.add_need(pantry_id, 5, "bread")
        allocation = self.system.match()[0]

        with self.assertRaisesRegex(ValueError, "cannot change allocation"):
            self.system.update_allocation_status(allocation["id"], "delivered")

    def test_records_category_and_distance_as_matching_constraints(self):
        source_id = self.system.add_source("Restaurant", "restaurant", 51.5, -0.12)
        pantry_id = self.system.add_pantry("Pantry", 40.7, -74.0)
        self.system.post_surplus(source_id, 5, "bread", 12, "ambient", "Shelf")
        self.system.add_need(pantry_id, 5, "produce")

        self.assertEqual(self.system.match(max_distance_km=10), [])

    def test_expired_surplus_is_listed_but_not_matched(self):
        source_id = self.system.add_source("Restaurant", "restaurant", 0, 0)
        pantry_id = self.system.add_pantry("Pantry", 0, 0)
        surplus_id = self.system.post_surplus(source_id, 5, "bread", 12, "ambient", "Shelf")
        self.system.add_need(pantry_id, 5, "bread")
        with sqlite3.connect(self.system.database_path) as connection:
            connection.execute(
                "UPDATE surplus SET expires_at = ? WHERE id = ?",
                ("2000-01-01T00:00:00+00:00", surplus_id),
            )

        self.assertEqual(self.system.match(), [])
        self.assertEqual(self.system.list_surplus()[0]["status"], "expired")


if __name__ == "__main__":
    unittest.main()
