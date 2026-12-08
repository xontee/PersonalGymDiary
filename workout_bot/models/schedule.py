"""Модели расписания тренировок."""

from __future__ import annotations

from datetime import date, datetime

from pydantic import Field, field_validator

from .base import (
    BaseDomainModel,
    ScheduleMode,
    UserScopedModel,
    Weekday,
    utcnow,
)


class FixedSlot(BaseDomainModel):
    """Привязка тренировки к дню недели (режим ``fixed``)."""

    weekday: Weekday
    workout_id: str = Field(min_length=1)


class Schedule(UserScopedModel):
    """Расписание пользователя.

    * ``fixed`` — каждая тренировка закреплена за днём недели;
    * ``cycle`` — тренировки идут по кругу. ``cycle_position`` указывает
      на следующую тренировку; он сдвигается только при **завершении**
      сессии, поэтому пропуск не двигает цикл.
    """

    mode: ScheduleMode = ScheduleMode.CYCLE
    start_date: date = Field(default_factory=date.today)
    cycle: list[str] = Field(default_factory=list)
    cycle_position: int = Field(default=0, ge=0)
    fixed_slots: list[FixedSlot] = Field(default_factory=list)
    rest_days: list[Weekday] = Field(default_factory=list)
    updated_at: datetime = Field(default_factory=utcnow)

    @field_validator("rest_days")
    @classmethod
    def _dedupe_rest_days(cls, value: list[Weekday]) -> list[Weekday]:
        seen: list[Weekday] = []
        for item in value:
            if item not in seen:
                seen.append(item)
        return seen

    def is_rest_day(self, day: date) -> bool:
        return Weekday.from_date(day) in self.rest_days

    def current_cycle_workout_id(self) -> str | None:
        if not self.cycle:
            return None
        position = self.cycle_position % len(self.cycle)
        return self.cycle[position]

    def advance_cycle(self) -> None:
        """Сдвигает позицию цикла на одну тренировку вперёд."""
        if self.cycle:
            self.cycle_position = (self.cycle_position + 1) % len(self.cycle)
        self.updated_at = utcnow()

    def fixed_workout_id(self, day: date) -> str | None:
        weekday = Weekday.from_date(day)
        for slot in self.fixed_slots:
            if slot.weekday == weekday:
                return slot.workout_id
        return None

    def workout_id_for_date(self, day: date) -> str | None:
        """Возвращает ID тренировки, запланированной на дату (или ``None``)."""
        if self.is_rest_day(day):
            return None
        if self.mode == ScheduleMode.FIXED:
            return self.fixed_workout_id(day)
        return self.current_cycle_workout_id()

    def is_training_day(self, day: date) -> bool:
        return self.workout_id_for_date(day) is not None
