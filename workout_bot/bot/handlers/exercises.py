"""Хендлеры раздела «Упражнения»."""

from __future__ import annotations

import logging

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.filters import CommandStart, StateFilter
from aiogram.types import CallbackQuery, Message

from workout_bot.bot.keyboards import (
    cancel_keyboard,
    confirm_inline,
    exercises_inline,
    exercises_keyboard,
    muscle_group_inline,
)
from workout_bot.bot.states import ExerciseStates
from workout_bot.bot.texts import (
    BTN_ADD,
    BTN_BACK,
    BTN_CANCEL,
    BTN_DELETE,
    BTN_EXERCISES,
    BTN_MAIN_MENU,
    format_exercise_detail,
    muscle_group_title,
)

logger = logging.getLogger(__name__)

router = Router(name="exercises")


@router.message(F.text == BTN_EXERCISES)
async def open_exercises(
    message: Message,
    state: FSMContext,
    services: object,
    user: object,
) -> None:
    await state.set_state(ExerciseStates.browsing)
    exercises = await services.exercises.list(user.user_id)
    if not exercises:
        await message.answer(
            "📚 <b>Упражнения</b>\n\nБиблиотека пуста.\n"
            "Нажмите «➕ Добавить», чтобы создать первое упражнение.",
            parse_mode="HTML",
            reply_markup=exercises_keyboard(),
        )
        return
    await message.answer(
        f"📚 <b>Упражнения</b> ({len(exercises)})\n\nВыберите упражнение:",
        parse_mode="HTML",
        reply_markup=exercises_inline(exercises, show_add=True),
    )


@router.callback_query(F.data == "ex:list")
async def cb_list(
    query: CallbackQuery,
    state: FSMContext,
    services: object,
    user: object,
) -> None:
    exercises = await services.exercises.list(user.user_id)
    await state.set_state(ExerciseStates.browsing)
    if not exercises:
        await query.message.edit_text("Библиотека пуста.", parse_mode="HTML")
    else:
        await query.message.edit_text(
            f"📚 <b>Упражнения</b> ({len(exercises)})",
            parse_mode="HTML",
            reply_markup=exercises_inline(exercises, show_add=True),
        )
    await query.answer()


@router.callback_query(F.data.startswith("ex:view:"))
async def cb_view(
    query: CallbackQuery,
    state: FSMContext,
    services: object,
    user: object,
) -> None:
    exercise_id = query.data.split(":", 2)[2]
    exercise = await services.exercises.get(user.user_id, exercise_id)
    if exercise is None:
        return await query.answer("Упражнение не найдено")
    await state.set_state(ExerciseStates.viewing)
    await state.update_data(exercise_id=exercise_id)
    await query.message.edit_text(
        format_exercise_detail(exercise) + "\n\nВыберите действие:",
        parse_mode="HTML",
        reply_markup=_exercise_actions(exercise_id),
    )
    await query.answer()


def _exercise_actions(exercise_id: str):
    from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🗑 Удалить", callback_data=f"ex:delete:{exercise_id}"
                )
            ],
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="ex:list")],
        ]
    )


@router.callback_query(F.data.startswith("ex:delete:"))
async def cb_ask_delete(
    query: CallbackQuery,
    state: FSMContext,
    services: object,
    user: object,
) -> None:
    exercise_id = query.data.split(":", 2)[2]
    await query.message.edit_text(
        "🗑 Удалить упражнение? Действие необратимо.",
        parse_mode="HTML",
        reply_markup=confirm_inline(f"del_ex:{exercise_id}", back_callback="ex:list"),
    )
    await query.answer()


@router.callback_query(F.data.startswith("confirm:del_ex:"))
async def cb_delete(
    query: CallbackQuery,
    state: FSMContext,
    services: object,
    user: object,
) -> None:
    exercise_id = query.data.split(":", 2)[2]
    await services.exercises.delete(user.user_id, exercise_id)
    await query.message.edit_text("🗑 Упражнение удалено.", parse_mode="HTML")
    await cb_list(query, state, services, user)


# --- Добавление упражнения -----------------------------------------------
async def _begin_add(message: Message, state: FSMContext) -> None:
    await state.set_state(ExerciseStates.awaiting_name)
    await message.answer(
        "➕ <b>Новое упражнение</b>\n\n" "Введите название (до 120 символов):",
        parse_mode="HTML",
        reply_markup=cancel_keyboard(),
    )


@router.message(
    StateFilter(ExerciseStates.browsing, ExerciseStates.viewing), F.text == BTN_ADD
)
async def start_add(message: Message, state: FSMContext) -> None:
    """Кнопка «➕ Добавить» в разделе упражнений (не перехватывает её в «Программах»)."""
    await _begin_add(message, state)


@router.callback_query(F.data == "ex:add")
async def cb_start_add(
    query: CallbackQuery,
    state: FSMContext,
) -> None:
    """Кнопка «➕ Добавить» в inline-списке упражнений."""
    await state.set_state(ExerciseStates.awaiting_name)
    await query.message.answer(
        "➕ <b>Новое упражнение</b>\n\n" "Введите название (до 120 символов):",
        parse_mode="HTML",
        reply_markup=cancel_keyboard(),
    )
    await query.answer()


@router.message(ExerciseStates.awaiting_name)
async def handle_name(
    message: Message,
    state: FSMContext,
    services: object,
    user: object,
) -> None:
    if message.text in (BTN_CANCEL, BTN_BACK, BTN_MAIN_MENU):
        await state.set_state(ExerciseStates.browsing)
        await open_exercises(message, state, services, user)
        return
    name = (message.text or "").strip()
    if not name or len(name) > 120:
        await message.answer(
            "Нужен текстовый ответ: название от 1 до 120 символов. "
            "Попробуйте ещё раз:"
        )
        return
    # Проверяем дубликат заранее, чтобы не начинать выбор группы впустую.
    existing = await services.repos.exercises.find_by_name(user.user_id, name)
    if existing is not None:
        await message.answer(
            f"⚠️ Упражнение «{name}» уже существует. Введите другое название:"
        )
        return
    await state.update_data(new_exercise_name=name)
    await state.set_state(ExerciseStates.awaiting_group)
    await message.answer(
        f"Упражнение «<b>{name}</b>».\n\nВыберите группу мышц:",
        parse_mode="HTML",
        reply_markup=muscle_group_inline("ex:newgroup"),
    )


@router.callback_query(F.data.startswith("ex:newgroup:"))
async def cb_newgroup(
    query: CallbackQuery,
    state: FSMContext,
    services: object,
    user: object,
) -> None:
    muscle_group = query.data.split(":", 2)[2]
    data = await state.get_data()
    name = data.get("new_exercise_name")
    if not name:
        await state.set_state(ExerciseStates.browsing)
        return await query.answer("Начните добавление заново", show_alert=True)
    try:
        exercise = await services.exercises.create(
            user.user_id, name, muscle_group=muscle_group
        )
    except ValueError as exc:
        await state.set_state(ExerciseStates.browsing)
        await query.message.answer(f"⚠️ {exc}", parse_mode="HTML")
        await query.answer()
        return
    await state.set_state(ExerciseStates.browsing)
    await query.message.answer(
        f"✅ Упражнение «<b>{exercise.name}</b>» добавлено "
        f"(группа: {muscle_group_title(exercise.muscle_group)}).",
        parse_mode="HTML",
    )
    exercises = await services.exercises.list(user.user_id)
    await query.message.answer(
        f"📚 <b>Упражнения</b> ({len(exercises)})",
        parse_mode="HTML",
        reply_markup=exercises_inline(exercises, show_add=True),
    )
    await query.answer()
