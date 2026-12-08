"""Общие фикстуры pytest.

Фикстура ``repos`` параметризована по обоим бэкендам (json, sqlite),
поэтому общие тесты репозиториев и сервисов прогоняются для каждого
хранилища.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from workout_bot.config import Config
from workout_bot.repositories.factory import Repositories, create_repositories
from workout_bot.services.container import Services, build_services


@pytest.fixture
def data_dir(tmp_path: Path) -> Path:
    return tmp_path / "data"


@pytest.fixture
def config(data_dir: Path) -> Config:
    return Config(
        BOT_TOKEN="test:token",
        DATA_DIR=str(data_dir),
        DEFAULT_REMINDER_TIME="19:00",
        DEFAULT_TIMEZONE="Europe/Moscow",
    )


@pytest.fixture(params=["json", "sqlite"])
def backend(request) -> str:
    return request.param


@pytest.fixture
async def repos(config: Config, backend: str):
    config.STORAGE_BACKEND = backend  # type: ignore[attr-defined]
    repositories = await create_repositories(config)
    try:
        yield repositories
    finally:
        await repositories.close()


@pytest.fixture
async def services(config: Config, backend: str):
    config.STORAGE_BACKEND = backend  # type: ignore[attr-defined]
    app_services: Services = await build_services(config)
    try:
        yield app_services
    finally:
        await app_services.repos.close()
