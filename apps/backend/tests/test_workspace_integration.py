"""PostgreSQL tenant-isolation and RBAC integration coverage."""

import asyncio
import os
import uuid
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.config import Settings
from app.main import create_app
from app.memberships.models import Invitation
from app.memberships.service import hash_invitation_token
from app.users.models import User
from app.workspaces.models import Workspace


def _database_url() -> str:
    value = os.getenv("AGENTHUB_TEST_DATABASE_URL")
    if value is None:
        pytest.skip("AGENTHUB_TEST_DATABASE_URL is required for integration tests")
    return value


def _register(client: TestClient, email: str, full_name: str) -> dict[str, Any]:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "correct-horse-battery-staple",
            "full_name": full_name,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _authorization(registration: dict[str, Any]) -> dict[str, str]:
    token = registration["tokens"]["access_token"]
    return {"Authorization": f"Bearer {token}"}


async def _assert_invitation_is_hashed(
    database_url: str, invitation_id: str, raw_token: str
) -> None:
    engine = create_async_engine(database_url)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with factory() as db:
            invitation = await db.get(Invitation, uuid.UUID(invitation_id))
            assert invitation is not None
            assert invitation.token_hash == hash_invitation_token(raw_token)
            assert invitation.token_hash != raw_token
    finally:
        await engine.dispose()


async def _cleanup(database_url: str, user_ids: list[uuid.UUID]) -> None:
    engine = create_async_engine(database_url)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with factory() as db:
            workspace_ids = select(Workspace.id).where(
                Workspace.created_by.in_(user_ids)
            )
            await db.execute(delete(Workspace).where(Workspace.id.in_(workspace_ids)))
            await db.execute(delete(User).where(User.id.in_(user_ids)))
            await db.commit()
    finally:
        await engine.dispose()


