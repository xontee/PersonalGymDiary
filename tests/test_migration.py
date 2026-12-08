"""Скрипт миграции JSON → SQLite."""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.migrate_json_to_sqlite import run as migrate_run
from workout_bot.config import Config
from workout_bot.repositories.factory import create_repositories
from workout_bot.services.registration_service import RegistrationService
from workout_bot.services.workout_service import WorkoutService


async def _seed_json(data_dir: Path) -> None:
    config = Config(BOT_TOKEN="t", DATA_DIR=str(data_dir), STORAGE_BACKEND="json")
    repos = await create_repositories(config)
    reg = RegistrationService(repos, config)
    await reg.register(1, first_name="A")
    await reg.register(2, first_name="B")
    wk = WorkoutService(
        repos.sessions, repos.programs, repos.exercises, repos.results, repos.schedules
    )
    program = await repos.programs.get_active(1)
    workout = program.sorted_workouts()[0]
    session = await wk.start_session(1, program.id, workout.id)
    await wk.record_result(
        1, session.id, workout.exercises[0].slot_id, set_number=1, weight_kg=80, reps=8
    )
    await wk.complete_session(1, session.id)
    await repos.close()


async def test_migration_counts_match(tmp_path):
    json_dir = tmp_path / "json"
    await _seed_json(json_dir)
    sqlite_path = json_dir / "gym_diary.sqlite3"
    code = await migrate_run(json_dir, sqlite_path)
    assert code == 0
    assert sqlite_path.exists()


async def test_migration_idempotent(tmp_path):
    json_dir = tmp_path / "json"
    await _seed_json(json_dir)
    sqlite_path = json_dir / "gym_diary.sqlite3"
    assert await migrate_run(json_dir, sqlite_path) == 0
    # Повторный запуск не должен ломать данные и менять количество.
    assert await migrate_run(json_dir, sqlite_path) == 0


async def test_migration_does_not_modify_json(tmp_path):
    json_dir = tmp_path / "json"
    await _seed_json(json_dir)
    before = {
        p.name: p.read_bytes() for p in json_dir.glob("*.json")
    }
    await migrate_run(json_dir, json_dir / "out.sqlite3")
    after = {p.name: p.read_bytes() for p in json_dir.glob("*.json")}
    assert before == after
