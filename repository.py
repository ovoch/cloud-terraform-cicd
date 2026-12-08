from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models import PasswordHistory, Role, User


class AuthRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_role(self, name: str) -> Role | None:
        result = await self.session.execute(select(Role).where(Role.name == name))
        return result.scalar_one_or_none()

    async def ensure_roles(self) -> None:
        for name in ("user", "admin"):
            if not await self.get_role(name):
                self.session.add(Role(name=name))
        await self.session.flush()

    async def get_user_by_id(self, user_id: int) -> User | None:
        result = await self.session.execute(select(User).where(User.id == user_id))
        return result.scalar_one_or_none()

    async def get_user_by_username(self, username: str) -> User | None:
        result = await self.session.execute(select(User).where(User.username == username))
        return result.scalar_one_or_none()

    async def get_user_by_email(self, email: str) -> User | None:
        result = await self.session.execute(select(User).where(User.email == email))
        return result.scalar_one_or_none()

    async def get_user_by_refresh_hash(self, token_hash: str) -> User | None:
        result = await self.session.execute(
            select(User).where(User.refresh_token_hash == token_hash)
        )
        return result.scalar_one_or_none()

    async def create_user(
        self,
        username: str,
        email: str,
        password_hash: str,
        roles: list[Role],
    ) -> User:
        user = User(
            username=username,
            email=email,
            password_hash=password_hash,
            roles=roles,
        )
        self.session.add(user)
        await self.session.flush()
        return user

    async def set_refresh_token(
        self,
        user: User,
        token_hash: str | None,
        expires_at: datetime | None,
    ) -> None:
        user.refresh_token_hash = token_hash
        user.refresh_token_expires_at = expires_at
        await self.session.flush()

    async def set_password(self, user: User, new_password_hash: str) -> None:
        user.password_hash = new_password_hash
        await self.session.flush()

    async def add_password_history(self, user_id: int, password_hash: str) -> None:
        self.session.add(PasswordHistory(user_id=user_id, password_hash=password_hash))
        await self.session.flush()

    async def get_recent_passwords(self, user_id: int, limit: int) -> list[str]:
        stmt = (
            select(PasswordHistory.password_hash)
            .where(PasswordHistory.user_id == user_id)
            .order_by(PasswordHistory.created_at.desc(), PasswordHistory.id.desc())
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
