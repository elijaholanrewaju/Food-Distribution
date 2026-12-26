"""Local browser dashboard for the food recovery prototype."""

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sqlite3
from urllib.parse import urlparse

from workflow import FoodRecoverySystem


MAX_REQUEST_BYTES = 1_000_000


def _text(payload: dict[str, object], key: str) -> str:
    value = payload.get(key)
    if not isinstance(value, str):
        raise ValueError(f"{key} is required")
    return value


def _number(payload: dict[str, object], key: str) -> float:
    value = payload.get(key)
    if isinstance(value, bool):
        raise ValueError(f"{key} must be a number")
    try:
        return float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{key} must be a number") from None


def _integer(payload: dict[str, object], key: str) -> int:
    value = payload.get(key)
    if isinstance(value, bool):
        raise ValueError(f"{key} must be a whole number")
    try:
        return int(value)
    except (TypeError, ValueError):
        raise ValueError(f"{key} must be a whole number") from None


def create_server(
    database_path: str | Path = "food_distribution.sqlite3",
    host: str = "127.0.0.1",
    port: int = 8000,
) -> ThreadingHTTPServer:
    system = FoodRecoverySystem(database_path)
    dashboard_path = Path(__file__).with_name("dashboard.html")

    class DashboardHandler(BaseHTTPRequestHandler):
        def _send(self, status: int, body: bytes, content_type: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _send_json(self, status: int, payload: object) -> None:
            body = json.dumps(payload).encode("utf-8")
            self._send(status, body, "application/json; charset=utf-8")

        def _read_json(self) -> dict[str, object]:
            content_length = int(self.headers.get("Content-Length", "0"))
            if content_length <= 0 or content_length > MAX_REQUEST_BYTES:
                raise ValueError("request body is empty or too large")
            payload = json.loads(self.rfile.read(content_length))
            if not isinstance(payload, dict):
                raise ValueError("request body must be a JSON object")
            return payload

        def do_GET(self) -> None:
            route = urlparse(self.path).path
            if route == "/":
                self._send(
                    200,
                    dashboard_path.read_bytes(),
                    "text/html; charset=utf-8",
                )
            elif route == "/api/dashboard":
                self._send_json(200, system.dashboard_data())
            else:
                self._send_json(404, {"error": "not found"})

        def do_POST(self) -> None:
            route = urlparse(self.path).path
            try:
                payload = self._read_json()
                if route == "/api/sources":
                    record_id = system.add_source(
                        _text(payload, "name"),
                        _text(payload, "kind"),
                        _number(payload, "latitude"),
                        _number(payload, "longitude"),
                    )
                    self._send_json(201, {"id": record_id})
                elif route == "/api/pantries":
                    record_id = system.add_pantry(
                        _text(payload, "name"),
                        _number(payload, "latitude"),
                        _number(payload, "longitude"),
                        _integer(payload, "priority"),
                    )
                    self._send_json(201, {"id": record_id})
                elif route == "/api/surplus":
                    record_id = system.post_surplus(
                        _text(payload, "source_id"),
                        _number(payload, "quantity"),
                        _text(payload, "category"),
                        _number(payload, "expires_in_hours"),
                        _text(payload, "storage_type"),
                        _text(payload, "storage_location"),
                        _text(payload, "storage_notes"),
                    )
                    self._send_json(201, {"id": record_id})
                elif route == "/api/needs":
                    record_id = system.add_need(
                        _text(payload, "pantry_id"),
                        _number(payload, "quantity"),
                        _text(payload, "category"),
                    )
                    self._send_json(201, {"id": record_id})
                elif route == "/api/match":
                    distance = payload.get("max_distance_km")
                    if distance is not None:
                        distance = _number(payload, "max_distance_km")
                    self._send_json(
                        200,
                        {"allocations": system.match(distance)},
                    )
                elif route.startswith("/api/allocations/") and route.endswith(
                    "/status"
                ):
                    allocation_id = route.removeprefix("/api/allocations/").removesuffix(
                        "/status"
                    )
                    if not allocation_id or "/" in allocation_id:
                        self._send_json(404, {"error": "not found"})
                        return
                    system.update_allocation_status(
                        allocation_id, _text(payload, "status")
                    )
                    self._send_json(200, {"ok": True})
                else:
                    self._send_json(404, {"error": "not found"})
            except ValueError as error:
                self._send_json(400, {"error": str(error)})
            except sqlite3.IntegrityError as error:
                self._send_json(400, {"error": str(error)})
            except sqlite3.Error as error:
                self._send_json(500, {"error": str(error)})

    return ThreadingHTTPServer((host, port), DashboardHandler)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the local food recovery dashboard.")
    parser.add_argument("--db", default="food_distribution.sqlite3")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    server = create_server(args.db, args.host, args.port)
    display_host = "127.0.0.1" if args.host == "0.0.0.0" else args.host
    print(f"Dashboard running at http://{display_host}:{args.port} (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nDashboard stopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
