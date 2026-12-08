"""FSM-состояния бота."""

from __future__ import annotations

from aiogram.fsm.state import State, StatesGroup


class MainMenuStates(StatesGroup):
    """Пользователь в главном меню."""

    menu = State()


class WorkoutStates(StatesGroup):
    """Сценарий тренировки."""

    viewing = State()
    entering_weight = State()
    entering_reps = State()
    entering_rpe = State()
    entering_note = State()
    confirming_cancel = State()
    confirming_finish = State()


class ExerciseStates(StatesGroup):
    """Раздел упражнений."""

    browsing = State()
    viewing = State()
    awaiting_name = State()
    awaiting_group = State()
    confirming_delete = State()


class ProgramStates(StatesGroup):
    """Раздел программ."""

    browsing = State()
    viewing_program = State()
    viewing_workout = State()
    replacing_exercise = State()
    awaiting_program_name = State()
    awaiting_workout_name = State()
    adding_exercise = State()
    awaiting_slot_sets = State()
    awaiting_slot_reps = State()
    confirming_delete = State()


class ScheduleStates(StatesGroup):
    """Раздел расписания."""

    viewing = State()
    choosing_mode = State()
    choosing_rest_days = State()


class HistoryStates(StatesGroup):
    """Раздел истории."""

    browsing = State()
    viewing_exercise = State()
    viewing_session = State()


class SettingsStates(StatesGroup):
    """Раздел настроек."""

    viewing = State()
    awaiting_reminder_time = State()
    awaiting_timezone = State()


class AdminStates(StatesGroup):
    """Административный раздел."""

    viewing = State()
