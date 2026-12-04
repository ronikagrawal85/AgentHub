"""Authentication workflows and transactional session rules."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import RefreshToken, Session
from app.auth.schemas import TokenResponse
from app.auth.security import (
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)
from app.core.config import Settings
from app.users.models import User
from app.users.repository import UserRepository


class AuthenticationError(Exception):
    """Expected authentication failure safe to expose as an HTTP 401."""


class DuplicateEmailError(Exception):
    """Registration attempted with an existing normalized email."""


@dataclass(frozen=True)
class ClientContext:
    user_agent: str | None
    ip_address: str | None


class AuthenticationService:
    def __init__(self, db: AsyncSession, settings: Settings) -> None:
        self.db = db
        self.settings = settings
        self.users = UserRepository(db)

    async def register(
        self, *, email: str, password: str, full_name: str, client: ClientContext
    ) -> tuple[User, TokenResponse]:
        if await self.users.get_by_email(email):
            raise DuplicateEmailError
        user = self.users.add(
            email=email, password_hash=hash_password(password), full_name=full_name
        )
        try:
            await self.db.flush()
            tokens = await self._create_session(user, client)
            await self.db.commit()
        except IntegrityError as exc:
            await self.db.rollback()
            raise DuplicateEmailError from exc
        await self.db.refresh(user)
        return user, tokens

    async def login(
        self, *, email: str, password: str, client: ClientContext
    ) -> TokenResponse:
        user = await self.users.get_by_email(email)
        if user is None or not verify_password(password, user.password_hash):
            raise AuthenticationError("Invalid email or password")
        if not user.is_active:
            raise AuthenticationError("Account is inactive")
        tokens = await self._create_session(user, client)
        await self.db.commit()
        return tokens

    async def _create_session(self, user: User, client: ClientContext) -> TokenResponse:
        now = datetime.now(UTC)
        expires_at = now + timedelta(days=self.settings.refresh_token_days)
        session = Session(
            user_id=user.id,
            user_agent=client.user_agent,
            ip_address=client.ip_address,
            expires_at=expires_at,
            last_used_at=now,
        )
        self.db.add(session)
        await self.db.flush()
        return await self._issue_tokens(user.id, session, expires_at)

    async def _issue_tokens(
        self, user_id: uuid.UUID, session: Session, expires_at: datetime
    ) -> TokenResponse:
        raw_refresh = generate_refresh_token()
        self.db.add(
            RefreshToken(
                session_id=session.id,
                token_hash=hash_refresh_token(raw_refresh),
                expires_at=expires_at,
            )
        )
        access, expires_in = create_access_token(
            user_id=user_id, session_id=session.id, settings=self.settings
        )
        return TokenResponse(
            access_token=access,
            refresh_token=raw_refresh,
            expires_in=expires_in,
        )

    async def rotate(self, raw_token: str) -> TokenResponse:
        now = datetime.now(UTC)
        token = await self.db.scalar(
            select(RefreshToken)
            .where(RefreshToken.token_hash == hash_refresh_token(raw_token))
            .with_for_update()
        )
        if token is None:
            raise AuthenticationError("Invalid refresh token")
        session = await self.db.scalar(
            select(Session).where(Session.id == token.session_id).with_for_update()
        )
        if session is None:
            raise AuthenticationError("Invalid refresh token")
        if token.used_at is not None:
            await self._revoke_session(session, now)
            await self.db.commit()
            raise AuthenticationError("Refresh token reuse detected")
        if (
            token.revoked_at is not None
            or token.expires_at <= now
            or session.revoked_at is not None
            or session.expires_at <= now
        ):
            raise AuthenticationError("Refresh token is expired or revoked")

        token.used_at = now
        session.last_used_at = now
        replacement = await self._issue_tokens(
            session.user_id, session, session.expires_at
        )
        await self.db.flush()
        replacement_row = await self.db.scalar(
            select(RefreshToken).where(
                RefreshToken.token_hash == hash_refresh_token(replacement.refresh_token)
            )
        )
        token.replaced_by_id = replacement_row.id if replacement_row else None
        await self.db.commit()
        return replacement

    async def logout(self, raw_token: str) -> None:
        token = await self.db.scalar(
            select(RefreshToken).where(
                RefreshToken.token_hash == hash_refresh_token(raw_token)
            )
        )
        if token is None:
            return
        session = await self.db.get(Session, token.session_id)
        if session is not None and session.revoked_at is None:
            await self._revoke_session(session, datetime.now(UTC))
            await self.db.commit()

    async def _revoke_session(self, session: Session, now: datetime) -> None:
        session.revoked_at = now
        await self.db.execute(
            update(RefreshToken)
            .where(
                RefreshToken.session_id == session.id,
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
