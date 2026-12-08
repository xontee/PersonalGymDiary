"""Сервисы пользователя, упражнений и программ тренировок.

Сервисы зависят только от абстрактных интерфейсов репозиториев,
поэтому одинаково работают поверх JSON и SQLite.
"""

from __future__ import annotations

import logging
from typing import Any, Iterable

from workout_bot.models import (
    Exercise,
    ProgramExercise,
    User,
    UserSettings,
    Workout,
    WorkoutProgram,
)
from workout_bot.models.base import utcnow
from workout_bot.repositories.interfaces import (
    ExerciseRepository,
    NotFoundError,
    ProgramRepository,
    UserRepository,
)

logger = logging.getLogger(__name__)


class UserService:
    """Регистрация, профиль и настройки пользователя."""

    def __init__(self, users: UserRepository) -> None:
        self._users = users

    async def get_user(self, user_id: int) -> User | None:
        return await self._users.get(user_id)

    async def ensure_user(
        self,
        user_id: int,
        *,
        username: str | None = None,
        first_name: str = "",
        last_name: str | None = None,
        language_code: str | None = None,
    ) -> tuple[User, UserSettings]:
        """Возвращает пользователя и настройки, создавая их при первом входе."""
        user = await self._users.get(user_id)
        if user is None:
            user = User(
                user_id=user_id,
                username=username,
                first_name=first_name,
                last_name=last_name,
                language_code=language_code,
            )
            await self._users.save(user)
            logger.info("Зарегистрирован новый пользователь %s", user_id)
        else:
            if username != user.username:
                user.username = username
            if first_name and first_name != user.first_name:
                user.first_name = first_name
            if last_name != user.last_name:
                user.last_name = last_name
            user.touch()
            await self._users.save(user)

        settings = await self._users.get_settings(user_id)
        if settings is None:
            settings = UserSettings(user_id=user_id, timezone=user.timezone)
            await self._users.save_settings(settings)
        return user, settings

    async def get_settings(self, user_id: int) -> UserSettings:
        settings = await self._users.get_settings(user_id)
        if settings is None:
            settings = UserSettings(user_id=user_id)
            await self._users.save_settings(settings)
        return settings

    async def update_settings(
        self,
        user_id: int,
        *,
        reminder_enabled: bool | None = None,
        reminder_time: str | None = None,
        timezone: str | None = None,
        weight_unit: str | None = None,
    ) -> UserSettings:
        settings = await self.get_settings(user_id)
        if reminder_enabled is not None:
            settings.reminder_enabled = reminder_enabled
        if reminder_time is not None:
            settings.reminder_time = reminder_time
        if timezone is not None:
            settings.timezone = timezone
        if weight_unit is not None:
            settings.weight_unit = weight_unit  # type: ignore[assignment]
        settings.updated_at = utcnow()
        await self._users.save_settings(settings)

        user = await self._users.get(user_id)
        if user is not None and timezone is not None:
            user.timezone = timezone
            user.touch()
            await self._users.save(user)
        return settings

    async def list_users(self, *, include_inactive: bool = False) -> list[User]:
        return await self._users.list_all(include_inactive=include_inactive)


