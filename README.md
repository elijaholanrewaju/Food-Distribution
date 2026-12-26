# Food Distribution

A local prototype for the food recovery workflow:

1. Register restaurants, cafes, and other food-service sources.
2. Record surplus quantity, food category, expiry window, and storage details.
3. Register pantry needs.
4. Match surplus to needs by priority, category, distance, and expiry.
5. Track each redirection from assignment to pickup and delivery.

The prototype uses only Python's standard library and stores its records in a
local SQLite database (`food_distribution.sqlite3` by default). It does not yet
discover businesses automatically, contact partners, arrange transportation, or
verify food safety; storage fields are operational recordkeeping only.

## See it in a browser

Start the local dashboard from this directory:

```bash
python3 web.py
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). If using a remote
development container, start it with `python3 web.py --host 0.0.0.0`, forward
port `8000` in VS Code, and open the forwarded port. Keep that port private:
the prototype does not have user accounts or authentication. The page lets you
register sources and pantries, record surplus and storage, add needs, run
matching, and advance pickups/deliveries. It refreshes automatically every 15
seconds and after each change. Press `Ctrl+C` in the terminal to stop it.

To keep the dashboard database separate from the CLI's default database, start
it with `python3 web.py --db /tmp/food-loop-demo.sqlite3`.

## Run the workflow

Run commands from this directory. The first command creates the local database:

```bash
python3 cli.py init
```

Register a source and pantry. Each command prints an ID; use those IDs in the
following commands:

```bash
python3 cli.py source add --name "Community Cafe" --kind cafe \
  --latitude 40.7128 --longitude -74.0060
python3 cli.py pantry add --name "Neighborhood Pantry" \
  --latitude 40.7282 --longitude -73.9942 --priority 3
```

Post stored surplus and a pantry need, replacing the example IDs with the IDs
printed above:

```bash
python3 cli.py surplus post --source-id SOURCE_ID --quantity 20 \
  --category produce --expires-in-hours 8 --storage-type refrigerated \
  --storage-location "Walk-in cooler" --storage-notes "Sealed containers"
python3 cli.py need add --pantry-id PANTRY_ID --quantity 15 --category produce
```

Run matching, inspect saved records, and advance an allocation through pickup
and delivery:

```bash
python3 cli.py match --max-distance-km 25
python3 cli.py list surplus
python3 cli.py list allocations
python3 cli.py allocation status --id ALLOCATION_ID --to picked_up
python3 cli.py allocation status --id ALLOCATION_ID --to delivered
```

Matching creates persistent allocations and will not assign the same food or
pantry demand twice. Allocation status must progress from `assigned` to
`picked_up` to `delivered`.

Use `python3 cli.py --help` or `python3 cli.py <command> --help` for command
options. To use a different local database, put `--db PATH` before the command.

## Run tests

```bash
python3 -m unittest -v
```
