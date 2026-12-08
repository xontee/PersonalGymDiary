"""Регистрация пользователей и изоляция их данных."""

from __future__ import annotations

import pytest

from workout_bot.services.registration_service import RegistrationService


async def test_register_new_user_creates_starter_content(services):
    result = await services.registration.register(
        1001, username="alice", first_name="Alice"
    )
    assert result.is_new is True
    assert result.program is not None
    assert len(result.exercises) > 0
    assert result.schedule is not None
    assert len(result.schedule.cycle) == len(result.program.workouts)
    assert result.warmup is not None


async def test_register_is_idempotent(services):
    first = await services.registration.register(1001, first_name="Alice")
    second = await services.registration.register(1001, first_name="Alice")
    assert first.is_new is True
    assert second.is_new is False
    # Программа и упражнения не дублируются.
    assert len(await services.exercises.list(1001)) == len(first.exercises)
    assert len(await services.programs.list(1001)) == 1


async def test_multiple_users_isolated(services):
    reg = services.registration
    r1 = await reg.register(2001, first_name="Ann")
    r2 = await reg.register(2002, first_name="Bob")

    # Разные наборы упражнений.
    ids1 = {e.id for e in await services.exercises.list(2001)}
    ids2 = {e.id for e in await services.exercises.list(2002)}
    assert ids1 and ids2
    assert ids1.isdisjoint(ids2)

    # Разные программы.
    p1 = await services.programs.get_active(2001)
    p2 = await services.programs.get_active(2002)
    assert p1.id != p2.id

    # Слоты одной программы не ссылаются на упражнения другой.
    slots1 = {s.exercise_id for w in p1.workouts for s in w.exercises}
    assert slots1 <= ids1
    assert slots1.isdisjoint(ids2)


async def test_default_settings_from_config(services, config):
    result = await services.registration.register(3001, first_name="Carl")
    assert result.settings.reminder_time == config.DEFAULT_REMINDER_TIME
    assert result.settings.timezone == config.DEFAULT_TIMEZONE
