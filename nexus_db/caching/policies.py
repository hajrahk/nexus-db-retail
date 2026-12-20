"""Cache eviction and expiration policies: LRU, LFU, TTL, and Adaptive."""

from __future__ import annotations

import time
from abc import ABC, abstractmethod
from collections import OrderedDict, defaultdict
from dataclasses import dataclass
from typing import Any, Callable


@dataclass
class CacheEntry:
    """Stored value plus metadata for eviction, expiration, and table invalidation."""

    key: str
    value: Any
    tables: tuple[str, ...]
    created_at: float
    last_accessed: float
    access_count: int = 1
    expires_at: float | None = None

    def is_expired(self, now: float) -> bool:
        return self.expires_at is not None and now >= self.expires_at


class BaseCachePolicy(ABC):
    """Common interface for all cache policies."""

    policy_name: str

    def __init__(self, max_size: int, clock: Callable[[], float] | None = None) -> None:
        if max_size < 1:
            raise ValueError("max_size must be >= 1.")
        self.max_size = max_size
        self._clock = clock or time.monotonic

    @abstractmethod
    def get(self, key: str) -> tuple[Any | None, bool, int]:
        """Return (value_or_None, hit, expired_removed_count)."""

    @abstractmethod
    def put(
        self,
        key: str,
        value: Any,
        tables: tuple[str, ...] = (),
        ttl: float | None = None,
    ) -> tuple[int, int]:
        """Store entry. Return (evictions_count, expirations_count)."""

    @abstractmethod
    def delete(self, key: str) -> bool:
        """Remove a single key. Return True if it existed."""

    @abstractmethod
    def invalidate_table(self, table_name: str) -> int:
        """Remove all entries referencing `table_name`. Return removed count."""

    @abstractmethod
    def clear(self) -> int:
        """Remove all entries. Return removed count."""

    @abstractmethod
    def size(self) -> int:
        """Current number of stored entries."""


class LRUCache(BaseCachePolicy):
    """Least Recently Used eviction using an OrderedDict."""

    policy_name = "lru"

    def __init__(self, max_size: int, clock: Callable[[], float] | None = None) -> None:
        super().__init__(max_size, clock=clock)
        self._entries: OrderedDict[str, CacheEntry] = OrderedDict()

    def _purge_expired(self, now: float) -> int:
        expired_keys = [k for k, e in self._entries.items() if e.is_expired(now)]
        for k in expired_keys:
            del self._entries[k]
        return len(expired_keys)

    def get(self, key: str) -> tuple[Any | None, bool, int]:
        now = self._clock()
        entry = self._entries.get(key)
        if entry is None:
            return None, False, 0
        if entry.is_expired(now):
            del self._entries[key]
            return None, False, 1
        entry.last_accessed = now
        entry.access_count += 1
        self._entries.move_to_end(key)
        return entry.value, True, 0

    def put(
        self,
        key: str,
        value: Any,
        tables: tuple[str, ...] = (),
        ttl: float | None = None,
    ) -> tuple[int, int]:
        now = self._clock()
        expirations = self._purge_expired(now)
        evictions = 0
        expires_at = (now + ttl) if ttl is not None else None

        if key in self._entries:
            entry = self._entries[key]
            entry.value = value
            entry.tables = tables
            entry.last_accessed = now
            entry.expires_at = expires_at
            entry.access_count += 1
            self._entries.move_to_end(key)
            return evictions, expirations

        if len(self._entries) >= self.max_size:
            self._entries.popitem(last=False)
            evictions += 1

        self._entries[key] = CacheEntry(
            key=key,
            value=value,
            tables=tables,
            created_at=now,
            last_accessed=now,
            access_count=1,
            expires_at=expires_at,
        )
        return evictions, expirations

    def delete(self, key: str) -> bool:
        return self._entries.pop(key, None) is not None

    def invalidate_table(self, table_name: str) -> int:
        targets = [k for k, e in self._entries.items() if table_name in e.tables]
        for k in targets:
            del self._entries[k]
        return len(targets)

    def clear(self) -> int:
        n = len(self._entries)
        self._entries.clear()
        return n

    def size(self) -> int:
        return len(self._entries)


