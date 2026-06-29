"""Async SQLAlchemy engine + session management.

Defaults to SQLite (aiosqlite) so the app runs with no external database; point
DATABASE_URL at Postgres (asyncpg) for production.

Schema management: Alembic migrations are the source of truth in production
(`alembic upgrade head` — see migrations/). init_db() uses create_all as a
convenience for local dev, tests, and first boot; it is a no-op against an
already-migrated database."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from ..config import get_settings
from ..observability.logging import get_logger
from .models import Base

log = get_logger(__name__)

_engine = None
_sessionmaker: async_sessionmaker[AsyncSession] | None = None


def _ensure_engine() -> None:
    global _engine, _sessionmaker
    if _engine is None:
        url = get_settings().database_url
        _engine = create_async_engine(url, future=True)
        _sessionmaker = async_sessionmaker(_engine, expire_on_commit=False)
        log.info("db_engine_created", url=url.split("@")[-1])


async def init_db() -> None:
    _ensure_engine()
    assert _engine is not None
    async with _engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    log.info("db_initialized")


@asynccontextmanager
async def get_session() -> AsyncIterator[AsyncSession]:
    _ensure_engine()
    assert _sessionmaker is not None
    async with _sessionmaker() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
