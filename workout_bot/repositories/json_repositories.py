"""JSON-реализации репозиториев.

Каждый репозиторий работает через ``JsonTable`` и **обязательно**
фильтрует документы по ``user_id`` — это исключает доступ к чужим данным.
"""

from __future__ import annotations

import logging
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

from .interfaces import (
    ExerciseRepository,
    NotFoundError,
    ProgramRepository,
    ResultRepository,
    ScheduleRepository,
    SessionRepository,
    UserRepository,
    WarmupRepository,
)
from .json_store import JsonStore

logger = logging.getLogger(__name__)


class _JsonRepositoryBase:
    def __init__(self, store: JsonStore) -> None:
        self.store = store


class JsonUserRepository(_JsonRepositoryBase, UserRepository):
    async def get(self, user_id: int) -> User | None:
        for user in await self.store.users.read():
            if user.user_id == user_id:
                return user
        return None

    async def save(self, user: User) -> User:
        async with self.store.users.transaction() as users:
            for index, existing in enumerate(users):
                if existing.user_id == user.user_id:
                    users[index] = user
                    break
            else:
                users.append(user)
        return user

    async def exists(self, user_id: int) -> bool:
        return any(user.user_id == user_id for user in await self.store.users.read())

    async def list_all(self, *, include_inactive: bool = False) -> list[User]:
        users = await self.store.users.read()
        if not include_inactive:
            users = [user for user in users if user.is_active]
        return sorted(users, key=lambda user: user.created_at)

    async def delete(self, user_id: int) -> bool:
        removed = False
        async with self.store.users.transaction() as users:
            remaining = [user for user in users if user.user_id != user_id]
            removed = len(remaining) != len(users)
            users[:] = remaining
        if removed:
            async with self.store.settings.transaction() as settings:
                settings[:] = [item for item in settings if item.user_id != user_id]
        return removed

    async def get_settings(self, user_id: int) -> UserSettings | None:
        for settings in await self.store.settings.read():
            if settings.user_id == user_id:
                return settings
        return None

    async def save_settings(self, settings: UserSettings) -> UserSettings:
        async with self.store.settings.transaction() as items:
            for index, existing in enumerate(items):
                if existing.user_id == settings.user_id:
                    items[index] = settings
                    break
            else:
                items.append(settings)
        return settings


class JsonExerciseRepository(_JsonRepositoryBase, ExerciseRepository):
    async def list(
        self, user_id: int, *, include_archived: bool = False
    ) -> list[Exercise]:
        exercises = [
            item for item in await self.store.exercises.read() if item.user_id == user_id
        ]
        if not include_archived:
            exercises = [item for item in exercises if not item.is_archived]
        return sorted(exercises, key=lambda item: (item.name.casefold(), item.id))

    async def get(self, user_id: int, exercise_id: str) -> Exercise | None:
        for item in await self.store.exercises.read():
            if item.user_id == user_id and item.id == exercise_id:
                return item
        return None

    async def save(self, exercise: Exercise) -> Exercise:
        async with self.store.exercises.transaction() as items:
            for index, existing in enumerate(items):
                if existing.user_id == exercise.user_id and existing.id == exercise.id:
                    items[index] = exercise
                    break
            else:
                items.append(exercise)
        return exercise

    async def save_many(self, exercises: Iterable[Exercise]) -> list[Exercise]:
        batch = list(exercises)
        if not batch:
            return []
        async with self.store.exercises.transaction() as items:
            index_by_key = {
                (item.user_id, item.id): position for position, item in enumerate(items)
            }
            for exercise in batch:
                key = (exercise.user_id, exercise.id)
                if key in index_by_key:
                    items[index_by_key[key]] = exercise
                else:
                    items.append(exercise)
                    index_by_key[key] = len(items) - 1
        return batch

    async def delete(self, user_id: int, exercise_id: str) -> bool:
        async with self.store.exercises.transaction() as items:
            remaining = [
                item
                for item in items
                if not (item.user_id == user_id and item.id == exercise_id)
            ]
            removed = len(remaining) != len(items)
            items[:] = remaining
        return removed

    async def find_by_name(self, user_id: int, name: str) -> Exercise | None:
        target = name.strip().casefold()
        for item in await self.store.exercises.read():
            if item.user_id == user_id and item.name.strip().casefold() == target:
                return item
        return None


