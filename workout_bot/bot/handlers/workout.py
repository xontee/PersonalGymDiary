"""Хендлеры раздела тренировки.

Сценарий:
1. Главное меню → «🏋️ Тренировка»
2. Если есть активная сессия — «Продолжить», иначе — «Начать»
3. При старте создаётся сессия со снимком программы
4. Поочерёдно записываются результаты подходов
5. Сессия завершается (сдвиг цикла) или отменяется (без сдвига)
"""

from __future__ import annotations

import logging
from datetime import date

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from workout_bot.bot.keyboards import (
    confirm_inline,
    session_slots_inline,
    slot_detail_inline,
    workout_menu_keyboard,
    workouts_start_inline,
)
from workout_bot.bot.states import WorkoutStates
from workout_bot.bot.texts import (
    BTN_BACK,
    BTN_CANCEL,
    BTN_CONTINUE_WORKOUT,
    BTN_ENTER_RESULT,
    BTN_FINISH_WORKOUT,
    BTN_MAIN_MENU,
    BTN_SKIP_EXERCISE,
    BTN_START_WORKOUT,
    BTN_YES,
    format_session_header,
    format_session_summary,
    format_session_view,
    format_weight,
)
from workout_bot.models.base import SessionStatus
from workout_bot.bot.handlers.utils import (
    parse_note,
    parse_rpe,
    parse_reps,
    parse_weight,
    results_by_slot,
    short,
    today,
)

logger = logging.getLogger(__name__)

router = Router(name="workout")


# --- Главное меню → Тренировка ------------------------------------------
@router.message(F.text == "🏋️ Тренировка")
async def open_workout_menu(
    message: Message,
    state: FSMContext,
    services: object,
    user: object,
) -> None:
    svc = services.workouts
    active = await svc.get_active_session(user.user_id)
    if active:
        await state.set_state(WorkoutStates.viewing)
        await state.update_data(session_id=active.id)
        await message.answer(
            f"⏩ Активная сессия: <b>{active.workout_name}</b> "
            f"({active.session_date})\n\nВыберите действие:",
            parse_mode="HTML",
            reply_markup=workout_menu_keyboard(has_active=True, can_start=False),
        )
        return
    program = await services.programs.get_active(user.user_id)
    schedule = await services.schedules.get(user.user_id)
    d = today()
    workout_id = schedule.workout_id_for_date(d) if schedule else None
    if program and workout_id:
        workout = program.find_workout(workout_id)
        if workout:
            await message.answer(
                f"🏋️ Сегодня по плану: <b>{workout.name}</b>\n"
                f"{len(workout.exercises)} упражнений.\n\nВыберите действие:",
                parse_mode="HTML",
                reply_markup=workout_menu_keyboard(has_active=False, can_start=True),
            )
            return
    await message.answer(
        "На сегодня тренировка не запланирована.\n\n" "Выберите действие:",
        reply_markup=workout_menu_keyboard(has_active=False, can_start=True),
    )


# --- Продолжить / Начать ------------------------------------------------
@router.message(F.text == BTN_CONTINUE_WORKOUT)
async def continue_workout(
    message: Message,
    state: FSMContext,
    services: object,
    user: object,
) -> None:
    active = await services.workouts.get_active_session(user.user_id)
    if active:
        await _render_session(message, state, services, user, active.id)
    else:
        await message.answer(
            "Активная сессия не найдена.",
            reply_markup=workout_menu_keyboard(has_active=False, can_start=True),
        )


@router.message(F.text == BTN_START_WORKOUT)
async def start_workout(
    message: Message,
    state: FSMContext,
    services: object,
    user: object,
) -> None:
    program = await services.programs.get_active(user.user_id)
    if program is None:
        await message.answer(
            "Нет активной программы.",
            reply_markup=workout_menu_keyboard(has_active=False, can_start=False),
        )
        return
    schedule = await services.schedules.get(user.user_id)
    workout_id = schedule.workout_id_for_date(today()) if schedule else None
    if workout_id:
        workout = program.find_workout(workout_id)
        if workout:
            session = await services.workouts.start_session(
                user.user_id, program.id, workout.id
            )
            await message.answer(
                f"✅ Тренировка «{workout.name}» начата!",
                parse_mode="HTML",
            )
            await _render_session(message, state, services, user, session.id)
            return
    await message.answer(
        f"Программа «{program.name}»:\n\n"
        + "\n".join(f"• {w.name}" for w in program.sorted_workouts())
        + "\n\nВыберите тренировку:",
        reply_markup=workouts_start_inline(program),
    )


