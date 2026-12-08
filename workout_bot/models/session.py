"""Модели тренировочной сессии и результатов упражнений."""

from __future__ import annotations

from datetime import date, datetime

from pydantic import Field, field_validator

from .base import BaseDomainModel, SessionStatus, UserScopedModel, utcnow

#: Максимальная длина примечания к результату (в символах).
MAX_RESULT_NOTE_LENGTH = 2000


class SnapshotExercise(BaseDomainModel):
    """Неизменяемый снимок упражнения программы на момент старта сессии."""

    slot_id: str
    exercise_id: str
    exercise_name: str = Field(default="", max_length=120)
    sets: int = Field(default=3, ge=0, le=100)
    reps: str = Field(default="", max_length=32)
    weight_kg: float | None = Field(default=None, ge=0, le=1000)
    order: int = Field(default=0, ge=0)


class WorkoutSnapshot(BaseDomainModel):
    """Снимок тренировки, зафиксированный при создании сессии."""

    program_id: str | None = None
    workout_id: str | None = None
    workout_name: str = Field(default="", max_length=120)
    exercises: list[SnapshotExercise] = Field(default_factory=list)

    def sorted_exercises(self) -> list[SnapshotExercise]:
        return sorted(self.exercises, key=lambda item: (item.order, item.slot_id))

    def find_slot(self, slot_id: str) -> SnapshotExercise | None:
        return next((item for item in self.exercises if item.slot_id == slot_id), None)


class WorkoutSession(UserScopedModel):
    """Тренировочная сессия пользователя."""

    program_id: str | None = None
    workout_id: str | None = None
    workout_name: str = Field(default="", max_length=120)
    session_date: date = Field(default_factory=date.today)
    status: SessionStatus = SessionStatus.IN_PROGRESS
    snapshot: WorkoutSnapshot = Field(default_factory=WorkoutSnapshot)
    started_at: datetime = Field(default_factory=utcnow)
    finished_at: datetime | None = None
    #: Слоты, которые пользователь пропустил в этой сессии.
    skipped_slot_ids: list[str] = Field(default_factory=list)
    notes: str | None = Field(default=None, max_length=MAX_RESULT_NOTE_LENGTH)

    @property
    def is_active(self) -> bool:
        return self.status == SessionStatus.IN_PROGRESS

    def skip_slot(self, slot_id: str) -> None:
        if slot_id not in self.skipped_slot_ids:
            self.skipped_slot_ids.append(slot_id)

    def unskip_slot(self, slot_id: str) -> None:
        if slot_id in self.skipped_slot_ids:
            self.skipped_slot_ids.remove(slot_id)

    def is_slot_skipped(self, slot_id: str) -> bool:
        return slot_id in self.skipped_slot_ids


class ExerciseResult(UserScopedModel):
    """Результат одного подхода упражнения в рамках сессии."""

    session_id: str = Field(min_length=1)
    slot_id: str = Field(min_length=1)
    exercise_id: str = Field(min_length=1)
    exercise_name: str = Field(default="", max_length=120)
    set_number: int = Field(default=1, ge=1, le=100)
    weight_kg: float | None = Field(default=None, ge=0, le=1000)
    reps: int | None = Field(default=None, ge=0, le=1000)
    rpe: float | None = Field(default=None, ge=1, le=10)
    note: str | None = Field(default=None, max_length=MAX_RESULT_NOTE_LENGTH)
    is_skipped: bool = False
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)

    @field_validator("note")
    @classmethod
    def _validate_note(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if len(value) > MAX_RESULT_NOTE_LENGTH:
            raise ValueError(
                f"Примечание не должно превышать {MAX_RESULT_NOTE_LENGTH} символов"
            )
        return value or None
