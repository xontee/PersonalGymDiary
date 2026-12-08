"""Административные хендлеры (доступны только ADMIN_IDS)."""

from __future__ import annotations

import logging

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from workout_bot.bot.keyboards import admin_keyboard
from workout_bot.bot.states import AdminStates
from workout_bot.bot.texts import BTN_ADMIN, format_date, format_datetime
from workout_bot.models import User

logger = logging.getLogger(__name__)

router = Router(name="admin")


async def _guard(message: Message, is_admin: bool) -> bool:
    if not is_admin:
        await message.answer("⛔ Доступ запрещён.")
        return False
    return True


@router.message(F.text == BTN_ADMIN)
async def open_admin(
    message: Message,
    state: FSMContext,
    services: object,
    is_admin: bool,
) -> None:
    if not await _guard(message, is_admin):
        return
    await state.set_state(AdminStates.viewing)
    users = await services.users.list_users(include_inactive=True)
    lines = [f"👥 <b>Пользователи: {len(users)}</b>", ""]
    for user in users[:50]:
        lines.append(
            f"• {user.user_id} · {user.display_name} · с {format_date(user.created_at.date())}"
        )
    await message.answer(
        "\n".join(lines) or "Нет пользователей.",
        parse_mode="HTML",
        reply_markup=admin_keyboard(),
    )


@router.message(F.text.startswith("/stats"))
async def cmd_stats(message: Message, services: object, is_admin: bool) -> None:
    if not await _guard(message, is_admin):
        return
    users = await services.users.list_users(include_inactive=True)
    total_sessions = 0
    total_results = 0
    for user in users:
        sessions = await services.workouts.list_sessions(user.user_id)
        results = await services.results.list_all(user.user_id)
        total_sessions += len(sessions)
        total_results += len(results)
    await message.answer(
        "📊 <b>Статистика</b>\n\n"
        f"Пользователей: {len(users)}\n"
        f"Тренировок: {total_sessions}\n"
        f"Записанных подходов: {total_results}\n"
        f"Хранилище: {services.repos.backend}",
        parse_mode="HTML",
    )
