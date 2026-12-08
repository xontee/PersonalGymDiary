"""Хендлеры раздела «Настройки» и экспорта данных."""

from __future__ import annotations

import logging

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from workout_bot.bot.keyboards import (
    cancel_keyboard,
    settings_inline,
    settings_keyboard,
    timezone_inline,
)
from workout_bot.bot.states import SettingsStates
from workout_bot.bot.texts import (
    BTN_CHANGE_TIME,
    BTN_CHANGE_TZ,
    BTN_EXPORT_CSV,
    BTN_EXPORT_JSON,
    BTN_EXPORT_XLSX,
    BTN_MAIN_MENU,
    BTN_REMINDER_OFF,
    BTN_REMINDER_ON,
    BTN_SETTINGS,
    format_settings,
)
from workout_bot.bot.handlers.utils import parse_time

logger = logging.getLogger(__name__)

router = Router(name="settings")


@router.message(F.text == BTN_SETTINGS)
async def open_settings(
    message: Message,
    state: FSMContext,
    settings: object,
) -> None:
    await state.set_state(SettingsStates.viewing)
    await message.answer(
        format_settings(settings),
        parse_mode="HTML",
        reply_markup=settings_keyboard(settings),
    )


@router.callback_query(F.data == "set:view")
async def cb_view(
    query: CallbackQuery,
    state: FSMContext,
    services: object,
    user: object,
) -> None:
    settings = await services.users.get_settings(user.user_id)
    await state.set_state(SettingsStates.viewing)
    await query.message.edit_text(
        format_settings(settings),
        parse_mode="HTML",
        reply_markup=settings_keyboard(settings),
    )
    await query.answer()


@router.message(F.text == BTN_CHANGE_TIME)
async def open_time_menu(
    message: Message,
    state: FSMContext,
    services: object,
    user: object,
) -> None:
    await state.set_state(SettingsStates.awaiting_reminder_time)
    await message.answer(
        "🕒 Введите новое время напоминания в формате ЧЧ:ММ (например, 07:30):",
        reply_markup=cancel_keyboard(),
    )


@router.message(SettingsStates.awaiting_reminder_time)
async def handle_time(
    message: Message,
    state: FSMContext,
    services: object,
    user: object,
) -> None:
    if message.text == "✖️ Отмена":
        await open_settings(
            message, state, await services.users.get_settings(user.user_id)
        )
        return
    try:
        value = parse_time(message.text)
        await services.users.update_settings(user.user_id, reminder_time=value)
        await state.set_state(SettingsStates.viewing)
        await message.answer(
            f"✅ Время напоминания: {value}",
            reply_markup=settings_keyboard(
                await services.users.get_settings(user.user_id)
            ),
        )
    except ValueError as exc:
        await message.answer(f"⚠️ {exc}")


@router.callback_query(F.data == "set:tz_menu")
async def cb_tz_menu(query: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(SettingsStates.awaiting_timezone)
    await query.message.edit_text(
        "🌍 Выберите часовой пояс:",
        reply_markup=timezone_inline(),
    )
    await query.answer()


@router.message(F.text == BTN_CHANGE_TZ)
async def open_tz_menu(message: Message, state: FSMContext) -> None:
    await state.set_state(SettingsStates.awaiting_timezone)
    await message.answer(
        "🌍 Выберите часовой пояс:",
        reply_markup=timezone_inline(),
    )


@router.callback_query(F.data.startswith("set:tz:"))
async def cb_set_tz(
    query: CallbackQuery,
    state: FSMContext,
    services: object,
    user: object,
) -> None:
    zone = query.data.split(":", 2)[2]
    try:
        await services.users.update_settings(user.user_id, timezone=zone)
    except Exception as exc:
        logger.exception("Не удалось установить часовой пояс")
        return await query.answer(f"Ошибка: {exc}", show_alert=True)
    await state.set_state(SettingsStates.viewing)
    settings = await services.users.get_settings(user.user_id)
    await query.message.edit_text(
        format_settings(settings),
        parse_mode="HTML",
        reply_markup=settings_keyboard(settings),
    )
    await query.answer(f"Часовой пояс: {zone}")


@router.message(F.text == BTN_REMINDER_ON)
@router.message(F.text == BTN_REMINDER_OFF)
async def toggle_reminder(
    message: Message,
    state: FSMContext,
    services: object,
    user: object,
) -> None:
    settings = await services.users.get_settings(user.user_id)
    new_value = not settings.reminder_enabled
    await services.users.update_settings(user.user_id, reminder_enabled=new_value)
    settings = await services.users.get_settings(user.user_id)
    await state.set_state(SettingsStates.viewing)
    await message.answer(
        format_settings(settings),
        parse_mode="HTML",
        reply_markup=settings_keyboard(settings),
    )


# --- Экспорт -------------------------------------------------------------
@router.message(F.text == BTN_EXPORT_JSON)
async def export_json(message: Message, services: object, user: object) -> None:
    await _send_export(message, services, user, "json")


@router.message(F.text == BTN_EXPORT_CSV)
async def export_csv(message: Message, services: object, user: object) -> None:
    await _send_export(message, services, user, "csv")


@router.message(F.text == BTN_EXPORT_XLSX)
async def export_xlsx(message: Message, services: object, user: object) -> None:
    await _send_export(message, services, user, "xlsx")


async def _send_export(
    message: Message, services: object, user: object, kind: str
) -> None:
    sent = await message.answer("⏳ Формирую файл экспорта…")
    try:
        if kind == "json":
            export = await services.exports.export_json(user.user_id)
        elif kind == "csv":
            export = await services.exports.export_csv(user.user_id)
        else:
            export = await services.exports.export_xlsx(user.user_id)
    except Exception as exc:
        logger.exception("Ошибка экспорта (%s)", kind)
        await sent.edit_text(f"⚠️ Не удалось сформировать экспорт: {exc}")
        return
    await sent.edit_text(
        "✅ Экспорт готов. В файле только ваши данные.",
        parse_mode="HTML",
    )
    await message.answer_document(
        export.path,
        caption=f"Экспорт данных ({kind.upper()})",
        reply_to_message_id=sent.message_id,
    )
