"""Модели пользователя и его настроек."""

from __future__ import annotations

import re
from datetime import datetime

from pydantic import Field, field_validator

from .base import BaseDomainModel, WeightUnit, utcnow

_TIME_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


class User(BaseDomainModel):
    """Запись пользователя Telegram.

    ``user_id`` совпадает с Telegram user id и служит первичным ключом.
    """

    user_id: int = Field(gt=0)
    username: str | None = None
    first_name: str = Field(default="", max_length=128)
    last_name: str | None = Field(default=None, max_length=128)
    language_code: str | None = None
    timezone: str = "Europe/Moscow"
    is_active: bool = True
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)
    last_seen_at: datetime = Field(default_factory=utcnow)

    @property
    def display_name(self) -> str:
        name = self.first_name.strip()
        if self.username:
            return f"{name} (@{self.username})" if name else f"@{self.username}"
        return name or f"user {self.user_id}"

    def touch(self) -> None:
        """Обновляет отметку активности."""
        self.updated_at = utcnow()
        self.last_seen_at = self.updated_at


class UserSettings(BaseDomainModel):
    """Персональные настройки пользователя."""

    user_id: int = Field(gt=0)
    reminder_enabled: bool = True
    reminder_time: str = "18:00"
    timezone: str = "Europe/Moscow"
    weight_unit: WeightUnit = WeightUnit.KG
    week_starts_on_monday: bool = True
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)

    @field_validator("reminder_time")
    @classmethod
    def _validate_time(cls, value: str) -> str:
        if not _TIME_RE.match(value):
            raise ValueError("reminder_time должен быть в формате ЧЧ:ММ")
        return value

    @property
    def reminder_hour(self) -> int:
        return int(self.reminder_time.split(":")[0])

    @property
    def reminder_minute(self) -> int:
        return int(self.reminder_time.split(":")[1])
