"""SQLite-репозитории, реализующие те же интерфейсы, что и JSON-версии.

Каждый запрос обязательно фильтруется по ``user_id``, что обеспечивает
изоляция данных пользователя на уровне SQL.
"""

from __future__ import annotations

from datetime import date
from typing import Iterable, Sequence, TypeVar

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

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
from workout_bot.repositories.interfaces import (
    ExerciseRepository,
    NotFoundError,
    ProgramRepository,
    ResultRepository,
    ScheduleRepository,
    SessionRepository,
    UserRepository,
    WarmupRepository,
)

from .engine import Database
from .models import (
    ExerciseRow,
    ProgramRow,
    ResultRow,
    ScheduleRow,
    SessionRow,
    SettingsRow,
    UserRow,
    WarmupRow,
)

T = TypeVar("T")


def _dump(model: object) -> str:
    import json

    return json.dumps(model.model_dump(mode="json"), ensure_ascii=False)


async def _rows_to_models(session: AsyncSession, stmt, model_cls: type[T]) -> list[T]:
    rows = (await session.execute(stmt)).scalars().all()
    return [model_cls.model_validate_json(row.data) for row in rows]


class SqlUserRepository(UserRepository):
    def __init__(self, db: Database) -> None:
        self._db = db

    async def get(self, user_id: int) -> User | None:
        async with self._db.session() as s:
            row = await s.get(UserRow, user_id)
            return User.model_validate_json(row.data) if row else None

    async def save(self, user: User) -> User:
        async with self._db.session() as s:
            await s.merge(
                UserRow(
                    user_id=user.user_id,
                    is_active=1 if user.is_active else 0,
                    created_at=user.created_at.isoformat(),
                    data=_dump(user),
                )
            )
            await s.commit()
        return user

    async def exists(self, user_id: int) -> bool:
        async with self._db.session() as s:
            return (await s.get(UserRow, user_id)) is not None

    async def list_all(self, *, include_inactive: bool = False) -> list[User]:
        async with self._db.session() as s:
            stmt = select(UserRow)
            if not include_inactive:
                stmt = stmt.where(UserRow.is_active == 1)
            stmt = stmt.order_by(UserRow.created_at)
            return await _rows_to_models(s, stmt, User)

    async def delete(self, user_id: int) -> bool:
        async with self._db.session() as s:
            row = await s.get(UserRow, user_id)
            if row is None:
                return False
            await s.delete(row)
            await s.execute(delete(SettingsRow).where(SettingsRow.user_id == user_id))
            await s.commit()
        return True

    async def get_settings(self, user_id: int) -> UserSettings | None:
        async with self._db.session() as s:
            row = await s.get(SettingsRow, user_id)
            return UserSettings.model_validate_json(row.data) if row else None

    async def save_settings(self, settings: UserSettings) -> UserSettings:
        async with self._db.session() as s:
            await s.merge(SettingsRow(user_id=settings.user_id, data=_dump(settings)))
            await s.commit()
        return settings


class SqlExerciseRepository(ExerciseRepository):
    def __init__(self, db: Database) -> None:
        self._db = db

    async def list(
        self, user_id: int, *, include_archived: bool = False
    ) -> list[Exercise]:
        async with self._db.session() as s:
            stmt = select(ExerciseRow).where(ExerciseRow.user_id == user_id)
            if not include_archived:
                stmt = stmt.where(ExerciseRow.is_archived == 0)
            exercises = await _rows_to_models(s, stmt, Exercise)
        exercises.sort(key=lambda item: (item.name.casefold(), item.id))
        return exercises

    async def get(self, user_id: int, exercise_id: str) -> Exercise | None:
        async with self._db.session() as s:
            row = (
                await s.execute(
                    select(ExerciseRow).where(
                        ExerciseRow.user_id == user_id, ExerciseRow.id == exercise_id
                    )
                )
            ).scalar_one_or_none()
            return Exercise.model_validate_json(row.data) if row else None

    async def save(self, exercise: Exercise) -> Exercise:
        async with self._db.session() as s:
            await s.merge(
                ExerciseRow(
                    id=exercise.id,
                    user_id=exercise.user_id,
                    name=exercise.name,
                    is_archived=1 if exercise.is_archived else 0,
                    data=_dump(exercise),
                )
            )
            await s.commit()
        return exercise

    async def save_many(self, exercises: Iterable[Exercise]) -> list[Exercise]:
        batch = list(exercises)
        if not batch:
            return []
        async with self._db.session() as s:
            for exercise in batch:
                await s.merge(
                    ExerciseRow(
                        id=exercise.id,
                        user_id=exercise.user_id,
                        name=exercise.name,
                        is_archived=1 if exercise.is_archived else 0,
                        data=_dump(exercise),
                    )
                )
            await s.commit()
        return batch

    async def delete(self, user_id: int, exercise_id: str) -> bool:
        async with self._db.session() as s:
            result = await s.execute(
                delete(ExerciseRow).where(
                    ExerciseRow.user_id == user_id, ExerciseRow.id == exercise_id
                )
            )
            await s.commit()
        return result.rowcount > 0

    async def find_by_name(self, user_id: int, name: str) -> Exercise | None:
        target = name.strip().casefold()
        for item in await self.list(user_id, include_archived=True):
            if item.name.strip().casefold() == target:
                return item
        return None


