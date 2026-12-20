"""Range-based and deterministic hash-based sharding strategies."""

from __future__ import annotations

import hashlib
from abc import ABC, abstractmethod
from dataclasses import dataclass

from nexus_db.sharding.config import DEFAULT_SHARDS


@dataclass(frozen=True)
class RangeBoundary:
    shard_name: str
    min_branch_id: int
    max_branch_id: int


class ShardingStrategy(ABC):
    """Maps a `branch_id` to one logical shard schema."""

    name: str

    def __init__(self, shard_names: tuple[str, ...] = DEFAULT_SHARDS) -> None:
        if not shard_names:
            raise ValueError("shard_names cannot be empty")
        self.shard_names = shard_names

    @abstractmethod
    def get_shard(self, branch_id: int) -> str:
        """Return the target shard schema name for `branch_id`."""

    @abstractmethod
    def describe(self) -> str:
        """Return a human-readable description of the mapping rule."""

    def map_branches(self, branch_ids: list[int]) -> dict[str, list[int]]:
        """Group branch IDs by target shard."""
        mapping: dict[str, list[int]] = {s: [] for s in self.shard_names}
        for bid in sorted(branch_ids):
            mapping[self.get_shard(bid)].append(bid)
        return mapping


class RangeShardingStrategy(ShardingStrategy):
    """Assigns contiguous, non-overlapping `branch_id` ranges to shards."""

    name = "range"

    def __init__(
        self,
        shard_names: tuple[str, ...] = DEFAULT_SHARDS,
        min_id: int = 1,
        max_id: int = 50,
    ) -> None:
        super().__init__(shard_names)
        if max_id < min_id:
            raise ValueError("max_id must be >= min_id")
        self.min_id = min_id
        self.max_id = max_id
        self.boundaries = self._compute_boundaries()

    def _compute_boundaries(self) -> tuple[RangeBoundary, ...]:
        total = self.max_id - self.min_id + 1
        n = len(self.shard_names)
        base, rem = divmod(total, n)
        boundaries: list[RangeBoundary] = []
        cursor = self.min_id
        for idx, shard in enumerate(self.shard_names):
            size = base + (1 if idx < rem else 0)
            hi = cursor + max(size, 1) - 1
            boundaries.append(RangeBoundary(shard, cursor, hi))
            cursor = hi + 1
        return tuple(boundaries)

    def get_shard(self, branch_id: int) -> str:
        if branch_id < 1:
            raise ValueError(f"branch_id must be positive, got {branch_id}")
        for b in self.boundaries:
            if b.min_branch_id <= branch_id <= b.max_branch_id:
                return b.shard_name
        # Any branch_id above max_id falls into the final range shard
        return self.boundaries[-1].shard_name

    def describe(self) -> str:
        parts = [f"{b.shard_name}: [{b.min_branch_id}..{b.max_branch_id}]" for b in self.boundaries]
        return "RangeSharding(" + ", ".join(parts) + ")"


class HashShardingStrategy(ShardingStrategy):
    """Deterministic SHA-256 hash modulo sharding on `branch_id`."""

    name = "hash"

    def get_shard(self, branch_id: int) -> str:
        if branch_id < 1:
            raise ValueError(f"branch_id must be positive, got {branch_id}")
        digest = hashlib.sha256(str(branch_id).encode("utf-8")).digest()
        bucket = int.from_bytes(digest[:8], "big") % len(self.shard_names)
        return self.shard_names[bucket]

    def describe(self) -> str:
        return f"HashSharding(sha256(str(branch_id))[:8] % {len(self.shard_names)})"


def get_strategy(
    strategy_name: str,
    shard_names: tuple[str, ...] = DEFAULT_SHARDS,
    min_id: int = 1,
    max_id: int = 50,
) -> ShardingStrategy:
    """Factory for supported sharding strategies ('range' or 'hash')."""
    key = strategy_name.strip().lower()
    if key == "range":
        return RangeShardingStrategy(shard_names=shard_names, min_id=min_id, max_id=max_id)
    if key == "hash":
        return HashShardingStrategy(shard_names=shard_names)
    raise ValueError(f"Unknown sharding strategy '{strategy_name}'. Expected 'range' or 'hash'.")
