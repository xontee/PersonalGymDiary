"""Общие хендлеры: /start, /help, главное меню."""

from __future__ import annotations

import logging

from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from workout_bot.bot.keyboards import main_menu_keyboard
from workout_bot.bot.states import MainMenuStates
from workout_bot.bot.texts import BTN_BACK, BTN_CANCEL, BTN_MAIN_MENU
from workout_bot.models import User, UserSettings

logger = logging.getLogger(__name__)

router = Router(name="common")
#: Fallback-роутер регистрируется последним: обрабатывает «Назад» в разделах,
#: которые не перехватили кнопку сами.
fallback_router = Router(name="common_fallback")

START_TEXT = (
    "👋 Привет, {name}!\n\n"
    "Это <b>Personal Gym Diary</b> — твой личный дневник тренировок.\n\n"
    "Здесь можно:\n"
    "• вести программу и расписание;\n"
    "• записывать вес и повторения каждого подхода;\n"
    "• следить за прогрессом и историей;\n"
    "• получать напоминания о тренировках;\n"
    "• выгружать данные в JSON, CSV и Excel.\n\n"
    "Для старта я уже создал тебе программу с упражнениями и расписание. "
    "Выбирай раздел в меню 👇"
)

HELP_TEXT = (
    "ℹ️ <b>Помощь</b>\n\n"
    "• 🏋️ <b>Тренировка</b> — начать или продолжить тренировку, "
    "записать подходы, пропустить упражнение.\n"
    "• 📋 <b>Программы</b> — создавать свои программы: добавлять и удалять "
    "тренировки, добавлять упражнения из библиотеки, менять подходы и "
    "повторения, заменять упражнения с сохранением истории.\n"
    "• 📚 <b>Упражнения</b> — личная библиотека: добавлять упражнения "
    "с выбором группы мышц, смотреть и удалять.\n"
    "• 🗓 <b>Расписание</b> — циклический или фиксированный режим и выходные.\n"
    "• 📈 <b>История</b> — последние тренировки и прогресс по упражнениям.\n"
    "• ⚙️ <b>Настройки</b> — напоминания, часовой пояс, экспорт данных.\n\n"
    "Команды: /start — перезапуск, /menu — главное меню, /help — помощь."
)


async def show_main_menu(message: Message, state: FSMContext, is_admin: bool) -> None:
    await state.set_state(MainMenuStates.menu)
    await message.answer(
        "🏠 <b>Главное меню</b>\n\nВыбери раздел:",
        parse_mode="HTML",
        reply_markup=main_menu_keyboard(is_admin),
    )


@router.message(CommandStart())
async def cmd_start(
    message: Message,
    state: FSMContext,
    user: User,
    is_admin: bool,
) -> None:
    await state.set_state(MainMenuStates.menu)
    name = user.first_name or "друг"
    await message.answer(
        START_TEXT.format(name=name),
        parse_mode="HTML",
        reply_markup=main_menu_keyboard(is_admin),
    )


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    await message.answer(HELP_TEXT, parse_mode="HTML")


@router.message(Command("menu"))
async def cmd_menu(message: Message, state: FSMContext, is_admin: bool) -> None:
    await show_main_menu(message, state, is_admin)


@router.message(F.text == BTN_MAIN_MENU)
async def go_main_menu(message: Message, state: FSMContext, is_admin: bool) -> None:
    await show_main_menu(message, state, is_admin)


@router.message(F.text == BTN_CANCEL)
async def cancel_to_menu(message: Message, state: FSMContext, is_admin: bool) -> None:
    await show_main_menu(message, state, is_admin)


@fallback_router.message(F.text == BTN_BACK)
async def back_to_menu(message: Message, state: FSMContext, is_admin: bool) -> None:
    """Общий fallback для «Назад» — возвращает в главное меню."""
    await show_main_menu(message, state, is_admin)
