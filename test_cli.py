import json
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import cli


class CommandLineWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temp_dir.name) / "cli.sqlite3"

    def tearDown(self):
        self.temp_dir.cleanup()

    def run_cli(self, *args):
        output = StringIO()
        with patch("sys.argv", ["cli.py", "--db", str(self.database_path), *args]):
            with redirect_stdout(output):
                cli.main()
        return output.getvalue().strip()

    def test_cli_runs_source_to_delivery_workflow(self):
        self.run_cli("init")
        source_id = self.run_cli(
            "source", "add", "--name", "Community Cafe", "--kind", "cafe",
            "--latitude", "40.7", "--longitude", "-74",
        ).split(": ", 1)[1]
        pantry_id = self.run_cli(
            "pantry", "add", "--name", "Neighborhood Pantry",
            "--latitude", "40.71", "--longitude", "-74", "--priority", "3",
        ).split(": ", 1)[1]
        self.run_cli(
            "surplus", "post", "--source-id", source_id, "--quantity", "12",
            "--category", "produce", "--expires-in-hours", "8",
            "--storage-type", "refrigerated", "--storage-location", "Cooler",
        )
        self.run_cli(
            "need", "add", "--pantry-id", pantry_id, "--quantity", "10",
            "--category", "produce",
        )

        allocations = json.loads(self.run_cli("match"))
        self.assertEqual(len(allocations), 1)
        self.assertEqual(allocations[0]["quantity"], 10)
        allocation_id = allocations[0]["id"]
        self.run_cli("allocation", "status", "--id", allocation_id, "--to", "picked_up")
        self.run_cli("allocation", "status", "--id", allocation_id, "--to", "delivered")

        records = json.loads(self.run_cli("list", "allocations"))
        self.assertEqual(records[0]["status"], "delivered")


if __name__ == "__main__":
    unittest.main()
