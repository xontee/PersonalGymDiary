"""Сервисы управления тренировочными сессиями и результатами.

``WorkoutService`` — создание/продолжение/завершение сессии и ввод
результатов. ``ResultService`` — история и поиск последнего результата
по упражнению или группе прогрессии.
"""

from __future__ import annotations

import logging
from datetime import date
from typing import Any

from workout_bot.models import (
    ExerciseResult,
    ScheduleMode,
    SnapshotExercise,
    WorkoutSession,
    WorkoutSnapshot,
)
from workout_bot.models.base import SessionStatus, utcnow
from workout_bot.repositories.interfaces import (
    ExerciseRepository,
    NotFoundError,
    ProgramRepository,
    ResultRepository,
    ScheduleRepository,
    SessionRepository,
)

logger = logging.getLogger(__name__)


class WorkoutService:
    """Управление тренировочными сессиями."""

    def __init__(
        self,
        sessions: SessionRepository,
        programs: ProgramRepository,
        exercises: ExerciseRepository,
        results: ResultRepository,
        schedules: ScheduleRepository | None = None,
    ) -> None:
        self._sessions = sessions
        self._programs = programs
        self._exercises = exercises
        self._results = results
        self._schedules = schedules

    # --- чтение ----------------------------------------------------------
    async def get_session(self, user_id: int, session_id: str) -> WorkoutSession | None:
        return await self._sessions.get(user_id, session_id)

    async def get_or_raise(self, user_id: int, session_id: str) -> WorkoutSession:
        session = await self._sessions.get(user_id, session_id)
        if session is None:
            raise NotFoundError(f"Сессия {session_id} не найдена")
        return session

    async def get_active_session(self, user_id: int) -> WorkoutSession | None:
        return await self._sessions.get_active(user_id)

    async def list_sessions(
        self,
        user_id: int,
        *,
        status: str | None = None,
        limit: int | None = None,
    ) -> list[WorkoutSession]:
        return await self._sessions.list(user_id, status=status, limit=limit)

    async def get_session_results(
        self, user_id: int, session_id: str
    ) -> list[ExerciseResult]:
        return await self._results.list_by_session(user_id, session_id)

    # --- создание / продолжение ------------------------------------------
    async def start_session(
        self,
        user_id: int,
        program_id: str,
        workout_id: str,
        *,
        session_date: date | None = None,
    ) -> WorkoutSession:
        """Начинает тренировку, фиксируя снимок программы."""
        program = await self._programs.get(user_id, program_id)
        if program is None:
            raise NotFoundError(f"Программа {program_id} не найдена")
        workout = program.find_workout(workout_id)
        if workout is None:
            raise NotFoundError(
                f"Тренировка {workout_id} не найдена в программе {program_id}"
            )

        snapshot_exercises: list[SnapshotExercise] = []
        for slot in sorted(workout.exercises, key=lambda item: (item.order, item.slot_id)):
            exercise = await self._exercises.get(user_id, slot.exercise_id)
            snapshot_exercises.append(
                SnapshotExercise(
                    slot_id=slot.slot_id,
                    exercise_id=slot.exercise_id,
                    exercise_name=exercise.name if exercise else "",
                    sets=slot.sets,
                    reps=slot.reps,
                    weight_kg=slot.weight_kg,
                    order=slot.order,
                )
            )

        session = WorkoutSession(
            user_id=user_id,
            program_id=program_id,
            workout_id=workout_id,
            workout_name=workout.name,
            session_date=session_date or date.today(),
            status=SessionStatus.IN_PROGRESS,
            snapshot=WorkoutSnapshot(
                program_id=program_id,
                workout_id=workout_id,
                workout_name=workout.name,
                exercises=snapshot_exercises,
            ),
        )
        return await self._sessions.save(session)

    async def continue_session(self, user_id: int) -> WorkoutSession | None:
        """Возвращает незавершённую сессию (для продолжения)."""
        return await self._sessions.get_active(user_id)

    # --- пропуск упражнения ----------------------------------------------
    async def skip_slot(
        self, user_id: int, session_id: str, slot_id: str
    ) -> WorkoutSession:
        """Помечает упражнение в слоте пропущенным (не сдвигает цикл)."""
        session = await self.get_or_raise(user_id, session_id)
        if session.status != SessionStatus.IN_PROGRESS:
            raise ValueError("Пропускать можно только в активной сессии")
        if session.snapshot.find_slot(slot_id) is None:
            raise NotFoundError(f"Слот {slot_id} отсутствует в снимке сессии")
        session.skip_slot(slot_id)
        return await self._sessions.save(session)

    async def unskip_slot(
        self, user_id: int, session_id: str, slot_id: str
    ) -> WorkoutSession:
        session = await self.get_or_raise(user_id, session_id)
        session.unskip_slot(slot_id)
        return await self._sessions.save(session)

    # --- результаты -------------------------------------------------------
    async def record_result(
        self,
        user_id: int,
        session_id: str,
        slot_id: str,
        *,
        exercise_id: str | None = None,
        set_number: int = 1,
        weight_kg: float | None = None,
        reps: int | None = None,
        rpe: float | None = None,
        note: str | None = None,
    ) -> ExerciseResult:
        """Записывает или обновляет результат подхода.

        Если результат для этой сессии/слота/подхода уже есть — он
        обновляется, иначе создаётся новый.
        """
        session = await self.get_or_raise(user_id, session_id)
        if session.status != SessionStatus.IN_PROGRESS:
            raise ValueError("Результаты можно записывать только в активную сессию")

        snapshot_exercise = session.snapshot.find_slot(slot_id)
        if snapshot_exercise is None:
            raise NotFoundError(f"Слот {slot_id} отсутствует в снимке сессии")

        existing = await self._find_set_result(user_id, session_id, slot_id, set_number)
        if existing is not None:
            existing.weight_kg = weight_kg
            existing.reps = reps
            existing.rpe = rpe
            existing.note = note
            existing.updated_at = utcnow()
            return await self._results.save(existing)

        result = ExerciseResult(
            user_id=user_id,
            session_id=session_id,
            slot_id=slot_id,
            exercise_id=exercise_id or snapshot_exercise.exercise_id,
            exercise_name=snapshot_exercise.exercise_name,
            set_number=set_number,
            weight_kg=weight_kg,
            reps=reps,
            rpe=rpe,
            note=note,
        )
        return await self._results.save(result)

    async def _find_set_result(
        self, user_id: int, session_id: str, slot_id: str, set_number: int
    ) -> ExerciseResult | None:
        results = await self._results.list_by_session(user_id, session_id)
        for item in results:
            if item.slot_id == slot_id and item.set_number == set_number:
                return item
        return None

    async def update_result(
        self, user_id: int, result_id: str, **fields: Any
    ) -> ExerciseResult:
        result = await self._results.get(user_id, result_id)
        if result is None:
            raise NotFoundError(f"Результат {result_id} не найден")
        for key, value in fields.items():
            if value is not None and key in type(result).model_fields:
                setattr(result, key, value)
        result.updated_at = utcnow()
        return await self._results.save(result)

    async def delete_result(self, user_id: int, result_id: str) -> bool:
        return await self._results.delete(user_id, result_id)

    # --- завершение / отмена ---------------------------------------------
    async def complete_session(
        self,
        user_id: int,
        session_id: str,
        *,
        notes: str | None = None,
    ) -> WorkoutSession:
        """Завершает тренировку.

        В циклическом режиме завершение сдвигает позицию цикла вперёд.
        Отмена и пропуск цикл **не** двигают.
        """
        session = await self.get_or_raise(user_id, session_id)
        if session.status != SessionStatus.IN_PROGRESS:
            raise ValueError("Завершить можно только активную сессию")

        session.status = SessionStatus.COMPLETED
        session.finished_at = utcnow()
        if notes is not None:
            session.notes = notes
        session = await self._sessions.save(session)

        await self._maybe_advance_cycle(user_id, session)
        return session

    async def _maybe_advance_cycle(
        self, user_id: int, session: WorkoutSession
    ) -> None:
        if self._schedules is None:
            return
        schedule = await self._schedules.get(user_id)
        if schedule is None or schedule.mode != ScheduleMode.CYCLE:
            return
        if not schedule.cycle:
            return
        if session.workout_id is not None and (
            session.workout_id != schedule.current_cycle_workout_id()
        ):
            # Завершили не ту тренировку, что стоит в цикле — не сдвигаем.
            return
        schedule.advance_cycle()
        await self._schedules.save(schedule)

    async def cancel_session(self, user_id: int, session_id: str) -> WorkoutSession:
        """Отменяет тренировку. Цикл расписания не сдвигается."""
        session = await self.get_or_raise(user_id, session_id)
        if session.status != SessionStatus.IN_PROGRESS:
            raise ValueError("Отменить можно только активную сессию")
        session.status = SessionStatus.CANCELLED
        session.finished_at = utcnow()
        return await self._sessions.save(session)

    async def delete_session_results(self, user_id: int, session_id: str) -> int:
        return await self._results.delete_by_session(user_id, session_id)


class ResultService:
    """Поиск и история результатов."""

    def __init__(self, results: ResultRepository) -> None:
        self._results = results

    async def find_last(
        self,
        user_id: int,
        exercise_id: str,
        *,
        only_completed: bool = True,
    ) -> ExerciseResult | None:
        return await self._results.find_last(
            user_id, exercise_id, only_completed=only_completed
        )

    async def get_history(
        self,
        user_id: int,
        exercise_id: str,
        *,
        limit: int | None = None,
        only_completed: bool = True,
    ) -> list[ExerciseResult]:
        return await self._results.list_by_exercise(
            user_id, exercise_id, limit=limit, only_completed=only_completed
        )

    async def get_progression_history(
        self,
        user_id: int,
        exercise_ids: list[str],
        *,
        limit: int | None = None,
        only_completed: bool = True,
    ) -> list[ExerciseResult]:
        """История по группе прогрессии (несколько упражнений)."""
        if not exercise_ids:
            return []
        return await self._results.list_by_exercises(
            user_id, exercise_ids, limit=limit, only_completed=only_completed
        )

    async def list_all(self, user_id: int) -> list[ExerciseResult]:
        return await self._results.list_all(user_id)
