"""Deterministic workspace and membership contract tests."""

from pydantic import ValidationError

from app.memberships.service import hash_invitation_token
from app.workspaces.schemas import WorkspaceCreate, WorkspaceUpdate


def test_workspace_slug_rejects_noncanonical_tenant_identifier() -> None:
    try:
        WorkspaceCreate(name="Acme", slug="Acme Internal")
    except ValidationError as exc:
        assert "slug" in str(exc)
    else:
        raise AssertionError("Invalid workspace slug was accepted")


def test_workspace_update_requires_an_explicit_change() -> None:
    try:
        WorkspaceUpdate()
    except ValidationError as exc:
        assert "At least one workspace field" in str(exc)
    else:
        raise AssertionError("Empty workspace update was accepted")


def test_invitation_token_hash_is_deterministic_and_one_way() -> None:
    raw_token = "fictional-invitation-token-with-sufficient-length"
    digest = hash_invitation_token(raw_token)

    assert len(digest) == 64
    assert digest == hash_invitation_token(raw_token)
    assert raw_token not in digest
