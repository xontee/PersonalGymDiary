"""Сервис управления разминкой."""

from __future__ import annotations

import logging
from typing import Any

from workout_bot.models import Warmup, WarmupItem
from workout_bot.repositories.interfaces import (
    NotFoundError,
    WarmupRepository,
)

logger = logging.getLogger(__name__)


class WarmupService:
    """Управление разминками пользователя."""

    def __init__(self, warmups: WarmupRepository) -> None:
        self._warmups = warmups

    async def list(self, user_id: int) -> list[Warmup]:
        return await self._warmups.list(user_id)

    async def get(self, user_id: int, warmup_id: str) -> Warmup | None:
        return await self._warmups.get(user_id, warmup_id)

    async def get_or_raise(self, user_id: int, warmup_id: str) -> Warmup:
        warmup = await self._warmups.get(user_id, warmup_id)
        if warmup is None:
            raise NotFoundError(f"Разминка {warmup_id} не найдена")
        return warmup

    async def create(
        self,
        user_id: int,
        name: str,
        *,
        items: list[WarmupItem] | None = None,
        is_default: bool = False,
    ) -> Warmup:
        name = name.strip()
        if not name:
            raise ValueError("Название разминки не может быть пустым")
        warmup = Warmup(
            user_id=user_id,
            name=name,
            items=items or [],
            is_default=is_default,
        )
        return await self._warmups.save(warmup)

    async def update(
        self, user_id: int, warmup_id: str, **fields: Any
    ) -> Warmup:
        warmup = await self.get_or_raise(user_id, warmup_id)
        for key, value in fields.items():
            if value is not None and key in type(warmup).model_fields:
                setattr(warmup, key, value)
        return await self._warmups.save(warmup)

    async def delete(self, user_id: int, warmup_id: str) -> bool:
        return await self._warmups.delete(user_id, warmup_id)

    async def get_default(self, user_id: int) -> Warmup | None:
        warmups = await self.list(user_id)
        for w in warmups:
            if w.is_default:
                return w
        return None
