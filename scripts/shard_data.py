"""Create and populate logical PostgreSQL shards (`shard_1`..`shard_4`).

Examples (from project root with .venv active):
    .venv\\Scripts\\python.exe -m scripts.shard_data --strategy range
    .venv\\Scripts\\python.exe -m scripts.shard_data --strategy hash --replace
    .venv\\Scripts\\python.exe -m scripts.shard_data --strategy hash --validate-only
"""

from __future__ import annotations

import argparse
import sys
import time

from nexus_db.database import check_connection
from nexus_db.sharding import (
    ShardConfig,
    distribute_shards,
    get_strategy,
    validate_shards,
)
from nexus_db.sharding.config import ALL_TABLES


def _print_stats(stats: dict[str, object]) -> None:
    source: dict[str, int] = stats["source"]  # type: ignore[assignment]
    shards: dict[str, dict[str, int]] = stats["shards"]  # type: ignore[assignment]

    header = f"{'Table':<14} | {'public':>9} | " + " | ".join(f"{s:>9}" for s in shards)
    print("\n" + header)
    print("-" * len(header))
    for table in ALL_TABLES:
        vals = " | ".join(f"{shards[s][table]:>9,}" for s in shards)
        print(f"{table:<14} | {source[table]:>9,} | {vals}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Distribute NEXUS DB data into logical shards.")
    parser.add_argument("--strategy", choices=("range", "hash"), required=True, help="sharding strategy")
    parser.add_argument("--replace", action="store_true", help="drop and recreate existing shard schemas")
    parser.add_argument("--validate-only", action="store_true", help="only validate existing shards")
    args = parser.parse_args()

    ok, msg = check_connection()
    if not ok:
        print(f"ERROR: PostgreSQL connection failed: {msg}")
        return 1
    print(f"Connected: {msg.split(',')[0]}")

    cfg = ShardConfig()
    strategy = get_strategy(args.strategy, shard_names=cfg.shard_names)
    print(f"Strategy: {strategy.describe()}")

    if not args.validate_only:
        t0 = time.perf_counter()
        try:
            mapping = distribute_shards(strategy, cfg=cfg, replace=args.replace)
        except RuntimeError as exc:
            print(f"ABORTED: {exc}")
            return 1
        elapsed = time.perf_counter() - t0
        print(f"Distributed in {elapsed:.2f}s:")
        for shard_name, bids in mapping.items():
            print(f"  {shard_name}: {len(bids):>2} branches -> {bids}")

    print("\nValidating shards...")
    report = validate_shards(strategy, cfg=cfg)
    _print_stats(report["stats"])  # type: ignore[arg-type]

    print("\nValidation checks:")
    for key in (
        "missing_branches",
        "extra_branches",
        "duplicate_placements",
        "wrong_shard_rows",
        "duplicate_branch_across_shards",
        "reference_count_mismatches",
        "sharded_sum_mismatches",
        "cross_schema_fks",
        "ok",
    ):
        print(f"  {key:<31}: {report[key]}")

    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
