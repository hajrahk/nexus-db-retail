"""Intelligent caching engine (LRU, LFU, TTL, and Adaptive policies)."""

from nexus_db.caching.config import CacheConfig, CachePolicyName
from nexus_db.caching.keys import QUERY_TABLE_DEPENDENCIES, build_cache_key
from nexus_db.caching.manager import CacheManager
from nexus_db.caching.policies import (
    AdaptiveCache,
    BaseCachePolicy,
    LFUCache,
    LRUCache,
    TTLCache,
)
from nexus_db.caching.stats import CacheStats

__all__ = [
    "AdaptiveCache",
    "BaseCachePolicy",
    "CacheConfig",
    "CacheManager",
    "CachePolicyName",
    "CacheStats",
    "LFUCache",
    "LRUCache",
    "QUERY_TABLE_DEPENDENCIES",
    "TTLCache",
    "build_cache_key",
]
