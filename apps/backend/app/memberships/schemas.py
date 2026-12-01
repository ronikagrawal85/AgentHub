"""Membership and invitation API contracts."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.memberships.models import InvitationStatus, WorkspaceRole
from app.workspaces.schemas import WorkspaceResponse


class InvitationCreate(BaseModel):
    email: EmailStr
    role: WorkspaceRole = WorkspaceRole.MEMBER


class InvitationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    invited_by: uuid.UUID
    email: EmailStr
    role: WorkspaceRole
    status: InvitationStatus
    expires_at: datetime
    accepted_at: datetime | None
    created_at: datetime


class InvitationCreatedResponse(BaseModel):
    invitation: InvitationResponse
    invitation_token: str


class InvitationAccept(BaseModel):
    token: str = Field(min_length=32, max_length=512)


class MemberResponse(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    email: EmailStr
    full_name: str
    role: WorkspaceRole
    joined_at: datetime


class RoleUpdate(BaseModel):
    role: WorkspaceRole


class AcceptedInvitationResponse(BaseModel):
    workspace: WorkspaceResponse
    membership: MemberResponse
