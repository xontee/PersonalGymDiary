"""Интерфейсы репозиториев.

Все методы асинхронные и обязательным параметром содержат ``user_id`` —
это делает невозможным случайный доступ к чужим данным на уровне API.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date
from typing import Iterable

from workout_bot.models import (
    Exercise,
    ExerciseResult,
    Schedule,
    User,
    UserSettings,
    WorkoutProgram,
    WorkoutSession,
    Warmup,
)


class RepositoryError(Exception):
    """Ошибка уровня хранилища."""


class NotFoundError(RepositoryError):
    """Объект не найден."""


class ConflictError(RepositoryError):
    """Нарушение целостности (например, дубликат имени)."""


class CorruptedDataError(RepositoryError):
    """Данные повреждены и не могут быть прочитаны."""


class UserRepository(ABC):
    """Хранилище пользователей и их настроек."""

    @abstractmethod
    async def get(self, user_id: int) -> User | None: ...

    @abstractmethod
    async def save(self, user: User) -> User: ...

    @abstractmethod
    async def exists(self, user_id: int) -> bool: ...

    @abstractmethod
    async def list_all(self, *, include_inactive: bool = False) -> list[User]: ...

    @abstractmethod
    async def delete(self, user_id: int) -> bool: ...

    @abstractmethod
    async def get_settings(self, user_id: int) -> UserSettings | None: ...

    @abstractmethod
    async def save_settings(self, settings: UserSettings) -> UserSettings: ...


class ExerciseRepository(ABC):
    """Хранилище библиотеки упражнений пользователя."""

    @abstractmethod
    async def list(
        self, user_id: int, *, include_archived: bool = False
    ) -> list[Exercise]: ...

    @abstractmethod
    async def get(self, user_id: int, exercise_id: str) -> Exercise | None: ...

    @abstractmethod
    async def save(self, exercise: Exercise) -> Exercise: ...

    @abstractmethod
    async def save_many(self, exercises: Iterable[Exercise]) -> list[Exercise]: ...

    @abstractmethod
    async def delete(self, user_id: int, exercise_id: str) -> bool: ...

    @abstractmethod
    async def find_by_name(self, user_id: int, name: str) -> Exercise | None: ...


class ProgramRepository(ABC):
    """Хранилище программ тренировок."""

    @abstractmethod
    async def list(self, user_id: int) -> list[WorkoutProgram]: ...

    @abstractmethod
    async def get(self, user_id: int, program_id: str) -> WorkoutProgram | None: ...

    @abstractmethod
    async def save(self, program: WorkoutProgram) -> WorkoutProgram: ...

    @abstractmethod
    async def delete(self, user_id: int, program_id: str) -> bool: ...

    @abstractmethod
    async def get_active(self, user_id: int) -> WorkoutProgram | None: ...

    @abstractmethod
    async def set_active(self, user_id: int, program_id: str) -> WorkoutProgram: ...


class ScheduleRepository(ABC):
    """Хранилище расписания пользователя."""

    @abstractmethod
    async def get(self, user_id: int) -> Schedule | None: ...

    @abstractmethod
    async def save(self, schedule: Schedule) -> Schedule: ...

    @abstractmethod
    async def delete(self, user_id: int) -> bool: ...


class WarmupRepository(ABC):
    """Хранилище разминок пользователя."""

    @abstractmethod
    async def list(self, user_id: int) -> list[Warmup]: ...

    @abstractmethod
    async def get(self, user_id: int, warmup_id: str) -> Warmup | None: ...

    @abstractmethod
    async def save(self, warmup: Warmup) -> Warmup: ...

    @abstractmethod
    async def delete(self, user_id: int, warmup_id: str) -> bool: ...


class SessionRepository(ABC):
    """Хранилище тренировочных сессий."""

    @abstractmethod
    async def get(self, user_id: int, session_id: str) -> WorkoutSession | None: ...

    @abstractmethod
    async def save(self, session: WorkoutSession) -> WorkoutSession: ...

    @abstractmethod
    async def list(
        self,
        user_id: int,
        *,
        status: str | None = None,
        limit: int | None = None,
    ) -> list[WorkoutSession]: ...

    @abstractmethod
    async def get_active(self, user_id: int) -> WorkoutSession | None:
        """Возвращает незавершённую сессию пользователя (для продолжения)."""

    @abstractmethod
    async def get_by_date(self, user_id: int, day: date) -> WorkoutSession | None:
        """Сессия пользователя за указанную дату (неотменённая)."""


class ResultRepository(ABC):
    """Хранилище результатов упражнений (история)."""

    @abstractmethod
    async def list_by_session(
        self, user_id: int, session_id: str
    ) -> list[ExerciseResult]: ...

    @abstractmethod
    async def get(self, user_id: int, result_id: str) -> ExerciseResult | None: ...

    @abstractmethod
    async def save(self, result: ExerciseResult) -> ExerciseResult: ...

    @abstractmethod
    async def delete(self, user_id: int, result_id: str) -> bool: ...

    @abstractmethod
    async def list_by_exercise(
        self,
        user_id: int,
        exercise_id: str,
        *,
        limit: int | None = None,
        only_completed: bool = True,
    ) -> list[ExerciseResult]:
        """История по упражнению.

        ``only_completed=True`` — учитывать только завершённые сессии.
        """

    @abstractmethod
    async def list_by_exercises(
        self,
        user_id: int,
        exercise_ids: Iterable[str],
        *,
        limit: int | None = None,
        only_completed: bool = True,
    ) -> list[ExerciseResult]:
        """История сразу по нескольким упражнениям (для группы прогрессии)."""

    @abstractmethod
    async def find_last(
        self,
        user_id: int,
        exercise_id: str,
        *,
        only_completed: bool = True,
    ) -> ExerciseResult | None:
        """Последний результат по упражнению (по дате сессии)."""

    @abstractmethod
    async def list_all(self, user_id: int) -> list[ExerciseResult]: ...

    @abstractmethod
    async def delete_by_session(self, user_id: int, session_id: str) -> int: ...
