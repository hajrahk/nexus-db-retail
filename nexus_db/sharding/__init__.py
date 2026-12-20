"""Logical sharding engine (range and hash strategies on `branch_id`)."""

from nexus_db.sharding.config import DEFAULT_SHARDS, ShardConfig
from nexus_db.sharding.distributor import distribute_shards
from nexus_db.sharding.query_models import (
    QueryRequest,
    QueryResult,
    RoutingExplanation,
    ShardExecutionError,
    UnknownBranchError,
)
from nexus_db.sharding.router import QueryRouter
from nexus_db.sharding.stats import get_shard_stats
from nexus_db.sharding.strategies import (
    HashShardingStrategy,
    RangeShardingStrategy,
    ShardingStrategy,
    get_strategy,
)
from nexus_db.sharding.validator import validate_shards

__all__ = [
    "DEFAULT_SHARDS",
    "HashShardingStrategy",
    "QueryRequest",
    "QueryResult",
    "QueryRouter",
    "RangeShardingStrategy",
    "RoutingExplanation",
    "ShardConfig",
    "ShardExecutionError",
    "ShardingStrategy",
    "UnknownBranchError",
    "distribute_shards",
    "get_shard_stats",
    "get_strategy",
    "validate_shards",
]