class JsonProgramRepository(_JsonRepositoryBase, ProgramRepository):
    async def list(self, user_id: int) -> list[WorkoutProgram]:
        programs = [
            item for item in await self.store.programs.read() if item.user_id == user_id
        ]
        return sorted(programs, key=lambda item: (item.created_at, item.id))

    async def get(self, user_id: int, program_id: str) -> WorkoutProgram | None:
        for item in await self.store.programs.read():
            if item.user_id == user_id and item.id == program_id:
                return item
        return None

    async def save(self, program: WorkoutProgram) -> WorkoutProgram:
        async with self.store.programs.transaction() as items:
            for index, existing in enumerate(items):
                if existing.user_id == program.user_id and existing.id == program.id:
                    items[index] = program
                    break
            else:
                items.append(program)
        return program

    async def delete(self, user_id: int, program_id: str) -> bool:
        async with self.store.programs.transaction() as items:
            remaining = [
                item
                for item in items
                if not (item.user_id == user_id and item.id == program_id)
            ]
            removed = len(remaining) != len(items)
            items[:] = remaining
        return removed

    async def get_active(self, user_id: int) -> WorkoutProgram | None:
        programs = await self.list(user_id)
        active = [item for item in programs if item.is_active]
        if not active:
            return None
        return sorted(active, key=lambda item: item.created_at)[0]

    async def set_active(self, user_id: int, program_id: str) -> WorkoutProgram:
        async with self.store.programs.transaction() as items:
            target: WorkoutProgram | None = None
            for item in items:
                if item.user_id != user_id:
                    continue
                if item.id == program_id:
                    item.is_active = True
                    target = item
                else:
                    item.is_active = False
            if target is None:
                raise NotFoundError(f"Программа {program_id} не найдена")
        return target


class JsonScheduleRepository(_JsonRepositoryBase, ScheduleRepository):
    async def get(self, user_id: int) -> Schedule | None:
        for item in await self.store.schedules.read():
            if item.user_id == user_id:
                return item
        return None

    async def save(self, schedule: Schedule) -> Schedule:
        async with self.store.schedules.transaction() as items:
            for index, existing in enumerate(items):
                if existing.user_id == schedule.user_id:
                    items[index] = schedule
                    break
            else:
                items.append(schedule)
        return schedule

    async def delete(self, user_id: int) -> bool:
        async with self.store.schedules.transaction() as items:
            remaining = [item for item in items if item.user_id != user_id]
            removed = len(remaining) != len(items)
            items[:] = remaining
        return removed


class JsonWarmupRepository(_JsonRepositoryBase, WarmupRepository):
    async def list(self, user_id: int) -> list[Warmup]:
        warmups = [
            item for item in await self.store.warmups.read() if item.user_id == user_id
        ]
        return sorted(warmups, key=lambda item: (not item.is_default, item.name.casefold()))

    async def get(self, user_id: int, warmup_id: str) -> Warmup | None:
        for item in await self.store.warmups.read():
            if item.user_id == user_id and item.id == warmup_id:
                return item
        return None

    async def save(self, warmup: Warmup) -> Warmup:
        async with self.store.warmups.transaction() as items:
            for index, existing in enumerate(items):
                if existing.user_id == warmup.user_id and existing.id == warmup.id:
                    items[index] = warmup
                    break
            else:
                items.append(warmup)
        return warmup

    async def delete(self, user_id: int, warmup_id: str) -> bool:
        async with self.store.warmups.transaction() as items:
            remaining = [
                item
                for item in items
                if not (item.user_id == user_id and item.id == warmup_id)
            ]
            removed = len(remaining) != len(items)
            items[:] = remaining
        return removed


class JsonSessionRepository(_JsonRepositoryBase, SessionRepository):
    async def get(self, user_id: int, session_id: str) -> WorkoutSession | None:
        for item in await self.store.sessions.read():
            if item.user_id == user_id and item.id == session_id:
                return item
        return None

    async def save(self, session: WorkoutSession) -> WorkoutSession:
        async with self.store.sessions.transaction() as items:
            for index, existing in enumerate(items):
                if existing.user_id == session.user_id and existing.id == session.id:
                    items[index] = session
                    break
            else:
                items.append(session)
        return session

    async def list(
        self,
        user_id: int,
        *,
        status: str | None = None,
        limit: int | None = None,
    ) -> list[WorkoutSession]:
        sessions = [
            item for item in await self.store.sessions.read() if item.user_id == user_id
        ]
        if status is not None:
            sessions = [item for item in sessions if item.status == status]
        sessions.sort(key=lambda item: (item.session_date, item.started_at), reverse=True)
        if limit is not None:
            sessions = sessions[:limit]
        return sessions

    async def get_active(self, user_id: int) -> WorkoutSession | None:
        active = [
            item
            for item in await self.store.sessions.read()
            if item.user_id == user_id and item.is_active
        ]
        if not active:
            return None
        active.sort(key=lambda item: item.started_at, reverse=True)
        return active[0]

    async def get_by_date(self, user_id: int, day: date) -> WorkoutSession | None:
        sessions = [
            item
            for item in await self.store.sessions.read()
            if item.user_id == user_id
            and item.session_date == day
            and item.status != "cancelled"
        ]
        if not sessions:
            return None
        sessions.sort(key=lambda item: item.started_at, reverse=True)
        return sessions[0]


