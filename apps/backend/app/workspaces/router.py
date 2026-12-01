"""Workspace lifecycle and context HTTP endpoints."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import CurrentUser
from app.db.session import get_db_session
from app.memberships.dependencies import (
    AuthorizedWorkspace,
    HeaderWorkspace,
    WorkspaceAdmin,
    WorkspaceOwner,
)
from app.workspaces.schemas import (
    WorkspaceContextResponse,
    WorkspaceCreate,
    WorkspaceResponse,
    WorkspaceUpdate,
    WorkspaceWithRole,
)
from app.workspaces.service import WorkspaceConflictError, WorkspaceService

router = APIRouter(prefix="/workspaces", tags=["workspaces"])
Database = Annotated[AsyncSession, Depends(get_db_session)]


def _context_response(context: AuthorizedWorkspace) -> WorkspaceContextResponse:
    return WorkspaceContextResponse(
        workspace=WorkspaceResponse.model_validate(context.workspace),
        role=context.membership.role,
    )


@router.post("", response_model=WorkspaceResponse, status_code=status.HTTP_201_CREATED)
async def create_workspace(
    payload: WorkspaceCreate, current_user: CurrentUser, db: Database
) -> WorkspaceResponse:
    try:
        workspace = await WorkspaceService(db).create(payload, current_user)
    except WorkspaceConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return WorkspaceResponse.model_validate(workspace)


@router.get("", response_model=list[WorkspaceWithRole])
async def list_workspaces(
    current_user: CurrentUser, db: Database
) -> list[WorkspaceWithRole]:
    rows = await WorkspaceService(db).list_for_user(current_user)
    return [
        WorkspaceWithRole(
            **WorkspaceResponse.model_validate(workspace).model_dump(), role=role
        )
        for workspace, role in rows
    ]


@router.get("/current", response_model=WorkspaceContextResponse)
async def current_workspace(context: HeaderWorkspace) -> WorkspaceContextResponse:
    return _context_response(context)


@router.post("/{workspace_id}/switch", response_model=WorkspaceContextResponse)
async def switch_workspace(context: AuthorizedWorkspace) -> WorkspaceContextResponse:
    return _context_response(context)


@router.get("/{workspace_id}", response_model=WorkspaceContextResponse)
async def workspace_details(context: AuthorizedWorkspace) -> WorkspaceContextResponse:
    return _context_response(context)


@router.patch("/{workspace_id}", response_model=WorkspaceResponse)
async def update_workspace(
    payload: WorkspaceUpdate, context: WorkspaceAdmin, db: Database
) -> WorkspaceResponse:
    try:
        workspace = await WorkspaceService(db).update(context.workspace, payload)
    except WorkspaceConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return WorkspaceResponse.model_validate(workspace)


@router.delete("/{workspace_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_workspace(
    workspace_id: uuid.UUID, context: WorkspaceOwner, db: Database
) -> Response:
    await WorkspaceService(db).delete(context.workspace.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
