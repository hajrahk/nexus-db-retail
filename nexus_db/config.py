"""Central configuration. All secrets come from environment variables / .env."""

import os
import secrets
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except ValueError:
        return default


@dataclass(frozen=True)
class PostgresConfig:
    host: str = field(default_factory=lambda: os.getenv("POSTGRES_HOST", "localhost"))
    port: int = field(default_factory=lambda: _int("POSTGRES_PORT", 5432))
    dbname: str = field(default_factory=lambda: os.getenv("POSTGRES_DB", "nexus_db"))
    user: str = field(default_factory=lambda: os.getenv("POSTGRES_USER", "postgres"))
    password: str = field(default_factory=lambda: os.getenv("POSTGRES_PASSWORD", ""), repr=False)

    def connect_kwargs(self, dbname: str | None = None) -> dict:
        """Keyword arguments for psycopg.connect(); safe for passwords with spaces/symbols."""
        return {
            "host": self.host,
            "port": self.port,
            "dbname": dbname or self.dbname,
            "user": self.user,
            "password": self.password,
            "connect_timeout": 5,
        }

    def conninfo(self) -> str:
        return (
            f"host={self.host} port={self.port} dbname={self.dbname} "
            f"user={self.user} password={self.password}"
        )

    def safe_summary(self) -> str:
        """Connection description WITHOUT the password (safe to display)."""
        return f"{self.user}@{self.host}:{self.port}/{self.dbname}"


@dataclass(frozen=True)
class MongoConfig:
    uri: str = field(default_factory=lambda: os.getenv("MONGO_URI", "mongodb://localhost:27017"), repr=False)
    dbname: str = field(default_factory=lambda: os.getenv("MONGO_DB", "nexus_db"))


def _cors_origins() -> tuple[str, ...]:
    raw = os.getenv("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000")
    return tuple(o.strip() for o in raw.split(",") if o.strip())


@dataclass(frozen=True)
class AppConfig:
    num_shards: int = field(default_factory=lambda: _int("NUM_SHARDS", 4))
    cache_capacity: int = field(default_factory=lambda: _int("CACHE_CAPACITY", 1000))
    cache_ttl_seconds: int = field(default_factory=lambda: _int("CACHE_TTL_SECONDS", 60))
    cors_origins: tuple[str, ...] = field(default_factory=_cors_origins)


@dataclass(frozen=True)
class AuthConfig:
    secret_key: str = field(
        default_factory=lambda: os.getenv("AUTH_SECRET_KEY") or secrets.token_urlsafe(32),
        repr=False,
    )
    token_ttl_minutes: int = field(default_factory=lambda: _int("AUTH_TOKEN_TTL_MINUTES", 120))
    admin_registration_code: str = field(
        default_factory=lambda: os.getenv("RETAIL_ADMIN_CODE", ""),
        repr=False,
    )


postgres = PostgresConfig()
mongo = MongoConfig()
app = AppConfig()
auth = AuthConfig()
