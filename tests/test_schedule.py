"""Расписание: циклический и фиксированный режимы, выходные, пропуск."""

from __future__ import annotations

from datetime import date

import pytest

from workout_bot.models import ScheduleMode


async def test_cycle_workout_for_date(services):
    await services.registration.register(1)
    schedule = await services.schedules.get(1)
    assert schedule.mode == ScheduleMode.CYCLE
    assert len(schedule.cycle) == 3

    # Для любого дня в цикле возвращается ID тренировки.
    today = date.today()
    wid = schedule.workout_id_for_date(today)
    assert wid is not None
    assert wid in schedule.cycle


async def test_cycle_position_advances_on_complete(services):
    await services.registration.register(1)
    schedule = await services.schedules.get(1)
    pos_before = schedule.cycle_position
    await services.schedules.advance_cycle(1)
    schedule = await services.schedules.get(1)
    assert schedule.cycle_position == (pos_before + 1) % 3


async def test_advance_cycle_wraps_around(services):
    await services.registration.register(1)
    for _ in range(3):
        await services.schedules.advance_cycle(1)
    schedule = await services.schedules.get(1)
    # Три шага по циклу из трёх тренировок возвращают исходную позицию.
    assert schedule.cycle_position == 0


async def test_rest_day_no_workout(services):
    await services.registration.register(1)
    today = date.today()
    # Помечаем сегодняшний день недели как выходной.
    from workout_bot.models.base import Weekday, WEEKDAY_ORDER

    wd = WEEKDAY_ORDER[today.weekday()]
    await services.schedules.update_rest_days(1, [wd])
    schedule = await services.schedules.get(1)
    assert schedule.is_rest_day(today) is True
    # workout_id_for_date возвращает None для выходного дня.
    assert schedule.workout_id_for_date(today) is None


async def test_fixed_schedule_workout_for_date(services):
    await services.registration.register(1)
    program = await services.programs.get_active(1)
    workout = program.sorted_workouts()[0]
    from workout_bot.models.base import Weekday
    from workout_bot.models import FixedSlot

    schedule = await services.schedules.get(1)
    schedule.mode = ScheduleMode.FIXED
    schedule.cycle = []
    schedule.fixed_slots = [FixedSlot(weekday=Weekday.MONDAY, workout_id=workout.id)]
    await services.schedules.save(schedule)

    monday = date(2026, 12, 7)  # понедельник
    assert monday.weekday() == 0
    assert schedule.workout_id_for_date(monday) == workout.id
    # Среда — нет тренировки.
    wednesday = date(2026, 12, 9)
    assert schedule.workout_id_for_date(wednesday) is None
