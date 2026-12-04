"""Reusable tenant authorization and role dependencies."""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import CurrentUser
from app.db.session import get_db_session
from app.memberships.models import WorkspaceMember, WorkspaceRole
from app.workspaces.models import Workspace


@dataclass(frozen=True)
class WorkspaceContext:
    workspace: Workspace
    membership: WorkspaceMember


async def _load_context(
    workspace_id: uuid.UUID, user_id: uuid.UUID, db: AsyncSession
) -> WorkspaceContext:
    row = (
        await db.execute(
            select(Workspace, WorkspaceMember)
            .join(WorkspaceMember, WorkspaceMember.workspace_id == Workspace.id)
            .where(
                Workspace.id == workspace_id,
                WorkspaceMember.user_id == user_id,
            )
        )
    ).one_or_none()
    if row is None:
        # Do not disclose whether a workspace exists to a non-member.
        raise HTTPException(status_code=404, detail="Workspace not found")
    workspace, membership = row
    return WorkspaceContext(workspace=workspace, membership=membership)


async def get_authorized_workspace(
    workspace_id: uuid.UUID,
    current_user: CurrentUser,
    db: Annotated[AsyncSession, Depends(get_db_session)],
) -> WorkspaceContext:
    return await _load_context(workspace_id, current_user.id, db)


async def get_header_workspace_context(
    current_user: CurrentUser,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    workspace_id: Annotated[uuid.UUID, Header(alias="X-Workspace-ID")],
) -> WorkspaceContext:
    return await _load_context(workspace_id, current_user.id, db)


def require_workspace_roles(
    *roles: WorkspaceRole,
) -> Callable[..., WorkspaceContext]:
    async def dependency(
        context: Annotated[WorkspaceContext, Depends(get_authorized_workspace)],
    ) -> WorkspaceContext:
        if context.membership.role not in roles:
            raise HTTPException(
                status_code=403,
                detail="Insufficient workspace permissions",
            )
        return context

    return dependency


AuthorizedWorkspace = Annotated[WorkspaceContext, Depends(get_authorized_workspace)]
HeaderWorkspace = Annotated[WorkspaceContext, Depends(get_header_workspace_context)]
WorkspaceAdmin = Annotated[
    WorkspaceContext,
    Depends(require_workspace_roles(WorkspaceRole.OWNER, WorkspaceRole.ADMIN)),
]
WorkspaceOwner = Annotated[
    WorkspaceContext,
    Depends(require_workspace_roles(WorkspaceRole.OWNER)),
]