# --- Callback: запуск тренировки ----------------------------------------
@router.callback_query(F.data.startswith("wk:start:"))
async def cb_start_workout(
    query: CallbackQuery,
    state: FSMContext,
    services: object,
    user: object,
) -> None:
    workout_id = query.data.split(":", 2)[2]
    program = await services.programs.get_active(user.user_id)
    if program is None:
        return await query.answer("Нет активной программы")
    workout = program.find_workout(workout_id)
    if workout is None:
        return await query.answer("Тренировка не найдена")
    session = await services.workouts.start_session(
        user.user_id, program.id, workout.id
    )
    await query.message.answer(
        f"✅ Тренировка «{workout.name}» начата!",
        parse_mode="HTML",
    )
    await _render_session(query.message, state, services, user, session.id)
    await query.answer()


# --- Callback: просмотр сессии ------------------------------------------
@router.callback_query(F.data == "wk:session")
async def cb_session_view(
    query: CallbackQuery,
    state: FSMContext,
    services: object,
    user: object,
) -> None:
    data = await state.get_data()
    sid = data.get("session_id")
    if sid:
        await _render_session(query.message, state, services, user, sid, edit=True)
    await query.answer()


# --- Callback: завершение / отмена --------------------------------------
@router.callback_query(F.data == "wk:finish")
async def cb_ask_finish(
    query: CallbackQuery,
    state: FSMContext,
    services: object,
    user: object,
) -> None:
    await query.message.edit_text(
        "✅ <b>Завершить тренировку?</b>\n\n"
        "Результаты будут подсчитаны, расписание сдвинется.\n\n"
        "Эта операция необратима.",
        parse_mode="HTML",
        reply_markup=confirm_inline("wk_finish", back_callback="wk:session"),
    )
    await query.answer()


@router.callback_query(F.data == "confirm:wk_finish")
async def cb_finish(
    query: CallbackQuery,
    state: FSMContext,
    services: object,
    user: object,
) -> None:
    data = await state.get_data()
    sid = data.get("session_id")
    if sid is None:
        return await query.answer("Сессия не найдена")
    try:
        session = await services.workouts.complete_session(user.user_id, sid)
        results = await services.workouts.get_session_results(user.user_id, sid)
        await query.message.edit_text(
            format_session_summary(session, results),
            parse_mode="HTML",
            reply_markup=(
                workouts_start_inline(await services.programs.get_active(user.user_id))
                if session.status == SessionStatus.COMPLETED
                else session_slots_inline(session, results_by_slot(results))
            ),
        )
        await state.set_state(None)
    except Exception as exc:
        await query.message.edit_text(f"Ошибка: {exc}", parse_mode="HTML")
    await query.answer()


@router.callback_query(F.data == "wk:cancel")
async def cb_ask_cancel(
    query: CallbackQuery,
    state: FSMContext,
    services: object,
    user: object,
) -> None:
    await query.message.edit_text(
        "✖️ <b>Отменить тренировку?</b>\n\n" "Цикл расписания не сдвинется.",
        parse_mode="HTML",
        reply_markup=confirm_inline("wk_cancel", back_callback="wk:session"),
    )
    await query.answer()


@router.callback_query(F.data == "confirm:wk_cancel")
async def cb_cancel(
    query: CallbackQuery,
    state: FSMContext,
    services: object,
    user: object,
) -> None:
    data = await state.get_data()
    sid = data.get("session_id")
    if sid:
        await services.workouts.cancel_session(user.user_id, sid)
    await state.set_state(None)
    await query.message.edit_text("❌ Тренировка отменена.", parse_mode="HTML")
    await query.answer()


# --- Callback: слот упражнения ------------------------------------------
@router.callback_query(F.data.startswith("wk:slot:"))
async def cb_slot_detail(
    query: CallbackQuery,
    state: FSMContext,
    services: object,
    user: object,
) -> None:
    await query.answer()
    slot_id = query.data.split(":", 2)[2]
    data = await state.get_data()
    session_id = data.get("session_id")
    session = await services.workouts.get_session(user.user_id, session_id)
    if session is None:
        return await query.message.answer("Сессия не найдена")
    snap = session.snapshot.find_slot(slot_id)
    if snap is None:
        return await query.message.answer("Упражнение не найдено в снимке")
    results = await services.workouts.get_session_results(user.user_id, session_id)
    counts = results_by_slot(results)
    lines = [
        f"🏋️ <b>{snap.exercise_name}</b>",
        f"План: {snap.sets}×{snap.reps}",
    ]
    if snap.weight_kg is not None:
        lines.append(f"Начальный вес: {format_weight(snap.weight_kg)}")
    last = await services.results.find_last(user.user_id, snap.exercise_id)
    if last:
        lines.append(
            f"\nПоследний результат: {format_weight(last.weight_kg)} "
            f"× {last.reps or '—'} повт. ({last.session_date})"
        )
    if session.is_slot_skipped(slot_id):
        lines.append("\n⏭ <i>Пропущено</i>")
    await query.message.edit_text(
        "\n".join(lines),
        parse_mode="HTML",
        reply_markup=slot_detail_inline(slot_id),
    )


