"""Transactional membership and invitation workflows."""

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.memberships.dependencies import WorkspaceContext
from app.memberships.models import (
    Invitation,
    InvitationStatus,
    WorkspaceMember,
    WorkspaceRole,
)
from app.memberships.schemas import InvitationCreate, MemberResponse
from app.users.models import User
from app.users.repository import UserRepository
from app.workspaces.models import Workspace


class MembershipConflictError(Exception):
    """The requested membership state already exists or conflicts."""


class MembershipPermissionError(Exception):
    """The caller's workspace role cannot perform the operation."""


class InvalidInvitationError(Exception):
    """An invitation is invalid, expired, consumed, or belongs to another user."""


def hash_invitation_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class MembershipService:
    INVITATION_LIFETIME = timedelta(days=7)

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def list_members(self, workspace_id: uuid.UUID) -> list[MemberResponse]:
        rows = await self.db.execute(
            select(WorkspaceMember, User)
            .join(User, User.id == WorkspaceMember.user_id)
            .where(WorkspaceMember.workspace_id == workspace_id)
            .order_by(User.full_name, User.id)
        )
        return [self._member_response(member, user) for member, user in rows.all()]

    async def invite(
        self,
        context: WorkspaceContext,
        inviter: User,
        payload: InvitationCreate,
    ) -> tuple[Invitation, str]:
        if payload.role is WorkspaceRole.OWNER:
            raise MembershipPermissionError("The OWNER role cannot be invited")
        if (
            context.membership.role is WorkspaceRole.ADMIN
            and payload.role is not WorkspaceRole.MEMBER
        ):
            raise MembershipPermissionError("Admins may only invite members")

        normalized_email = UserRepository.normalize_email(str(payload.email))
        existing_member = await self.db.scalar(
            select(WorkspaceMember)
            .join(User, User.id == WorkspaceMember.user_id)
            .where(
                WorkspaceMember.workspace_id == context.workspace.id,
                User.email == normalized_email,
            )
        )
        if existing_member is not None:
            raise MembershipConflictError("User is already a workspace member")

        raw_token = secrets.token_urlsafe(48)
        invitation = Invitation(
            workspace_id=context.workspace.id,
            invited_by=inviter.id,
            email=normalized_email,
            role=payload.role,
            token_hash=hash_invitation_token(raw_token),
            status=InvitationStatus.PENDING,
            expires_at=datetime.now(UTC) + self.INVITATION_LIFETIME,
        )
        self.db.add(invitation)
        try:
            await self.db.commit()
        except IntegrityError as exc:
            await self.db.rollback()
            raise MembershipConflictError(
                "A pending invitation already exists for this email"
            ) from exc
        await self.db.refresh(invitation)
        return invitation, raw_token

    async def accept(
        self, token: str, user: User
    ) -> tuple[Workspace, WorkspaceMember, User]:
        now = datetime.now(UTC)
        invitation = await self.db.scalar(
            select(Invitation)
            .where(Invitation.token_hash == hash_invitation_token(token))
            .with_for_update()
        )
        if (
            invitation is None
            or invitation.status is not InvitationStatus.PENDING
            or invitation.expires_at <= now
            or invitation.email != UserRepository.normalize_email(user.email)
        ):
            raise InvalidInvitationError("Invitation is invalid or expired")
        existing = await self.db.scalar(
            select(WorkspaceMember).where(
                WorkspaceMember.workspace_id == invitation.workspace_id,
                WorkspaceMember.user_id == user.id,
            )
        )
        if existing is not None:
            raise MembershipConflictError("User is already a workspace member")

        member = WorkspaceMember(
            workspace_id=invitation.workspace_id,
            user_id=user.id,
            role=invitation.role,
        )
        self.db.add(member)
        invitation.status = InvitationStatus.ACCEPTED
        invitation.accepted_at = now
        try:
            await self.db.commit()
        except IntegrityError as exc:
            await self.db.rollback()
            raise MembershipConflictError("Invitation could not be accepted") from exc
        await self.db.refresh(member)
        workspace = await self.db.get(Workspace, invitation.workspace_id)
        if workspace is None:  # Defensive: the row lock should make this unreachable.
            raise InvalidInvitationError("Invitation is invalid or expired")
        return workspace, member, user

    async def update_role(
        self,
        context: WorkspaceContext,
        member_id: uuid.UUID,
        role: WorkspaceRole,
    ) -> WorkspaceMember:
        member = await self._locked_member(context.workspace.id, member_id)
        if member is None:
            raise MembershipConflictError("Workspace member not found")
        if member.role is WorkspaceRole.OWNER:
            raise MembershipPermissionError("The workspace owner cannot be demoted")
        if role is WorkspaceRole.OWNER:
            raise MembershipPermissionError("Ownership transfer is not supported")
        member.role = role
        await self.db.commit()
        await self.db.refresh(member)
        return member

    async def remove_member(
        self,
        context: WorkspaceContext,
        current_user: User,
        member_id: uuid.UUID,
    ) -> None:
        member = await self._locked_member(context.workspace.id, member_id)
        if member is None:
            raise MembershipConflictError("Workspace member not found")
        if member.role is WorkspaceRole.OWNER:
            raise MembershipPermissionError("The workspace owner cannot be removed")

        removing_self = member.user_id == current_user.id
        allowed_by_role = context.membership.role is WorkspaceRole.OWNER or (
            context.membership.role is WorkspaceRole.ADMIN
            and member.role is WorkspaceRole.MEMBER
        )
        if not removing_self and not allowed_by_role:
            raise MembershipPermissionError(
                "Insufficient permissions to remove this member"
            )
        await self.db.delete(member)
        await self.db.commit()

    async def member_response(self, member: WorkspaceMember) -> MemberResponse:
        user = await self.db.get(User, member.user_id)
        if user is None:
            raise MembershipConflictError("Workspace member not found")
        return self._member_response(member, user)

    async def _locked_member(
        self, workspace_id: uuid.UUID, member_id: uuid.UUID
    ) -> WorkspaceMember | None:
        return await self.db.scalar(
            select(WorkspaceMember)
            .where(
                WorkspaceMember.id == member_id,
                WorkspaceMember.workspace_id == workspace_id,
            )
            .with_for_update()
        )

    @staticmethod
    def _member_response(member: WorkspaceMember, user: User) -> MemberResponse:
        return MemberResponse(
            id=member.id,
            user_id=user.id,
            email=user.email,
            full_name=user.full_name,
            role=member.role,
            joined_at=member.created_at,
        )
