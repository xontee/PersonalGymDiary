"""Упражнения: создание, поиск, дубликаты, изоляция, группа прогрессии."""

from __future__ import annotations

import pytest


async def test_create_and_list(services):
    await services.registration.register(1, first_name="A")
    exercise = await services.exercises.create(
        1, "Тяга гантели одной рукой", muscle_group="back"
    )
    assert exercise.id
    names = [e.name for e in await services.exercises.list(1)]
    assert "Тяга гантели одной рукой" in names


async def test_duplicate_name_rejected(services):
    await services.registration.register(1)
    await services.exercises.create(1, "Гиперэкстензия в римском стуле")
    with pytest.raises(ValueError):
        # Регистронезависимая проверка дубликата.
        await services.exercises.create(1, "гиперэкстензия в римском стуле")


async def test_search(services):
    await services.registration.register(1)
    await services.exercises.create(1, "Французский жим узким хватом")
    await services.exercises.create(1, "Подъём штанги на бицепл стоя")
    found = await services.exercises.search(1, "французский")
    assert [e.name for e in found] == ["Французский жим узким хватом"]


async def test_isolation_between_users(services):
    await services.registration.register(1)
    await services.registration.register(2)
    await services.exercises.create(1, "Уникальное у Ани")
    # На уровне репозитория чужое упражнение не находится.
    assert await services.repos.exercises.find_by_name(2, "Уникальное у Ани") is None
    assert all(e.name != "Уникальное у Ани" for e in await services.exercises.list(2))


async def test_progression_group_members(services):
    await services.registration.register(1)
    a = await services.exercises.create(1, "Упражнение А", progression_group="my_group")
    b = await services.exercises.create(1, "Упражнение Б", progression_group="my_group")
    c = await services.exercises.create(1, "Упражнение В", progression_group="other_group")
    members = await services.exercises.progression_group_members(1, a.id)
    member_ids = {e.id for e in members}
    assert member_ids == {a.id, b.id}
    assert c.id not in member_ids


async def test_archive_hidden_from_list(services):
    await services.registration.register(1)
    ex = await services.exercises.create(1, "Устаревшее упражнение")
    await services.exercises.archive(1, ex.id)
    assert all(e.id != ex.id for e in await services.exercises.list(1))
    assert any(
        e.id == ex.id for e in await services.exercises.list(1, include_archived=True)
    )
