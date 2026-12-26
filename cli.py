"""Command-line interface for the local food recovery prototype."""

import argparse
import json
import sqlite3

from workflow import FoodRecoverySystem, STORAGE_TYPES


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Manage local surplus food recovery.")
    parser.add_argument(
        "--db",
        default="food_distribution.sqlite3",
        help="SQLite database path (default: food_distribution.sqlite3)",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    commands.add_parser("init", help="create the local database")

    source = commands.add_parser("source", help="manage registered food sources")
    source_commands = source.add_subparsers(dest="action", required=True)
    source_add = source_commands.add_parser("add", help="register a restaurant or food spot")
    source_add.add_argument("--name", required=True)
    source_add.add_argument("--kind", required=True, help="e.g. restaurant or cafe")
    source_add.add_argument("--latitude", required=True, type=float)
    source_add.add_argument("--longitude", required=True, type=float)

    pantry = commands.add_parser("pantry", help="manage recipient pantries")
    pantry_commands = pantry.add_subparsers(dest="action", required=True)
    pantry_add = pantry_commands.add_parser("add", help="register a pantry")
    pantry_add.add_argument("--name", required=True)
    pantry_add.add_argument("--latitude", required=True, type=float)
    pantry_add.add_argument("--longitude", required=True, type=float)
    pantry_add.add_argument("--priority", type=int, default=1)

    surplus = commands.add_parser("surplus", help="post food and its storage details")
    surplus_commands = surplus.add_subparsers(dest="action", required=True)
    surplus_post = surplus_commands.add_parser("post", help="record available surplus")
    surplus_post.add_argument("--source-id", required=True)
    surplus_post.add_argument("--quantity", required=True, type=float)
    surplus_post.add_argument("--category", required=True)
    surplus_post.add_argument("--expires-in-hours", required=True, type=float)
    surplus_post.add_argument("--storage-type", required=True, choices=sorted(STORAGE_TYPES))
    surplus_post.add_argument("--storage-location", required=True)
    surplus_post.add_argument("--storage-notes", default="")

    need = commands.add_parser("need", help="record a pantry's food requirement")
    need_commands = need.add_subparsers(dest="action", required=True)
    need_add = need_commands.add_parser("add", help="record a pantry need")
    need_add.add_argument("--pantry-id", required=True)
    need_add.add_argument("--quantity", required=True, type=float)
    need_add.add_argument("--category", required=True)

    match = commands.add_parser("match", help="assign surplus to pantry needs")
    match.add_argument("--max-distance-km", type=float)

    allocation = commands.add_parser("allocation", help="track a redirection")
    allocation_commands = allocation.add_subparsers(dest="action", required=True)
    status = allocation_commands.add_parser("status", help="advance pickup/delivery status")
    status.add_argument("--id", required=True)
    status.add_argument("--to", required=True, choices=("picked_up", "delivered"))

    listing = commands.add_parser("list", help="show current records")
    listing.add_argument("kind", choices=("surplus", "allocations"))
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    try:
        system = FoodRecoverySystem(args.db)
        if args.command == "init":
            print(f"Database ready: {args.db}")
        elif args.command == "source":
            record_id = system.add_source(
                args.name, args.kind, args.latitude, args.longitude
            )
            print(f"Source registered: {record_id}")
        elif args.command == "pantry":
            record_id = system.add_pantry(
                args.name, args.latitude, args.longitude, args.priority
            )
            print(f"Pantry registered: {record_id}")
        elif args.command == "surplus":
            record_id = system.post_surplus(
                args.source_id,
                args.quantity,
                args.category,
                args.expires_in_hours,
                args.storage_type,
                args.storage_location,
                args.storage_notes,
            )
            print(f"Surplus posted: {record_id}")
        elif args.command == "need":
            record_id = system.add_need(args.pantry_id, args.quantity, args.category)
            print(f"Pantry need recorded: {record_id}")
        elif args.command == "match":
            print(json.dumps(system.match(args.max_distance_km), indent=2))
        elif args.command == "allocation":
            system.update_allocation_status(args.id, args.to)
            print(f"Allocation updated: {args.id} -> {args.to}")
        elif args.command == "list":
            records = (
                system.list_surplus()
                if args.kind == "surplus"
                else system.list_allocations()
            )
            print(json.dumps(records, indent=2))
    except (ValueError, sqlite3.Error) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
