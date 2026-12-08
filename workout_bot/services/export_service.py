"""Экспорт данных пользователя в JSON, CSV и XLSX.

* формирование файлов выполняется в отдельном потоке (``asyncio.to_thread``),
  чтобы не блокировать event loop;
* файлы складываются во временный каталог и удаляются по истечении TTL;
* экспортируются **только данные текущего пользователя**;
* размер файла проверяется на соответствие лимиту Telegram.
"""

from __future__ import annotations

import asyncio
import csv
import json
import logging
import os
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

from workout_bot.models import (
    Exercise,
    ExerciseResult,
    Schedule,
    User,
    UserSettings,
    WorkoutProgram,
    WorkoutSession,
    Warmup,
)
from workout_bot.repositories.factory import Repositories

logger = logging.getLogger(__name__)

EXPORT_VERSION = 1
#: Лимит Telegram Bot API на размер отправляемого файла (50 МБ).
TELEGRAM_MAX_FILE_SIZE = 50 * 1024 * 1024
#: Время жизни файла экспорта по умолчанию (часы).
DEFAULT_TTL_HOURS = 24

JSON_MEDIA_TYPE = "application/json"
CSV_MEDIA_TYPE = "text/csv"
XLSX_MEDIA_TYPE = (
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
)


class ExportError(Exception):
    """Ошибка формирования экспорта."""


@dataclass(slots=True)
class ExportFile:
    """Готовый файл экспорта."""

    path: Path
    filename: str
    media_type: str

    @property
    def size(self) -> int:
        return self.path.stat().st_size


@dataclass(slots=True)
class _ExportBundle:
    user: User
    settings: UserSettings | None
    exercises: list[Exercise]
    programs: list[WorkoutProgram]
    schedule: Schedule | None
    warmups: list[Warmup]
    sessions: list[WorkoutSession]
    results: list[ExerciseResult]


