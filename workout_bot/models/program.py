"""Модели программы тренировок, тренировки и упражнения в программе."""

from __future__ import annotations

from datetime import datetime

from pydantic import Field, field_validator

from .base import BaseDomainModel, UserScopedModel, new_id, utcnow


class ProgramExercise(BaseDomainModel):
    """Упражнение внутри тренировки программы.

    ``slot_id`` стабилен на всё время жизни слота: при ручной замене
    упражнения меняется только ``exercise_id``, а прежние варианты
    сохраняются в ``previous_exercise_ids``.
    """

    slot_id: str = Field(default_factory=new_id)
    exercise_id: str = Field(min_length=1)
    sets: int = Field(default=3, ge=0, le=100)
    reps: str = Field(default="8-12", max_length=32)
    weight_kg: float | None = Field(default=None, ge=0, le=1000)
    rest_seconds: int | None = Field(default=None, ge=0, le=3600)
    notes: str | None = Field(default=None, max_length=500)
    order: int = Field(default=0, ge=0)
    #: История замен: старые ``exercise_id`` этого слота.
    previous_exercise_ids: list[str] = Field(default_factory=list)
    replaced_at: datetime | None = None

    @field_validator("reps")
    @classmethod
    def _validate_reps(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("reps не может быть пустым")
        return value

    def replace_with(self, new_exercise_id: str, *, weight_kg: float | None = None) -> None:
        """Заменяет упражнение в слоте, сохраняя прежний вариант в истории."""
        if new_exercise_id == self.exercise_id:
            return
        self.previous_exercise_ids.append(self.exercise_id)
        self.exercise_id = new_exercise_id
        self.weight_kg = weight_kg
        self.replaced_at = utcnow()


class Workout(BaseDomainModel):
    """Одна тренировка (день) внутри программы."""

    id: str = Field(default_factory=new_id)
    name: str = Field(min_length=1, max_length=120)
    order: int = Field(default=0, ge=0)
    exercises: list[ProgramExercise] = Field(default_factory=list)
    notes: str | None = Field(default=None, max_length=1000)

    def sort_exercises(self) -> None:
        self.exercises.sort(key=lambda item: (item.order, item.slot_id))

    def find_slot(self, slot_id: str) -> ProgramExercise | None:
        return next((item for item in self.exercises if item.slot_id == slot_id), None)


class WorkoutProgram(UserScopedModel):
    """Программа тренировок пользователя (набор тренировок)."""

    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    workouts: list[Workout] = Field(default_factory=list)
    is_active: bool = True
    is_default: bool = False
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)

    def find_workout(self, workout_id: str) -> Workout | None:
        return next((item for item in self.workouts if item.id == workout_id), None)

    def find_slot(self, slot_id: str) -> tuple[Workout, ProgramExercise] | None:
        for workout in self.workouts:
            slot = workout.find_slot(slot_id)
            if slot is not None:
                return workout, slot
        return None

    def sorted_workouts(self) -> list[Workout]:
        return sorted(self.workouts, key=lambda item: (item.order, item.name))

    def touch(self) -> None:
        self.updated_at = utcnow()
