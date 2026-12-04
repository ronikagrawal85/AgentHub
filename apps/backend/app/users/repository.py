"""Database access for user identities."""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.users.models import User


class UserRepository:
    """Keep user queries and normalization in the owning module."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    @staticmethod
    def normalize_email(email: str) -> str:
        return email.strip().casefold()

    async def get_by_email(self, email: str) -> User | None:
        return await self.session.scalar(
            select(User).where(User.email == self.normalize_email(email))
        )

    async def get_by_id(self, user_id: uuid.UUID) -> User | None:
        return await self.session.get(User, user_id)

    def add(self, *, email: str, password_hash: str, full_name: str) -> User:
        user = User(
            email=self.normalize_email(email),
            password_hash=password_hash,
            full_name=full_name.strip(),
        )
        self.session.add(user)
        return user