class ExportService:
    """Формирует файлы экспорта для одного пользователя."""

    def __init__(
        self,
        repos: Repositories,
        export_dir: Path,
        *,
        ttl_hours: int = DEFAULT_TTL_HOURS,
    ) -> None:
        self._repos = repos
        self._export_dir = Path(export_dir)
        self._ttl_seconds = ttl_hours * 3600

    # --- публичное API ---------------------------------------------------
    async def export_json(self, user_id: int) -> ExportFile:
        bundle = await self._collect(user_id)
        payload = self._build_json_payload(bundle)
        return await self._write(
            user_id,
            "json",
            lambda path: self._write_json(path, payload),
            JSON_MEDIA_TYPE,
        )

    async def export_csv(self, user_id: int) -> ExportFile:
        bundle = await self._collect(user_id)
        rows = self._build_csv_rows(bundle)
        return await self._write(
            user_id,
            "csv",
            lambda path: self._write_csv(path, rows),
            CSV_MEDIA_TYPE,
        )

    async def export_xlsx(self, user_id: int) -> ExportFile:
        bundle = await self._collect(user_id)
        return await self._write(
            user_id,
            "xlsx",
            lambda path: self._write_xlsx(path, bundle),
            XLSX_MEDIA_TYPE,
        )

    async def cleanup_expired(self) -> int:
        """Удаляет устаревшие файлы экспорта. Возвращает число удалённых."""
        return await asyncio.to_thread(self._cleanup_expired_sync)

    # --- сбор данных ------------------------------------------------------
    async def _collect(self, user_id: int) -> _ExportBundle:
        user = await self._repos.users.get(user_id)
        if user is None:
            raise ExportError(f"Пользователь {user_id} не найден")
        return _ExportBundle(
            user=user,
            settings=await self._repos.users.get_settings(user_id),
            exercises=await self._repos.exercises.list(
                user_id, include_archived=True
            ),
            programs=await self._repos.programs.list(user_id),
            schedule=await self._repos.schedules.get(user_id),
            warmups=await self._repos.warmups.list(user_id),
            sessions=await self._repos.sessions.list(user_id),
            results=await self._repos.results.list_all(user_id),
        )

    # --- JSON -------------------------------------------------------------
    def _build_json_payload(self, bundle: _ExportBundle) -> dict:
        return {
            "export_version": EXPORT_VERSION,
            "schema_version": bundle.user.schema_version,
            "exported_at": datetime.now(timezone.utc).isoformat(),
            "user": bundle.user.model_dump(mode="json"),
            "settings": (
                bundle.settings.model_dump(mode="json") if bundle.settings else None
            ),
            "exercises": [item.model_dump(mode="json") for item in bundle.exercises],
            "programs": [item.model_dump(mode="json") for item in bundle.programs],
            "schedule": (
                bundle.schedule.model_dump(mode="json") if bundle.schedule else None
            ),
            "warmups": [item.model_dump(mode="json") for item in bundle.warmups],
            "sessions": [item.model_dump(mode="json") for item in bundle.sessions],
            "results": [item.model_dump(mode="json") for item in bundle.results],
        }

    @staticmethod
    def _write_json(path: Path, payload: dict) -> None:
        path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    # --- CSV --------------------------------------------------------------
    @staticmethod
    def _build_csv_rows(bundle: _ExportBundle) -> list[list[str]]:
        sessions = {item.id: item for item in bundle.sessions}
        rows: list[list[str]] = [
            [
                "Дата",
                "Тренировка",
                "Упражнение",
                "Подход",
                "Вес, кг",
                "Повторения",
                "RPE",
                "Примечание",
                "Статус тренировки",
            ]
        ]
        for result in bundle.results:
            session = sessions.get(result.session_id)
            rows.append(
                [
                    session.session_date.isoformat() if session else "",
                    session.workout_name if session else "",
                    result.exercise_name,
                    str(result.set_number),
                    "" if result.weight_kg is None else f"{result.weight_kg:g}",
                    "" if result.reps is None else str(result.reps),
                    "" if result.rpe is None else f"{result.rpe:g}",
                    result.note or "",
                    session.status if session else "",
                ]
            )
        return rows

    @staticmethod
    def _write_csv(path: Path, rows: list[list[str]]) -> None:
        # utf-8-sig — чтобы Excel корректно открывал кириллицу.
        with open(path, "w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.writer(handle, delimiter=";")
            writer.writerows(rows)

    # --- XLSX -------------------------------------------------------------
    @staticmethod
    def _write_xlsx(path: Path, bundle: _ExportBundle) -> None:
        workbook = Workbook()
        header_font = Font(bold=True, color="FFFFFF")
        header_fill = PatternFill("solid", fgColor="4472C4")

        def _style_header(sheet) -> None:
            for cell in sheet[1]:
                cell.font = header_font
                cell.fill = header_fill

        # Лист «Тренировки»
        sessions_sheet = workbook.active
        sessions_sheet.title = "Тренировки"
        sessions_sheet.append(
            ["Дата", "Тренировка", "Статус", "Начало", "Окончание", "Примечание"]
        )
        for session in sorted(
            bundle.sessions, key=lambda item: item.session_date, reverse=True
        ):
            sessions_sheet.append(
                [
                    session.session_date.isoformat(),
                    session.workout_name,
                    session.status,
                    session.started_at.strftime("%d.%m.%Y %H:%M"),
                    session.finished_at.strftime("%d.%m.%Y %H:%M")
                    if session.finished_at
                    else "",
                    session.notes or "",
                ]
            )
        _style_header(sessions_sheet)

        # Лист «Результаты»
        results_sheet = workbook.create_sheet("Результаты")
        results_sheet.append(
            [
                "Дата",
                "Тренировка",
                "Упражнение",
                "Подход",
                "Вес, кг",
                "Повторения",
                "RPE",
                "Примечание",
            ]
        )
        sessions = {item.id: item for item in bundle.sessions}
        for result in bundle.results:
            session = sessions.get(result.session_id)
            results_sheet.append(
                [
                    session.session_date.isoformat() if session else "",
                    session.workout_name if session else "",
                    result.exercise_name,
                    result.set_number,
                    result.weight_kg,
                    result.reps,
                    result.rpe,
                    result.note or "",
                ]
            )
        _style_header(results_sheet)

        # Лист «Упражнения»
        exercises_sheet = workbook.create_sheet("Упражнения")
        exercises_sheet.append(
            ["Название", "Группа мышц", "Оборудование", "Группа прогрессии"]
        )
        for exercise in bundle.exercises:
            exercises_sheet.append(
                [
                    exercise.name,
                    exercise.muscle_group,
                    exercise.equipment or "",
                    exercise.progression_group or "",
                ]
            )
        _style_header(exercises_sheet)

        # Лист «Программы»
        programs_sheet = workbook.create_sheet("Программы")
        programs_sheet.append(
            ["Программа", "Тренировка", "Упражнение", "Подходы", "Повторы", "Вес, кг"]
        )
        exercise_names = {item.id: item.name for item in bundle.exercises}
        for program in bundle.programs:
            for workout in program.sorted_workouts():
                for slot in sorted(workout.exercises, key=lambda item: item.order):
                    programs_sheet.append(
                        [
                            program.name,
                            workout.name,
                            exercise_names.get(slot.exercise_id, slot.exercise_id),
                            slot.sets,
                            slot.reps,
                            slot.weight_kg,
                        ]
                    )
        _style_header(programs_sheet)

        workbook.save(path)

    # --- запись файла -----------------------------------------------------
    async def _write(
        self,
        user_id: int,
        extension: str,
        writer,
        media_type: str,
    ) -> ExportFile:
        await self.cleanup_expired()
        await asyncio.to_thread(self._export_dir.mkdir, parents=True, exist_ok=True)
        filename = (
            f"gym_diary_{user_id}_"
            f"{datetime.now().strftime('%Y%m%d_%H%M%S')}.{extension}"
        )
        path = self._export_dir / filename
        await asyncio.to_thread(writer, path)
        size = await asyncio.to_thread(lambda: path.stat().st_size)
        if size > TELEGRAM_MAX_FILE_SIZE:
            try:
                path.unlink()
            except OSError:  # pragma: no cover
                pass
            raise ExportError(
                "Файл экспорта превышает лимит Telegram (50 МБ). "
                "Попробуйте выгрузить данные за меньший период."
            )
        return ExportFile(path=path, filename=filename, media_type=media_type)

    # --- очистка ----------------------------------------------------------
    def _cleanup_expired_sync(self) -> int:
        if not self._export_dir.exists():
            return 0
        deadline = time.time() - self._ttl_seconds
        removed = 0
        for item in self._export_dir.iterdir():
            if not item.is_file():
                continue
            try:
                if item.stat().st_mtime < deadline:
                    os.remove(item)
                    removed += 1
            except OSError:  # pragma: no cover
                logger.warning("Не удалось удалить файл экспорта %s", item)
        return removed
