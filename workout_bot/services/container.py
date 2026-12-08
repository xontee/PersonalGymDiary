"""Контейнер сервисов приложения (AppContext).

Собирает все сервисы в один объект, который передаётся через ``data``
в хендлеры и middleware.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from workout_bot.config import Config
from workout_bot.repositories.factory import Repositories

from .export_service import ExportService
from .registration_service import RegistrationService
from .schedule_service import ScheduleService
from .user_services import ExerciseService, ProgramService, UserService
from .warmup_service import WarmupService
from .workout_service import ResultService, WorkoutService


@dataclass(slots=True)
class Services:
    """Полный набор сервисов приложения."""

    config: Config
    repos: Repositories
    registration: RegistrationService
    users: UserService
    exercises: ExerciseService
    programs: ProgramService
    warmups: WarmupService
    schedules: ScheduleService
    workouts: WorkoutService
    results: ResultService
    exports: ExportService


async def build_services(config: Config) -> Services:
    """Создаёт и связывает все сервисы приложения."""
    from workout_bot.repositories.factory import create_repositories

    repos = await create_repositories(config)
    return Services(
        config=config,
        repos=repos,
        registration=RegistrationService(repos, config),
        users=UserService(repos.users),
        exercises=ExerciseService(repos.exercises),
        programs=ProgramService(repos.programs, repos.exercises),
        warmups=WarmupService(repos.warmups),
        schedules=ScheduleService(repos.schedules),
        workouts=WorkoutService(
            repos.sessions,
            repos.programs,
            repos.exercises,
            repos.results,
            repos.schedules,
        ),
        results=ResultService(repos.results),
        exports=ExportService(repos, config.data_dir / "exports"),
    )


def get_services(data: dict) -> Services:
    """Извлекает сервисы из контекста хендлера."""
    return data["services"]


def get_config(data: dict) -> Config:
    return data["config"]


def get_user(data: dict):
    return data["user"]


def get_settings(data: dict):
    return data["settings"]


def get_repos(data: dict) -> Repositories:
    return data["repos"]


def is_admin(data: dict) -> bool:
    return bool(data.get("is_admin", False))