@router.callback_query(F.data.startswith("wk:skip:"))
async def cb_skip(
    query: CallbackQuery,
    state: FSMContext,
    services: object,
    user: object,
) -> None:
    slot_id = query.data.split(":", 2)[2]
    data = await state.get_data()
    sid = data.get("session_id")
    if sid is None:
        return await query.answer("Сессия не найдена")
    try:
        await services.workouts.skip_slot(user.user_id, sid, slot_id)
        await query.answer("⏭ Пропущено.")
        await _render_session(query.message, state, services, user, sid, edit=True)
    except Exception as exc:
        await query.answer(f"Ошибка: {exc}", show_alert=True)


@router.callback_query(F.data.startswith("wk:pick_set:"))
async def cb_pick_set(
    query: CallbackQuery,
    state: FSMContext,
    services: object,
    user: object,
) -> None:
    slot_id = query.data.split(":", 2)[2]
    data = await state.get_data()
    session_id = data.get("session_id")
    session = await services.workouts.get_session(user.user_id, session_id)
    if session is None:
        return await query.answer("Сессия не найдена")
    snap = session.snapshot.find_slot(slot_id)
    if snap is None:
        return await query.answer("Упражнение не найдено")
    sets = snap.sets
    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

    rows = []
    for n in range(1, sets + 1):
        rows.append([(f"Подход {n}", f"wk:set:{slot_id}:{n}")])
    rows.append([("⬅️ Назад", "wk:session")])
    markup = InlineKeyboardMarkup(inline_keyboard=rows)
    await query.message.edit_text(
        f"✏️ <b>{snap.exercise_name}</b>\n\nВыберите номер подхода:",
        parse_mode="HTML",
        reply_markup=markup,
    )
    await query.answer()


@router.callback_query(F.data.startswith("wk:set:"))
async def cb_enter_weight(
    query: CallbackQuery,
    state: FSMContext,
    services: object,
    user: object,
) -> None:
    parts = query.data.split(":")
    slot_id = parts[2]
    set_number = int(parts[3])
    data = await state.get_data()
    data["slot_id"] = slot_id
    data["set_number"] = set_number
    await state.update_data(data)
    await state.set_state(WorkoutStates.entering_weight)
    await query.message.edit_text(
        f"✏️ <b>Подход {set_number}</b>\n\n"
        "Введите вес в кг (или «-» для веса тела):",
        parse_mode="HTML",
    )
    await query.answer()


# --- Ввод результатов (текст) -------------------------------------------
@router.message(WorkoutStates.entering_weight)
async def handle_weight(
    message: Message,
    state: FSMContext,
    services: object,
    user: object,
) -> None:
    raw = message.text
    if raw in (BTN_BACK, BTN_CANCEL):
        data = await state.get_data()
        sid = data.get("session_id")
        if sid:
            await _render_session(message, state, services, user, sid)
        return
    try:
        weight = parse_weight(raw)
        data = await state.get_data()
        data["weight_kg"] = weight
        await state.update_data(data)
        await state.set_state(WorkoutStates.entering_reps)
        await message.answer("Введите количество повторений (или «-»):")
    except ValueError as exc:
        await message.answer(f"⚠️ {exc}. Попробуйте ещё раз:")


@router.message(WorkoutStates.entering_reps)
async def handle_reps(
    message: Message,
    state: FSMContext,
    services: object,
    user: object,
) -> None:
    raw = message.text
    if raw in (BTN_BACK, BTN_CANCEL):
        data = await state.get_data()
        sid = data.get("session_id")
        if sid:
            await _render_session(message, state, services, user, sid)
        return
    try:
        reps = parse_reps(raw)
        data = await state.get_data()
        data["reps"] = reps
        await state.update_data(data)
        await state.set_state(WorkoutStates.entering_rpe)
        await message.answer("RPE (1–10) или «-» для пропуска:")
    except ValueError as exc:
        await message.answer(f"⚠️ {exc}. Попробуйте ещё раз:")


