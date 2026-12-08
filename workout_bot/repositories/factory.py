"""Фабрика репозиториев.

Выбирает реализацию хранилища по ``STORAGE_BACKEND`` (``json`` или
``sqlite``) и возвращает единый набор репозиториев.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Awaitable, Callable

from workout_bot.config import Config

from .interfaces import (
    ExerciseRepository,
    ProgramRepository,
    ResultRepository,
    ScheduleRepository,
    SessionRepository,
    UserRepository,
    WarmupRepository,
)


@dataclass(slots=True)
class Repositories:
    """Набор репозиториев одного хранилища."""

    backend: str
    users: UserRepository
    exercises: ExerciseRepository
    programs: ProgramRepository
    schedules: ScheduleRepository
    warmups: WarmupRepository
    sessions: SessionRepository
    results: ResultRepository
    _closer: Callable[[], Awaitable[None]] | None = field(default=None, repr=False)

    async def close(self) -> None:
        if self._closer is not None:
            await self._closer()
            self._closer = None

    async def __aenter__(self) -> "Repositories":
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        await self.close()


async def create_repositories(config: Config) -> Repositories:
    """Создаёт набор репозиториев согласно конфигурации."""
    backend = config.STORAGE_BACKEND
    if backend == "json":
        return await _create_json_repositories(config)
    if backend == "sqlite":
        return await _create_sqlite_repositories(config)
    raise ValueError(f"Неизвестный STORAGE_BACKEND: {backend!r}")


async def _create_json_repositories(config: Config) -> Repositories:
    from .json_store import JsonStore
    from .json_repositories import (
        JsonExerciseRepository,
        JsonProgramRepository,
        JsonResultRepository,
        JsonScheduleRepository,
        JsonSessionRepository,
        JsonUserRepository,
        JsonWarmupRepository,
    )

    store = JsonStore(config.data_dir)
    await store.init()
    return Repositories(
        backend="json",
        users=JsonUserRepository(store),
        exercises=JsonExerciseRepository(store),
        programs=JsonProgramRepository(store),
        schedules=JsonScheduleRepository(store),
        warmups=JsonWarmupRepository(store),
        sessions=JsonSessionRepository(store),
        results=JsonResultRepository(store),
    )


async def _create_sqlite_repositories(config: Config) -> Repositories:
    from workout_bot.database.engine import Database
    from workout_bot.database.repositories import (
        SqlExerciseRepository,
        SqlProgramRepository,
        SqlResultRepository,
        SqlScheduleRepository,
        SqlSessionRepository,
        SqlUserRepository,
        SqlWarmupRepository,
    )

    database = Database(config.data_dir / "gym_diary.sqlite3")
    await database.init()
    return Repositories(
        backend="sqlite",
        users=SqlUserRepository(database),
        exercises=SqlExerciseRepository(database),
        programs=SqlProgramRepository(database),
        schedules=SqlScheduleRepository(database),
        warmups=SqlWarmupRepository(database),
        sessions=SqlSessionRepository(database),
        results=SqlResultRepository(database),
        _closer=database.close,
    )
