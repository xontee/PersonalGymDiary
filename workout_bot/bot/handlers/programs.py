"""Хендлеры раздела «Программы»."""

from __future__ import annotations

import logging

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from workout_bot.bot.keyboards import (
    cancel_keyboard,
    confirm_inline,
    exercises_inline,
    programs_inline,
    slot_actions_inline,
    workouts_inline,
)
from workout_bot.bot.states import ProgramStates
from workout_bot.bot.texts import (
    BTN_ADD_SLOT,
    BTN_BACK,
    BTN_CANCEL,
    BTN_DELETE_WORKOUT,
    BTN_MAIN_MENU,
    BTN_PROGRAMS,
    format_program_summary,
    format_workout_detail,
)

logger = logging.getLogger(__name__)

router = Router(name="programs")


# --- Вспомогательная клавиатура тренировки --------------------------------


def _workout_slots_kb(program_id: str, workout, exercise_names: dict[str, str]) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for slot in sorted(workout.exercises, key=lambda s: s.order):
        name = exercise_names.get(slot.exercise_id, "—")
        if len(name) > 36:
            name = name[:33] + "…"
        rows.append([InlineKeyboardButton(text=name, callback_data=f"slot:menu:{slot.slot_id}")])
    rows.append([InlineKeyboardButton(text=BTN_ADD_SLOT, callback_data=f"pw:addex:{workout.id}")])
    rows.append([InlineKeyboardButton(text=BTN_DELETE_WORKOUT, callback_data=f"pw:delwk:{workout.id}")])
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data=f"prog:view:{program_id}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


# --- Открытие раздела -------------------------------------------------------


@router.message(F.text == BTN_PROGRAMS)
async def open_programs(
    message: Message, state: FSMContext, services: object, user: object
) -> None:
    await state.set_state(ProgramStates.browsing)
    programs = await services.programs.list(user.user_id)
    await message.answer(
        "📋 <b>Программы</b>\n\nВыберите программу:",
        parse_mode="HTML",
        reply_markup=programs_inline(programs, show_add=True),
    )


@router.callback_query(F.data == "prog:list")
async def cb_list_programs(
    query: CallbackQuery, state: FSMContext, services: object, user: object
) -> None:
    programs = await services.programs.list(user.user_id)
    await state.set_state(ProgramStates.browsing)
    await query.message.edit_text(
        "📋 <b>Программы</b>\n\nВыберите программу:",
        parse_mode="HTML",
        reply_markup=programs_inline(programs, show_add=True),
    )
    await query.answer()


# --- Просмотр программы -----------------------------------------------------


@router.callback_query(F.data.startswith("prog:view:"))
async def cb_view_program(
    query: CallbackQuery, state: FSMContext, services: object, user: object
) -> None:
    program_id = query.data.split(":", 2)[2]
    await cb_view_program_by_id(query, state, services, user, program_id)


async def cb_view_program_by_id(
    query: CallbackQuery, state: FSMContext, services: object, user: object, program_id: str
) -> None:
    program = await services.programs.get(user.user_id, program_id)
    if program is None:
        await cb_list_programs(query, state, services, user)
        return
    await state.set_state(ProgramStates.viewing_program)
    await state.update_data(program_id=program_id)
    await query.message.edit_text(
        format_program_summary(program) + "\n\nВыберите тренировку:",
        parse_mode="HTML",
        reply_markup=workouts_inline(program, back_callback="prog:list", show_add=True),
    )
    await query.answer()


# --- Просмотр тренировки ----------------------------------------------------