class SqlProgramRepository(ProgramRepository):
    def __init__(self, db: Database) -> None:
        self._db = db

    async def list(self, user_id: int) -> list[WorkoutProgram]:
        async with self._db.session() as s:
            stmt = (
                select(ProgramRow)
                .where(ProgramRow.user_id == user_id)
                .order_by(ProgramRow.created_at)
            )
            return await _rows_to_models(s, stmt, WorkoutProgram)

    async def get(self, user_id: int, program_id: str) -> WorkoutProgram | None:
        async with self._db.session() as s:
            row = (
                await s.execute(
                    select(ProgramRow).where(
                        ProgramRow.user_id == user_id, ProgramRow.id == program_id
                    )
                )
            ).scalar_one_or_none()
            return WorkoutProgram.model_validate_json(row.data) if row else None

    async def save(self, program: WorkoutProgram) -> WorkoutProgram:
        async with self._db.session() as s:
            await s.merge(
                ProgramRow(
                    id=program.id,
                    user_id=program.user_id,
                    is_active=1 if program.is_active else 0,
                    created_at=program.created_at.isoformat(),
                    data=_dump(program),
                )
            )
            await s.commit()
        return program

    async def delete(self, user_id: int, program_id: str) -> bool:
        async with self._db.session() as s:
            result = await s.execute(
                delete(ProgramRow).where(
                    ProgramRow.user_id == user_id, ProgramRow.id == program_id
                )
            )
            await s.commit()
        return result.rowcount > 0

    async def get_active(self, user_id: int) -> WorkoutProgram | None:
        programs = await self.list(user_id)
        active = [item for item in programs if item.is_active]
        if not active:
            return None
        return sorted(active, key=lambda item: item.created_at)[0]

    async def set_active(self, user_id: int, program_id: str) -> WorkoutProgram:
        programs = await self.list(user_id)
        target: WorkoutProgram | None = None
        for program in programs:
            program.is_active = program.id == program_id
            if program.id == program_id:
                target = program
            await self.save(program)
        if target is None:
            raise NotFoundError(f"Программа {program_id} не найдена")
        return target


class SqlScheduleRepository(ScheduleRepository):
    def __init__(self, db: Database) -> None:
        self._db = db

    async def get(self, user_id: int) -> Schedule | None:
        async with self._db.session() as s:
            row = await s.get(ScheduleRow, user_id)
            return Schedule.model_validate_json(row.data) if row else None

    async def save(self, schedule: Schedule) -> Schedule:
        async with self._db.session() as s:
            await s.merge(ScheduleRow(user_id=schedule.user_id, data=_dump(schedule)))
            await s.commit()
        return schedule

    async def delete(self, user_id: int) -> bool:
        async with self._db.session() as s:
            result = await s.execute(
                delete(ScheduleRow).where(ScheduleRow.user_id == user_id)
            )
            await s.commit()
        return result.rowcount > 0


class SqlWarmupRepository(WarmupRepository):
    def __init__(self, db: Database) -> None:
        self._db = db

    async def list(self, user_id: int) -> list[Warmup]:
        async with self._db.session() as s:
            stmt = select(WarmupRow).where(WarmupRow.user_id == user_id)
            warmups = await _rows_to_models(s, stmt, Warmup)
        warmups.sort(key=lambda item: (not item.is_default, item.name.casefold()))
        return warmups

    async def get(self, user_id: int, warmup_id: str) -> Warmup | None:
        async with self._db.session() as s:
            row = (
                await s.execute(
                    select(WarmupRow).where(
                        WarmupRow.user_id == user_id, WarmupRow.id == warmup_id
                    )
                )
            ).scalar_one_or_none()
            return Warmup.model_validate_json(row.data) if row else None

    async def save(self, warmup: Warmup) -> Warmup:
        async with self._db.session() as s:
            await s.merge(
                WarmupRow(
                    id=warmup.id,
                    user_id=warmup.user_id,
                    name=warmup.name,
                    data=_dump(warmup),
                )
            )
            await s.commit()
        return warmup

    async def delete(self, user_id: int, warmup_id: str) -> bool:
        async with self._db.session() as s:
            result = await s.execute(
                delete(WarmupRow).where(
                    WarmupRow.user_id == user_id, WarmupRow.id == warmup_id
                )
            )
            await s.commit()
        return result.rowcount > 0


