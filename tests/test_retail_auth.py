"""Authentication, password hashing, token security, and RBAC tests."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
import psycopg
import pytest

from nexus_db import config
from nexus_db.api.main import create_app
from nexus_db.api.retail.auth import (
    AuthUser,
    RetailAuthService,
    TokenManager,
    hash_password,
    verify_password,
)
from nexus_db.api.services.nexus_service import NexusService
from nexus_db.database.connection import check_connection

DB_OK, DB_MSG = check_connection()
requires_db = pytest.mark.skipif(not DB_OK, reason=f"PostgreSQL unavailable: {DB_MSG}")


def test_password_hashing_salted_and_verified():
    h1 = hash_password("SecretPass123!")
    h2 = hash_password("SecretPass123!")
    assert h1 != h2  # unique per-user random salt
    assert "SecretPass123!" not in h1
    assert verify_password("SecretPass123!", h1) is True
    assert verify_password("WrongPass!", h1) is False

    with pytest.raises(ValueError):
        hash_password("short")


def test_token_signing_tampering_expiry_and_revocation():
    tm = TokenManager(secret_key="test-secret-key", ttl_minutes=5)
    user = AuthUser(user_id=7, email="u@example.com", full_name="Test User", role="customer")
    token, _ = tm.create_token(user)

    decoded, _ = tm.verify_token(token)
    assert decoded == user

    # Tampered payload or signature rejected
    parts = token.split(".")
    bad_token = f"{parts[0]}.{parts[1]}.tampered_sig"
    with pytest.raises(ValueError, match="signature"):
        tm.verify_token(bad_token)

    # Revoked token rejected
    tm.revoke_token(token)
    with pytest.raises(ValueError, match="revoked"):
        tm.verify_token(token)

    # Expired token rejected
    expired_tm = TokenManager(secret_key="test-secret-key", ttl_minutes=-1)
    exp_token, _ = expired_tm.create_token(user)
    with pytest.raises(ValueError, match="expired"):
        expired_tm.verify_token(exp_token)


@requires_db
def test_register_login_logout_and_duplicate_email_in_rolled_back_tx():
    conn = psycopg.connect(**config.postgres.connect_kwargs(), row_factory=psycopg.rows.dict_row)
    try:
        auth = RetailAuthService(TokenManager(secret_key="unit-test-secret"))
        user, token, _ = auth.register("alice@nexus.local", "Alice", "StrongPass123", role="customer", conn=conn)
        assert user.role == "customer"
        assert user.email == "alice@nexus.local"

        # Duplicate email rejected
        with pytest.raises(ValueError, match="already exists"):
            auth.register("alice@nexus.local", "Alice 2", "StrongPass123", role="customer", conn=conn)

        # Wrong password rejected
        with pytest.raises(PermissionError, match="Invalid"):
            auth.login("alice@nexus.local", "WrongPass", conn=conn)

        # Valid login succeeds
        logged_user, login_token, _ = auth.login("alice@nexus.local", "StrongPass123", conn=conn)
        assert logged_user.email == "alice@nexus.local"

        # Logout revokes token
        auth.logout(login_token)
        with pytest.raises(ValueError, match="revoked"):
            auth.tokens.verify_token(login_token)
        _ = token
    finally:
        conn.rollback()
        conn.close()


def test_api_auth_validation_and_logout_flow(tmp_path):
    mock_telemetry = MagicMock()
    mock_telemetry.is_available.return_value = False
    svc = NexusService(benchmark_dir=tmp_path, telemetry=mock_telemetry)
    client = TestClient(create_app(service=svc))

    # Validation rejects weak password and invalid email
    bad_pw = client.post(
        "/api/retail/auth/register",
        json={"email": "bob@example.com", "full_name": "Bob", "password": "123", "role": "customer"},
    )
    assert bad_pw.status_code == 422

    bad_email = client.post(
        "/api/retail/auth/register",
        json={"email": "not-an-email", "full_name": "Bob", "password": "StrongPassword1", "role": "customer"},
    )
    assert bad_email.status_code == 422

    # Mocked login + me + logout flow without polluting DB
    fake_user = AuthUser(user_id=99, email="admin@nexus.local", full_name="Admin", role="admin")
    tok, exp = svc.retail_auth.tokens.create_token(fake_user)
    with patch.object(svc.retail_auth, "login", return_value=(fake_user, tok, exp)):
        res = client.post(
            "/api/retail/auth/login",
            json={"email": "admin@nexus.local", "password": "StrongPassword1"},
        )
    assert res.status_code == 200
    body = res.json()
    assert "password_hash" not in body["user"]
    bearer = {"Authorization": f"Bearer {body['access_token']}"}

    assert client.get("/api/retail/auth/me", headers=bearer).status_code == 200
    assert client.post("/api/retail/auth/logout", headers=bearer).status_code == 200
    # After logout, token is revoked
    assert client.get("/api/retail/auth/me", headers=bearer).status_code == 401
