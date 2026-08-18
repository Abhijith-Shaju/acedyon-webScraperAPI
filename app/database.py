"""
app/database.py

Async SQLite engine + session factory.
DATABASE_URL env var lets tests swap in any SQLite path without patching.

Engine is created lazily (on first call to get_engine) so test fixtures
can set DATABASE_URL before the engine is instantiated.

init_db() is synchronous — it uses a plain sqlite3/SQLAlchemy sync engine
to create tables. This avoids greenlet/event-loop interference that occurs
when mixing async aiosqlite with SQLAlchemy's async create_all in tests.
"""
import os
from contextlib import asynccontextmanager
from typing import AsyncGenerator, Optional

from sqlmodel import SQLModel, create_engine
from sqlmodel.ext.asyncio.session import AsyncSession
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncEngine

_async_engine: Optional[AsyncEngine] = None
_SessionLocal: Optional[async_sessionmaker] = None


def _get_db_url() -> str:
    return os.getenv("DATABASE_URL", "sqlite+aiosqlite:///./jobs.db")


def get_engine() -> AsyncEngine:
    """Lazily create the async engine so DATABASE_URL is read at first use."""
    global _async_engine, _SessionLocal
    if _async_engine is None or _SessionLocal is None:
        url = _get_db_url()
        _async_engine = create_async_engine(
            url,
            echo=False,
            connect_args={"check_same_thread": False},
        )
        _SessionLocal = async_sessionmaker(
            bind=_async_engine,
            class_=AsyncSession,
            expire_on_commit=False,
        )
    return _async_engine


def init_db() -> None:
    """
    Create all tables synchronously.

    We intentionally use a sync engine here because SQLModel's
    metadata.create_all requires a synchronous connection, and
    doing this via the async engine's run_sync can create tables
    in a separate greenlet/connection that isn't visible to subsequent
    async sessions in test environments.

    NOTE: models must be imported before this call so SQLModel.metadata
    has the table definitions registered.
    """
    # Import models to ensure their SQLModel table definitions
    # are registered on SQLModel.metadata before create_all is called.
    from app.models import JobListing  # noqa: F401

    # Convert async URL to sync: "sqlite+aiosqlite:///..." -> "sqlite:///..."
    async_url = _get_db_url()
    sync_url = async_url.replace("sqlite+aiosqlite", "sqlite")

    sync_engine = create_engine(sync_url, echo=False)
    SQLModel.metadata.create_all(sync_engine)
    sync_engine.dispose()

    # Warm up the async engine cache
    get_engine()


@asynccontextmanager
async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """Async context manager yielding a DB session."""
    get_engine()  # ensure engine + SessionLocal are initialised
    async with _SessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
