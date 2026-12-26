"""Greedy surplus-food redistribution algorithm.

The implementation has no external dependencies.  It accepts the dataclasses
below or equivalent dictionaries, making it straightforward to use with an API,
database, or command-line application.
"""

from dataclasses import dataclass
from math import asin, cos, radians, sin, sqrt
from typing import Iterable, Mapping, Sequence


@dataclass(frozen=True)
class Supplier:
    id: str
    quantity: float
    latitude: float
    longitude: float
    expires_in_hours: float = 24.0
    categories: frozenset[str] = frozenset()


@dataclass(frozen=True)
class Pantry:
    id: str
    demand: float
    latitude: float
    longitude: float
    priority: int = 1
    requested_categories: frozenset[str] = frozenset()


@dataclass(frozen=True)
class Allocation:
    supplier_id: str
    pantry_id: str
    quantity: float
    distance_km: float


def _location(item: Mapping[str, object]) -> tuple[float, float]:
    location = item.get("location")
    if isinstance(location, Sequence) and not isinstance(location, (str, bytes)):
        if len(location) >= 2:
            return float(location[0]), float(location[1])

    return float(item["latitude"]), float(item["longitude"])


def _as_suppliers(
    suppliers: Iterable[Supplier | Mapping[str, object]],
) -> list[Supplier]:
    result = []
    for supplier in suppliers:
        if isinstance(supplier, Supplier):
            result.append(supplier)
            continue

        latitude, longitude = _location(supplier)
        categories = frozenset(str(value) for value in supplier.get("categories", ()) or ())
        result.append(
            Supplier(
                id=str(supplier["id"]),
                quantity=float(supplier.get("quantity", 0)),
                latitude=latitude,
                longitude=longitude,
                expires_in_hours=float(supplier.get("expires_in_hours", 24)),
                categories=categories,
            )
        )
    return result


def _as_pantries(
    pantries: Iterable[Pantry | Mapping[str, object]],
) -> list[Pantry]:
    result = []
    for pantry in pantries:
        if isinstance(pantry, Pantry):
            result.append(pantry)
            continue

        latitude, longitude = _location(pantry)
        categories = frozenset(
            str(value) for value in pantry.get("requested_categories", ()) or ()
        )
        result.append(
            Pantry(
                id=str(pantry["id"]),
                demand=float(pantry.get("demand", 0)),
                latitude=latitude,
                longitude=longitude,
                priority=int(pantry.get("priority", 1)),
                requested_categories=categories,
            )
        )
    return result


def haversine_km(latitude_a: float, longitude_a: float,
                 latitude_b: float, longitude_b: float) -> float:
    """Return the great-circle distance between two coordinates in kilometers."""
    latitude_a, longitude_a, latitude_b, longitude_b = map(
        radians, (latitude_a, longitude_a, latitude_b, longitude_b)
    )
    latitude_delta = latitude_b - latitude_a
    longitude_delta = longitude_b - longitude_a
    a = (
        sin(latitude_delta / 2) ** 2
        + cos(latitude_a) * cos(latitude_b) * sin(longitude_delta / 2) ** 2
    )
    return 6371.0 * 2 * asin(sqrt(min(1.0, a)))


def redistribute_surplus(
    suppliers: Iterable[Supplier | Mapping[str, object]],
    pantries: Iterable[Pantry | Mapping[str, object]],
    *,
    max_distance_km: float | None = None,
) -> list[Allocation]:
    """Match available surplus to pantry demand.

    Pantries are served in descending priority order.  Each pantry is matched
    first to suppliers with compatible categories and the shortest distance,
    while earlier-expiring supplies are preferred when distance is equal.
    Partial deliveries are supported.
    """
    available = [
        supplier
        for supplier in _as_suppliers(suppliers)
        if supplier.quantity > 0
    ]
    pantry_records = _as_pantries(pantries)
    remaining_demands = {
        pantry.id: max(0.0, pantry.demand)
        for pantry in pantry_records
    }
    pantry_order = sorted(
        pantry_records,
        key=lambda pantry: (-pantry.priority, pantry.id),
    )

    allocations: list[Allocation] = []
    remaining_supplier: dict[str, float] = {
        supplier.id: supplier.quantity for supplier in available
    }

    for pantry in pantry_order:
        demand = remaining_demands[pantry.id]
        if demand <= 0:
            continue

        candidates = []
        for supplier in available:
            quantity = remaining_supplier[supplier.id]
            if quantity <= 0:
                continue

            categories_match = (
                not pantry.requested_categories
                or not supplier.categories
                or bool(pantry.requested_categories & supplier.categories)
            )
            if not categories_match:
                continue

            distance = haversine_km(
                supplier.latitude,
                supplier.longitude,
                pantry.latitude,
                pantry.longitude,
            )
            if max_distance_km is not None and distance > max_distance_km:
                continue
            candidates.append((distance, supplier.expires_in_hours, supplier.id, supplier))

        for distance, _, _, supplier in sorted(candidates, key=lambda candidate: candidate[:3]):
            quantity = remaining_supplier[supplier.id]
            demand = remaining_demands[pantry.id]
            if demand <= 0 or quantity <= 0:
                break

            delivered = min(quantity, demand)
            remaining_supplier[supplier.id] -= delivered
            remaining_demands[pantry.id] -= delivered
            allocations.append(
                Allocation(
                    supplier_id=supplier.id,
                    pantry_id=pantry.id,
                    quantity=delivered,
                    distance_km=distance,
                )
            )

    return allocations


def assign_surplus(
    suppliers: Iterable[Supplier | Mapping[str, object]],
    pantries: Iterable[Pantry | Mapping[str, object]],
    *,
    max_distance_km: float | None = None,
) -> list[Allocation]:
    """Backward-friendly descriptive alias for redistribute_surplus."""
    return redistribute_surplus(
        suppliers,
        pantries,
        max_distance_km=max_distance_km,
    )
