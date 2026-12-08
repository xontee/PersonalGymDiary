"""Сервис управления расписанием тренировок."""

from __future__ import annotations

import logging
from datetime import date

from workout_bot.models import (
    FixedSlot,
    Schedule,
    ScheduleMode,
    Weekday,
)
from workout_bot.models.base import utcnow
from workout_bot.repositories.interfaces import (
    NotFoundError,
    ScheduleRepository,
)

logger = logging.getLogger(__name__)


class ScheduleService:
    """Управление расписанием: фиксированный и циклический режимы."""

    def __init__(self, schedules: ScheduleRepository) -> None:
        self._schedules = schedules

    async def get(self, user_id: int) -> Schedule | None:
        return await self._schedules.get(user_id)

    async def save(self, schedule: Schedule) -> Schedule:
        schedule.updated_at = utcnow()
        return await self._schedules.save(schedule)

    async def create_cycle(
        self,
        user_id: int,
        workout_ids: list[str],
        *,
        start_date: date | None = None,
        rest_days: list[str] | None = None,
    ) -> Schedule:
        if not workout_ids:
            raise ValueError("cycle должен содержать хотя бы один workout_id")
        rest = [Weekday(d) if isinstance(d, str) else d for d in rest_days or []]
        schedule = Schedule(
            user_id=user_id,
            mode=ScheduleMode.CYCLE,
            start_date=start_date or date.today(),
            cycle=workout_ids,
            cycle_position=0,
            rest_days=rest,
        )
        return await self.save(schedule)

    async def create_fixed(
        self,
        user_id: int,
        slots: list[tuple[str, str]],
        *,
        rest_days: list[str] | None = None,
    ) -> Schedule:
        """slots — список кортежей (weekday_str, workout_id)."""
        fixed_slots: list[FixedSlot] = []
        for weekday_str, workout_id in slots:
            fixed_slots.append(
                FixedSlot(weekday=Weekday(weekday_str), workout_id=workout_id)
            )
        rest = [Weekday(d) if isinstance(d, str) else d for d in rest_days or []]
        schedule = Schedule(
            user_id=user_id,
            mode=ScheduleMode.FIXED,
            start_date=date.today(),
            fixed_slots=fixed_slots,
            rest_days=rest,
        )
        return await self.save(schedule)

    async def update_rest_days(
        self,
        user_id: int,
        rest_days: list[str],
    ) -> Schedule:
        schedule = await self.get(user_id)
        if schedule is None:
            raise NotFoundError("Расписание не найдено")
        schedule.rest_days = [
            Weekday(d) if isinstance(d, str) else d for d in rest_days
        ]
        schedule.updated_at = utcnow()
        return await self._schedules.save(schedule)

    async def advance_cycle(self, user_id: int) -> Schedule:
        """Сдвигает позицию цикла на одну тренировку."""
        schedule = await self.get(user_id)
        if schedule is None:
            raise NotFoundError("Расписание не найдено")
        schedule.advance_cycle()
        return await self._schedules.save(schedule)

    async def workout_for_date(
        self,
        user_id: int,
        day: date,
    ) -> str | None:
        """Определяет, какая тренировка запланирована на дату."""
        schedule = await self.get(user_id)
        if schedule is None:
            return None
        return schedule.workout_id_for_date(day)

    async def is_training_day(self, user_id: int, day: date) -> bool:
        schedule = await self.get(user_id)
        if schedule is None:
            return False
        return schedule.is_training_day(day)
