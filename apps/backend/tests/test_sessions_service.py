import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.db import Base
from app.services.sessions import session_service


@pytest_asyncio.fixture
async def db_session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    Session = async_sessionmaker(engine, expire_on_commit=False)
    async with Session() as session:
        yield session
    await engine.dispose()


@pytest.mark.asyncio
async def test_owner_has_access(db_session):
    meta = await session_service.create(db_session, owner_id="owner-1", title="Test")
    assert await session_service.has_access(db_session, meta.id, "owner-1")


@pytest.mark.asyncio
async def test_invite_adds_participant(db_session):
    meta = await session_service.create(db_session, owner_id="owner-2", title="Test Invite")
    await session_service.invite(db_session, meta.id, ["user-1", "user-2"], invited_by="owner-2")
    assert await session_service.has_access(db_session, meta.id, "user-1")
    assert await session_service.has_access(db_session, meta.id, "user-2")
