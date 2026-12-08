"""Точка входа приложения: собирает Dispatcher и запускает поллинг.

Запуск: ``python -m workout_bot.main``
"""

from __future__ import annotations

import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramNetworkError
from aiogram.fsm.storage.memory import MemoryStorage

from workout_bot.config import Config, get_config, setup_logging
from workout_bot.bot.handlers import get_routers
from workout_bot.bot.middlewares import ServicesMiddleware, ThrottlingMiddleware
from workout_bot.scheduler.reminders import ReminderScheduler
from workout_bot.services.container import Services, build_services

logger = logging.getLogger(__name__)


async def main() -> None:
    config: Config = get_config()
    setup_logging(config.LOG_LEVEL)
    config.validate_runtime(require_token=True)

    services = await build_services(config)

    session: AiohttpSession | None = None
    if config.PROXY_URL.strip():
        session = AiohttpSession(proxy=config.PROXY_URL.strip())
        logger.info("Использую прокси для Telegram API: %s", config.PROXY_URL)

    bot = Bot(
        token=config.BOT_TOKEN,
        session=session,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    scheduler = ReminderScheduler(bot, services.repos)

    dp = Dispatcher(storage=MemoryStorage())
    dp["services"] = services
    dp["config"] = config
    dp["scheduler"] = scheduler

    # Глобальные middleware: регистрация/контекст и защита от двойных нажатий.
    dp.update.outer_middleware(ThrottlingMiddleware())
    dp.update.outer_middleware(ServicesMiddleware(services))

    for router in get_routers():
        dp.include_router(router)

    dp.startup.register(_startup_hook)
    dp.shutdown.register(_shutdown_hook)

    try:
        await bot.delete_webhook(drop_pending_updates=True)
        await dp.start_polling(bot)
    except TelegramNetworkError as exc:
        logger.error(
            "Нет связи с Telegram API: %s\n"
            "Проверьте интернет и при необходимости укажите PROXY_URL в .env "
            "(например, PROXY_URL=http://127.0.0.1:10809).",
            exc,
        )
    finally:
        # start_polling сам закрывает сессию бота; при ошибке до/во время
        # запуска закрываем её вручную, чтобы не оставлять «Unclosed session».
        # close() идемпотентен — повторный вызов безопасен.
        await bot.session.close()
        await services.repos.close()


async def _startup_hook(dispatcher: Dispatcher) -> None:
    services: Services = dispatcher["services"]
    scheduler: ReminderScheduler = dispatcher["scheduler"]
    await scheduler.restore_jobs()
    await services.exports.cleanup_expired()
    logger.info("Приложение готово к работе")


async def _shutdown_hook(dispatcher: Dispatcher) -> None:
    scheduler: ReminderScheduler = dispatcher["scheduler"]
    scheduler.shutdown(wait=False)
    logger.info("Приложение остановлено")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logger.info("Остановка по сигналу пользователя")
