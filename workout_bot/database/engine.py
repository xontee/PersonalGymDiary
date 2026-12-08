"""Асинхронный движок SQLAlchemy для SQLite."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from .models import Base


class Database:
    """Обёртка над движком и фабрикой сессий SQLAlchemy."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        url = f"sqlite+aiosqlite:///{self.path}"
        self._engine: AsyncEngine = create_async_engine(url, poolclass=NullPool)
        self._sessionmaker = async_sessionmaker(
            self._engine, expire_on_commit=False, class_=AsyncSession
        )

    async def init(self) -> None:
        """Создаёт таблицы, если их нет.

        Полные миграции выполняются через Alembic (см. ``alembic/``);
        этот метод удобен для разработки и тестов.
        """
        async with self._engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
            await conn.exec_driver_sql("PRAGMA foreign_keys = ON")

    def session(self) -> AsyncSession:
        return self._sessionmaker()

    async def close(self) -> None:
        await self._engine.dispose()