class ExerciseService:
    """Управление личной библиотекой упражнений."""

    def __init__(self, exercises: ExerciseRepository) -> None:
        self._exercises = exercises

    async def list(
        self, user_id: int, *, include_archived: bool = False
    ) -> list[Exercise]:
        return await self._exercises.list(user_id, include_archived=include_archived)

    async def get(self, user_id: int, exercise_id: str) -> Exercise | None:
        return await self._exercises.get(user_id, exercise_id)

    async def get_or_raise(self, user_id: int, exercise_id: str) -> Exercise:
        exercise = await self._exercises.get(user_id, exercise_id)
        if exercise is None:
            raise NotFoundError(f"Упражнение {exercise_id} не найдено")
        return exercise

    async def create(
        self,
        user_id: int,
        name: str,
        *,
        muscle_group: str = "general",
        equipment: str | None = None,
        description: str | None = None,
        progression_group: str | None = None,
        is_custom: bool = True,
    ) -> Exercise:
        name = name.strip()
        if not name:
            raise ValueError("Название упражнения не может быть пустым")
        existing = await self._exercises.find_by_name(user_id, name)
        if existing is not None:
            raise ValueError(f"Упражнение «{name}» уже существует")
        exercise = Exercise(
            user_id=user_id,
            name=name,
            muscle_group=muscle_group,
            equipment=equipment,
            description=description,
            progression_group=progression_group,
            is_custom=is_custom,
        )
        return await self._exercises.save(exercise)

    async def update(self, user_id: int, exercise_id: str, **fields: Any) -> Exercise:
        exercise = await self.get_or_raise(user_id, exercise_id)
        for key, value in fields.items():
            if value is not None and key in type(exercise).model_fields:
                setattr(exercise, key, value)
        exercise.updated_at = utcnow()
        return await self._exercises.save(exercise)

    async def archive(self, user_id: int, exercise_id: str) -> bool:
        exercise = await self._exercises.get(user_id, exercise_id)
        if exercise is None:
            return False
        exercise.is_archived = True
        exercise.updated_at = utcnow()
        await self._exercises.save(exercise)
        return True

    async def delete(self, user_id: int, exercise_id: str) -> bool:
        return await self._exercises.delete(user_id, exercise_id)

    async def search(self, user_id: int, query: str) -> list[Exercise]:
        exercises = await self.list(user_id)
        needle = query.strip().casefold()
        if not needle:
            return exercises
        return [item for item in exercises if needle in item.name.casefold()]

    async def progression_group_members(
        self, user_id: int, exercise_id: str
    ) -> list[Exercise]:
        """Все упражнения той же группы прогрессии (включая само упражнение)."""
        exercise = await self._exercises.get(user_id, exercise_id)
        if exercise is None:
            return []
        key = exercise.group_key
        members = [
            item
            for item in await self._exercises.list(user_id)
            if item.group_key == key
        ]
        if exercise not in members:
            members.append(exercise)
        return members


