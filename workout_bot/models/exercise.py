"""Модель упражнения (библиотека пользователя)."""

from __future__ import annotations

from datetime import datetime

from pydantic import Field

from .base import UserScopedModel, utcnow


class Exercise(UserScopedModel):
    """Упражнение в личной библиотеке пользователя.

    Пользователь может создавать собственные упражнения; стартовая
    библиотека копируется при регистрации, поэтому упражнения одного
    пользователя не видны другому.
    """

    name: str = Field(min_length=1, max_length=120)
    muscle_group: str = Field(default="general", max_length=64)
    equipment: str | None = Field(default=None, max_length=64)
    description: str | None = Field(default=None, max_length=1000)
    #: Группа прогрессии: упражнения с одинаковым значением считаются
    #: взаимозаменяемыми при поиске «последнего результата».
    progression_group: str | None = Field(default=None, max_length=120)
    is_custom: bool = True
    is_archived: bool = False
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)

    @property
    def group_key(self) -> str:
        """Ключ для поиска результатов: группа прогрессии или имя."""
        return (self.progression_group or self.name).strip().lower()
