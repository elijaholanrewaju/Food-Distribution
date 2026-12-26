import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from web import create_server


class DashboardApiTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.server = create_server(
            Path(self.temp_dir.name) / "web.sqlite3",
            port=0,
        )
        self.thread = threading.Thread(target=self.server.serve_forever)
        self.thread.start()
        host, port = self.server.server_address
        self.base_url = f"http://{host}:{port}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.temp_dir.cleanup()

    def get_json(self, path):
        with urlopen(f"{self.base_url}{path}") as response:
            return json.loads(response.read())

    def post_json(self, path, payload):
        request = Request(
            f"{self.base_url}{path}",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(request) as response:
            return json.loads(response.read())

    def test_dashboard_and_api_show_a_completed_redirection(self):
        with urlopen(self.base_url) as response:
            self.assertIn(b"Recovery dashboard", response.read())
        self.assertEqual(self.get_json("/api/dashboard")["sources"], [])

        source_id = self.post_json(
            "/api/sources",
            {"name": "Cafe", "kind": "cafe", "latitude": 40.7, "longitude": -74},
        )["id"]
        pantry_id = self.post_json(
            "/api/pantries",
            {
                "name": "Pantry",
                "latitude": 40.71,
                "longitude": -74,
                "priority": 2,
            },
        )["id"]
        self.post_json(
            "/api/surplus",
            {
                "source_id": source_id,
                "quantity": 8,
                "category": "produce",
                "expires_in_hours": 6,
                "storage_type": "refrigerated",
                "storage_location": "Cooler",
                "storage_notes": "",
            },
        )
        self.post_json(
            "/api/needs",
            {"pantry_id": pantry_id, "quantity": 5, "category": "produce"},
        )
        allocation_id = self.post_json(
            "/api/match", {"max_distance_km": 10}
        )["allocations"][0]["id"]
        self.post_json(
            f"/api/allocations/{allocation_id}/status", {"status": "picked_up"}
        )
        self.post_json(
            f"/api/allocations/{allocation_id}/status", {"status": "delivered"}
        )

        dashboard = self.get_json("/api/dashboard")
        self.assertEqual(dashboard["allocations"][0]["status"], "delivered")
        self.assertEqual(dashboard["surplus"][0]["available"], 3)

    def test_invalid_api_input_returns_readable_error(self):
        request = Request(
            f"{self.base_url}/api/sources",
            data=b'{"name":"Cafe","kind":"cafe","latitude":200,"longitude":0}',
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with self.assertRaises(HTTPError) as raised:
            urlopen(request)

        with raised.exception as response:
            error = json.loads(response.read())
        self.assertEqual(raised.exception.code, 400)
        self.assertIn("latitude", error["error"])


if __name__ == "__main__":
    unittest.main()
