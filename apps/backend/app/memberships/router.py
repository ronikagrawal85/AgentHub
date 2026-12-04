"""Membership, invitation, and role-management HTTP endpoints."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import CurrentUser
from app.db.session import get_db_session
from app.memberships.dependencies import (
    AuthorizedWorkspace,
    WorkspaceAdmin,
    WorkspaceOwner,
)
from app.memberships.schemas import (
    AcceptedInvitationResponse,
    InvitationAccept,
    InvitationCreate,
    InvitationCreatedResponse,
    InvitationResponse,
    MemberResponse,
    RoleUpdate,
)
from app.memberships.service import (
    InvalidInvitationError,
    MembershipConflictError,
    MembershipPermissionError,
    MembershipService,
)
from app.workspaces.schemas import WorkspaceResponse

router = APIRouter(tags=["memberships"])
Database = Annotated[AsyncSession, Depends(get_db_session)]


def _raise_membership_error(exc: Exception) -> None:
    if isinstance(exc, MembershipPermissionError):
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    if isinstance(exc, MembershipConflictError):
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if isinstance(exc, InvalidInvitationError):
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    raise exc


@router.post(
    "/workspaces/{workspace_id}/invitations",
    response_model=InvitationCreatedResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_invitation(
    payload: InvitationCreate,
    context: WorkspaceAdmin,
    current_user: CurrentUser,
    db: Database,
) -> InvitationCreatedResponse:
    try:
        invitation, raw_token = await MembershipService(db).invite(
            context, current_user, payload
        )
    except (MembershipConflictError, MembershipPermissionError) as exc:
        _raise_membership_error(exc)
    return InvitationCreatedResponse(
        invitation=InvitationResponse.model_validate(invitation),
        invitation_token=raw_token,
    )


@router.post(
    "/invitations/accept",
    response_model=AcceptedInvitationResponse,
)
async def accept_invitation(
    payload: InvitationAccept, current_user: CurrentUser, db: Database
) -> AcceptedInvitationResponse:
    service = MembershipService(db)
    try:
        workspace, member, user = await service.accept(payload.token, current_user)
        response_member = service._member_response(member, user)
    except (InvalidInvitationError, MembershipConflictError) as exc:
        _raise_membership_error(exc)
    return AcceptedInvitationResponse(
        workspace=WorkspaceResponse.model_validate(workspace),
        membership=response_member,
    )


@router.get("/workspaces/{workspace_id}/members", response_model=list[MemberResponse])
async def list_members(
    context: AuthorizedWorkspace, db: Database
) -> list[MemberResponse]:
    return await MembershipService(db).list_members(context.workspace.id)


@router.delete(
    "/workspaces/{workspace_id}/members/{member_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def remove_member(
    member_id: uuid.UUID,
    context: AuthorizedWorkspace,
    current_user: CurrentUser,
    db: Database,
) -> Response:
    try:
        await MembershipService(db).remove_member(context, current_user, member_id)
    except (MembershipConflictError, MembershipPermissionError) as exc:
        _raise_membership_error(exc)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.patch(
    "/workspaces/{workspace_id}/members/{member_id}/role",
    response_model=MemberResponse,
)
async def update_member_role(
    member_id: uuid.UUID,
    payload: RoleUpdate,
    context: WorkspaceOwner,
    db: Database,
) -> MemberResponse:
    service = MembershipService(db)
    try:
        member = await service.update_role(context, member_id, payload.role)
        return await service.member_response(member)
    except (MembershipConflictError, MembershipPermissionError) as exc:
        _raise_membership_error(exc)
    raise AssertionError("Membership error handler must raise")
