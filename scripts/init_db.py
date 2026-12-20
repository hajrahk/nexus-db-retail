"""Initialize the NEXUS DB PostgreSQL database.

Usage (from the project root, with the venv active):
    python -m scripts.init_db            # create database (if missing) + tables + indexes
    python -m scripts.init_db --reset    # DROP all tables first, then recreate (deletes data!)
    python -m scripts.init_db --check    # only test the connection and verify the schema
"""

from __future__ import annotations

import argparse
import sys

from nexus_db import config
from nexus_db.database import schema
from nexus_db.database.connection import check_connection, create_database_if_missing


def main() -> int:
    parser = argparse.ArgumentParser(description="Initialize the NEXUS DB schema.")
    parser.add_argument("--reset", action="store_true", help="drop all tables before creating them")
    parser.add_argument("--check", action="store_true", help="only check connectivity and schema")
    args = parser.parse_args()

    print(f"Target: {config.postgres.safe_summary()}")
    if not config.postgres.password:
        print("WARNING: POSTGRES_PASSWORD is empty. Did you create .env from .env.example?")

    if not args.check:
        try:
            if create_database_if_missing():
                print(f"Created database '{config.postgres.dbname}'.")
        except Exception as exc:  # noqa: BLE001
            print(f"ERROR: cannot reach PostgreSQL server: {type(exc).__name__}: {exc}")
            return 1

    ok, msg = check_connection()
    if not ok:
        print(f"ERROR: connection failed: {msg}")
        return 1
    print(f"Connected: {msg.split(',')[0]}")

    if not args.check:
        if args.reset:
            schema.drop_schema()
            print("Dropped existing tables.")
        schema.init_schema()
        print("Schema initialized.")

    result = schema.verify_schema()
    print(f"Tables:  {', '.join(schema.list_tables()) or '(none)'}")
    if result["missing_tables"] or result["missing_indexes"]:
        print(f"MISSING: {result}")
        return 1
    print(f"All {len(schema.EXPECTED_TABLES)} tables and {len(schema.EXPECTED_INDEXES)} custom indexes verified.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
