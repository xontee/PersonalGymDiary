"""Регистрация нового пользователя.

При первом обращении пользователь получает:

* запись профиля и настройки по умолчанию (из конфигурации);
* **персональную копию** стартовой программы с упражнениями вместе с её
  упражнениями — данные пользователей полностью раздельны;
* расписание (циклический режим) по этой программе;
* базовую разминку.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date

from workout_bot.config import Config
from workout_bot.models import (
    Exercise,
    Schedule,
    ScheduleMode,
    User,
    UserSettings,
    Warmup,
    WarmupItem,
    WorkoutProgram,
)
from workout_bot.repositories.factory import Repositories

from .default_program import build_starter_content

logger = logging.getLogger(__name__)

DEFAULT_WARMUP_ITEMS = [
    ("Беговая дорожка / велотренажёр", 300, None),
    ("Суставная разминка", 120, None),
    ("Прыжки Jumping Jack", None, 30),
    ("Приседания без веса", None, 15),
    ("Наклонные отжимания", None, 10),
]


@dataclass(slots=True)
class RegistrationResult:
    """Итог регистрации пользователя."""

    user: User
    settings: UserSettings
    program: WorkoutProgram | None = None
    schedule: Schedule | None = None
    exercises: list[Exercise] = field(default_factory=list)
    warmup: Warmup | None = None
    is_new: bool = False


class RegistrationService:
    """Создаёт пользователя и наполняет его стартовыми данными."""

    def __init__(self, repos: Repositories, config: Config) -> None:
        self._repos = repos
        self._config = config

    async def register(
        self,
        user_id: int,
        *,
        username: str | None = None,
        first_name: str = "",
        last_name: str | None = None,
        language_code: str | None = None,
    ) -> RegistrationResult:
        existing = await self._repos.users.get(user_id)
        if existing is not None:
            changed = False
            if username is not None and username != existing.username:
                existing.username = username
                changed = True
            if first_name and first_name != existing.first_name:
                existing.first_name = first_name
                changed = True
            if last_name is not None and last_name != existing.last_name:
                existing.last_name = last_name
                changed = True
            if changed:
                existing.touch()
                await self._repos.users.save(existing)
            return RegistrationResult(
                user=existing,
                settings=await self._ensure_settings(user_id),
                program=await self._repos.programs.get_active(user_id),
                schedule=await self._repos.schedules.get(user_id),
                is_new=False,
            )

        user = User(
            user_id=user_id,
            username=username,
            first_name=first_name,
            last_name=last_name,
            language_code=language_code,
        )
        settings = self._default_settings(user_id)
        user.timezone = settings.timezone

        starter = build_starter_content(user_id)
        program = starter.program
        schedule = Schedule(
            user_id=user_id,
            mode=ScheduleMode.CYCLE,
            start_date=date.today(),
            cycle=[workout.id for workout in program.sorted_workouts()],
            cycle_position=0,
        )
        warmup = Warmup(
            user_id=user_id,
            name="Стандартная разминка",
            is_default=True,
            items=[
                WarmupItem(name=name, duration_seconds=duration, reps=reps, order=index)
                for index, (name, duration, reps) in enumerate(DEFAULT_WARMUP_ITEMS)
            ],
        )

        await self._repos.users.save(user)
        await self._repos.users.save_settings(settings)
        await self._repos.exercises.save_many(starter.exercises)
        await self._repos.programs.save(program)
        await self._repos.schedules.save(schedule)
        await self._repos.warmups.save(warmup)

        logger.info(
            "Пользователь %s зарегистрирован: %d упражнений, программа «%s»",
            user_id,
            len(starter.exercises),
            program.name,
        )
        return RegistrationResult(
            user=user,
            settings=settings,
            program=program,
            schedule=schedule,
            exercises=starter.exercises,
            warmup=warmup,
            is_new=True,
        )

    async def _ensure_settings(self, user_id: int) -> UserSettings:
        settings = await self._repos.users.get_settings(user_id)
        if settings is None:
            settings = self._default_settings(user_id)
            await self._repos.users.save_settings(settings)
        return settings

    def _default_settings(self, user_id: int) -> UserSettings:
        return UserSettings(
            user_id=user_id,
            reminder_enabled=True,
            reminder_time=self._config.DEFAULT_REMINDER_TIME,
            timezone=self._config.DEFAULT_TIMEZONE,
        )
