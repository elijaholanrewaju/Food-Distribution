"""SQLite-backed local prototype for surplus food recovery."""

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sqlite3
from typing import Iterator
from uuid import uuid4

from algorithm import Pantry, Supplier, redistribute_surplus


STORAGE_TYPES = {"ambient", "refrigerated", "frozen"}
ALLOCATION_STATUSES = {"assigned", "picked_up", "delivered"}
STATUS_TRANSITIONS = {
    "assigned": "picked_up",
    "picked_up": "delivered",
}


class FoodRecoverySystem:
    """Persist sources, pantry needs, food storage, and redirection records."""

    def __init__(self, database_path: str | Path = "food_distribution.sqlite3"):
        self.database_path = str(database_path)
        with self._connection() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS sources (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    latitude REAL NOT NULL,
                    longitude REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS pantries (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    latitude REAL NOT NULL,
                    longitude REAL NOT NULL,
                    priority INTEGER NOT NULL CHECK (priority >= 1)
                );
                CREATE TABLE IF NOT EXISTS surplus (
                    id TEXT PRIMARY KEY,
                    source_id TEXT NOT NULL REFERENCES sources(id),
                    quantity REAL NOT NULL CHECK (quantity > 0),
                    category TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    storage_type TEXT NOT NULL,
                    storage_location TEXT NOT NULL,
                    storage_notes TEXT NOT NULL DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS needs (
                    id TEXT PRIMARY KEY,
                    pantry_id TEXT NOT NULL REFERENCES pantries(id),
                    quantity REAL NOT NULL CHECK (quantity > 0),
                    category TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS allocations (
                    id TEXT PRIMARY KEY,
                    surplus_id TEXT NOT NULL REFERENCES surplus(id),
                    need_id TEXT NOT NULL REFERENCES needs(id),
                    quantity REAL NOT NULL CHECK (quantity > 0),
                    distance_km REAL NOT NULL,
                    status TEXT NOT NULL CHECK (
                        status IN ('assigned', 'picked_up', 'delivered')
                    ),
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                """
            )

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    @staticmethod
    def _validate_location(latitude: float, longitude: float) -> None:
        if not -90 <= latitude <= 90:
            raise ValueError("latitude must be between -90 and 90")
        if not -180 <= longitude <= 180:
            raise ValueError("longitude must be between -180 and 180")

    @staticmethod
    def _required_text(value: str, field: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError(f"{field} cannot be empty")
        return cleaned

    def add_source(
        self, name: str, kind: str, latitude: float, longitude: float
    ) -> str:
        self._validate_location(latitude, longitude)
        source_id = str(uuid4())
        with self._connection() as connection:
            connection.execute(
                "INSERT INTO sources (id, name, kind, latitude, longitude) "
                "VALUES (?, ?, ?, ?, ?)",
                (
                    source_id,
                    self._required_text(name, "source name"),
                    self._required_text(kind, "source type"),
                    latitude,
                    longitude,
                ),
            )
        return source_id

    def add_pantry(
        self,
        name: str,
        latitude: float,
        longitude: float,
        priority: int = 1,
    ) -> str:
        self._validate_location(latitude, longitude)
        if priority < 1:
            raise ValueError("priority must be at least 1")
        pantry_id = str(uuid4())
        with self._connection() as connection:
            connection.execute(
                "INSERT INTO pantries (id, name, latitude, longitude, priority) "
                "VALUES (?, ?, ?, ?, ?)",
                (pantry_id, self._required_text(name, "pantry name"),
                 latitude, longitude, priority),
            )
        return pantry_id

    def post_surplus(
        self,
        source_id: str,
        quantity: float,
        category: str,
        expires_in_hours: float,
        storage_type: str,
        storage_location: str,
        storage_notes: str = "",
    ) -> str:
        if quantity <= 0:
            raise ValueError("quantity must be greater than zero")
        if expires_in_hours <= 0:
            raise ValueError("expires-in-hours must be greater than zero")
        storage_type = storage_type.strip().lower()
        if storage_type not in STORAGE_TYPES:
            raise ValueError(
                "storage type must be ambient, refrigerated, or frozen"
            )

        surplus_id = str(uuid4())
        expires_at = (
            datetime.now(timezone.utc) + timedelta(hours=expires_in_hours)
        ).isoformat()
        with self._connection() as connection:
            connection.execute(
                """
                INSERT INTO surplus (
                    id, source_id, quantity, category, expires_at,
                    storage_type, storage_location, storage_notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    surplus_id,
                    source_id,
                    quantity,
                    self._required_text(category, "food category").casefold(),
                    expires_at,
                    storage_type,
                    self._required_text(storage_location, "storage location"),
                    storage_notes.strip(),
                ),
            )
        return surplus_id

    def add_need(self, pantry_id: str, quantity: float, category: str) -> str:
        if quantity <= 0:
            raise ValueError("quantity must be greater than zero")
        need_id = str(uuid4())
        with self._connection() as connection:
            connection.execute(
                "INSERT INTO needs (id, pantry_id, quantity, category) "
                "VALUES (?, ?, ?, ?)",
                (
                    need_id,
                    pantry_id,
                    quantity,
                    self._required_text(category, "food category").casefold(),
                ),
            )
        return need_id

    def match(self, max_distance_km: float | None = None) -> list[dict[str, object]]:
        if max_distance_km is not None and max_distance_km < 0:
            raise ValueError("maximum distance cannot be negative")

        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            suppliers = [
                Supplier(
                    id=row["id"],
                    quantity=row["remaining"],
                    latitude=row["latitude"],
                    longitude=row["longitude"],
                    expires_in_hours=row["expires_in_hours"],
                    categories=frozenset({row["category"]}),
                )
                for row in connection.execute(
                    """
                    SELECT s.id, s.quantity - COALESCE(SUM(a.quantity), 0) AS remaining,
                           (julianday(s.expires_at) - julianday('now')) * 24
                               AS expires_in_hours,
                           s.category, src.latitude, src.longitude
                    FROM surplus AS s
                    JOIN sources AS src ON src.id = s.source_id
                    LEFT JOIN allocations AS a ON a.surplus_id = s.id
                    WHERE julianday(s.expires_at) > julianday('now')
                    GROUP BY s.id
                    HAVING remaining > 0
                    """
                )
            ]
            pantries = [
                Pantry(
                    id=row["id"],
                    demand=row["remaining"],
                    latitude=row["latitude"],
                    longitude=row["longitude"],
                    priority=row["priority"],
                    requested_categories=frozenset({row["category"]}),
                )
                for row in connection.execute(
                    """
                    SELECT n.id, n.quantity - COALESCE(SUM(a.quantity), 0) AS remaining,
                           n.category, p.latitude, p.longitude, p.priority
                    FROM needs AS n
                    JOIN pantries AS p ON p.id = n.pantry_id
                    LEFT JOIN allocations AS a ON a.need_id = n.id
                    GROUP BY n.id
                    HAVING remaining > 0
                    """
                )
            ]
            planned = redistribute_surplus(
                suppliers, pantries, max_distance_km=max_distance_km
            )
            saved = []
            for allocation in planned:
                allocation_id = str(uuid4())
                connection.execute(
                    """
                    INSERT INTO allocations (
                        id, surplus_id, need_id, quantity, distance_km, status
                    ) VALUES (?, ?, ?, ?, ?, 'assigned')
                    """,
                    (
                        allocation_id,
                        allocation.supplier_id,
                        allocation.pantry_id,
                        allocation.quantity,
                        allocation.distance_km,
                    ),
                )
                saved.append(
                    {
                        "id": allocation_id,
                        "surplus_id": allocation.supplier_id,
                        "need_id": allocation.pantry_id,
                        "quantity": allocation.quantity,
                        "distance_km": allocation.distance_km,
                        "status": "assigned",
                    }
                )
            return saved

    def update_allocation_status(self, allocation_id: str, status: str) -> None:
        if status not in ALLOCATION_STATUSES:
            raise ValueError("status must be assigned, picked_up, or delivered")
        with self._connection() as connection:
            row = connection.execute(
                "SELECT status FROM allocations WHERE id = ?", (allocation_id,)
            ).fetchone()
            if row is None:
                raise ValueError(f"allocation not found: {allocation_id}")
            expected = STATUS_TRANSITIONS.get(row["status"])
            if status != expected:
                raise ValueError(
                    f"cannot change allocation from {row['status']} to {status}"
                )
            connection.execute(
                """
                UPDATE allocations
                SET status = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (status, allocation_id),
            )

    def list_surplus(self) -> list[dict[str, object]]:
        with self._connection() as connection:
            return [
                dict(row)
                for row in connection.execute(
                    """
                    SELECT s.id, src.name AS source, s.category, s.quantity,
                           s.quantity - COALESCE(SUM(a.quantity), 0) AS available,
                           s.expires_at, s.storage_type, s.storage_location,
                           s.storage_notes,
                           CASE
                               WHEN julianday(s.expires_at) <= julianday('now')
                                   THEN 'expired'
                               WHEN COALESCE(SUM(a.quantity), 0) = 0
                                   THEN 'available'
                               WHEN s.quantity - COALESCE(SUM(a.quantity), 0) <= 0
                                   THEN 'allocated'
                               ELSE 'partially_allocated'
                           END AS status
                    FROM surplus AS s
                    JOIN sources AS src ON src.id = s.source_id
                    LEFT JOIN allocations AS a ON a.surplus_id = s.id
                    GROUP BY s.id
                    ORDER BY src.name, s.category
                    """
                )
            ]

    def list_allocations(self) -> list[dict[str, object]]:
        with self._connection() as connection:
            return [
                dict(row)
                for row in connection.execute(
                    """
                    SELECT a.id, src.name AS source, p.name AS pantry,
                           s.category, a.quantity, a.distance_km, a.status,
                           a.created_at, a.updated_at
                    FROM allocations AS a
                    JOIN surplus AS s ON s.id = a.surplus_id
                    JOIN sources AS src ON src.id = s.source_id
                    JOIN needs AS n ON n.id = a.need_id
                    JOIN pantries AS p ON p.id = n.pantry_id
                    ORDER BY a.created_at, a.id
                    """
                )
            ]

    def dashboard_data(self) -> dict[str, list[dict[str, object]]]:
        with self._connection() as connection:
            sources = [
                dict(row)
                for row in connection.execute(
                    "SELECT id, name, kind, latitude, longitude "
                    "FROM sources ORDER BY name"
                )
            ]
            pantries = [
                dict(row)
                for row in connection.execute(
                    "SELECT id, name, latitude, longitude, priority "
                    "FROM pantries ORDER BY name"
                )
            ]
            needs = [
                dict(row)
                for row in connection.execute(
                    """
                    SELECT n.id, p.name AS pantry, n.category, n.quantity,
                           n.quantity - COALESCE(SUM(a.quantity), 0) AS remaining
                    FROM needs AS n
                    JOIN pantries AS p ON p.id = n.pantry_id
                    LEFT JOIN allocations AS a ON a.need_id = n.id
                    GROUP BY n.id
                    ORDER BY p.name, n.category
                    """
                )
            ]
        return {
            "sources": sources,
            "pantries": pantries,
            "needs": needs,
            "surplus": self.list_surplus(),
            "allocations": self.list_allocations(),
        }
