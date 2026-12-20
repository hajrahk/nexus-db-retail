"""PostgreSQL connectivity helpers (psycopg 3).

All settings come from `nexus_db.config` (which reads `.env`).
Nothing in this file contains credentials.
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator

import psycopg
from psycopg import sql
from psycopg.rows import dict_row

from nexus_db import config


@contextmanager
def get_connection(dbname: str | None = None, autocommit: bool = False) -> Iterator[psycopg.Connection]:
    """Open a connection, commit on success, roll back on error, always close.

    Example:
        with get_connection() as conn:
            rows = conn.execute("SELECT * FROM branches WHERE region = %s", ("North",)).fetchall()
    """
    conn = psycopg.connect(**config.postgres.connect_kwargs(dbname), autocommit=autocommit, row_factory=dict_row)
    try:
        yield conn
        if not autocommit:
            conn.commit()
    except Exception:
        if not autocommit:
            conn.rollback()
        raise
    finally:
        conn.close()


def check_connection() -> tuple[bool, str]:
    """Return (ok, message). Never raises; never includes the password."""
    try:
        with get_connection() as conn:
            version = conn.execute("SELECT version() AS v").fetchone()["v"]
        return True, version
    except Exception as exc:  # noqa: BLE001 - we want a friendly message for any failure
        return False, f"{type(exc).__name__}: {exc}"


def database_exists(name: str | None = None) -> bool:
    """Check whether the target database exists (connects to the default 'postgres' db)."""
    name = name or config.postgres.dbname
    with get_connection(dbname="postgres", autocommit=True) as conn:
        row = conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,)).fetchone()
    return row is not None


def create_database_if_missing(name: str | None = None) -> bool:
    """Create the database if needed. Returns True if it was created."""
    name = name or config.postgres.dbname
    if database_exists(name):
        return False
    with get_connection(dbname="postgres", autocommit=True) as conn:
        # Identifiers can't be passed as %s parameters, so we quote them safely with sql.Identifier.
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    return True
