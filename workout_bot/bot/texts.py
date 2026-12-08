"""Текстовые константы кнопок и вспомогательные функции форматирования."""

from __future__ import annotations

from datetime import date, datetime

from workout_bot.models import ExerciseResult, UserSettings, WorkoutSession
from workout_bot.models.base import WEEKDAY_TITLES_RU, Weekday

# --- Главное меню --------------------------------------------------------
BTN_WORKOUT = "🏋️ Тренировка"
BTN_PROGRAMS = "📋 Программы"
BTN_EXERCISES = "📚 Упражнения"
BTN_SCHEDULE = "🗓 Расписание"
BTN_HISTORY = "📈 История"
BTN_SETTINGS = "⚙️ Настройки"
BTN_ADMIN = "🛠 Админка"
BTN_BACK = "⬅️ Назад"
BTN_MAIN_MENU = "🏠 Главное меню"
BTN_CANCEL = "✖️ Отмена"

# --- Тренировка ----------------------------------------------------------
BTN_START_WORKOUT = "▶️ Начать тренировку"
BTN_CONTINUE_WORKOUT = "⏩ Продолжить тренировку"
BTN_FINISH_WORKOUT = "✅ Завершить тренировку"
BTN_SKIP_EXERCISE = "⏭ Пропустить упражнение"
BTN_ENTER_RESULT = "✏️ Записать подход"
BTN_NEXT_SET = "➕ Следующий подход"
BTN_YES = "✅ Да"
BTN_NO = "❌ Нет"

# --- Прочее --------------------------------------------------------------
BTN_ADD = "➕ Добавить"
BTN_EDIT = "✏️ Изменить"
BTN_DELETE = "🗑 Удалить"
BTN_REPLACE = "🔁 Заменить упражнение"
BTN_SET_ACTIVE = "⭐ Сделать активной"
BTN_SCHEDULE_MODE = "🔁 Режим расписания"
BTN_REST_DAYS = "🛌 Выходные дни"
BTN_CYCLE_VIEW = "📆 Текущий цикл"
BTN_PROGRESS = "📈 Прогресс по упражнению"
BTN_EXPORT_JSON = "📄 Экспорт JSON"
BTN_EXPORT_CSV = "📊 Экспорт CSV"
BTN_EXPORT_XLSX = "📈 Экспорт XLSX"
BTN_REMINDER_ON = "🔔 Включить напоминания"
BTN_REMINDER_OFF = "🔕 Отключить напоминания"
BTN_CHANGE_TIME = "🕒 Время напоминания"
BTN_CHANGE_TZ = "🌍 Часовой пояс"
BTN_ADD_PROGRAM = "➕ Новая программа"
BTN_ADD_WORKOUT = "➕ Добавить тренировку"
BTN_ADD_SLOT = "➕ Добавить упражнение"
BTN_DELETE_WORKOUT = "🗑 Удалить тренировку"
BTN_EDIT_SETS = "✏️ Подходы"
BTN_EDIT_REPS = "✏️ Повторения"

WEEKDAY_TITLES_SHORT = {
    "monday": "Пн",
    "tuesday": "Вт",
    "wednesday": "Ср",
    "thursday": "Чт",
    "friday": "Пт",
    "saturday": "Сб",
    "sunday": "Вс",
}


def format_date(value: date) -> str:
    return value.strftime("%d.%m.%Y")


def format_datetime(value: datetime) -> str:
    return value.strftime("%d.%m.%Y %H:%M")


def weekday_title(day: date) -> str:
    return WEEKDAY_TITLES_RU[Weekday.from_date(day).value]


def format_weight(value: float | None, unit: str = "кг") -> str:
    if value is None:
        return "—"
    if float(value).is_integer():
        return f"{int(value)} {unit}"
    return f"{value:g} {unit}"


def format_result_line(result: ExerciseResult, unit: str = "кг") -> str:
    parts: list[str] = [f"Подход {result.set_number}:"]
    if result.weight_kg is not None:
        parts.append(format_weight(result.weight_kg, unit))
    if result.reps is not None:
        parts.append(f"× {result.reps} повт.")
    if result.rpe is not None:
        parts.append(f"RPE {result.rpe:g}")
    if result.note:
        parts.append(f"— {result.note}")
    return " ".join(parts)


def format_session_header(session: WorkoutSession) -> str:
    return (
        f"🏋️ <b>{session.workout_name}</b>\n"
        f"📅 {format_date(session.session_date)} ({weekday_title(session.session_date)})"
    )


def format_settings(settings: UserSettings) -> str:
    reminder = (
        f"включены в {settings.reminder_time}"
        if settings.reminder_enabled
        else "отключены"
    )
    unit = "кг" if settings.weight_unit == "kg" else "фунты"
    return (
        "⚙️ <b>Настройки</b>\n\n"
        f"🔔 Напоминания: {reminder}\n"
        f"🌍 Часовой пояс: {settings.timezone}\n"
        f"⚖️ Единицы веса: {unit}"
    )


