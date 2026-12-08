"""Базовые классы и общие типы для моделей домена.

Все доменные документы содержат поле ``schema_version`` — оно позволяет
эволюционировать формат JSON-хранилища и SQLite без потери данных.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

#: Текущая версия схемы всех документов приложения.
SCHEMA_VERSION = 1


def new_id() -> str:
    """Генерирует стабильный строковый идентификатор (uuid4 hex)."""
    return uuid.uuid4().hex


def utcnow() -> datetime:
    """Текущий момент времени в UTC (aware)."""
    return datetime.now(timezone.utc)


class BaseDomainModel(BaseModel):
    """Базовая модель домена.

    Запрещает неизвестные поля, чтобы опечатки в JSON не «проглатывались»,
    и фиксирует версию схемы документа.
    """

    model_config = ConfigDict(
        extra="forbid",
        validate_assignment=True,
        use_enum_values=True,
        str_strip_whitespace=True,
    )

    schema_version: int = Field(default=SCHEMA_VERSION, ge=1)


class UserScopedModel(BaseDomainModel):
    """Модель, жёстко привязанная к владельцу данных."""

    id: str = Field(default_factory=new_id)
    user_id: int = Field(gt=0)


class Weekday(StrEnum):
    """День недели. Значение 0 — понедельник (совпадает с ``date.weekday``)."""

    MONDAY = "monday"
    TUESDAY = "tuesday"
    WEDNESDAY = "wednesday"
    THURSDAY = "thursday"
    FRIDAY = "friday"
    SATURDAY = "saturday"
    SUNDAY = "sunday"

    @property
    def index(self) -> int:
        return WEEKDAY_ORDER.index(self.value)

    @classmethod
    def from_date(cls, value: date) -> "Weekday":
        return cls(WEEKDAY_ORDER[value.weekday()])

    @property
    def title_ru(self) -> str:
        return WEEKDAY_TITLES_RU[self.value]


WEEKDAY_ORDER: list[str] = [
    Weekday.MONDAY.value,
    Weekday.TUESDAY.value,
    Weekday.WEDNESDAY.value,
    Weekday.THURSDAY.value,
    Weekday.FRIDAY.value,
    Weekday.SATURDAY.value,
    Weekday.SUNDAY.value,
]

WEEKDAY_TITLES_RU: dict[str, str] = {
    "monday": "Понедельник",
    "tuesday": "Вторник",
    "wednesday": "Среда",
    "thursday": "Четверг",
    "friday": "Пятница",
    "saturday": "Суббота",
    "sunday": "Воскресенье",
}


class SessionStatus(StrEnum):
    """Статус тренировки."""

    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class ScheduleMode(StrEnum):
    """Режим работы расписания.

    ``fixed`` — тренировки привязаны к дням недели;
    ``cycle`` — тренировки идут по кругу, пропуск не сдвигает цикл.
    """

    FIXED = "fixed"
    CYCLE = "cycle"


class WeightUnit(StrEnum):
    """Единицы измерения веса."""

    KG = "kg"
    LB = "lb"


def to_local_date(value: datetime, tz_name: str) -> date:  # pragma: no cover - helper
    """Переводит aware-дату в локальную дату указанного часового пояса."""
    from zoneinfo import ZoneInfo

    return value.astimezone(ZoneInfo(tz_name)).date()
