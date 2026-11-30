"""PostgreSQL authentication lifecycle and concurrency coverage."""

import asyncio
import os
import uuid

import pytest
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.auth.models import RefreshToken, Session
from app.auth.security import hash_refresh_token
from app.auth.service import AuthenticationError, AuthenticationService, ClientContext
from app.core.config import Settings
from app.users.models import User


def _database_url() -> str:
    value = os.getenv("AGENTHUB_TEST_DATABASE_URL")
    if value is None:
        pytest.skip("AGENTHUB_TEST_DATABASE_URL is required for integration tests")
    return value


@pytest.mark.integration
def test_authentication_lifecycle_and_refresh_reuse_detection() -> None:
    async def exercise() -> None:
        engine = create_async_engine(_database_url())
        factory = async_sessionmaker(engine, expire_on_commit=False)
        settings = Settings(
            app_env="test", database_url=_database_url(), _env_file=None
        )
        email = f"auth-{uuid.uuid4()}@example.com"
        try:
            async with factory() as db:
                service = AuthenticationService(db, settings)
                user, first = await service.register(
                    email=email,
                    password="correct-horse-battery-staple",
                    full_name="Auth Test",
                    client=ClientContext("pytest", "127.0.0.1"),
                )
                assert await service.login(
                    email=email,
                    password="correct-horse-battery-staple",
                    client=ClientContext(None, None),
                )
                logout_tokens = await service.login(
                    email=email,
                    password="correct-horse-battery-staple",
                    client=ClientContext(None, None),
                )
                await service.logout(logout_tokens.refresh_token)
                logged_out_token = await db.scalar(
                    select(RefreshToken).where(
                        RefreshToken.token_hash
                        == hash_refresh_token(logout_tokens.refresh_token)
                    )
                )
                logged_out_session = await db.get(
                    Session, logged_out_token.session_id if logged_out_token else None
                )
                assert (
                    logged_out_session is not None
                    and logged_out_session.revoked_at is not None
                )
                replacement = await service.rotate(first.refresh_token)
                assert replacement.refresh_token != first.refresh_token

                with pytest.raises(AuthenticationError, match="reuse detected"):
                    await service.rotate(first.refresh_token)

                session = await db.scalar(
                    select(Session)
                    .join(RefreshToken)
                    .where(
                        RefreshToken.token_hash
                        == hash_refresh_token(replacement.refresh_token)
                    )
                )
                assert session is not None and session.revoked_at is not None

                await db.execute(delete(Session).where(Session.user_id == user.id))
                await db.execute(delete(User).where(User.id == user.id))
                await db.commit()
        finally:
            await engine.dispose()

    asyncio.run(exercise())


@pytest.mark.integration
def test_concurrent_refresh_allows_only_one_rotation() -> None:
    async def exercise() -> None:
        engine = create_async_engine(_database_url())
        factory = async_sessionmaker(engine, expire_on_commit=False)
        settings = Settings(
            app_env="test", database_url=_database_url(), _env_file=None
        )
        user_id: uuid.UUID | None = None
        try:
            async with factory() as db:
                service = AuthenticationService(db, settings)
                user, tokens = await service.register(
                    email=f"race-{uuid.uuid4()}@example.com",
                    password="correct-horse-battery-staple",
                    full_name="Race Test",
                    client=ClientContext(None, None),
                )
                user_id = user.id

            async def rotate_once() -> object:
                async with factory() as db:
                    try:
                        return await AuthenticationService(db, settings).rotate(
                            tokens.refresh_token
                        )
                    except AuthenticationError as exc:
                        return exc

            results = await asyncio.gather(rotate_once(), rotate_once())
            assert sum(isinstance(item, AuthenticationError) for item in results) == 1
            assert sum(isinstance(item, TokenResponse) for item in results) == 1
        finally:
            if user_id is not None:
                async with factory() as db:
                    await db.execute(delete(User).where(User.id == user_id))
                    await db.commit()
            await engine.dispose()

    from app.auth.schemas import TokenResponse

    asyncio.run(exercise())
