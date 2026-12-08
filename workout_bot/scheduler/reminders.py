"""Планировщик напоминаний о тренировках (APScheduler).

Особенности:

* напоминание ставится на локальное время пользователя (его часовой пояс);
* перед отправкой проверяется расписание: в выходной и в день без
  тренировки напоминание не приходит;
* при старте приложения задачи восстанавливаются для всех пользователей;
* повторная постановка задачи для пользователя не создаёт дублей
  (используется стабильный ``job_id``);
* если пользователь заблокировал бота, задача снимается, а учётная запись
  помечается неактивной;
* работа планировщика не блокирует поллинг (AsyncIOScheduler).
"""

from __future__ import annotations

import logging
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from aiogram import Bot
from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from workout_bot.models import User, UserSettings
from workout_bot.repositories.factory import Repositories
from workout_bot.services.schedule_service import ScheduleService

logger = logging.getLogger(__name__)

JOB_ID_PREFIX = "reminder:"


class ReminderScheduler:
    """Управляет задачами напоминаний для всех пользователей."""

    def __init__(self, bot: Bot, repos: Repositories) -> None:
        self._bot = bot
        self._repos = repos
        self._schedules = ScheduleService(repos.schedules)
        self._scheduler = AsyncIOScheduler(timezone="UTC")

    # --- жизненный цикл --------------------------------------------------
    def start(self) -> None:
        if not self._scheduler.running:
            self._scheduler.start()
            logger.info("Планировщик напоминаний запущен")

    def shutdown(self, wait: bool = False) -> None:
        if self._scheduler.running:
            self._scheduler.shutdown(wait=wait)
            logger.info("Планировщик напоминаний остановлен")

    # --- восстановление при старте ---------------------------------------
    async def restore_jobs(self) -> int:
        """Ставит задачи для всех пользователей с включёнными напоминаниями."""
        count = 0
        for user in await self._repos.users.list_all():
            settings = await self._repos.users.get_settings(user.user_id)
            if settings is None or not settings.reminder_enabled:
                continue
            self.schedule_user(user, settings)
            count += 1
        logger.info("Восстановлено задач напоминаний: %d", count)
        return count

    # --- постановка задачи ------------------------------------------------
    def schedule_user(self, user: User, settings: UserSettings) -> bool:
        """Ставит (или обновляет) ежедневное напоминание пользователя.

        Используется стабильный ``job_id``, поэтому повторный вызов
        заменяет задачу, а не создаёт дубль.
        """
        try:
            tz = ZoneInfo(settings.timezone)
        except (ZoneInfoNotFoundError, ValueError):
            logger.warning(
                "Пользователь %s: некорректный часовой пояс %s, пропуск",
                user.user_id,
                settings.timezone,
            )
            return False
        trigger = CronTrigger(
            hour=settings.reminder_hour,
            minute=settings.reminder_minute,
            timezone=tz,
        )
        self._scheduler.add_job(
            self._send_reminder,
            trigger=trigger,
            args=[user.user_id],
            id=f"{JOB_ID_PREFIX}{user.user_id}",
            replace_existing=True,
            coalesce=True,
            max_instances=1,
            misfire_grace_time=3600,
        )
        return True

    def remove_user(self, user_id: int) -> None:
        job_id = f"{JOB_ID_PREFIX}{user_id}"
        try:
            self._scheduler.remove_job(job_id)
        except Exception:  # job may not exist
            pass

    def reschedule_user(self, user: User, settings: UserSettings) -> None:
        """Пересобирает задачу после изменения настроек (время/зона/вкл-выкл)."""
        self.remove_user(user.user_id)
        if settings.reminder_enabled:
            self.schedule_user(user, settings)

    # --- исполнение задачи ------------------------------------------------
    async def _send_reminder(self, user_id: int) -> None:
        try:
            settings = await self._repos.users.get_settings(user_id)
            if settings is None or not settings.reminder_enabled:
                return
            if not await self._should_remind(user_id, settings):
                logger.debug("Пользователь %s: сегодня напоминание не нужно", user_id)
                return
            workout_name = await self._today_workout_name(user_id)
            text = self._build_message(workout_name)
            await self._bot.send_message(user_id, text, parse_mode="HTML")
            logger.info("Напоминание отправлено пользователю %s", user_id)
        except TelegramForbiddenError:
            logger.info("Пользователь %s заблокировал бота — снимаю задачу", user_id)
            self.remove_user(user_id)
            await self._deactivate_user(user_id)
        except TelegramRetryAfter as exc:
            logger.warning(
                "Флуд-лимит при отправке %s: пауза %s сек", user_id, exc.retry_after
            )
        except Exception:  # noqa: BLE001 — задача не должна ронять планировщик
            logger.exception("Ошибка напоминания для пользователя %s", user_id)

    async def _should_remind(self, user_id: int, settings: UserSettings) -> bool:
        """Проверяет расписание и выходные в локальной дате пользователя."""
        try:
            tz = ZoneInfo(settings.timezone)
        except (ZoneInfoNotFoundError, ValueError):
            tz = ZoneInfo("UTC")
        today_local = datetime.now(tz).date()
        # Не напоминаем, если тренировка на сегодня уже завершена.
        session = await self._repos.sessions.get_by_date(user_id, today_local)
        if session is not None and session.status == "completed":
            return False
        return await self._schedules.is_training_day(user_id, today_local)

    async def _today_workout_name(self, user_id: int) -> str | None:
        schedule = await self._repos.schedules.get(user_id)
        if schedule is None:
            return None
        try:
            settings = await self._repos.users.get_settings(user_id)
            tz = ZoneInfo(settings.timezone if settings else "UTC")
        except (ZoneInfoNotFoundError, ValueError):
            tz = ZoneInfo("UTC")
        workout_id = schedule.workout_id_for_date(datetime.now(tz).date())
        if workout_id is None:
            return None
        for program in await self._repos.programs.list(user_id):
            workout = program.find_workout(workout_id)
            if workout is not None:
                return workout.name
        return None

    @staticmethod
    def _build_message(workout_name: str | None) -> str:
        if workout_name:
            return (
                "🏋️ <b>Пора на тренировку!</b>\n\n"
                f"Сегодня по плану: <b>{workout_name}</b>.\n"
                "Открой бота и нажми «Начать тренировку» 💪"
            )
        return (
            "🏋️ <b>Пора на тренировку!</b>\n\n"
            "Сегодня тренировочный день. Открой бота и начни тренировку 💪"
        )

    async def _deactivate_user(self, user_id: int) -> None:
        user = await self._repos.users.get(user_id)
        if user is not None:
            user.is_active = False
            user.touch()
            await self._repos.users.save(user)