class LFUCache(BaseCachePolicy):
    """Least Frequently Used eviction with LRU tie-breaking per frequency bucket."""

    policy_name = "lfu"

    def __init__(self, max_size: int, clock: Callable[[], float] | None = None) -> None:
        super().__init__(max_size, clock=clock)
        self._entries: dict[str, CacheEntry] = {}
        self._buckets: dict[int, OrderedDict[str, None]] = defaultdict(OrderedDict)
        self._min_freq: int = 0

    def _remove_key(self, key: str) -> None:
        entry = self._entries.pop(key)
        bucket = self._buckets[entry.access_count]
        bucket.pop(key, None)
        if not bucket:
            del self._buckets[entry.access_count]
            if self._min_freq == entry.access_count:
                self._min_freq = min(self._buckets.keys(), default=0)

    def _touch(self, entry: CacheEntry, now: float) -> None:
        old_freq = entry.access_count
        self._buckets[old_freq].pop(entry.key, None)
        if not self._buckets[old_freq]:
            del self._buckets[old_freq]
            if self._min_freq == old_freq:
                self._min_freq += 1
        entry.access_count = old_freq + 1
        entry.last_accessed = now
        self._buckets[entry.access_count][entry.key] = None

    def _purge_expired(self, now: float) -> int:
        expired_keys = [k for k, e in self._entries.items() if e.is_expired(now)]
        for k in expired_keys:
            self._remove_key(k)
        return len(expired_keys)

    def get(self, key: str) -> tuple[Any | None, bool, int]:
        now = self._clock()
        entry = self._entries.get(key)
        if entry is None:
            return None, False, 0
        if entry.is_expired(now):
            self._remove_key(key)
            return None, False, 1
        self._touch(entry, now)
        return entry.value, True, 0

    def put(
        self,
        key: str,
        value: Any,
        tables: tuple[str, ...] = (),
        ttl: float | None = None,
    ) -> tuple[int, int]:
        now = self._clock()
        expirations = self._purge_expired(now)
        evictions = 0
        expires_at = (now + ttl) if ttl is not None else None

        if key in self._entries:
            entry = self._entries[key]
            entry.value = value
            entry.tables = tables
            entry.expires_at = expires_at
            self._touch(entry, now)
            return evictions, expirations

        if len(self._entries) >= self.max_size:
            victim_bucket = self._buckets[self._min_freq]
            victim_key, _ = victim_bucket.popitem(last=False)
            if not victim_bucket:
                del self._buckets[self._min_freq]
            del self._entries[victim_key]
            evictions += 1

        entry = CacheEntry(
            key=key,
            value=value,
            tables=tables,
            created_at=now,
            last_accessed=now,
            access_count=1,
            expires_at=expires_at,
        )
        self._entries[key] = entry
        self._buckets[1][key] = None
        self._min_freq = 1
        return evictions, expirations

    def delete(self, key: str) -> bool:
        if key not in self._entries:
            return False
        self._remove_key(key)
        return True

    def invalidate_table(self, table_name: str) -> int:
        targets = [k for k, e in self._entries.items() if table_name in e.tables]
        for k in targets:
            self._remove_key(k)
        return len(targets)

    def clear(self) -> int:
        n = len(self._entries)
        self._entries.clear()
        self._buckets.clear()
        self._min_freq = 0
        return n

    def size(self) -> int:
        return len(self._entries)


class TTLCache(LRUCache):
    """Time-To-Live cache (expires entries after `default_ttl_seconds`, LRU fallback when full)."""

    policy_name = "ttl"

    def __init__(
        self,
        max_size: int,
        default_ttl_seconds: float = 60.0,
        clock: Callable[[], float] | None = None,
    ) -> None:
        super().__init__(max_size, clock=clock)
        self.default_ttl_seconds = default_ttl_seconds

    def put(
        self,
        key: str,
        value: Any,
        tables: tuple[str, ...] = (),
        ttl: float | None = None,
    ) -> tuple[int, int]:
        effective_ttl = self.default_ttl_seconds if ttl is None else ttl
        return super().put(key, value, tables=tables, ttl=effective_ttl)


class AdaptiveCache(BaseCachePolicy):
    """Adaptive cache that switches between LRU and LFU based on windowed hit ratio."""

    policy_name = "adaptive"

    def __init__(
        self,
        max_size: int,
        default_ttl_seconds: float | None = 60.0,
        window_size: int = 20,
        switch_threshold: float = 0.35,
        clock: Callable[[], float] | None = None,
    ) -> None:
        super().__init__(max_size, clock=clock)
        self.default_ttl_seconds = default_ttl_seconds
        self.window_size = window_size
        self.switch_threshold = switch_threshold
        self._active: LRUCache | LFUCache = LRUCache(max_size, clock=self._clock)
        self._window_hits = 0
        self._window_total = 0
        self.switches = 0

    @property
    def active_subpolicy(self) -> str:
        return self._active.policy_name

    def _record_window(self, hit: bool) -> None:
        self._window_total += 1
        if hit:
            self._window_hits += 1
        if self._window_total >= self.window_size:
            hit_rate = self._window_hits / self._window_total
            if hit_rate < self.switch_threshold:
                self._switch_subpolicy()
            self._window_hits = 0
            self._window_total = 0

    def _switch_subpolicy(self) -> None:
        """Swap between LRU and LFU while preserving live non-expired entries."""
        now = self._clock()
        if isinstance(self._active, LRUCache):
            items = list(self._active._entries.values())
            new_cache: LRUCache | LFUCache = LFUCache(self.max_size, clock=self._clock)
        else:
            items = list(self._active._entries.values())
            new_cache = LRUCache(self.max_size, clock=self._clock)

        for entry in items:
            if entry.is_expired(now):
                continue
            remaining_ttl = (entry.expires_at - now) if entry.expires_at is not None else None
            new_cache.put(entry.key, entry.value, tables=entry.tables, ttl=remaining_ttl)

        self._active = new_cache
        self.switches += 1

    def get(self, key: str) -> tuple[Any | None, bool, int]:
        val, hit, expired = self._active.get(key)
        self._record_window(hit)
        return val, hit, expired

    def put(
        self,
        key: str,
        value: Any,
        tables: tuple[str, ...] = (),
        ttl: float | None = None,
    ) -> tuple[int, int]:
        effective_ttl = self.default_ttl_seconds if ttl is None else ttl
        return self._active.put(key, value, tables=tables, ttl=effective_ttl)

    def delete(self, key: str) -> bool:
        return self._active.delete(key)

    def invalidate_table(self, table_name: str) -> int:
        return self._active.invalidate_table(table_name)

    def clear(self) -> int:
        return self._active.clear()

    def size(self) -> int:
        return self._active.size()
