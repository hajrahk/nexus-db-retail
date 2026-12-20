"""Cache performance and health statistics."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class CacheStats:
    """Tracks hits, misses, evictions, expirations, and response timings."""

    active_policy: str = "lru"
    hits: int = 0
    misses: int = 0
    evictions: int = 0
    expirations: int = 0
    bypasses: int = 0
    invalidations: int = 0
    current_size: int = 0
    total_cache_time_ms: float = 0.0
    total_db_time_ms: float = 0.0
    db_queries_recorded: int = 0

    @property
    def db_queries_avoided(self) -> int:
        return self.hits

    @property
    def hit_ratio(self) -> float:
        total = self.hits + self.misses
        return round(self.hits / total, 4) if total > 0 else 0.0

    @property
    def avg_cache_time_ms(self) -> float:
        return round(self.total_cache_time_ms / self.hits, 3) if self.hits > 0 else 0.0

    @property
    def avg_db_time_ms(self) -> float:
        return round(self.total_db_time_ms / self.db_queries_recorded, 3) if self.db_queries_recorded > 0 else 0.0

    def to_dict(self) -> dict[str, object]:
        return {
            "active_policy": self.active_policy,
            "hits": self.hits,
            "misses": self.misses,
            "hit_ratio": self.hit_ratio,
            "evictions": self.evictions,
            "expirations": self.expirations,
            "bypasses": self.bypasses,
            "invalidations": self.invalidations,
            "current_size": self.current_size,
            "db_queries_avoided": self.db_queries_avoided,
            "avg_cache_time_ms": self.avg_cache_time_ms,
            "avg_db_time_ms": self.avg_db_time_ms,
        }
