"""Хендлеры раздела «Расписание»."""

from __future__ import annotations

import logging

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from workout_bot.bot.keyboards import (
    rest_days_inline,
    schedule_keyboard,
    schedule_mode_inline,
    workouts_inline,
)
from workout_bot.bot.states import ScheduleStates
from workout_bot.bot.texts import (
    BTN_CYCLE_VIEW,
    BTN_REST_DAYS,
    BTN_SCHEDULE,
    BTN_SCHEDULE_MODE,
    format_schedule,
    weekday_title,
)
from workout_bot.models.base import WEEKDAY_ORDER, WEEKDAY_TITLES_RU

logger = logging.getLogger(__name__)

router = Router(name="schedule")


@router.message(F.text == BTN_SCHEDULE)
async def open_schedule(
    message: Message,
    state: FSMContext,
    services: object,
    user: object,
) -> None:
    await state.set_state(ScheduleStates.viewing)
    schedule = await services.schedules.get(user.user_id)
    workout_names = await _workout_names(services, user)
    await message.answer(
        format_schedule(schedule, workout_names),
        parse_mode="HTML",
        reply_markup=schedule_keyboard(),
    )


@router.callback_query(F.data == "sched:view")
async def cb_view(
    query: CallbackQuery,
    state: FSMContext,
    services: object,
    user: object,
) -> None:
    schedule = await services.schedules.get(user.user_id)
    workout_names = await _workout_names(services, user)
    await state.set_state(ScheduleStates.viewing)
    await query.message.edit_text(
        format_schedule(schedule, workout_names),
        parse_mode="HTML",
        reply_markup=schedule_keyboard(),
    )
    await query.answer()


@router.message(F.text == BTN_SCHEDULE_MODE)
async def open_mode_menu(
    message: Message,
    state: FSMContext,
    services: object,
    user: object,
) -> None:
    schedule = await services.schedules.get(user.user_id)
    current = schedule.mode if schedule else None
    await state.set_state(ScheduleStates.choosing_mode)
    await message.answer(
        "🗓 <b>Режим расписания</b>\n\n"
        "🔁 <b>Цикл</b> — тренировки идут по кругу; пропуск не сдвигает цикл.\n"
        "📅 <b>По дням недели</b> — каждая тренировка закреплена за днём.",
        parse_mode="HTML",
        reply_markup=schedule_mode_inline(current),
    )


@router.message(F.text == BTN_REST_DAYS)
async def open_rest_menu(
    message: Message,
    state: FSMContext,
    services: object,
    user: object,
) -> None:
    schedule = await services.schedules.get(user.user_id)
    if schedule is None:
        await message.answer("Расписание не найдено.", reply_markup=schedule_keyboard())
        return
    await state.set_state(ScheduleStates.choosing_rest_days)
    await message.answer(
        "🛌 <b>Выходные дни</b>\n\n"
        "Отмеченные дни — отдых, тренировок в них не будет.",
        parse_mode="HTML",
        reply_markup=rest_days_inline(schedule),
    )


@router.message(F.text == BTN_CYCLE_VIEW)
async def open_cycle_view(
    message: Message,
    state: FSMContext,
    services: object,
    user: object,
) -> None:
    schedule = await services.schedules.get(user.user_id)
    if schedule is None:
        await message.answer("Расписание не найдено.", reply_markup=schedule_keyboard())
        return
    workout_names = await _workout_names(services, user)
    lines = ["🔁 <b>Цикл тренировок</b>\n"]
    position = schedule.cycle_position % max(len(schedule.cycle), 1)
    for index, workout_id in enumerate(schedule.cycle):
        marker = "➡️" if index == position else "  "
        lines.append(f"{marker} {index + 1}. {workout_names.get(workout_id, '—')}")
    lines.append("\nПозиция сдвигается только при завершении тренировки.")
    await message.answer(
        "\n".join(lines), parse_mode="HTML", reply_markup=schedule_keyboard()
    )


