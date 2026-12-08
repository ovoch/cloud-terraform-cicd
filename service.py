from datetime import datetime, timedelta, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from database import PASSWORD_HISTORY_LIMIT, REFRESH_TOKEN_EXPIRE_DAYS
from models import User
from repository import AuthRepository
from schemas import TokenPairResponse, UserResponse
from security import (
    AppError,
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)


class AuthService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.repo = AuthRepository(session)

    async def _issue_token_pair(self, user: User) -> TokenPairResponse:
        roles = [role.name for role in user.roles]
        access_token = create_access_token(user.id, user.username, roles)
        refresh_token = generate_refresh_token()
        expires_at = datetime.now(timezone.utc) + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)

        await self.repo.set_refresh_token(user, hash_refresh_token(refresh_token), expires_at)
        await self.session.commit()
        return TokenPairResponse(access_token=access_token, refresh_token=refresh_token)

    async def signup(self, username: str, email: str, password: str) -> UserResponse:
        if await self.repo.get_user_by_username(username):
            raise AppError(409, "USERNAME_TAKEN", "Username is already in use")
        if await self.repo.get_user_by_email(email):
            raise AppError(409, "EMAIL_TAKEN", "Email is already in use")

        user_role = await self.repo.get_role("user")
        if not user_role:
            raise AppError(500, "ROLE_MISSING", "Default role 'user' not found")

        pwd_hash = hash_password(password)
        user = await self.repo.create_user(username, email, pwd_hash, [user_role])
        await self.repo.add_password_history(user.id, pwd_hash)
        await self.session.commit()

        return UserResponse(
            id=user.id,
            username=user.username,
            email=user.email,
            roles=[role.name for role in user.roles],
        )

    async def signin(self, username: str, password: str) -> TokenPairResponse:
        user = await self.repo.get_user_by_username(username)
        if not user or not verify_password(password, user.password_hash):
            raise AppError(401, "INVALID_CREDENTIALS", "Invalid username or password")

        return await self._issue_token_pair(user)

    async def refresh(self, refresh_token: str) -> TokenPairResponse:
        user = await self.repo.get_user_by_refresh_hash(hash_refresh_token(refresh_token))
        if not user or not user.refresh_token_expires_at:
            raise AppError(401, "REFRESH_TOKEN_INVALID", "Refresh token is invalid or already used")

        if user.refresh_token_expires_at <= datetime.now(timezone.utc):
            await self.repo.set_refresh_token(user, None, None)
            await self.session.commit()
            raise AppError(401, "REFRESH_TOKEN_EXPIRED", "Refresh token has expired, please sign in again")

        return await self._issue_token_pair(user)

    async def logout(self, user_id: int) -> None:
        user = await self.repo.get_user_by_id(user_id)
        if not user:
            raise AppError(401, "USER_NOT_FOUND", "User does not exist")

        await self.repo.set_refresh_token(user, None, None)
        await self.session.commit()

    async def change_password(self, user_id: int, current_password: str, new_password: str) -> None:
        user = await self.repo.get_user_by_id(user_id)
        if not user:
            raise AppError(401, "USER_NOT_FOUND", "User does not exist")

        if not verify_password(current_password, user.password_hash):
            raise AppError(401, "INVALID_PASSWORD", "Current password is incorrect")

        recent_hashes = await self.repo.get_recent_passwords(user.id, PASSWORD_HISTORY_LIMIT)
        for old_hash in recent_hashes:
            if verify_password(new_password, old_hash):
                raise AppError(
                    400,
                    "PASSWORD_REUSED",
                    f"New password must not match any of the last {PASSWORD_HISTORY_LIMIT} passwords",
                )

        new_hash = hash_password(new_password)
        await self.repo.set_password(user, new_hash)
        await self.repo.add_password_history(user.id, new_hash)
        await self.repo.set_refresh_token(user, None, None)
        await self.session.commit()