@router.callback_query(
    F.data.startswith("pw:")
    & ~F.data.startswith("pw:new:")
    & ~F.data.startswith("pw:delwk:")
    & ~F.data.startswith("pw:addex:")
)
async def cb_view_workout(
    query: CallbackQuery, state: FSMContext, services: object, user: object
) -> None:
    workout_id = query.data.split(":", 1)[1]
    data = await state.get_data()
    program_id = data.get("program_id")
    if program_id is None:
        return await query.answer("Сначала выберите программу")
    program = await services.programs.get(user.user_id, program_id)
    if program is None:
        return await query.answer("Программа не найдена")
    workout = program.find_workout(workout_id)
    if workout is None:
        return await query.answer("Тренировка не найдена")
    exercise_names = {e.id: e.name for e in await services.exercises.list(user.user_id)}
    await state.set_state(ProgramStates.viewing_workout)
    await state.update_data(workout_id=workout_id)
    await query.message.edit_text(
        format_workout_detail(workout, exercise_names) + "\n\nВыберите действие:",
        parse_mode="HTML",
        reply_markup=_workout_slots_kb(program.id, workout, exercise_names),
    )
    await query.answer()


# --- Действия с программой --------------------------------------------------


@router.callback_query(F.data.startswith("prog:set_active:"))
async def cb_set_active(
    query: CallbackQuery, state: FSMContext, services: object, user: object
) -> None:
    program_id = query.data.split(":", 2)[2]
    try:
        program = await services.programs.set_active(user.user_id, program_id)
        await query.answer(f"⭐ Активная: {program.name}")
        await cb_view_program_by_id(query, state, services, user, program_id)
    except Exception as exc:
        await query.answer(f"Ошибка: {exc}", show_alert=True)


@router.callback_query(F.data.startswith("prog:delete:"))
async def cb_ask_delete_program(
    query: CallbackQuery, state: FSMContext, services: object, user: object
) -> None:
    program_id = query.data.split(":", 2)[2]
    program = await services.programs.get(user.user_id, program_id)
    if program is None:
        return await query.answer("Программа не найдена")
    await query.message.edit_text(
        f"🗑 <b>Удалить программу «{program.name}»?</b>\n\nДействие необратимо.",
        parse_mode="HTML",
        reply_markup=confirm_inline(f"del_prog:{program_id}", back_callback="prog:list"),
    )
    await query.answer()


@router.callback_query(F.data.startswith("confirm:del_prog:"))
async def cb_delete_program(
    query: CallbackQuery, state: FSMContext, services: object, user: object
) -> None:
    program_id = query.data.split(":", 2)[2]
    await services.programs.delete(user.user_id, program_id)
    await cb_list_programs(query, state, services, user)


# --- Создание программы -----------------------------------------------------