@pytest.mark.integration
def test_two_fictional_workspaces_enforce_tenant_isolation_and_rbac(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    database_url = _database_url()
    monkeypatch.setenv("AGENTHUB_DATABASE_URL", database_url)
    command.upgrade(Config(Path(__file__).parents[1] / "alembic.ini"), "head")
    settings = Settings(
        app_env="test",
        database_url=database_url,
        jwt_secret="integration-test-secret-that-is-longer-than-32-bytes",
        _env_file=None,
    )
    suffix = uuid.uuid4().hex
    user_ids: list[uuid.UUID] = []

    try:
        with TestClient(create_app(settings), client=("127.0.0.1", 50000)) as client:
            acme_owner = _register(client, f"owner-{suffix}@acme.example", "Avery Acme")
            globex_owner = _register(
                client, f"owner-{suffix}@globex.example", "Gale Globex"
            )
            prospective_member = _register(
                client, f"member-{suffix}@example.com", "Morgan Member"
            )
            user_ids.extend(
                uuid.UUID(item["user"]["id"])
                for item in (acme_owner, globex_owner, prospective_member)
            )
            acme_headers = _authorization(acme_owner)
            globex_headers = _authorization(globex_owner)
            member_headers = _authorization(prospective_member)

            acme_response = client.post(
                "/api/v1/workspaces",
                headers=acme_headers,
                json={
                    "name": "Acme Research Lab",
                    "slug": f"acme-research-{suffix}",
                    "description": "A fictional research tenant",
                },
            )
            globex_response = client.post(
                "/api/v1/workspaces",
                headers=globex_headers,
                json={
                    "name": "Globex Legal Office",
                    "slug": f"globex-legal-{suffix}",
                    "description": "A fictional legal tenant",
                },
            )
            assert acme_response.status_code == 201, acme_response.text
            assert globex_response.status_code == 201, globex_response.text
            acme_id = acme_response.json()["id"]
            globex_id = globex_response.json()["id"]

            listed = client.get("/api/v1/workspaces", headers=acme_headers)
            assert listed.status_code == 200
            assert [(item["name"], item["role"]) for item in listed.json()] == [
                ("Acme Research Lab", "OWNER")
            ]

            # An authenticated user cannot infer, access, or switch into another tenant.
            assert (
                client.get(
                    f"/api/v1/workspaces/{acme_id}", headers=globex_headers
                ).status_code
                == 404
            )
            assert (
                client.post(
                    f"/api/v1/workspaces/{acme_id}/switch", headers=globex_headers
                ).status_code
                == 404
            )
            assert (
                client.get(
                    "/api/v1/workspaces/current",
                    headers={**globex_headers, "X-Workspace-ID": acme_id},
                ).status_code
                == 404
            )

            updated = client.patch(
                f"/api/v1/workspaces/{acme_id}",
                headers=acme_headers,
                json={"description": "Updated fictional research tenant"},
            )
            assert updated.status_code == 200
            assert updated.json()["description"].startswith("Updated")

            invitation_response = client.post(
                f"/api/v1/workspaces/{acme_id}/invitations",
                headers=acme_headers,
                json={
                    "email": prospective_member["user"]["email"],
                    "role": "MEMBER",
                },
            )
            assert invitation_response.status_code == 201, invitation_response.text
            invitation = invitation_response.json()
            raw_token = invitation["invitation_token"]
            asyncio.run(
                _assert_invitation_is_hashed(
                    database_url, invitation["invitation"]["id"], raw_token
                )
            )

            # A valid token is still bound to its normalized invited email.
            wrong_acceptance = client.post(
                "/api/v1/invitations/accept",
                headers=globex_headers,
                json={"token": raw_token},
            )
            assert wrong_acceptance.status_code == 400
            accepted = client.post(
                "/api/v1/invitations/accept",
                headers=member_headers,
                json={"token": raw_token},
            )
            assert accepted.status_code == 200, accepted.text
            assert accepted.json()["membership"]["role"] == "MEMBER"
            member_id = accepted.json()["membership"]["id"]

            details = client.get(
                f"/api/v1/workspaces/{acme_id}", headers=member_headers
            )
            assert details.status_code == 200
            assert details.json()["role"] == "MEMBER"
            members = client.get(
                f"/api/v1/workspaces/{acme_id}/members", headers=member_headers
            )
            assert members.status_code == 200
            assert {item["role"] for item in members.json()} == {"OWNER", "MEMBER"}
            owner_member_id = next(
                item["id"] for item in members.json() if item["role"] == "OWNER"
            )

            assert (
                client.patch(
                    f"/api/v1/workspaces/{acme_id}",
                    headers=member_headers,
                    json={"name": "Unauthorized rename"},
                ).status_code
                == 403
            )

            promoted = client.patch(
                f"/api/v1/workspaces/{acme_id}/members/{member_id}/role",
                headers=acme_headers,
                json={"role": "ADMIN"},
            )
            assert promoted.status_code == 200
            assert promoted.json()["role"] == "ADMIN"

            # ADMIN may manage settings and invite MEMBER, but never grant roles.
            assert (
                client.patch(
                    f"/api/v1/workspaces/{acme_id}",
                    headers=member_headers,
                    json={"name": "Acme Research and Development"},
                ).status_code
                == 200
            )
            assert (
                client.post(
                    f"/api/v1/workspaces/{acme_id}/invitations",
                    headers=member_headers,
                    json={"email": f"future-{suffix}@example.com", "role": "ADMIN"},
                ).status_code
                == 403
            )
            assert (
                client.patch(
                    f"/api/v1/workspaces/{acme_id}/members/{owner_member_id}/role",
                    headers=member_headers,
                    json={"role": "MEMBER"},
                ).status_code
                == 403
            )
            assert (
                client.delete(
                    f"/api/v1/workspaces/{acme_id}/members/{owner_member_id}",
                    headers=member_headers,
                ).status_code
                == 403
            )
            assert (
                client.delete(
                    f"/api/v1/workspaces/{acme_id}", headers=member_headers
                ).status_code
                == 403
            )

            switched = client.post(
                f"/api/v1/workspaces/{acme_id}/switch", headers=member_headers
            )
            assert switched.status_code == 200
            assert switched.json()["workspace"]["id"] == acme_id
            current = client.get(
                "/api/v1/workspaces/current",
                headers={**member_headers, "X-Workspace-ID": acme_id},
            )
            assert current.status_code == 200
            assert current.json()["role"] == "ADMIN"

            demoted = client.patch(
                f"/api/v1/workspaces/{acme_id}/members/{member_id}/role",
                headers=acme_headers,
                json={"role": "MEMBER"},
            )
            assert demoted.status_code == 200
            removed = client.delete(
                f"/api/v1/workspaces/{acme_id}/members/{member_id}",
                headers=acme_headers,
            )
            assert removed.status_code == 204
            assert (
                client.post(
                    f"/api/v1/workspaces/{acme_id}/switch", headers=member_headers
                ).status_code
                == 404
            )

            assert (
                client.delete(
                    f"/api/v1/workspaces/{globex_id}", headers=globex_headers
                ).status_code
                == 204
            )
            assert (
                client.delete(
                    f"/api/v1/workspaces/{acme_id}", headers=acme_headers
                ).status_code
                == 204
            )
    finally:
        if user_ids:
            asyncio.run(_cleanup(database_url, user_ids))
