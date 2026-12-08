"""Общие интерфейсы репозиториев: одинаковое поведение на JSON и SQLite.

Фикстура ``repos`` параметризована по бэкендам, поэтому каждый тест
прогоняется для обоих хранилищ.
"""

from __future__ import annotations

from datetime import date

from workout_bot.models import (
    Exercise,
    ExerciseResult,
    User,
    UserSettings,
    WorkoutSession,
)
from workout_bot.repositories.interfaces import (
    ExerciseRepository,
    ProgramRepository,
    ResultRepository,
    ScheduleRepository,
    SessionRepository,
    UserRepository,
    WarmupRepository,
)


def test_repositories_implement_interfaces(repos):
    assert isinstance(repos.users, UserRepository)
    assert isinstance(repos.exercises, ExerciseRepository)
    assert isinstance(repos.programs, ProgramRepository)
    assert isinstance(repos.schedules, ScheduleRepository)
    assert isinstance(repos.warmups, WarmupRepository)
    assert isinstance(repos.sessions, SessionRepository)
    assert isinstance(repos.results, ResultRepository)


async def test_user_roundtrip(repos):
    await repos.users.save(User(user_id=10, first_name="Zoe"))
    user = await repos.users.get(10)
    assert user is not None and user.first_name == "Zoe"
    assert await repos.users.exists(10)


async def test_settings_roundtrip(repos):
    await repos.users.save_settings(UserSettings(user_id=11, reminder_time="07:15"))
    settings = await repos.users.get_settings(11)
    assert settings.reminder_time == "07:15"


async def test_exercise_isolation(repos):
    await repos.exercises.save_many(
        [Exercise(user_id=1, name="A"), Exercise(user_id=2, name="B")]
    )
    assert [e.name for e in await repos.exercises.list(1)] == ["A"]
    assert [e.name for e in await repos.exercises.list(2)] == ["B"]
    assert await repos.exercises.get(1, (await repos.exercises.list(2))[0].id) is None


async def test_exercise_update_and_delete(repos):
    ex = Exercise(user_id=1, name="Temp")
    await repos.exercises.save(ex)
    ex.name = "Renamed"
    await repos.exercises.save(ex)
    found = await repos.exercises.get(1, ex.id)
    assert found.name == "Renamed"
    assert await repos.exercises.delete(1, ex.id) is True
    assert await repos.exercises.get(1, ex.id) is None


async def test_session_active_lookup(repos):
    session = WorkoutSession(user_id=1, workout_name="W")
    await repos.sessions.save(session)
    active = await repos.sessions.get_active(1)
    assert active is not None and active.id == session.id


async def test_result_find_last_completed_only(repos):
    from workout_bot.models.base import SessionStatus

    session = WorkoutSession(user_id=1, workout_name="W")
    await repos.sessions.save(session)
    result = ExerciseResult(
        user_id=1, session_id=session.id, slot_id="s", exercise_id="e",
        weight_kg=50, reps=5,
    )
    await repos.results.save(result)
    # Сессия не завершена — last не находится.
    assert await repos.results.find_last(1, "e") is None
    session.status = SessionStatus.COMPLETED
    await repos.sessions.save(session)
    last = await repos.results.find_last(1, "e")
    assert last is not None and last.weight_kg == 50
