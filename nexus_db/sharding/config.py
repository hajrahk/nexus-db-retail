"""Shard configuration constants and dataclasses."""

from __future__ import annotations

from dataclasses import dataclass

DEFAULT_SHARDS: tuple[str, ...] = ("shard_1", "shard_2", "shard_3", "shard_4")
REFERENCE_TABLES: tuple[str, ...] = ("branches", "products")
SHARDED_TABLES: tuple[str, ...] = ("inventory", "orders", "order_items")
ALL_TABLES: tuple[str, ...] = REFERENCE_TABLES + SHARDED_TABLES


@dataclass(frozen=True)
class ShardConfig:
    """Configuration for logical PostgreSQL shards."""

    shard_names: tuple[str, ...] = DEFAULT_SHARDS
    source_schema: str = "public"
    meta_schema: str = "nexus_meta"

    def __post_init__(self) -> None:
        if len(self.shard_names) < 2:
            raise ValueError("At least 2 shards are required.")
        if len(set(self.shard_names)) != len(self.shard_names):
            raise ValueError("Shard names must be unique.")