def format_duration(started: datetime, finished: datetime | None) -> str:
    if finished is None:
        return "—"
    delta = finished - started
    total_minutes = int(delta.total_seconds() // 60)
    hours, minutes = divmod(total_minutes, 60)
    if hours:
        return f"{hours} ч {minutes} мин"
    return f"{minutes} мин"


MUSCLE_GROUP_TITLES = {
    "chest": "Грудь",
    "back": "Спина",
    "legs": "Ноги",
    "shoulders": "Плечи",
    "arms": "Руки",
    "core": "Пресс",
    "general": "Общая",
}


def muscle_group_title(value: str) -> str:
    return MUSCLE_GROUP_TITLES.get(value, value)


def format_exercise_detail(exercise) -> str:
    lines = [f"📚 <b>{exercise.name}</b>"]
    lines.append(f"Группа мышц: {muscle_group_title(exercise.muscle_group)}")
    if exercise.equipment:
        lines.append(f"Оборудование: {exercise.equipment}")
    if exercise.progression_group:
        lines.append(f"Группа прогрессии: {exercise.progression_group}")
    if exercise.description:
        lines.append(f"\n{exercise.description}")
    return "\n".join(lines)


def format_program_summary(program) -> str:
    lines = [f"📋 <b>{program.name}</b>"]
    if program.is_active:
        lines.append("⭐ Активная программа")
    if program.description:
        lines.append(f"\n{program.description}")
    lines.append(f"\nТренировок: {len(program.workouts)}")
    for workout in program.sorted_workouts():
        lines.append(f"• {workout.name} — {len(workout.exercises)} упражнений")
    return "\n".join(lines)


def format_workout_detail(workout, exercise_names: dict[str, str]) -> str:
    lines = [f"🏋️ <b>{workout.name}</b>"]
    if not workout.exercises:
        lines.append("\nПока нет упражнений. Добавьте первое!")
        return "\n".join(lines)
    lines.append("")
    for slot in sorted(workout.exercises, key=lambda item: item.order):
        name = exercise_names.get(slot.exercise_id, "—")
        detail = f"• {name}: {slot.sets}×{slot.reps}"
        if slot.weight_kg is not None:
            detail += f", {format_weight(slot.weight_kg)}"
        lines.append(detail)
    return "\n".join(lines)


def format_schedule(schedule, workout_names: dict[str, str]) -> str:
    if schedule is None:
        return "🗓 <b>Расписание</b>\n\nРасписание ещё не настроено."
    lines = ["🗓 <b>Расписание</b>", ""]
    if schedule.mode == "cycle":
        lines.append("Режим: 🔁 цикл (пропуск не сдвигает цикл)")
        current = schedule.current_cycle_workout_id()
        order = " → ".join(workout_names.get(item, "—") for item in schedule.cycle)
        lines.append(f"Порядок: {order or '—'}")
        lines.append(
            f"Следующая тренировка: {workout_names.get(current, '—') if current else '—'}"
        )
    else:
        lines.append("Режим: 📅 по дням недели")
        for slot in schedule.fixed_slots:
            lines.append(
                f"• {WEEKDAY_TITLES_RU[slot.weekday]}: "
                f"{workout_names.get(slot.workout_id, '—')}"
            )
    if schedule.rest_days:
        rest = ", ".join(WEEKDAY_TITLES_RU[item] for item in schedule.rest_days)
        lines.append(f"\n🛌 Выходные: {rest}")
    else:
        lines.append("\n🛌 Выходные: не заданы")
    return "\n".join(lines)


def format_session_view(session, results_by_slot: dict[str, list]) -> str:
    lines = [format_session_header(session), ""]
    for item in session.snapshot.sorted_exercises():
        if session.is_slot_skipped(item.slot_id):
            lines.append(f"⏭ <s>{item.exercise_name or 'Упражнение'}</s>")
            continue
        results = results_by_slot.get(item.slot_id, [])
        mark = "✅" if results else "⬜"
        lines.append(f"{mark} <b>{item.exercise_name or 'Упражнение'}</b>")
        if results:
            for result in sorted(results, key=lambda r: r.set_number):
                lines.append(f"   {format_result_line(result)}")
        else:
            lines.append(f"   План: {item.sets}×{item.reps}")
    lines.append("")
    lines.append("Выберите упражнение, чтобы записать результат.")
    return "\n".join(lines)


def format_session_summary(session, results: list) -> str:
    lines = [format_session_header(session), ""]
    if results:
        lines.append(f"Подходов записано: {len(results)}")
        total_volume = sum((item.weight_kg or 0) * (item.reps or 0) for item in results)
        if total_volume:
            lines.append(f"Общий тоннаж: {total_volume:g} кг")
    else:
        lines.append("Результаты не записаны.")
    if session.skipped_slot_ids:
        lines.append(f"Пропущено упражнений: {len(session.skipped_slot_ids)}")
    lines.append(
        f"\nДлительность: {format_duration(session.started_at, session.finished_at)}"
    )
    return "\n".join(lines)
