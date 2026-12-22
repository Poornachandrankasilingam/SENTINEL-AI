"""Async database engine and session lifecycle management."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from backend.core.config import Settings, get_settings
from backend.database.base import Base


def _configure_sqlite_connection(dbapi_connection: Any, _connection_record: Any) -> None:
    """Enable SQLite WAL mode, foreign keys, and busy timeout for safe concurrent access."""
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA synchronous=NORMAL")
    cursor.execute("PRAGMA busy_timeout=5000")
    cursor.close()


class DatabaseManager:
    """Manages SQLAlchemy async engine and sessions for SQLite and PostgreSQL."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.database_url = self.settings.resolved_database_url
        self.is_sqlite = self.database_url.startswith("sqlite")

        engine_kwargs: dict[str, Any] = {
            "echo": self.settings.db_echo,
            "future": True,
        }
        if self.is_sqlite:
            engine_kwargs["connect_args"] = {"timeout": 30}
        else:
            engine_kwargs.update({"pool_pre_ping": True, "pool_size": 10, "max_overflow": 20})

        self.engine: AsyncEngine = create_async_engine(self.database_url, **engine_kwargs)
        if self.is_sqlite:
            event.listen(self.engine.sync_engine, "connect", _configure_sqlite_connection)

        self.session_factory = async_sessionmaker(
            bind=self.engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
        )

    async def create_tables(self) -> None:
        """Create schema tables if not already migrated."""
        import backend.models.entities  # noqa: F401

        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    async def check_health(self) -> bool:
        """Execute a lightweight connectivity query."""
        async with self.session_factory() as session:
            await session.execute(text("SELECT 1"))
        return True

    async def dispose(self) -> None:
        """Close all pooled connections cleanly on shutdown."""
        await self.engine.dispose()

    async def session(self) -> AsyncIterator[AsyncSession]:
        """Yield an async database session."""
        async with self.session_factory() as session:
            yield session


_db_manager: DatabaseManager | None = None


def get_db_manager() -> DatabaseManager:
    """Return process-wide DatabaseManager instance."""
    global _db_manager
    if _db_manager is None:
        _db_manager = DatabaseManager()
    return _db_manager


def reset_db_manager(settings: Settings | None = None) -> DatabaseManager:
    """Reset DatabaseManager (used in tests or after restore)."""
    global _db_manager
    _db_manager = DatabaseManager(settings=settings)
    return _db_manager


async def get_db_session() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency yielding an AsyncSession."""
    manager = get_db_manager()
    async with manager.session_factory() as session:
        yield session
