"""Сборка всех роутеров бота.

Порядок регистрации важен: специфичные роутеры подключаются раньше
fallback-роутера общего раздела.
"""

from __future__ import annotations

from aiogram import Router

from . import (
    admin,
    common,
    exercises,
    history,
    programs,
    schedule,
    settings,
    workout,
)


def get_routers() -> list[Router]:
    """Возвращает роутеры в порядке регистрации."""
    return [
        common.router,
        workout.router,
        exercises.router,
        programs.router,
        schedule.router,
        history.router,
        settings.router,
        admin.router,
        common.fallback_router,
    ]


__all__ = ["get_routers"]
