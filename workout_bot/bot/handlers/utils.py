"""Вспомогательные функции хендлеров."""

from __future__ import annotations

import re
from datetime import date

from aiogram.types import Message

from workout_bot.models import ExerciseResult

_TIME_RE = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")


def parse_weight(text: str) -> float | None:
    value = text.strip().replace(",", ".")
    if value in {"-", "—", ""}:
        return None
    number = float(value)
    if number < 0 or number > 1000:
        raise ValueError("Вес должен быть от 0 до 1000 кг")
    return number


def parse_reps(text: str) -> int | None:
    value = text.strip()
    if value in {"-", "—", ""}:
        return None
    number = int(value)
    if number < 0 or number > 1000:
        raise ValueError("Количество повторений должно быть от 0 до 1000")
    return number


def parse_rpe(text: str) -> float | None:
    value = text.strip().replace(",", ".")
    if value in {"-", "—", ""}:
        return None
    number = float(value)
    if number < 1 or number > 10:
        raise ValueError("RPE должен быть от 1 до 10")
    return number


def parse_time(text: str) -> str:
    value = text.strip()
    match = _TIME_RE.match(value)
    if not match:
        raise ValueError("Время должно быть в формате ЧЧ:ММ, например 18:30")
    hour, minute = int(match.group(1)), int(match.group(2))
    return f"{hour:02d}:{minute:02d}"


def parse_note(text: str) -> str | None:
    value = text.strip()
    if value in {"-", "—", ""}:
        return None
    if len(value) > 2000:
        raise ValueError("Примечание не должно превышать 2000 символов")
    return value


def results_by_slot(results: list[ExerciseResult]) -> dict[str, list[ExerciseResult]]:
    grouped: dict[str, list[ExerciseResult]] = {}
    for item in results:
        grouped.setdefault(item.slot_id, []).append(item)
    return grouped


def today() -> date:
    return date.today()


def short(text: str, limit: int = 60) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


async def reply(message: Message, text: str, **kwargs) -> Message:
    """Отправляет сообщение с учётом HTML-разметки."""
    return await message.answer(text, parse_mode="HTML", **kwargs)
