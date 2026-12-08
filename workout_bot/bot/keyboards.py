"""Клавиатуры бота.

Reply-клавиатуры используются для основной навигации, inline — для
списков и действий над конкретными объектами.
"""

from __future__ import annotations

from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)

from workout_bot.models import (
    Exercise,
    Schedule,
    UserSettings,
    WorkoutProgram,
    WorkoutSession,
)
from workout_bot.models.base import WEEKDAY_ORDER

from .texts import (
    BTN_ADD,
    BTN_ADD_PROGRAM,
    BTN_ADD_SLOT,
    BTN_ADD_WORKOUT,
    BTN_ADMIN,
    BTN_BACK,
    BTN_CANCEL,
    BTN_CHANGE_TIME,
    BTN_CHANGE_TZ,
    BTN_CONTINUE_WORKOUT,
    BTN_CYCLE_VIEW,
    BTN_DELETE,
    BTN_DELETE_WORKOUT,
    BTN_EDIT,
    BTN_EDIT_SETS,
    BTN_EDIT_REPS,
    BTN_ENTER_RESULT,
    BTN_EXERCISES,
    BTN_EXPORT_CSV,
    BTN_EXPORT_JSON,
    BTN_EXPORT_XLSX,
    BTN_FINISH_WORKOUT,
    BTN_HISTORY,
    BTN_MAIN_MENU,
    BTN_NO,
    BTN_PROGRAMS,
    BTN_PROGRESS,
    BTN_REMINDER_OFF,
    BTN_REMINDER_ON,
    BTN_REPLACE,
    BTN_REST_DAYS,
    BTN_SCHEDULE,
    BTN_SCHEDULE_MODE,
    BTN_SET_ACTIVE,
    BTN_SETTINGS,
    BTN_SKIP_EXERCISE,
    BTN_START_WORKOUT,
    BTN_WORKOUT,
    BTN_YES,
    WEEKDAY_TITLES_SHORT,
)

MAX_BUTTONS = 24


def _reply(rows: list[list[str]], *, resize: bool = True) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=label) for label in row] for row in rows],
        resize_keyboard=resize,
    )


def main_menu_keyboard(is_admin: bool = False) -> ReplyKeyboardMarkup:
    rows = [
        [BTN_WORKOUT, BTN_PROGRAMS],
        [BTN_EXERCISES, BTN_SCHEDULE],
        [BTN_HISTORY, BTN_SETTINGS],
    ]
    if is_admin:
        rows.append([BTN_ADMIN])
    return _reply(rows)


def back_keyboard(*, main_menu: bool = True) -> ReplyKeyboardMarkup:
    rows = [[BTN_BACK, BTN_MAIN_MENU if main_menu else BTN_CANCEL]]
    return _reply(rows)


def cancel_keyboard() -> ReplyKeyboardMarkup:
    return _reply([[BTN_CANCEL]])


def confirm_keyboard() -> ReplyKeyboardMarkup:
    return _reply([[BTN_YES, BTN_NO]])


def workout_menu_keyboard(*, has_active: bool, can_start: bool) -> ReplyKeyboardMarkup:
    rows: list[list[str]] = []
    if has_active:
        rows.append([BTN_CONTINUE_WORKOUT])
    if can_start:
        rows.append([BTN_START_WORKOUT])
    rows.append([BTN_MAIN_MENU])
    return _reply(rows)


def workout_session_keyboard() -> ReplyKeyboardMarkup:
    return _reply([[BTN_FINISH_WORKOUT], [BTN_BACK], [BTN_MAIN_MENU]])


def workouts_start_inline(program: WorkoutProgram) -> InlineKeyboardMarkup:
    """Список тренировок программы для запуска (короткие callback-данные)."""
    rows: list[list[tuple[str, str]]] = [
        [(workout.name, f"wk:start:{workout.id}")]
        for workout in program.sorted_workouts()
    ]
    rows.append([("⬅️ Назад", "wk:menu")])
    return _inline(rows)


def exercises_keyboard() -> ReplyKeyboardMarkup:
    return _reply([[BTN_ADD, BTN_BACK], [BTN_MAIN_MENU]])


def programs_keyboard() -> ReplyKeyboardMarkup:
    return _reply([[BTN_ADD, BTN_BACK], [BTN_MAIN_MENU]])


def schedule_keyboard() -> ReplyKeyboardMarkup:
    return _reply(
        [
            [BTN_SCHEDULE_MODE, BTN_CYCLE_VIEW],
            [BTN_REST_DAYS, BTN_BACK],
            [BTN_MAIN_MENU],
        ]
    )


def history_keyboard() -> ReplyKeyboardMarkup:
    return _reply([[BTN_PROGRESS, BTN_BACK], [BTN_MAIN_MENU]])


