"""Хендлеры раздела «История»."""

from __future__ import annotations

import logging

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from workout_bot.bot.keyboards import (
    history_exercises_inline,
    history_keyboard,
    history_sessions_inline,
)
from workout_bot.bot.states import HistoryStates
from workout_bot.bot.texts import (
    BTN_HISTORY,
    BTN_PROGRESS,
    format_date,
    format_result_line,
    format_session_summary,
    format_weight,
)

logger = logging.getLogger(__name__)

router = Router(name="history")


@router.message(F.text == BTN_HISTORY)
async def open_history(
    message: Message,
    state: FSMContext,
    services: object,
    user: object,
) -> None:
    await state.set_state(HistoryStates.browsing)
    sessions = await services.workouts.list_sessions(
        user.user_id, status="completed", limit=20
    )
    if not sessions:
        await message.answer(
            "📈 <b>История</b>\n\nЗавершённых тренировок пока нет.",
            parse_mode="HTML",
            reply_markup=history_keyboard(),
        )
        return
    await message.answer(
        "📈 <b>История тренировок</b>\n\nВыберите тренировку:",
        parse_mode="HTML",
        reply_markup=history_sessions_inline(sessions),
    )


@router.callback_query(F.data.startswith("hist:session:"))
async def cb_session(
    query: CallbackQuery,
    state: FSMContext,
    services: object,
    user: object,
) -> None:
    session_id = query.data.split(":", 2)[2]
    session = await services.workouts.get_session(user.user_id, session_id)
    if session is None:
        return await query.answer("Тренировка не найдена")
    results = await services.workouts.get_session_results(user.user_id, session_id)
    await state.set_state(HistoryStates.viewing_session)
    await query.message.edit_text(
        format_session_summary(session, results),
        parse_mode="HTML",
        reply_markup=_session_back_kb(),
    )
    await query.answer()


def _session_back_kb():
    from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="⬅️ К истории", callback_data="hist:list")]
        ]
    )


@router.callback_query(F.data == "hist:list")
async def cb_list(
    query: CallbackQuery,
    state: FSMContext,
    services: object,
    user: object,
) -> None:
    sessions = await services.workouts.list_sessions(
        user.user_id, status="completed", limit=20
    )
    await state.set_state(HistoryStates.browsing)
    if not sessions:
        await query.message.edit_text(
            "Завершённых тренировок пока нет.", parse_mode="HTML"
        )
    else:
        await query.message.edit_text(
            "📈 <b>История тренировок</b>",
            parse_mode="HTML",
            reply_markup=history_sessions_inline(sessions),
        )
    await query.answer()


@router.callback_query(F.data == "hist:progress")
async def cb_progress(
    query: CallbackQuery,
    state: FSMContext,
    services: object,
    user: object,
) -> None:
    exercises = await services.exercises.list(user.user_id)
    if not exercises:
        return await query.answer("Нет упражнений", show_alert=True)
    await state.set_state(HistoryStates.viewing_exercise)
    await query.message.edit_text(
        "📈 <b>Прогресс по упражнению</b>\n\nВыберите упражнение:",
        parse_mode="HTML",
        reply_markup=history_exercises_inline(exercises, back_callback="hist:list"),
    )
    await query.answer()


@router.message(F.text == BTN_PROGRESS)
async def open_progress(
    message: Message,
    state: FSMContext,
    services: object,
    user: object,
) -> None:
    exercises = await services.exercises.list(user.user_id)
    await state.set_state(HistoryStates.viewing_exercise)
    if not exercises:
        await message.answer(
            "Нет упражнений.",
            reply_markup=history_keyboard(),
        )
        return
    await message.answer(
        "📈 <b>Прогресс по упражнению</b>\n\nВыберите упражнение:",
        parse_mode="HTML",
        reply_markup=history_exercises_inline(exercises, back_callback="hist:list"),
    )


@router.callback_query(F.data.startswith("hist:exercise:"))
async def cb_exercise_history(
    query: CallbackQuery,
    state: FSMContext,
    services: object,
    user: object,
) -> None:
    exercise_id = query.data.split(":", 2)[2]
    exercise = await services.exercises.get(user.user_id, exercise_id)
    if exercise is None:
        return await query.answer("Упражнение не найдено")
    group = await services.exercises.progression_group_members(
        user.user_id, exercise_id
    )
    history = await services.results.get_progression_history(
        user.user_id, [e.id for e in group], limit=15
    )
    lines = [f"📈 <b>{exercise.name}</b>"]
    if len(group) > 1:
        lines.append("<i>Учтена группа прогрессии</i>")
    if not history:
        lines.append("\nРезультатов пока нет.")
    else:
        lines.append("")
        sessions = {
            s.id: s
            for s in await services.workouts.list_sessions(user.user_id, limit=200)
        }
        for result in history:
            session = sessions.get(result.session_id)
            day = format_date(session.session_date) if session else "—"
            lines.append(f"{day} · {format_result_line(result)}")
    await query.message.edit_text(
        "\n".join(lines),
        parse_mode="HTML",
        reply_markup=_session_back_kb(),
    )
    await query.answer()
