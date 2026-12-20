"""Optional MongoDB telemetry store for workload events (gracefully degrades if offline)."""

from __future__ import annotations

from typing import Any

from pymongo import DESCENDING, MongoClient

from nexus_db import config as root_config
from nexus_db.optimizer.models import WorkloadEvent


class MongoTelemetryStore:
    """Stores WorkloadEvent documents in MongoDB without blocking query execution."""

    def __init__(
        self,
        uri: str | None = None,
        dbname: str | None = None,
        collection_name: str = "workload_events",
        client: Any | None = None,
        timeout_ms: int = 1500,
    ) -> None:
        self._uri = uri or root_config.mongo.uri
        self._dbname = dbname or root_config.mongo.dbname
        self._collection_name = collection_name
        self._timeout_ms = timeout_ms
        self._client = client
        self.last_error: str | None = None

    def _get_collection(self) -> Any:
        if self._client is None:
            self._client = MongoClient(
                self._uri,
                serverSelectionTimeoutMS=self._timeout_ms,
                connectTimeoutMS=self._timeout_ms,
            )
        return self._client[self._dbname][self._collection_name]

    def is_available(self) -> bool:
        """Return True if MongoDB responds to ping within timeout_ms."""
        try:
            if self._client is None:
                self._get_collection()
            self._client.admin.command("ping")
            self.last_error = None
            return True
        except Exception as exc:  # noqa: BLE001
            self.last_error = type(exc).__name__
            return False

    def record_event(self, event: WorkloadEvent) -> bool:
        """Insert a WorkloadEvent document. Never raises; returns True on success."""
        try:
            coll = self._get_collection()
            coll.insert_one(event.to_dict())
            self.last_error = None
            return True
        except Exception as exc:  # noqa: BLE001
            self.last_error = type(exc).__name__
            return False

    def fetch_recent(self, limit: int = 20) -> list[dict[str, Any]]:
        """Fetch recent workload events, or [] if MongoDB is unavailable."""
        try:
            coll = self._get_collection()
            cursor = coll.find({}, {"_id": 0}).sort("timestamp", DESCENDING).limit(limit)
            return list(cursor)
        except Exception as exc:  # noqa: BLE001
            self.last_error = type(exc).__name__
            return []

    def count_events(self) -> int:
        """Return total stored events, or 0 if MongoDB is unavailable."""
        try:
            coll = self._get_collection()
            return int(coll.count_documents({}))
        except Exception as exc:  # noqa: BLE001
            self.last_error = type(exc).__name__
            return 0
