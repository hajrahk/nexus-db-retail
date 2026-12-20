"""Password hashing, signed bearer tokens, and retail user persistence."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from dataclasses import dataclass
from typing import Literal

import psycopg

from nexus_db import config as root_config
from nexus_db.database.connection import get_connection

RetailRole = Literal["customer", "admin"]


@dataclass(frozen=True)
class AuthUser:
    user_id: int
    email: str
    full_name: str
    role: RetailRole


def hash_password(password: str) -> str:
    """Hash password with per-user random salt using scrypt."""
    if len(password) < 8:
        raise ValueError("Password must be at least 8 characters long.")
    salt = os.urandom(16)
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1, dklen=32)
    return f"scrypt${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Constant-time verification against a stored scrypt hash."""
    try:
        scheme, salt_hex, dk_hex = stored_hash.split("$", 2)
        if scheme != "scrypt":
            return False
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(dk_hex)
        actual = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1, dklen=32)
        return hmac.compare_digest(actual, expected)
    except Exception:  # noqa: BLE001
        return False


def _b64_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64_decode(val: str) -> bytes:
    padding = "=" * (-len(val) % 4)
    return base64.urlsafe_b64decode((val + padding).encode("ascii"))


class TokenManager:
    """Issues, verifies, and revokes HMAC-SHA256 signed bearer tokens."""

    def __init__(self, secret_key: str | None = None, ttl_minutes: int | None = None) -> None:
        self._secret = (secret_key or root_config.auth.secret_key).encode("utf-8")
        self._ttl_seconds = (ttl_minutes or root_config.auth.token_ttl_minutes) * 60
        self._revoked_jtis: dict[str, int] = {}

    def create_token(self, user: AuthUser) -> tuple[str, int]:
        now = int(time.time())
        exp = now + self._ttl_seconds
        header = _b64_encode(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode("utf-8"))
        payload = _b64_encode(
            json.dumps(
                {
                    "sub": user.user_id,
                    "email": user.email,
                    "full_name": user.full_name,
                    "role": user.role,
                    "jti": secrets.token_hex(12),
                    "iat": now,
                    "exp": exp,
                },
                separators=(",", ":"),
            ).encode("utf-8")
        )
        signing_input = f"{header}.{payload}".encode("ascii")
        sig = _b64_encode(hmac.new(self._secret, signing_input, hashlib.sha256).digest())
        return f"{header}.{payload}.{sig}", exp

    def verify_token(self, token: str) -> tuple[AuthUser, str]:
        """Return (AuthUser, jti) or raise ValueError if invalid/expired/revoked."""
        parts = token.split(".")
        if len(parts) != 3:
            raise ValueError("Malformed token.")
        header_b64, payload_b64, sig_b64 = parts
        signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
        expected_sig = _b64_encode(hmac.new(self._secret, signing_input, hashlib.sha256).digest())
        if not hmac.compare_digest(sig_b64, expected_sig):
            raise ValueError("Invalid token signature.")

        try:
            payload = json.loads(_b64_decode(payload_b64).decode("utf-8"))
        except Exception as exc:  # noqa: BLE001
            raise ValueError("Invalid token payload.") from exc

        now = int(time.time())
        if int(payload.get("exp", 0)) <= now:
            raise ValueError("Token has expired.")

        jti = str(payload.get("jti", ""))
        if not jti or jti in self._revoked_jtis:
            raise ValueError("Token has been revoked.")

        role = payload.get("role")
        if role not in ("customer", "admin"):
            raise ValueError("Invalid role in token.")

        return (
            AuthUser(
                user_id=int(payload["sub"]),
                email=str(payload["email"]),
                full_name=str(payload["full_name"]),
                role=role,
            ),
            jti,
        )

    def revoke_token(self, token: str) -> None:
        try:
            _, jti = self.verify_token(token)
            self._revoked_jtis[jti] = int(time.time())
        except ValueError:
            pass


def ensure_users_table(conn: psycopg.Connection) -> None:
    """Create `nexus_meta.retail_users` idempotently (keeps `public` and shards untouched)."""
    conn.execute("CREATE SCHEMA IF NOT EXISTS nexus_meta")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS nexus_meta.retail_users (
            user_id       BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            email         VARCHAR(160) NOT NULL UNIQUE,
            full_name     VARCHAR(120) NOT NULL,
            password_hash TEXT NOT NULL,
            role          VARCHAR(20) NOT NULL,
            is_active     BOOLEAN NOT NULL DEFAULT TRUE,
            created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            CONSTRAINT chk_retail_user_role CHECK (role IN ('customer', 'admin'))
        )
        """
    )


class RetailAuthService:
    """Handles registration, login, and logout for NEXUS Retail."""

    def __init__(self, token_manager: TokenManager | None = None) -> None:
        self.tokens = token_manager or TokenManager()

    def register(
        self,
        email: str,
        full_name: str,
        password: str,
        role: RetailRole = "customer",
        admin_code: str = "",
        conn: psycopg.Connection | None = None,
    ) -> tuple[AuthUser, str, int]:
        clean_email = email.strip().lower()
        clean_name = full_name.strip()
        if not clean_name:
            raise ValueError("Full name is required.")
        if role == "admin":
            expected_code = root_config.auth.admin_registration_code
            if expected_code and not hmac.compare_digest(admin_code, expected_code):
                raise PermissionError("Invalid administrator registration code.")

        pw_hash = hash_password(password)

        def _insert(c: psycopg.Connection) -> AuthUser:
            ensure_users_table(c)
            existing = c.execute(
                "SELECT 1 FROM nexus_meta.retail_users WHERE email = %s",
                (clean_email,),
            ).fetchone()
            if existing is not None:
                raise ValueError("An account with this email already exists.")
            row = c.execute(
                """
                INSERT INTO nexus_meta.retail_users (email, full_name, password_hash, role)
                VALUES (%s, %s, %s, %s)
                RETURNING user_id, email, full_name, role
                """,
                (clean_email, clean_name, pw_hash, role),
            ).fetchone()
            return AuthUser(
                user_id=int(row["user_id"]),
                email=str(row["email"]),
                full_name=str(row["full_name"]),
                role=row["role"],
            )

        if conn is not None:
            user = _insert(conn)
        else:
            with get_connection() as managed:
                user = _insert(managed)

        token, exp = self.tokens.create_token(user)
        return user, token, exp

    def login(
        self,
        email: str,
        password: str,
        conn: psycopg.Connection | None = None,
    ) -> tuple[AuthUser, str, int]:
        clean_email = email.strip().lower()

        def _fetch(c: psycopg.Connection) -> dict | None:
            ensure_users_table(c)
            return c.execute(
                """
                SELECT user_id, email, full_name, password_hash, role, is_active
                FROM nexus_meta.retail_users
                WHERE email = %s
                """,
                (clean_email,),
            ).fetchone()

        if conn is not None:
            row = _fetch(conn)
        else:
            with get_connection() as managed:
                row = _fetch(managed)

        if row is None or not verify_password(password, str(row["password_hash"])):
            raise PermissionError("Invalid email or password.")
        if not row["is_active"]:
            raise PermissionError("This account is disabled.")

        user = AuthUser(
            user_id=int(row["user_id"]),
            email=str(row["email"]),
            full_name=str(row["full_name"]),
            role=row["role"],
        )
        token, exp = self.tokens.create_token(user)
        return user, token, exp

    def logout(self, token: str) -> None:
        self.tokens.revoke_token(token)