@router.message(WorkoutStates.entering_rpe)
async def handle_rpe(
    message: Message,
    state: FSMContext,
    services: object,
    user: object,
) -> None:
    raw = message.text
    if raw in (BTN_BACK, BTN_CANCEL):
        data = await state.get_data()
        sid = data.get("session_id")
        if sid:
            await _render_session(message, state, services, user, sid)
        return
    try:
        rpe = parse_rpe(raw)
        data = await state.get_data()
        data["rpe"] = rpe
        await state.update_data(data)
        await state.set_state(WorkoutStates.entering_note)
        await message.answer("Примечание (до 2000 символов) или «-» для пропуска:")
    except ValueError as exc:
        await message.answer(f"⚠️ {exc}. Попробуйте ещё раз:")


@router.message(WorkoutStates.entering_note)
async def handle_note(
    message: Message,
    state: FSMContext,
    services: object,
    user: object,
) -> None:
    raw = message.text
    if raw in (BTN_BACK, BTN_CANCEL):
        data = await state.get_data()
        sid = data.get("session_id")
        if sid:
            await _render_session(message, state, services, user, sid)
        return
    try:
        note = parse_note(raw)
        data = await state.get_data()
        session_id = data["session_id"]
        slot_id = data["slot_id"]
        set_number = data["set_number"]
        weight = data.get("weight_kg")
        reps = data.get("reps")
        rpe = data.get("rpe")
        await services.workouts.record_result(
            user.user_id,
            session_id,
            slot_id,
            set_number=set_number,
            weight_kg=weight,
            reps=reps,
            rpe=rpe,
            note=note,
        )
        await state.set_state(WorkoutStates.viewing)
        await _render_session(message, state, services, user, session_id)
    except ValueError as exc:
        await message.answer(f"⚠️ {exc}. Попробуйте ещё раз:")
    except Exception as exc:
        await message.answer(f"Ошибка: {exc}", parse_mode="HTML")


# --- Вспомогательное ----------------------------------------------------
async def _render_session(
    target: Message | CallbackQuery,
    state: FSMContext,
    services: object,
    user: object,
    session_id: str,
    *,
    edit: bool = False,
) -> None:
    await state.set_state(WorkoutStates.viewing)
    await state.update_data(session_id=session_id)
    session = await services.workouts.get_session(user.user_id, session_id)
    if session is None:
        await _send(target, "Сессия не найдена", None, edit=edit)
        return
    results = await services.workouts.get_session_results(user.user_id, session_id)
    counts = {sid: len(res) for sid, res in results_by_slot(results).items()}
    text = format_session_view(session, counts)
    markup = session_slots_inline(session, counts)
    await _send(target, text, markup, edit=edit)


# --- Reply: завершить тренировку ----------------------------------------
@router.message(F.text == BTN_FINISH_WORKOUT)
async def finish_workout_button(
    message: Message,
    state: FSMContext,
    services: object,
    user: object,
) -> None:
    data = await state.get_data()
    sid = data.get("session_id")
    if sid is None:
        active = await services.workouts.get_active_session(user.user_id)
        sid = active.id if active else None
    if sid is None:
        await message.answer(
            "Нет активной тренировки.",
            reply_markup=workout_menu_keyboard(has_active=False, can_start=True),
        )
        return
    await message.answer(
        "✅ <b>Завершить тренировку?</b>\n\n"
        "Результаты будут подсчитаны, расписание сдвинется.\n\n"
        "Эта операция необратима.",
        parse_mode="HTML",
        reply_markup=confirm_inline("wk_finish", back_callback="wk:session"),
    )


# --- Кнопка «Назад» в сессии --------------------------------------------
@router.callback_query(F.data == "wk:back")
@router.callback_query(F.data == "wk:menu")
async def cb_session_back(
    query: CallbackQuery,
    state: FSMContext,
    services: object,
    user: object,
) -> None:
    data = await state.get_data()
    sid = data.get("session_id")
    if sid:
        await _render_session(query.message, state, services, user, sid, edit=True)
    await query.answer()


async def _send(
    target: Message | CallbackQuery,
    text: str,
    markup,
    *,
    edit: bool = False,
) -> None:
    if edit:
        await target.message.edit_text(text, parse_mode="HTML", reply_markup=markup)
    else:
        await target.answer(text, parse_mode="HTML", reply_markup=markup)
