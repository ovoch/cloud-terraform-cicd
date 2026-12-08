import logging
import time
from collections import defaultdict
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.middleware.base import BaseHTTPMiddleware
# test
from database import (
    ADMIN_EMAIL,
    ADMIN_PASSWORD,
    ADMIN_USERNAME,
    APP_ENV,
    APP_VERSION,
    Base,
    async_session,
    engine,
    get_db,
)
from repository import AuthRepository
from routes import auth_router, test_router
from security import AppError, JWTAuthMiddleware, hash_password

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("lab5.auth")


class MetricsStore:
    def __init__(self) -> None:
        self.started_at = time.monotonic()
        self.total_requests = 0
        self.total_latency_ms = 0.0
        self.errors_4xx = 0
        self.errors_5xx = 0
        self.status_codes: dict[str, int] = defaultdict(int)
        self.paths: dict[str, int] = defaultdict(int)

    def record(self, path: str, status_code: int, latency_ms: float) -> None:
        self.total_requests += 1
        self.total_latency_ms += latency_ms
        self.status_codes[str(status_code)] += 1
        self.paths[path] += 1
        if 400 <= status_code < 500:
            self.errors_4xx += 1
        elif status_code >= 500:
            self.errors_5xx += 1

    def snapshot(self) -> dict:
        avg_latency = (
            round(self.total_latency_ms / self.total_requests, 2)
            if self.total_requests > 0
            else 0.0
        )
        return {
            "app_version": APP_VERSION,
            "app_env": APP_ENV,
            "uptime_seconds": round(time.monotonic() - self.started_at, 2),
            "total_requests": self.total_requests,
            "errors_4xx": self.errors_4xx,
            "errors_5xx": self.errors_5xx,
            "avg_latency_ms": avg_latency,
            "status_codes": dict(self.status_codes),
            "paths": dict(self.paths),
        }


metrics_store = MetricsStore()


class MetricsMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        start = time.perf_counter()
        response = await call_next(request)
        latency_ms = (time.perf_counter() - start) * 1000
        metrics_store.record(request.url.path, response.status_code, latency_ms)
        logger.info(
            "%s %s -> %s (%.2f ms)",
            request.method,
            request.url.path,
            response.status_code,
            latency_ms,
        )
        return response


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with async_session() as session:
        repo = AuthRepository(session)
        await repo.ensure_roles()

        if ADMIN_USERNAME and ADMIN_EMAIL and ADMIN_PASSWORD:
            if not await repo.get_user_by_username(ADMIN_USERNAME):
                user_role = await repo.get_role("user")
                admin_role = await repo.get_role("admin")
                pwd_hash = hash_password(ADMIN_PASSWORD)
                admin = await repo.create_user(
                    ADMIN_USERNAME,
                    ADMIN_EMAIL,
                    pwd_hash,
                    [r for r in (user_role, admin_role) if r is not None],
                )
                await repo.add_password_history(admin.id, pwd_hash)

        await session.commit()

    yield


app = FastAPI(title="Lab 5 - JWT Auth CI/CD (Variant 15)", version=APP_VERSION, lifespan=lifespan)

app.add_middleware(JWTAuthMiddleware)
app.add_middleware(MetricsMiddleware)
app.include_router(auth_router)
app.include_router(test_router)


@app.exception_handler(AppError)
async def app_error_handler(request: Request, exc: AppError):
    return JSONResponse(
        status_code=exc.status_code,
        content={"code": exc.code, "detail": exc.detail},
    )


@app.get("/health", tags=["Monitoring"])
async def health_check(db: AsyncSession = Depends(get_db)):
    try:
        await db.execute(text("SELECT 1"))
        return {
            "status": "ok",
            "db": "connected",
            "app_version": APP_VERSION,
            "app_env": APP_ENV,
        }
    except Exception:
        return JSONResponse(
            status_code=503,
            content={
                "status": "degraded",
                "db": "disconnected",
                "app_version": APP_VERSION,
                "app_env": APP_ENV,
            },
        )


@app.get("/metrics", tags=["Monitoring"])
async def get_metrics():
    return metrics_store.snapshot()
