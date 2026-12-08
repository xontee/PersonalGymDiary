"""Тренировки: сессии, результаты, поиск последнего, пропуск не двигает цикл."""

from __future__ import annotations

from datetime import date

import pytest

from workout_bot.models.base import SessionStatus


async def test_start_session_has_snapshot(services):
    await services.registration.register(1)
    program = await services.programs.get_active(1)
    workout = program.sorted_workouts()[0]
    session = await services.workouts.start_session(1, program.id, workout.id)
    assert session.snapshot.program_id == program.id
    assert session.snapshot.workout_id == workout.id
    assert len(session.snapshot.exercises) == len(workout.exercises)
    # Снимок содержит имена упражнений.
    assert all(e.exercise_name for e in session.snapshot.exercises)


async def test_session_recovery(services):
    await services.registration.register(1)
    program = await services.programs.get_active(1)
    workout = program.sorted_workouts()[0]
    s1 = await services.workouts.start_session(1, program.id, workout.id)
    # Активная сессия должна быть найдена.
    recovered = await services.workouts.continue_session(1)
    assert recovered.id == s1.id


async def test_skip_does_not_advance_cycle(services):
    await services.registration.register(1)
    program = await services.programs.get_active(1)
    workout = program.sorted_workouts()[0]
    pos_before = (await services.schedules.get(1)).cycle_position
    s = await services.workouts.start_session(1, program.id, workout.id)
    await services.workouts.cancel_session(1, s.id)
    pos_after = (await services.schedules.get(1)).cycle_position
    assert pos_after == pos_before


async def test_complete_advances_cycle(services):
    await services.registration.register(1)
    program = await services.programs.get_active(1)
    workout = program.sorted_workouts()[0]
    pos_before = (await services.schedules.get(1)).cycle_position
    s = await services.workouts.start_session(1, program.id, workout.id)
    await services.workouts.complete_session(1, s.id)
    pos_after = (await services.schedules.get(1)).cycle_position
    assert pos_after == (pos_before + 1) % 3


async def test_record_and_update_result(services):
    await services.registration.register(1)
    program = await services.programs.get_active(1)
    workout = program.sorted_workouts()[0]
    slot = workout.exercises[0]
    s = await services.workouts.start_session(1, program.id, workout.id)
    r = await services.workouts.record_result(
        1, s.id, slot.slot_id, set_number=1, weight_kg=80, reps=10
    )
    assert r.weight_kg == 80
    # Обновляем тот же подход.
    r2 = await services.workouts.record_result(
        1, s.id, slot.slot_id, set_number=1, weight_kg=85, reps=8
    )
    assert r2.id == r.id
    assert r2.weight_kg == 85
    assert r2.reps == 8


async def test_find_last_completed_only(services):
    await services.registration.register(1)
    program = await services.programs.get_active(1)
    workout = program.sorted_workouts()[0]
    slot = workout.exercises[0]
    s = await services.workouts.start_session(1, program.id, workout.id)
    await services.workouts.record_result(
        1, s.id, slot.slot_id, set_number=1, weight_kg=90, reps=5
    )
    # До завершения last возвращает None.
    assert (await services.results.find_last(1, slot.exercise_id)) is None
    await services.workouts.complete_session(1, s.id)
    last = await services.results.find_last(1, slot.exercise_id)
    assert last is not None
    assert last.weight_kg == 90


async def test_results_isolation_between_users(services):
    await services.registration.register(1)
    await services.registration.register(2)
    p1 = await services.programs.get_active(1)
    p2 = await services.programs.get_active(2)
    w1 = p1.sorted_workouts()[0]; s1 = w1.exercises[0]
    w2 = p2.sorted_workouts()[0]; s2 = w2.exercises[0]

    ss = await services.workouts.start_session(1, p1.id, w1.id)
    await services.workouts.record_result(1, ss.id, s1.slot_id, set_number=1, weight_kg=100)
    await services.workouts.complete_session(1, ss.id)

    # У пользователя 2 нет результатов пользователя 1.
    assert await services.results.find_last(2, s2.exercise_id) is None
    assert all(r.user_id != 1 for r in await services.results.list_all(2))