def settings_keyboard(settings: UserSettings) -> ReplyKeyboardMarkup:
    reminder_button = BTN_REMINDER_OFF if settings.reminder_enabled else BTN_REMINDER_ON
    return _reply(
        [
            [reminder_button, BTN_CHANGE_TIME],
            [BTN_CHANGE_TZ],
            [BTN_EXPORT_JSON, BTN_EXPORT_CSV],
            [BTN_EXPORT_XLSX],
            [BTN_MAIN_MENU],
        ]
    )


def admin_keyboard() -> ReplyKeyboardMarkup:
    return _reply([[BTN_BACK], [BTN_MAIN_MENU]])


# --- Inline ---------------------------------------------------------------


def _inline(rows: list[list[tuple[str, str]]]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=text, callback_data=data) for text, data in row]
            for row in rows
        ]
    )


def exercises_inline(
    exercises: list[Exercise],
    *,
    action: str = "view",
    back_callback: str | None = None,
    show_add: bool = False,
) -> InlineKeyboardMarkup:
    rows: list[list[tuple[str, str]]] = []
    if show_add:
        rows.append([(BTN_ADD, "ex:add")])
    for exercise in exercises[:MAX_BUTTONS]:
        label = exercise.name
        if len(label) > 40:
            label = label[:37] + "…"
        rows.append([(label, f"ex:{action}:{exercise.id}")])
    if back_callback:
        rows.append([("⬅️ Назад", back_callback)])
    return _inline(rows)


def muscle_group_inline(prefix: str) -> InlineKeyboardMarkup:
    """Выбор группы мышц для нового упражнения.

    ``prefix`` — префикс callback-данных, например ``ex:newgroup``.
    """
    groups = [
        ("🏋️ Грудь", "chest"),
        ("🔙 Спина", "back"),
        ("🦵 Ноги", "legs"),
        ("💪 Плечи", "shoulders"),
        ("💪 Руки", "arms"),
        ("🧘 Пресс", "core"),
        ("📦 Общая", "general"),
    ]
    rows: list[list[tuple[str, str]]] = []
    row: list[tuple[str, str]] = []
    for label, value in groups:
        row.append((label, f"{prefix}:{value}"))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    return _inline(rows)


def programs_inline(
    programs: list[WorkoutProgram],
    *,
    back_callback: str | None = None,
    show_add: bool = False,
) -> InlineKeyboardMarkup:
    rows: list[list[tuple[str, str]]] = []
    if show_add:
        rows.append([(BTN_ADD_PROGRAM, "prog:add")])
    for program in programs[:MAX_BUTTONS]:
        mark = "⭐ " if program.is_active else ""
        label = f"{mark}{program.name}"
        if len(label) > 45:
            label = label[:42] + "…"
        rows.append([(label, f"prog:view:{program.id}")])
    if back_callback:
        rows.append([("⬅️ Назад", back_callback)])
    return _inline(rows)


def workouts_inline(
    program: WorkoutProgram,
    *,
    back_callback: str | None = None,
    show_add: bool = False,
) -> InlineKeyboardMarkup:
    # callback_data ограничен 64 байтами, поэтому используем короткий префикс.
    rows: list[list[tuple[str, str]]] = []
    if show_add:
        rows.append([(BTN_ADD_WORKOUT, f"pw:new:{program.id}")])
    for workout in program.sorted_workouts():
        rows.append([(workout.name, f"pw:{workout.id}")])
    if back_callback:
        rows.append([("⬅️ Назад", back_callback)])
    return _inline(rows)


def program_actions_inline(program: WorkoutProgram) -> InlineKeyboardMarkup:
    rows: list[list[tuple[str, str]]] = [
        [(BTN_SET_ACTIVE, f"prog:set_active:{program.id}")],
        [(BTN_DELETE, f"prog:delete:{program.id}")],
        [("⬅️ Назад", "prog:list")],
    ]
    return _inline(rows)


def workout_detail_inline(
    program_id: str,
    workout_id: str,
    *,
    back_callback: str = "prog:list",
    show_edit: bool = True,
) -> InlineKeyboardMarkup:
    rows: list[list[tuple[str, str]]] = [
        [(BTN_START_WORKOUT, f"wk:start:{program_id}:{workout_id}")],
    ]
    if show_edit:
        rows.append([(BTN_ADD_SLOT, f"pw:addex:{workout_id}")])
        rows.append([(BTN_DELETE_WORKOUT, f"pw:delwk:{workout_id}")])
    rows.append([("⬅️ Назад", f"prog:view:{program_id}")])
    return _inline(rows)


def slot_actions_inline(
    slot_id: str,
    program_id: str,
    *,
    show_edit: bool = True,
) -> InlineKeyboardMarkup:
    rows: list[list[tuple[str, str]]] = [
        [(BTN_REPLACE, f"slot:replace:{slot_id}")],
    ]
    if show_edit:
        rows.append([(BTN_EDIT_SETS, f"slot:sets:{slot_id}")])
        rows.append([(BTN_EDIT_REPS, f"slot:reps:{slot_id}")])
        rows.append([(BTN_DELETE, f"slot:del:{slot_id}")])
    rows.append([("⬅️ Назад", f"prog:view:{program_id}")])
    return _inline(rows)