@router.callback_query(F.data == "sched:mode")
async def cb_mode_menu(
    query: CallbackQuery,
    state: FSMContext,
    services: object,
    user: object,
) -> None:
    schedule = await services.schedules.get(user.user_id)
    current = schedule.mode if schedule else None
    await state.set_state(ScheduleStates.choosing_mode)
    await query.message.edit_text(
        "🗓 <b>Режим расписания</b>\n\n"
        "🔁 <b>Цикл</b> — тренировки идут по кругу; пропуск не сдвигает цикл.\n"
        "📅 <b>По дням недели</b> — каждая тренировка закреплена за днём.",
        parse_mode="HTML",
        reply_markup=schedule_mode_inline(current),
    )
    await query.answer()


@router.callback_query(F.data == "sched:mode:cycle")
async def cb_mode_cycle(
    query: CallbackQuery,
    state: FSMContext,
    services: object,
    user: object,
) -> None:
    schedule = await services.schedules.get(user.user_id)
    if schedule is None:
        return await query.answer("Расписание не найдено", show_alert=True)
    from workout_bot.models import ScheduleMode

    schedule.mode = ScheduleMode.CYCLE
    await services.schedules.save(schedule)
    await query.answer("Режим: цикл")
    await cb_view(query, state, services, user)


@router.callback_query(F.data == "sched:mode:fixed")
async def cb_mode_fixed(
    query: CallbackQuery,
    state: FSMContext,
    services: object,
    user: object,
) -> None:
    schedule = await services.schedules.get(user.user_id)
    if schedule is None:
        return await query.answer("Расписание не найдено", show_alert=True)
    from workout_bot.models import ScheduleMode

    schedule.mode = ScheduleMode.FIXED
    await services.schedules.save(schedule)
    await query.answer("Режим: по дням недели")
    await cb_view(query, state, services, user)


@router.callback_query(F.data == "sched:rest")
async def cb_rest_menu(
    query: CallbackQuery,
    state: FSMContext,
    services: object,
    user: object,
) -> None:
    schedule = await services.schedules.get(user.user_id)
    if schedule is None:
        return await query.answer("Расписание не найдено", show_alert=True)
    await state.set_state(ScheduleStates.choosing_rest_days)
    await query.message.edit_text(
        "🛌 <b>Выходные дни</b>\n\n"
        "Отмеченные дни — отдых, тренировок в них не будет.",
        parse_mode="HTML",
        reply_markup=rest_days_inline(schedule),
    )
    await query.answer()


@router.callback_query(F.data.startswith("sched:rest:"))
async def cb_toggle_rest(
    query: CallbackQuery,
    state: FSMContext,
    services: object,
    user: object,
) -> None:
    weekday = query.data.split(":", 2)[2]
    schedule = await services.schedules.get(user.user_id)
    if schedule is None:
        return await query.answer("Расписание не найдено", show_alert=True)
    current = {str(item) for item in schedule.rest_days}
    if weekday in current:
        current.discard(weekday)
    else:
        current.add(weekday)
    await services.schedules.update_rest_days(user.user_id, list(current))
    schedule = await services.schedules.get(user.user_id)
    await query.message.edit_reply_markup(reply_markup=rest_days_inline(schedule))
    await query.answer()


@router.callback_query(F.data == "sched:rest_done")
async def cb_rest_done(
    query: CallbackQuery,
    state: FSMContext,
    services: object,
    user: object,
) -> None:
    await query.answer("Выходные сохранены")
    await cb_view(query, state, services, user)


@router.callback_query(F.data == "sched:cycle")
async def cb_show_cycle(
    query: CallbackQuery,
    state: FSMContext,
    services: object,
    user: object,
) -> None:
    schedule = await services.schedules.get(user.user_id)
    if schedule is None:
        return await query.answer("Расписание не найдено", show_alert=True)
    workout_names = await _workout_names(services, user)
    lines = ["🔁 <b>Цикл тренировок</b>\n"]
    for index, workout_id in enumerate(schedule.cycle):
        marker = (
            "➡️"
            if index == schedule.cycle_position % max(len(schedule.cycle), 1)
            else "  "
        )
        lines.append(f"{marker} {index + 1}. {workout_names.get(workout_id, '—')}")
    lines.append("\nПозиция сбрасывается только при завершении тренировки.")
    await query.message.edit_text("\n".join(lines), parse_mode="HTML")
    await query.answer()


async def _workout_names(services: object, user: object) -> dict[str, str]:
    names: dict[str, str] = {}
    for program in await services.programs.list(user.user_id):
        for workout in program.workouts:
            names[workout.id] = workout.name
    return names
