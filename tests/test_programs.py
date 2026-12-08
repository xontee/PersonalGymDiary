"""Программы: создание, замена упражнения, изоляция."""

from __future__ import annotations

import pytest

from workout_bot.repositories.interfaces import NotFoundError


async def test_program_has_correct_workouts(services):
    await services.registration.register(1)
    program = await services.programs.get_active(1)
    assert program is not None
    assert len(program.workouts) == 3
    assert all(w.exercises for w in program.workouts)


async def test_manual_replacement_preserves_history(services):
    await services.registration.register(1)
    program = await services.programs.get_active(1)
    workout = program.sorted_workouts()[0]
    slot = workout.exercises[0]

    # Стартовый slot_id и exercise_id.
    old_exercise_id = slot.exercise_id
    assert old_exercise_id in [e.id for e in await services.exercises.list(1)]

    # Создаём новое упражнение.
    new_ex = await services.exercises.create(1, "Новое упражнение для замены")

    # Заменяем.
    updated = await services.programs.replace_exercise(1, slot.slot_id, new_ex.id)
    found = updated.find_slot(slot.slot_id)
    assert found is not None
    _workout, new_slot = found
    assert new_slot.exercise_id == new_ex.id
    assert new_slot.previous_exercise_ids == [old_exercise_id]


async def test_replacement_nonexistent_exercise_raises(services):
    await services.registration.register(1)
    program = await services.programs.get_active(1)
    workout = program.sorted_workouts()[0]
    slot = workout.exercises[0]
    with pytest.raises(NotFoundError):
        await services.programs.replace_exercise(1, slot.slot_id, "fake-id")


async def test_program_isolation_between_users(services):
    await services.registration.register(1, first_name="A")
    await services.registration.register(2, first_name="B")
    p1 = await services.programs.get_active(1)
    p2 = await services.programs.get_active(2)
    assert p1.id != p2.id
    assert p1.name == p2.name  # стартовая программа одинаковая по имени
    # Но слоты ссылаются на разные упражнения.
    slots1 = {s.exercise_id for w in p1.workouts for s in w.exercises}
    slots2 = {s.exercise_id for w in p2.workouts for s in w.exercises}
    assert slots1.isdisjoint(slots2)