def session_slots_inline(
    session: WorkoutSession,
    results_by_slot: dict[str, int],
) -> InlineKeyboardMarkup:
    rows: list[list[tuple[str, str]]] = []
    for item in session.snapshot.sorted_exercises():
        if session.is_slot_skipped(item.slot_id):
            mark = "⏭"
        elif results_by_slot.get(item.slot_id):
            mark = "✅"
        else:
            mark = "⬜"
        label = f"{mark} {item.exercise_name or 'Упражнение'}"
        if len(label) > 45:
            label = label[:42] + "…"
        rows.append([(label, f"wk:slot:{item.slot_id}")])
    rows.append([("✅ Завершить тренировку", "wk:finish")])
    rows.append([("✖️ Отменить тренировку", "wk:cancel")])
    return _inline(rows)


def set_number_inline(slot_id: str, sets: int) -> InlineKeyboardMarkup:
    rows: list[list[tuple[str, str]]] = []
    row: list[tuple[str, str]] = []
    for number in range(1, max(sets, 1) + 1):
        row.append((f"Подход {number}", f"wk:set:{slot_id}:{number}"))
        if len(row) == 3:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([("⬅️ Назад", "wk:session")])
    return _inline(rows)


def slot_detail_inline(slot_id: str) -> InlineKeyboardMarkup:
    return _inline(
        [
            [(BTN_ENTER_RESULT, f"wk:pick_set:{slot_id}")],
            [(BTN_SKIP_EXERCISE, f"wk:skip:{slot_id}")],
            [("⬅️ Назад", "wk:session")],
        ]
    )


def confirm_inline(
    action: str, *, back_callback: str = "prog:list"
) -> InlineKeyboardMarkup:
    return _inline(
        [
            [("✅ Подтвердить", f"confirm:{action}")],
            [("⬅️ Назад", back_callback)],
        ]
    )


def history_sessions_inline(
    sessions: list[WorkoutSession], *, back_callback: str | None = None
) -> InlineKeyboardMarkup:
    rows: list[list[tuple[str, str]]] = []
    for session in sessions[:MAX_BUTTONS]:
        label = f"{session.session_date.strftime('%d.%m')} · {session.workout_name}"
        if len(label) > 45:
            label = label[:42] + "…"
        rows.append([(label, f"hist:session:{session.id}")])
    if back_callback:
        rows.append([("⬅️ Назад", back_callback)])
    return _inline(rows)


def history_exercises_inline(
    exercises: list[Exercise], *, back_callback: str | None = None
) -> InlineKeyboardMarkup:
    rows: list[list[tuple[str, str]]] = []
    for exercise in exercises[:MAX_BUTTONS]:
        label = exercise.name
        if len(label) > 40:
            label = label[:37] + "…"
        rows.append([(label, f"hist:exercise:{exercise.id}")])
    if back_callback:
        rows.append([("⬅️ Назад", back_callback)])
    return _inline(rows)


def schedule_mode_inline(current: str | None) -> InlineKeyboardMarkup:
    cycle_mark = "✅ " if current == "cycle" else ""
    fixed_mark = "✅ " if current == "fixed" else ""
    return _inline(
        [
            [(f"{cycle_mark}🔁 Цикл", "sched:mode:cycle")],
            [(f"{fixed_mark}📅 По дням недели", "sched:mode:fixed")],
            [("⬅️ Назад", "sched:view")],
        ]
    )


def rest_days_inline(schedule: Schedule) -> InlineKeyboardMarkup:
    rows: list[list[tuple[str, str]]] = []
    row: list[tuple[str, str]] = []
    selected = {str(item) for item in schedule.rest_days}
    for weekday in WEEKDAY_ORDER:
        mark = "✅ " if weekday in selected else ""
        label = f"{mark}{WEEKDAY_TITLES_SHORT[weekday]}"
        row.append((label, f"sched:rest:{weekday}"))
        if len(row) == 4:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([("💾 Готово", "sched:rest_done")])
    rows.append([("⬅️ Назад", "sched:view")])
    return _inline(rows)


def timezone_inline() -> InlineKeyboardMarkup:
    zones = [
        "Europe/Kaliningrad",
        "Europe/Moscow",
        "Europe/Samara",
        "Asia/Yekaterinburg",
        "Asia/Omsk",
        "Asia/Novosibirsk",
        "Asia/Krasnoyarsk",
        "Asia/Irkutsk",
        "Asia/Yakutsk",
        "Asia/Vladivostok",
    ]
    rows: list[list[tuple[str, str]]] = []
    row: list[tuple[str, str]] = []
    for zone in zones:
        row.append((zone.split("/")[1], f"set:tz:{zone}"))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([("⬅️ Назад", "set:view")])
    return _inline(rows)


def settings_inline() -> InlineKeyboardMarkup:
    return _inline(
        [
            [(BTN_CHANGE_TIME, "set:time")],
            [(BTN_CHANGE_TZ, "set:tz_menu")],
        ]
    )