class JsonResultRepository(_JsonRepositoryBase, ResultRepository):
    async def _completed_session_ids(self, user_id: int) -> set[str]:
        sessions = await self.store.sessions.read()
        return {
            item.id
            for item in sessions
            if item.user_id == user_id and item.status == "completed"
        }

    async def list_by_session(self, user_id: int, session_id: str) -> list[ExerciseResult]:
        results = [
            item
            for item in await self.store.results.read()
            if item.user_id == user_id and item.session_id == session_id
        ]
        return sorted(results, key=lambda item: (item.set_number, item.created_at))

    async def get(self, user_id: int, result_id: str) -> ExerciseResult | None:
        for item in await self.store.results.read():
            if item.user_id == user_id and item.id == result_id:
                return item
        return None

    async def save(self, result: ExerciseResult) -> ExerciseResult:
        async with self.store.results.transaction() as items:
            for index, existing in enumerate(items):
                if existing.user_id == result.user_id and existing.id == result.id:
                    items[index] = result
                    break
            else:
                items.append(result)
        return result

    async def delete(self, user_id: int, result_id: str) -> bool:
        async with self.store.results.transaction() as items:
            remaining = [
                item
                for item in items
                if not (item.user_id == user_id and item.id == result_id)
            ]
            removed = len(remaining) != len(items)
            items[:] = remaining
        return removed

    async def _sorted_results(
        self,
        user_id: int,
        exercise_ids: set[str],
        *,
        only_completed: bool,
    ) -> list[ExerciseResult]:
        results = [
            item
            for item in await self.store.results.read()
            if item.user_id == user_id and item.exercise_id in exercise_ids
        ]
        if only_completed:
            completed = await self._completed_session_ids(user_id)
            results = [item for item in results if item.session_id in completed]
        if not results:
            return []
        sessions = {item.id: item for item in await self.store.sessions.read()}
        results.sort(
            key=lambda item: (
                sessions[item.session_id].session_date
                if item.session_id in sessions
                else date.min,
                item.created_at,
            ),
            reverse=True,
        )
        return results

    async def list_by_exercise(
        self,
        user_id: int,
        exercise_id: str,
        *,
        limit: int | None = None,
        only_completed: bool = True,
    ) -> list[ExerciseResult]:
        return await self.list_by_exercises(
            user_id, [exercise_id], limit=limit, only_completed=only_completed
        )

    async def list_by_exercises(
        self,
        user_id: int,
        exercise_ids: Iterable[str],
        *,
        limit: int | None = None,
        only_completed: bool = True,
    ) -> list[ExerciseResult]:
        ids = set(exercise_ids)
        if not ids:
            return []
        results = await self._sorted_results(user_id, ids, only_completed=only_completed)
        if limit is not None:
            results = results[:limit]
        return results

    async def find_last(
        self,
        user_id: int,
        exercise_id: str,
        *,
        only_completed: bool = True,
    ) -> ExerciseResult | None:
        results = await self.list_by_exercise(
            user_id, exercise_id, limit=1, only_completed=only_completed
        )
        return results[0] if results else None

    async def list_all(self, user_id: int) -> list[ExerciseResult]:
        results = [
            item for item in await self.store.results.read() if item.user_id == user_id
        ]
        return sorted(results, key=lambda item: (item.created_at, item.id))

    async def delete_by_session(self, user_id: int, session_id: str) -> int:
        async with self.store.results.transaction() as items:
            remaining = [
                item
                for item in items
                if not (item.user_id == user_id and item.session_id == session_id)
            ]
            removed = len(items) - len(remaining)
            items[:] = remaining
        return removed
