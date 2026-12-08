"""Middleware: регистрация пользователя, контекст и защита от повторных нажатий."""

from __future__ import annotations

import logging
import time
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject

from workout_bot.services.container import Services

logger = logging.getLogger(__name__)


class ServicesMiddleware(BaseMiddleware):
    """Регистрирует пользователя (при первом обращении) и кладёт контекст в ``data``."""

    def __init__(self, services: Services) -> None:
        self.services = services

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        event_from_user = data.get("event_from_user")
        data["services"] = self.services
        data["config"] = self.services.config
        data["repos"] = self.services.repos
        if event_from_user is not None and not event_from_user.is_bot:
            result = await self.services.registration.register(
                event_from_user.id,
                username=event_from_user.username,
                first_name=event_from_user.first_name or "",
                last_name=event_from_user.last_name,
                language_code=event_from_user.language_code,
            )
            data["user"] = result.user
            data["settings"] = result.settings
            data["is_admin"] = self.services.config.is_admin(
                event_from_user.id, event_from_user.username
            )
        return await handler(event, data)


class ThrottlingMiddleware(BaseMiddleware):
    """Защищает от двойных нажатий кнопок.

    Повторные обновления от одного пользователя в пределах ``rate_limit``
    секунд молча отбрасываются.
    """

    def __init__(self, rate_limit: float = 0.5, *, prune_after: float = 300.0) -> None:
        self.rate_limit = rate_limit
        self.prune_after = prune_after
        self._last_seen: dict[int, float] = {}
        self._last_prune = time.monotonic()

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        event_from_user = data.get("event_from_user")
        if event_from_user is None:
            return await handler(event, data)

        now = time.monotonic()
        user_id = event_from_user.id
        last_seen = self._last_seen.get(user_id, 0.0)
        if now - last_seen < self.rate_limit:
            logger.debug("Обновление от %s пропущено (throttling)", user_id)
            callback = data.get("callback_query")
            if callback is not None:
                try:
                    await callback.answer()
                except Exception:  # noqa: BLE001 - best effort
                    pass
            return None

        self._last_seen[user_id] = now
        if now - self._last_prune > self.prune_after:
            cutoff = now - self.prune_after
            self._last_seen = {
                key: value for key, value in self._last_seen.items() if value > cutoff
            }
            self._last_prune = now
        return await handler(event, data)
