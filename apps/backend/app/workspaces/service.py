"""Transactional workspace lifecycle workflows."""

import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.memberships.models import WorkspaceMember, WorkspaceRole
from app.users.models import User
from app.workspaces.models import Workspace
from app.workspaces.schemas import WorkspaceCreate, WorkspaceUpdate


class WorkspaceConflictError(Exception):
    """A workspace violates a uniqueness constraint."""


class WorkspaceService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def create(self, payload: WorkspaceCreate, user: User) -> Workspace:
        workspace = Workspace(
            name=payload.name.strip(),
            slug=payload.slug,
            description=payload.description.strip() if payload.description else None,
            created_by=user.id,
        )
        self.db.add(workspace)
        try:
            await self.db.flush()
            self.db.add(
                WorkspaceMember(
                    workspace_id=workspace.id,
                    user_id=user.id,
                    role=WorkspaceRole.OWNER,
                )
            )
            await self.db.commit()
        except IntegrityError as exc:
            await self.db.rollback()
            raise WorkspaceConflictError("Workspace slug is already in use") from exc
        await self.db.refresh(workspace)
        return workspace

    async def list_for_user(self, user: User) -> list[tuple[Workspace, WorkspaceRole]]:
        rows = await self.db.execute(
            select(Workspace, WorkspaceMember.role)
            .join(WorkspaceMember, WorkspaceMember.workspace_id == Workspace.id)
            .where(WorkspaceMember.user_id == user.id)
            .order_by(Workspace.name, Workspace.id)
        )
        return [(workspace, role) for workspace, role in rows.all()]

    async def update(self, workspace: Workspace, payload: WorkspaceUpdate) -> Workspace:
        changes = payload.model_dump(exclude_unset=True)
        if "name" in changes:
            changes["name"] = changes["name"].strip()
        if changes.get("description"):
            changes["description"] = changes["description"].strip()
        for field, value in changes.items():
            setattr(workspace, field, value)
        try:
            await self.db.commit()
        except IntegrityError as exc:
            await self.db.rollback()
            raise WorkspaceConflictError("Workspace slug is already in use") from exc
        await self.db.refresh(workspace)
        return workspace

    async def delete(self, workspace_id: uuid.UUID) -> None:
        workspace = await self.db.get(Workspace, workspace_id)
        if workspace is not None:
            await self.db.delete(workspace)
            await self.db.commit()
