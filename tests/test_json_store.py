"""JSON-хранилище: повреждённые файлы и атомарная запись."""

from __future__ import annotations

import json

import pytest

from workout_bot.models import Exercise
from workout_bot.repositories.interfaces import CorruptedDataError
from workout_bot.repositories.json_store import JsonStore


@pytest.fixture
async def store(tmp_path):
    s = JsonStore(tmp_path)
    await s.init()
    return s


async def test_read_missing_file_returns_empty(store):
    assert await store.exercises.read() == []


async def test_corrupted_json_detected_and_rescued(store, tmp_path):
    path = tmp_path / "exercises.json"
    path.write_text("{ not valid json", encoding="utf-8")
    with pytest.raises(CorruptedDataError):
        await store.exercises.read()
    # Создана спасательная копия.
    rescues = list(tmp_path.glob("exercises.json.corrupt-*"))
    assert rescues


async def test_write_blocked_after_corruption(store, tmp_path):
    path = tmp_path / "exercises.json"
    path.write_text("{ broken", encoding="utf-8")
    with pytest.raises(CorruptedDataError):
        await store.exercises.read()
    # Перезапись повреждённого файла запрещена.
    with pytest.raises(CorruptedDataError):
        await store.exercises.write([])
    # Содержимое не изменено.
    assert path.read_text(encoding="utf-8") == "{ broken"


async def test_invalid_document_rejected(store, tmp_path):
    path = tmp_path / "exercises.json"
    path.write_text(
        json.dumps({"schema_version": 1, "items": [{"id": "x"}]}), encoding="utf-8"
    )
    with pytest.raises(CorruptedDataError):
        await store.exercises.read()


async def test_atomic_write_no_temp_leftover(store, tmp_path):
    await store.exercises.write([Exercise(user_id=1, name="X")])
    assert (tmp_path / "exercises.json").exists()
    tmp_files = [p for p in tmp_path.iterdir() if p.name.endswith(".tmp")]
    assert tmp_files == []


async def test_backup_created_on_overwrite(store, tmp_path):
    await store.exercises.write([Exercise(user_id=1, name="Первое")])
    await store.exercises.write([Exercise(user_id=1, name="Второе")])
    assert (tmp_path / "exercises.json.bak").exists()


async def test_valid_roundtrip(store):
    await store.exercises.write([Exercise(user_id=1, name="Присед", muscle_group="legs")])
    items = await store.exercises.read()
    assert len(items) == 1
    assert items[0].name == "Присед"
