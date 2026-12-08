from fastapi import APIRouter, Depends, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from schemas import (
    ChangePasswordRequest,
    MessageResponse,
    RefreshRequest,
    SigninRequest,
    SignupRequest,
    TokenPairResponse,
    UserResponse,
)
from security import AppError
from service import AuthService

bearer_scheme = HTTPBearer(auto_error=False)

auth_router = APIRouter(prefix="/api/auth", tags=["Auth"])
test_router = APIRouter(prefix="/api/test", tags=["Test"])


def require_admin(request: Request) -> dict:
    user = request.state.user
    if "admin" not in user.get("roles", []):
        raise AppError(403, "FORBIDDEN", "Admin role is required")
    return user


@auth_router.post("/signup", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def signup(body: SignupRequest, db: AsyncSession = Depends(get_db)):
    return await AuthService(db).signup(body.username, body.email, body.password)


@auth_router.post("/signin", response_model=TokenPairResponse)
async def signin(body: SigninRequest, db: AsyncSession = Depends(get_db)):
    return await AuthService(db).signin(body.username, body.password)


@auth_router.post("/refresh", response_model=TokenPairResponse)
async def refresh(body: RefreshRequest, db: AsyncSession = Depends(get_db)):
    return await AuthService(db).refresh(body.refresh_token)


@auth_router.post("/logout", response_model=MessageResponse)
async def logout(
    request: Request,
    db: AsyncSession = Depends(get_db),
    _: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
):
    await AuthService(db).logout(int(request.state.user["sub"]))
    return MessageResponse(message="Logged out successfully")


@auth_router.post("/change-password", response_model=MessageResponse)
async def change_password(
    body: ChangePasswordRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    _: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
):
    await AuthService(db).change_password(
        int(request.state.user["sub"]),
        body.current_password,
        body.new_password,
    )
    return MessageResponse(message="Password changed successfully. Please sign in again.")


@test_router.get("/all")
async def public_content():
    return {"message": "Public content: accessible without token"}


@test_router.get("/user")
async def user_content(
    request: Request,
    _: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
):
    user = request.state.user
    return {
        "message": f"Protected user area for {user['username']}",
        "user_id": user["sub"],
        "roles": user["roles"],
    }


@test_router.get("/admin")
async def admin_content(
    user: dict = Depends(require_admin),
    _: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
):
    return {
        "message": f"Protected admin area for {user['username']}",
        "user_id": user["sub"],
        "roles": user["roles"],
    }
