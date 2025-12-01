from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.core.settings import settings


class Base(DeclarativeBase):
    pass


engine = create_async_engine(settings.database_url, future=True, echo=False)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)


async def _switch_to_fallback() -> None:
    """
    Swap the engine/session maker to the local SQLite fallback when Postgres isn't reachable.
    """
    global engine, SessionLocal
    fallback_url = settings.database_fallback_url or "sqlite+aiosqlite:///./docquery.db"
    engine = create_async_engine(fallback_url, future=True, echo=False)
    SessionLocal = async_sessionmaker(engine, expire_on_commit=False)
    print(f"[db] Falling back to SQLite at {fallback_url}")


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    async with SessionLocal() as session:
        yield session


async def init_db() -> None:
    """
    Create tables on startup for demo purposes.
    If the primary database is unavailable, fall back to SQLite so local/dev runs keep working.
    """
    # Import models so metadata is populated
    from app import models  # noqa: F401

    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
            return
    except Exception:
        # Try a local SQLite fallback instead of crashing the app
        if settings.database_url.startswith("sqlite"):
            raise
        await _switch_to_fallback()
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
