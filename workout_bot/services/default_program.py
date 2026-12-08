"""Стартовая программа и базовые упражнения для новых пользователей."""

from __future__ import annotations

from dataclasses import dataclass

from workout_bot.models import (
    Exercise,
    ProgramExercise,
    Workout,
    WorkoutProgram,
)

#: (название, мышечная группа, группа прогрессии, подходы, повторения, заметка)
_STARTER_EXERCISES: list[tuple[str, str, str | None, int, str, str | None]] = [
    (
        "Отжимания с колен",
        "chest",
        "pushup",
        3,
        "8-12",
        "Спина прямая, локти под углом 45°",
    ),
    ("Ровные мосты", "back", "bridge", 3, "8-12", "Поднимай таз плавно, без рывков"),
    (
        "Подтягивания",
        "back",
        "pullup",
        3,
        "3-6",
        "Если тяжело — делай негативные повторения",
    ),
    ("Вис на турнике", "back", "hang", 3, "20-30 сек", "Плечи расслаблены, дыши ровно"),
    (
        "Разновысокий вис",
        "back",
        "hang",
        3,
        "5-8",
        "Меняй руки местами после каждого подхода",
    ),
    (
        "Подъем прямых ног лежа",
        "core",
        "leg_raise",
        3,
        "10-15",
        "Поясница прижата к полу",
    ),
    (
        "Приседания 5 мин",
        "legs",
        "squat",
        1,
        "5 мин",
        "Темп медленный, колени по носкам",
    ),
    (
        "Приседания на 1 ноге",
        "legs",
        "squat_one_leg",
        3,
        "5-8",
        "Опирайся на пятку, держи баланс",
    ),
]

_DAY_NAMES = ["Тренировка A — База", "Тренировка B — Тяга", "Тренировка C — Прогрессии"]
_DAY_LAYOUT: list[list[int]] = [
    [0, 6, 5],
    [2, 3, 4],
    [1, 7],
]


@dataclass(slots=True)
class StarterContent:
    """Стартовые данные пользователя: упражнения + программа."""

    exercises: list[Exercise]
    program: WorkoutProgram


def build_starter_content(user_id: int) -> StarterContent:
    """Создаёт персональную копию стартовой библиотеки и программы."""
    exercises: list[Exercise] = []
    for (
        name,
        muscle_group,
        progression_group,
        _sets,
        _reps,
        _note,
    ) in _STARTER_EXERCISES:
        exercises.append(
            Exercise(
                user_id=user_id,
                name=name,
                muscle_group=muscle_group,
                progression_group=progression_group,
                is_custom=False,
            )
        )

    workouts: list[Workout] = []
    for day_index, indices in enumerate(_DAY_LAYOUT):
        day_exercises: list[ProgramExercise] = []
        for order, exercise_index in enumerate(indices):
            _name, _group, _progression, sets, reps, notes = _STARTER_EXERCISES[
                exercise_index
            ]
            day_exercises.append(
                ProgramExercise(
                    exercise_id=exercises[exercise_index].id,
                    sets=sets,
                    reps=reps,
                    order=order,
                    notes=notes,
                )
            )
        workouts.append(
            Workout(
                name=_DAY_NAMES[day_index], order=day_index, exercises=day_exercises
            )
        )

    program = WorkoutProgram(
        user_id=user_id,
        name="Мой старт — воркаут",
        description=(
            "Три тренировки с собственным весом в неделю. Когда во всех "
            "подходах получается верх диапазона повторений — переходи "
            "к более сложному варианту упражнения."
        ),
        workouts=workouts,
        is_active=True,
        is_default=True,
    )
    return StarterContent(exercises=exercises, program=program)
