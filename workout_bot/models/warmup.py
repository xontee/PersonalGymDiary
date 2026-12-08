"""Модели разминки."""

from __future__ import annotations

from pydantic import Field

from .base import BaseDomainModel, UserScopedModel, new_id


class WarmupItem(BaseDomainModel):
    """Один элемент разминки (упражнение, подход, растяжка)."""

    id: str = Field(default_factory=new_id)
    name: str = Field(min_length=1, max_length=120)
    duration_seconds: int | None = Field(default=None, ge=0, le=3600)
    reps: int | None = Field(default=None, ge=0, le=1000)
    order: int = Field(default=0, ge=0)
    notes: str | None = Field(default=None, max_length=500)


class Warmup(UserScopedModel):
    """Комплект разминки пользователя."""

    name: str = Field(min_length=1, max_length=120)
    items: list[WarmupItem] = Field(default_factory=list)
    is_default: bool = False

    def sorted_items(self) -> list[WarmupItem]:
        return sorted(self.items, key=lambda item: (item.order, item.id))
