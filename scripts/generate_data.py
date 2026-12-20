"""Generate and load synthetic retail data into PostgreSQL.

Examples (from project root with .venv active):
    .venv\\Scripts\\python.exe -m scripts.generate_data --preset small --truncate
    .venv\\Scripts\\python.exe -m scripts.generate_data --preset full --truncate
    .venv\\Scripts\\python.exe -m scripts.generate_data --validate-only
"""

from __future__ import annotations

import argparse
import sys
import time
from dataclasses import replace

from nexus_db.data_generation import PRESETS, GenerationConfig, populate_database, validate_database
from nexus_db.database import check_connection


def _print_progress(stage: str, done: int, total: int) -> None:
    pct = (done / total * 100) if total else 100.0
    print(f"  [{stage:<10}] {done:>7,} / {total:<7,} ({pct:5.1f}%)")


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate NEXUS DB synthetic retail dataset.")
    parser.add_argument("--preset", choices=tuple(PRESETS.keys()), default="small", help="dataset scale preset")
    parser.add_argument("--branches", type=int, help="override number of branches")
    parser.add_argument("--products", type=int, help="override number of products")
    parser.add_argument("--orders", type=int, help="override number of orders")
    parser.add_argument("--seed", type=int, help="random seed for reproducibility")
    parser.add_argument("--batch-size", type=int, help="order batch size")
    parser.add_argument("--truncate", action="store_true", help="truncate existing tables before inserting")
    parser.add_argument("--validate-only", action="store_true", help="skip generation and only validate DB")
    args = parser.parse_args()

    ok, msg = check_connection()
    if not ok:
        print(f"ERROR: PostgreSQL connection failed: {msg}")
        return 1
    print(f"Connected: {msg.split(',')[0]}")

    if not args.validate_only:
        cfg: GenerationConfig = PRESETS[args.preset]
        overrides = {
            k: v
            for k, v in {
                "branches": args.branches,
                "products": args.products,
                "orders": args.orders,
                "seed": args.seed,
                "batch_size": args.batch_size,
            }.items()
            if v is not None
        }
        cfg = replace(cfg, truncate=args.truncate, **overrides)

        print(
            f"Generating dataset (preset={args.preset}, branches={cfg.branches}, "
            f"products={cfg.products}, orders={cfg.orders:,}, seed={cfg.seed})..."
        )
        t0 = time.perf_counter()
        try:
            counts = populate_database(cfg, progress_cb=_print_progress)
        except RuntimeError as exc:
            print(f"ABORTED: {exc}")
            return 1
        elapsed = time.perf_counter() - t0
        print(f"\nInserted in {elapsed:.2f}s:")
        for table, n in counts.items():
            print(f"  {table:<12}: {n:,}")

    print("\nValidating database integrity...")
    report = validate_database()
    for table, n in report["counts"].items():  # type: ignore[union-attr]
        print(f"  {table:<12}: {n:,}")
    print(f"  expected_inventory     : {report['expected_inventory']:,}")
    print(f"  orphan_order_items     : {report['orphan_order_items']}")
    print(f"  mismatched_order_totals: {report['mismatched_order_totals']}")
    print(f"  negative_stock_rows    : {report['negative_stock_rows']}")
    print(f"  invalid_status_rows    : {report['invalid_status_rows']}")
    print(f"  validation_passed      : {report['ok']}")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