class ProgramService:
    """Управление программами тренировок."""

    def __init__(
        self,
        programs: ProgramRepository,
        exercises: ExerciseRepository,
    ) -> None:
        self._programs = programs
        self._exercises = exercises

    async def list(self, user_id: int) -> list[WorkoutProgram]:
        return await self._programs.list(user_id)

    async def get(self, user_id: int, program_id: str) -> WorkoutProgram | None:
        return await self._programs.get(user_id, program_id)

    async def get_or_raise(self, user_id: int, program_id: str) -> WorkoutProgram:
        program = await self._programs.get(user_id, program_id)
        if program is None:
            raise NotFoundError(f"Программа {program_id} не найдена")
        return program

    async def create(
        self,
        user_id: int,
        name: str,
        *,
        description: str | None = None,
        workouts: Iterable[Workout] | None = None,
        is_active: bool = False,
    ) -> WorkoutProgram:
        name = name.strip()
        if not name:
            raise ValueError("Название программы не может быть пустым")
        program = WorkoutProgram(
            user_id=user_id,
            name=name,
            description=description,
            workouts=list(workouts or []),
            is_active=is_active,
        )
        return await self._programs.save(program)

    async def save(self, program: WorkoutProgram) -> WorkoutProgram:
        program.touch()
        return await self._programs.save(program)

    async def delete(self, user_id: int, program_id: str) -> bool:
        return await self._programs.delete(user_id, program_id)

    async def get_active(self, user_id: int) -> WorkoutProgram | None:
        return await self._programs.get_active(user_id)

    async def set_active(self, user_id: int, program_id: str) -> WorkoutProgram:
        return await self._programs.set_active(user_id, program_id)

    async def find_slot(
        self, user_id: int, slot_id: str
    ) -> tuple[WorkoutProgram, Workout, ProgramExercise] | None:
        for program in await self._programs.list(user_id):
            found = program.find_slot(slot_id)
            if found is not None:
                workout, slot = found
                return program, workout, slot
        return None

    async def replace_exercise(
        self,
        user_id: int,
        slot_id: str,
        new_exercise_id: str,
        *,
        weight_kg: float | None = None,
    ) -> WorkoutProgram:
        """Ручная замена упражнения в слоте с сохранением прежнего варианта."""
        new_exercise = await self._exercises.get(user_id, new_exercise_id)
        if new_exercise is None:
            raise NotFoundError(f"Упражнение {new_exercise_id} не найдено")
        found = await self.find_slot(user_id, slot_id)
        if found is None:
            raise NotFoundError(f"Слот {slot_id} не найден")
        program, _workout, slot = found
        slot.replace_with(new_exercise_id, weight_kg=weight_kg)
        return await self.save(program)

    async def add_workout(
        self, user_id: int, program_id: str, name: str
    ) -> tuple[WorkoutProgram, Workout]:
        """Добавляет новую тренировку в программу."""
        program = await self.get_or_raise(user_id, program_id)
        name = name.strip()
        if not name:
            raise ValueError("Название тренировки не может быть пустым")
        workout = Workout(name=name, order=len(program.workouts))
        program.workouts.append(workout)
        saved = await self.save(program)
        saved_workout = saved.find_workout(workout.id) or workout
        return saved, saved_workout

    async def remove_workout(
        self, user_id: int, program_id: str, workout_id: str
    ) -> WorkoutProgram:
        """Удаляет тренировку из программы."""
        program = await self.get_or_raise(user_id, program_id)
        workout = program.find_workout(workout_id)
        if workout is None:
            raise NotFoundError(f"Тренировка {workout_id} не найдена")
        program.workouts = [w for w in program.workouts if w.id != workout_id]
        return await self.save(program)

    async def add_exercise(
        self,
        user_id: int,
        program_id: str,
        workout_id: str,
        exercise_id: str,
        *,
        sets: int = 3,
        reps: str = "8-12",
    ) -> ProgramExercise:
        """Добавляет упражнение в тренировку."""
        exercise = await self._exercises.get(user_id, exercise_id)
        if exercise is None:
            raise NotFoundError(f"Упражнение {exercise_id} не найдено")
        program = await self.get_or_raise(user_id, program_id)
        workout = program.find_workout(workout_id)
        if workout is None:
            raise NotFoundError(f"Тренировка {workout_id} не найдена")
        slot = ProgramExercise(
            exercise_id=exercise_id,
            sets=sets,
            reps=reps,
            order=len(workout.exercises),
        )
        workout.exercises.append(slot)
        await self.save(program)
        return slot

    async def remove_slot(self, user_id: int, slot_id: str) -> WorkoutProgram:
        """Удаляет слот упражнения из тренировки."""
        found = await self.find_slot(user_id, slot_id)
        if found is None:
            raise NotFoundError(f"Слот {slot_id} не найден")
        program, workout, slot = found
        workout.exercises = [it for it in workout.exercises if it.slot_id != slot_id]
        # Перенумеровать order
        for order, item in enumerate(sorted(workout.exercises, key=lambda i: i.order)):
            item.order = order
        return await self.save(program)

    async def update_slot(
        self,
        user_id: int,
        slot_id: str,
        *,
        sets: int | None = None,
        reps: str | None = None,
    ) -> WorkoutProgram:
        """Обновляет подходы или повторения слота."""
        found = await self.find_slot(user_id, slot_id)
        if found is None:
            raise NotFoundError(f"Слот {slot_id} не найден")
        program, _workout, slot = found
        if sets is not None:
            slot.sets = sets
        if reps is not None:
            slot.reps = reps
        return await self.save(program)

    async def find_workout(
        self, user_id: int, workout_id: str
    ) -> tuple[WorkoutProgram, Workout] | None:
        """Находит тренировку по ID в любой программе пользователя."""
        for program in await self.list(user_id):
            workout = program.find_workout(workout_id)
            if workout is not None:
                return program, workout
        return None
