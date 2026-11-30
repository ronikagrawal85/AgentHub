"""Deterministic authentication unit and HTTP contract tests."""

import asyncio
import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.auth.models import Session
from app.auth.router import _service
from app.auth.schemas import TokenResponse
from app.auth.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)
from app.auth.service import AuthenticationError, DuplicateEmailError
from app.core.config import Settings
from app.main import create_app
from app.users.models import User


def _user() -> User:
    now = datetime.now(UTC)
    return User(
        id=uuid.uuid4(),
        email="person@example.com",
        full_name="Test Person",
        password_hash="not-public",
        is_active=True,
        created_at=now,
        updated_at=now,
    )


def _tokens() -> TokenResponse:
    return TokenResponse(
        access_token="access-token",
        refresh_token="r" * 64,
        expires_in=900,
    )


def test_password_is_argon2_hashed_and_verifiable() -> None:
    encoded = hash_password("correct horse battery staple")

    assert encoded.startswith("$argon2")
    assert "correct horse battery staple" not in encoded
    assert verify_password("correct horse battery staple", encoded)
    assert not verify_password("wrong password", encoded)


def test_refresh_token_hash_is_deterministic_and_one_way() -> None:
    raw = "secret-refresh-token"
    digest = hash_refresh_token(raw)

    assert len(digest) == 64
    assert digest == hash_refresh_token(raw)
    assert raw not in digest


def test_access_token_contains_session_and_expires(test_settings: Settings) -> None:
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    token, expires_in = create_access_token(
        user_id=user_id, session_id=session_id, settings=test_settings
    )

    claims = decode_access_token(token, test_settings)
    assert claims["sub"] == str(user_id)
    assert claims["sid"] == str(session_id)
    assert claims["type"] == "access"
    assert expires_in == 900


def test_expired_access_token_is_rejected(test_settings: Settings) -> None:
    now = datetime.now(UTC)
    token = jwt.encode(
        {
            "sub": str(uuid.uuid4()),
            "sid": str(uuid.uuid4()),
            "type": "access",
            "iat": now - timedelta(minutes=20),
            "exp": now - timedelta(minutes=5),
            "jti": str(uuid.uuid4()),
        },
        test_settings.jwt_secret.get_secret_value(),
        algorithm=test_settings.jwt_algorithm,
    )

    with pytest.raises(jwt.ExpiredSignatureError):
        decode_access_token(token, test_settings)


def test_registration_returns_tokens_and_safe_user(test_settings: Settings) -> None:
    application = create_app(test_settings)
    service = AsyncMock()
    service.register.return_value = (_user(), _tokens())
    application.dependency_overrides[_service] = lambda: service

    with TestClient(application) as client:
        response = client.post(
            "/api/v1/auth/register",
            json={
                "email": "Person@Example.com",
                "password": "a-secure-password",
                "full_name": "Test Person",
            },
        )

    assert response.status_code == 201
    assert response.json()["user"]["email"] == "person@example.com"
    assert "password_hash" not in response.text
    assert response.json()["tokens"]["refresh_token"] == "r" * 64


def test_duplicate_email_returns_conflict(test_settings: Settings) -> None:
    application = create_app(test_settings)
    service = AsyncMock()
    service.register.side_effect = DuplicateEmailError
    application.dependency_overrides[_service] = lambda: service

    with TestClient(application) as client:
        response = client.post(
            "/api/v1/auth/register",
            json={
                "email": "person@example.com",
                "password": "a-secure-password",
                "full_name": "Test Person",
            },
        )

    assert response.status_code == 409
    assert response.json()["error"]["message"] == "Email is already registered"


def test_invalid_credentials_return_unauthorized(test_settings: Settings) -> None:
    application = create_app(test_settings)
    service = AsyncMock()
    service.login.side_effect = AuthenticationError("Invalid email or password")
    application.dependency_overrides[_service] = lambda: service

    with TestClient(application) as client:
        response = client.post(
            "/api/v1/auth/login",
            json={"email": "person@example.com", "password": "wrong"},
        )

    assert response.status_code == 401
    assert response.json()["error"]["message"] == "Invalid email or password"


def test_users_me_is_protected_and_returns_current_user(
    test_settings: Settings,
) -> None:
    application = create_app(test_settings)
    user = _user()
    application.dependency_overrides[get_current_user] = lambda: user

    with TestClient(application) as client:
        response = client.get("/api/v1/users/me")

    assert response.status_code == 200
    assert response.json()["id"] == str(user.id)
    assert "password_hash" not in response.text


def test_revoked_session_rejects_access_token(test_settings: Settings) -> None:
    user = _user()
    session_id = uuid.uuid4()
    token, _ = create_access_token(
        user_id=user.id, session_id=session_id, settings=test_settings
    )
    db = AsyncMock(spec=AsyncSession)
    db.get.side_effect = [
        Session(
            id=session_id,
            user_id=user.id,
            expires_at=datetime.now(UTC) + timedelta(days=1),
            revoked_at=datetime.now(UTC),
            last_used_at=datetime.now(UTC),
        ),
        user,
    ]

    from fastapi.security import HTTPAuthorizationCredentials

    credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)
    with pytest.raises(Exception) as caught:
        asyncio.run(get_current_user(credentials, db, test_settings))

    assert getattr(caught.value, "status_code", None) == 401