class SqlSessionRepository(SessionRepository):
    def __init__(self, db: Database) -> None:
        self._db = db

    async def get(self, user_id: int, session_id: str) -> WorkoutSession | None:
        async with self._db.session() as s:
            row = (
                await s.execute(
                    select(SessionRow).where(
                        SessionRow.user_id == user_id, SessionRow.id == session_id
                    )
                )
            ).scalar_one_or_none()
            return WorkoutSession.model_validate_json(row.data) if row else None

    async def save(self, session: WorkoutSession) -> WorkoutSession:
        async with self._db.session() as s:
            await s.merge(
                SessionRow(
                    id=session.id,
                    user_id=session.user_id,
                    status=session.status,
                    session_date=session.session_date.isoformat(),
                    started_at=session.started_at.isoformat(),
                    data=_dump(session),
                )
            )
            await s.commit()
        return session

    async def list(
        self,
        user_id: int,
        *,
        status: str | None = None,
        limit: int | None = None,
    ) -> list[WorkoutSession]:
        async with self._db.session() as s:
            stmt = select(SessionRow).where(SessionRow.user_id == user_id)
            if status is not None:
                stmt = stmt.where(SessionRow.status == status)
            sessions = await _rows_to_models(s, stmt, WorkoutSession)
        sessions.sort(
            key=lambda item: (item.session_date, item.started_at), reverse=True
        )
        if limit is not None:
            sessions = sessions[:limit]
        return sessions

    async def get_active(self, user_id: int) -> WorkoutSession | None:
        sessions = await self.list(user_id, status="in_progress")
        return sessions[0] if sessions else None

    async def get_by_date(self, user_id: int, day: date) -> WorkoutSession | None:
        sessions = [
            item
            for item in await self.list(user_id)
            if item.session_date == day and item.status != "cancelled"
        ]
        return sessions[0] if sessions else None


class SqlResultRepository(ResultRepository):
    def __init__(self, db: Database) -> None:
        self._db = db

    async def list_by_session(
        self, user_id: int, session_id: str
    ) -> list[ExerciseResult]:
        async with self._db.session() as s:
            stmt = select(ResultRow).where(
                ResultRow.user_id == user_id, ResultRow.session_id == session_id
            )
            results = await _rows_to_models(s, stmt, ExerciseResult)
        results.sort(key=lambda item: (item.set_number, item.created_at))
        return results

    async def get(self, user_id: int, result_id: str) -> ExerciseResult | None:
        async with self._db.session() as s:
            row = (
                await s.execute(
                    select(ResultRow).where(
                        ResultRow.user_id == user_id, ResultRow.id == result_id
                    )
                )
            ).scalar_one_or_none()
            return ExerciseResult.model_validate_json(row.data) if row else None

    async def save(self, result: ExerciseResult) -> ExerciseResult:
        async with self._db.session() as s:
            await s.merge(
                ResultRow(
                    id=result.id,
                    user_id=result.user_id,
                    session_id=result.session_id,
                    exercise_id=result.exercise_id,
                    slot_id=result.slot_id,
                    set_number=result.set_number,
                    created_at=result.created_at.isoformat(),
                    data=_dump(result),
                )
            )
            await s.commit()
        return result

    async def delete(self, user_id: int, result_id: str) -> bool:
        async with self._db.session() as s:
            result = await s.execute(
                delete(ResultRow).where(
                    ResultRow.user_id == user_id, ResultRow.id == result_id
                )
            )
            await s.commit()
        return result.rowcount > 0

    async def _completed_ids(self, user_id: int) -> set[str]:
        sessions = await SqlSessionRepository(self._db).list(
            user_id, status="completed"
        )
        return {item.id for item in sessions}

    async def _sorted(
        self, user_id: int, exercise_ids: set[str], *, only_completed: bool
    ) -> list[ExerciseResult]:
        async with self._db.session() as s:
            stmt = select(ResultRow).where(
                ResultRow.user_id == user_id, ResultRow.exercise_id.in_(exercise_ids)
            )
            results = await _rows_to_models(s, stmt, ExerciseResult)
        if only_completed:
            completed = await self._completed_ids(user_id)
            results = [item for item in results if item.session_id in completed]
        if not results:
            return []
        sessions = {
            item.id: item for item in await SqlSessionRepository(self._db).list(user_id)
        }
        results.sort(
            key=lambda item: (
                (
                    sessions[item.session_id].session_date
                    if item.session_id in sessions
                    else date.min
                ),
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
        results = await self._sorted(user_id, ids, only_completed=only_completed)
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
        async with self._db.session() as s:
            stmt = select(ResultRow).where(ResultRow.user_id == user_id)
            results = await _rows_to_models(s, stmt, ExerciseResult)
        results.sort(key=lambda item: (item.created_at, item.id))
        return results

    async def delete_by_session(self, user_id: int, session_id: str) -> int:
        async with self._db.session() as s:
            result = await s.execute(
                delete(ResultRow).where(
                    ResultRow.user_id == user_id, ResultRow.session_id == session_id
                )
            )
            await s.commit()
        return result.rowcount