@router.callback_query(F.data == "prog:add")
async def cb_ask_program_name(query: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(ProgramStates.awaiting_program_name)
    await query.message.answer(
        "➕ <b>Новая программа</b>\n\nВведите название программы:",
        parse_mode="HTML",
        reply_markup=cancel_keyboard(),
    )
    await query.answer()


@router.message(ProgramStates.awaiting_program_name)
async def handle_program_name(
    message: Message, state: FSMContext, services: object, user: object
) -> None:
    if message.text in (BTN_CANCEL, BTN_BACK, BTN_MAIN_MENU):
        await state.set_state(ProgramStates.browsing)
        await open_programs(message, state, services, user)
        return
    name = (message.text or "").strip()
    if not name or len(name) > 120:
        await message.answer("Название должно быть от 1 до 120 символов. Ещё раз:")
        return
    program = await services.programs.create(user.user_id, name)
    await state.set_state(ProgramStates.viewing_program)
    await state.update_data(program_id=program.id)
    await message.answer(
        f"✅ Программа «<b>{program.name}</b>» создана.\n\nДобавьте первую тренировку:",
        parse_mode="HTML",
        reply_markup=workouts_inline(program, back_callback="prog:list", show_add=True),
    )


# --- Добавление тренировки --------------------------------------------------


@router.callback_query(F.data.startswith("pw:new:"))
async def cb_ask_workout_name(query: CallbackQuery, state: FSMContext) -> None:
    program_id = query.data.split(":", 2)[2]
    await state.set_state(ProgramStates.awaiting_workout_name)
    await state.update_data(program_id=program_id)
    await query.message.answer(
        "➕ <b>Новая тренировка</b>\n\nВведите название (например: «Грудь», «Спина»):",
        parse_mode="HTML",
        reply_markup=cancel_keyboard(),
    )
    await query.answer()


@router.message(ProgramStates.awaiting_workout_name)
async def handle_workout_name(
    message: Message, state: FSMContext, services: object, user: object
) -> None:
    if message.text in (BTN_CANCEL, BTN_BACK, BTN_MAIN_MENU):
        data = await state.get_data()
        program_id = data.get("program_id")
        await state.set_state(ProgramStates.viewing_program)
        if program_id:
            program = await services.programs.get(user.user_id, program_id)
            if program:
                await message.answer(
                    format_program_summary(program) + "\n\nВыберите тренировку:",
                    parse_mode="HTML",
                    reply_markup=workouts_inline(program, back_callback="prog:list", show_add=True),
                )
                return
        await open_programs(message, state, services, user)
        return
    name = (message.text or "").strip()
    if not name or len(name) > 120:
        await message.answer("Название должно быть от 1 до 120 символов. Ещё раз:")
        return
    data = await state.get_data()
    program_id = data.get("program_id")
    if not program_id:
        return await message.answer("Сначала выберите программу.")
    try:
        program, workout = await services.programs.add_workout(user.user_id, program_id, name)
    except Exception as exc:
        return await message.answer(f"⚠️ {exc}")
    await state.set_state(ProgramStates.viewing_workout)
    await state.update_data(workout_id=workout.id)
    exercise_names = {e.id: e.name for e in await services.exercises.list(user.user_id)}
    await message.answer(
        f"✅ Тренировка «<b>{workout.name}</b>» добавлена.\n\nДобавьте упражнения:",
        parse_mode="HTML",
        reply_markup=_workout_slots_kb(program.id, workout, exercise_names),
    )


# --- Удаление тренировки ----------------------------------------------------


@router.callback_query(F.data.startswith("pw:delwk:"))
async def cb_ask_delete_workout(
    query: CallbackQuery, state: FSMContext, services: object, user: object
) -> None:
    workout_id = query.data.split(":", 2)[2]
    data = await state.get_data()
    program_id = data.get("program_id")
    if not program_id:
        return await query.answer("Программа не выбрана")
    program = await services.programs.get(user.user_id, program_id)
    if program is None:
        return await query.answer("Программа не найдена")
    workout = program.find_workout(workout_id)
    if workout is None:
        return await query.answer("Тренировка не найдена")
    await query.message.edit_text(
        f"🗑 <b>Удалить тренировку «{workout.name}»?</b>\n\nДействие необратимо.",
        parse_mode="HTML",
        reply_markup=confirm_inline(
            f"del_wk:{program_id}:{workout_id}", back_callback=f"prog:view:{program_id}"
        ),
    )
    await query.answer()


@router.callback_query(F.data.startswith("confirm:del_wk:"))
async def cb_delete_workout(
    query: CallbackQuery, state: FSMContext, services: object, user: object
) -> None:
    parts = query.data.split(":", 3)
    program_id, workout_id = parts[2], parts[3]
    try:
        await services.programs.remove_workout(user.user_id, program_id, workout_id)
        await _remove_workout_from_schedule(services, user.user_id, workout_id)
    except Exception as exc:
        return await query.answer(f"Ошибка: {exc}", show_alert=True)
    await query.answer("🗑 Тренировка удалена")
    await cb_view_program_by_id(query, state, services, user, program_id)


async def _remove_workout_from_schedule(services: object, user_id: int, workout_id: str) -> None:
    schedule = await services.schedules.get(user_id)
    if schedule is None:
        return
    changed = False
    if workout_id in schedule.cycle:
        schedule.cycle = [w for w in schedule.cycle if w != workout_id]
        changed = True
    if schedule.fixed_slots:
        new_fixed = [s for s in schedule.fixed_slots if s.workout_id != workout_id]
        if len(new_fixed) != len(schedule.fixed_slots):
            schedule.fixed_slots = new_fixed
            changed = True
    if changed:
        await services.schedules.save(schedule)


# --- Добавление упражнения в тренировку ------------------------------------


@router.callback_query(F.data.startswith("pw:addex:"))
async def cb_pick_exercise(
    query: CallbackQuery, state: FSMContext, services: object, user: object
) -> None:
    workout_id = query.data.split(":", 2)[2]
    data = await state.get_data()
    program_id = data.get("program_id")
    if not program_id:
        return await query.answer("Программа не выбрана")
    exercises = await services.exercises.list(user.user_id)
    await state.set_state(ProgramStates.adding_exercise)
    await state.update_data(add_workout_id=workout_id)
    await query.message.edit_text(
        "➕ <b>Какое упражнение добавить?</b>",
        parse_mode="HTML",
        reply_markup=exercises_inline(exercises, action="addex", back_callback=f"pw:{workout_id}"),
    )
    await query.answer()


@router.callback_query(F.data.startswith("ex:addex:"))
async def cb_ask_sets(
    query: CallbackQuery, state: FSMContext, services: object, user: object
) -> None:
    exercise_id = query.data.split(":", 2)[2]
    data = await state.get_data()
    workout_id = data.get("add_workout_id")
    program_id = data.get("program_id")
    if not workout_id or not program_id:
        return await query.answer("Данные потеряны, начните заново", show_alert=True)
    exercise = await services.exercises.get(user.user_id, exercise_id)
    name = exercise.name if exercise else "?"
    await state.set_state(ProgramStates.awaiting_slot_sets)
    await state.update_data(add_exercise_id=exercise_id, edit_slot_id=None)
    await query.message.answer(
        f"➕ <b>{name}</b>\n\nСколько подходов? (число 1–100):",
        parse_mode="HTML",
        reply_markup=cancel_keyboard(),
    )
    await query.answer()


@router.message(ProgramStates.awaiting_slot_sets)
async def handle_slot_sets(
    message: Message, state: FSMContext, services: object, user: object
) -> None:
    if message.text in (BTN_CANCEL, BTN_BACK, BTN_MAIN_MENU):
        await _cancel_to_workout(message, state, services, user)
        return
    raw = (message.text or "").strip()
    try:
        sets = int(raw)
    except ValueError:
        await message.answer("Введите целое число (например: 3):")
        return
    if not 1 <= sets <= 100:
        await message.answer("Количество подходов должно быть от 1 до 100:")
        return
    data = await state.get_data()
    slot_id = data.get("edit_slot_id")
    if slot_id:
        try:
            await services.programs.update_slot(user.user_id, slot_id, sets=sets)
        except Exception as exc:
            return await message.answer(f"⚠️ {exc}")
        await state.set_state(ProgramStates.viewing_workout)
        await _show_current_workout(message, state, services, user)
        return
    await state.update_data(add_sets=sets)
    await state.set_state(ProgramStates.awaiting_slot_reps)
    await message.answer("Сколько повторений? (например: 8-12, 5, 20-30 сек):", reply_markup=cancel_keyboard())


@router.message(ProgramStates.awaiting_slot_reps)
async def handle_slot_reps(
    message: Message, state: FSMContext, services: object, user: object
) -> None:
    if message.text in (BTN_CANCEL, BTN_BACK, BTN_MAIN_MENU):
        await _cancel_to_workout(message, state, services, user)
        return
    reps = (message.text or "").strip()
    if not reps or len(reps) > 32:
        await message.answer("Повторения: от 1 до 32 символов. Ещё раз:")
        return
    data = await state.get_data()
    slot_id = data.get("edit_slot_id")
    if slot_id:
        try:
            await services.programs.update_slot(user.user_id, slot_id, reps=reps)
        except Exception as exc:
            return await message.answer(f"⚠️ {exc}")
        await state.set_state(ProgramStates.viewing_workout)
        await _show_current_workout(message, state, services, user)
        return
    workout_id = data.get("add_workout_id")
    program_id = data.get("program_id")
    exercise_id = data.get("add_exercise_id")
    sets = data.get("add_sets", 3)
    if not all([workout_id, program_id, exercise_id]):
        return await message.answer("Данные потеряны, начните заново.")
    try:
        slot = await services.programs.add_exercise(
            user.user_id, program_id, workout_id, exercise_id, sets=sets, reps=reps
        )
    except Exception as exc:
        return await message.answer(f"⚠️ {exc}")
    await state.set_state(ProgramStates.viewing_workout)
    program = await services.programs.get(user.user_id, program_id)
    workout = program.find_workout(workout_id) if program else None
    if workout:
        exercise_names = {e.id: e.name for e in await services.exercises.list(user.user_id)}
        await message.answer(
            f"✅ Добавлено ({slot.sets}×{slot.reps}).",
            parse_mode="HTML",
            reply_markup=_workout_slots_kb(program_id, workout, exercise_names),
        )
    else:
        await message.answer("✅ Упражнение добавлено.")


# --- Действия со слотом -----------------------------------------------------


@router.callback_query(F.data.startswith("slot:menu:"))
async def cb_slot_menu(
    query: CallbackQuery, state: FSMContext, services: object, user: object
) -> None:
    slot_id = query.data.split(":", 2)[2]
    found = await services.programs.find_slot(user.user_id, slot_id)
    if found is None:
        return await query.answer("Слот не найден")
    program, _workout, slot = found
    exercise_names = {e.id: e.name for e in await services.exercises.list(user.user_id)}
    name = exercise_names.get(slot.exercise_id, "Упражнение")
    await query.message.edit_text(
        f"<b>{name}</b>\n{slot.sets} × {slot.reps}\n\nВыберите действие:",
        parse_mode="HTML",
        reply_markup=slot_actions_inline(slot_id, program.id),
    )
    await query.answer()


@router.callback_query(F.data.startswith("slot:sets:"))
async def cb_edit_sets(query: CallbackQuery, state: FSMContext) -> None:
    slot_id = query.data.split(":", 2)[2]
    await state.set_state(ProgramStates.awaiting_slot_sets)
    await state.update_data(edit_slot_id=slot_id)
    await query.message.answer(
        "✏️ Новое количество подходов (число 1–100):", reply_markup=cancel_keyboard()
    )
    await query.answer()


@router.callback_query(F.data.startswith("slot:reps:"))
async def cb_edit_reps(query: CallbackQuery, state: FSMContext) -> None:
    slot_id = query.data.split(":", 2)[2]
    await state.set_state(ProgramStates.awaiting_slot_reps)
    await state.update_data(edit_slot_id=slot_id)
    await query.message.answer(
        "✏️ Новые повторения (например: 8-12, 5, 20-30 сек):", reply_markup=cancel_keyboard()
    )
    await query.answer()


@router.callback_query(F.data.startswith("slot:del:"))
async def cb_ask_delete_slot(
    query: CallbackQuery, state: FSMContext, services: object, user: object
) -> None:
    slot_id = query.data.split(":", 2)[2]
    found = await services.programs.find_slot(user.user_id, slot_id)
    if found is None:
        return await query.answer("Слот не найден")
    program, workout, slot = found
    exercise_names = {e.id: e.name for e in await services.exercises.list(user.user_id)}
    name = exercise_names.get(slot.exercise_id, "Упражнение")
    await query.message.edit_text(
        f"🗑 <b>Удалить «{name}»</b> из тренировки «{workout.name}»?",
        parse_mode="HTML",
        reply_markup=confirm_inline(
            f"del_slot:{program.id}:{slot_id}", back_callback=f"pw:{workout.id}"
        ),
    )
    await query.answer()


@router.callback_query(F.data.startswith("confirm:del_slot:"))
async def cb_delete_slot(
    query: CallbackQuery, state: FSMContext, services: object, user: object
) -> None:
    parts = query.data.split(":", 3)
    program_id, slot_id = parts[2], parts[3]
    try:
        await services.programs.remove_slot(user.user_id, slot_id)
    except Exception as exc:
        return await query.answer(f"Ошибка: {exc}", show_alert=True)
    await query.answer("🗑 Упражнение удалено")
    await cb_view_program_by_id(query, state, services, user, program_id)


# --- Замена упражнения -----------------------------------------------------


@router.callback_query(F.data.startswith("slot:replace:"))
async def cb_ask_replace(
    query: CallbackQuery, state: FSMContext, services: object, user: object
) -> None:
    slot_id = query.data.split(":", 2)[2]
    found = await services.programs.find_slot(user.user_id, slot_id)
    if found is None:
        return await query.answer("Слот не найден")
    program, workout, slot = found
    exercises = await services.exercises.list(user.user_id)
    current = next((e for e in exercises if e.id == slot.exercise_id), None)
    await state.set_state(ProgramStates.replacing_exercise)
    await state.update_data(replace_slot=slot_id, replace_program=program.id)
    await query.message.edit_text(
        f"🔁 <b>Замена упражнения</b>\n\n"
        f"Сейчас: {current.name if current else '—'}\n"
        f"Тренировка: {workout.name}\n\n"
        "Выберите новое упражнение (прежний вариант сохранится в истории):",
        parse_mode="HTML",
        reply_markup=exercises_inline(
            exercises, action="replace", back_callback=f"prog:view:{program.id}"
        ),
    )
    await query.answer()


@router.callback_query(F.data.startswith("ex:replace:"))
async def cb_replace_exercise(
    query: CallbackQuery, state: FSMContext, services: object, user: object
) -> None:
    exercise_id = query.data.split(":", 2)[2]
    data = await state.get_data()
    slot_id = data.get("replace_slot")
    program_id = data.get("replace_program")
    if slot_id is None:
        return await query.answer("Слот не выбран")
    try:
        await services.programs.replace_exercise(user.user_id, slot_id, exercise_id)
        await query.answer("✅ Упражнение заменено")
    except Exception as exc:
        return await query.answer(f"Ошибка: {exc}", show_alert=True)
    if program_id:
        await cb_view_program_by_id(query, state, services, user, program_id)
    else:
        await cb_list_programs(query, state, services, user)


# --- Вспомогательные --------------------------------------------------------


async def _show_current_workout(
    message: Message, state: FSMContext, services: object, user: object
) -> None:
    data = await state.get_data()
    program_id = data.get("program_id")
    workout_id = data.get("workout_id")
    if not program_id or not workout_id:
        return
    program = await services.programs.get(user.user_id, program_id)
    if program is None:
        return
    workout = program.find_workout(workout_id)
    if workout is None:
        return
    exercise_names = {e.id: e.name for e in await services.exercises.list(user.user_id)}
    await message.answer(
        format_workout_detail(workout, exercise_names) + "\n\nВыберите действие:",
        parse_mode="HTML",
        reply_markup=_workout_slots_kb(program_id, workout, exercise_names),
    )


async def _cancel_to_workout(
    message: Message, state: FSMContext, services: object, user: object
) -> None:
    data = await state.get_data()
    workout_id = data.get("add_workout_id") or data.get("workout_id")
    program_id = data.get("program_id")
    await state.set_state(ProgramStates.viewing_workout)
    if program_id and workout_id:
        program = await services.programs.get(user.user_id, program_id)
        if program:
            workout = program.find_workout(workout_id)
            if workout:
                exercise_names = {e.id: e.name for e in await services.exercises.list(user.user_id)}
                await message.answer(
                    format_workout_detail(workout, exercise_names),
                    parse_mode="HTML",
                    reply_markup=_workout_slots_kb(program_id, workout, exercise_names),
                )
                return
    await open_programs(message, state, services, user)
