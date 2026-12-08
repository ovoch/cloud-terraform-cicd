import os

os.environ["TESTING"] = "1"
os.environ.setdefault("JWT_SECRET", "K9x!mP2$vL8qR4#wZ7nB1@cT6yF3^jH5dG0&sA9*eU2")

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from database import Base, async_session, engine
from main import app
from repository import AuthRepository


@pytest.fixture
async def clean_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await conn.execute(
            text("TRUNCATE TABLE password_history, user_roles, users RESTART IDENTITY CASCADE")
        )
    async with async_session() as session:
        await AuthRepository(session).ensure_roles()
        await session.commit()
    yield
    await engine.dispose()


@pytest.fixture
async def client(clean_db):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
