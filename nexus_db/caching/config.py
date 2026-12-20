"""Cache configuration integrated with project environment settings."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Literal

from nexus_db import config as root_config

CachePolicyName = Literal["lru", "lfu", "ttl", "adaptive"]


def _bool_env(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class CacheConfig:
    """Settings for the NEXUS DB caching engine."""

    enabled: bool = field(default_factory=lambda: _bool_env("CACHE_ENABLED", True))
    policy: CachePolicyName = field(
        default_factory=lambda: os.getenv("CACHE_POLICY", "lru").strip().lower()  # type: ignore[return-value]
    )
    max_size: int = field(default_factory=lambda: root_config.app.cache_capacity)
    default_ttl_seconds: float = field(default_factory=lambda: float(root_config.app.cache_ttl_seconds))
    adaptive_window: int = 20
    adaptive_switch_threshold: float = 0.35

    def __post_init__(self) -> None:
        if self.policy not in ("lru", "lfu", "ttl", "adaptive"):
            raise ValueError(f"Unsupported cache policy '{self.policy}'.")
        if self.max_size < 1:
            raise ValueError("max_size must be >= 1.")
        if self.default_ttl_seconds <= 0:
            raise ValueError("default_ttl_seconds must be > 0.")
        if self.adaptive_window < 2:
            raise ValueError("adaptive_window must be >= 2.")
        if not 0.0 <= self.adaptive_switch_threshold <= 1.0:
            raise ValueError("adaptive_switch_threshold must be between 0 and 1.")
