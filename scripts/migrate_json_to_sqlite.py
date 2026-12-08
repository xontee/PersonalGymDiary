"""Миграция данных из JSON-хранилища в SQLite.

Запуск:

    python -m scripts.migrate_json_to_sqlite --data-dir ./data [--sqlite ./data/gym_diary.sqlite3]

Гарантии:

* исходные JSON читаются и валидируются Pydantic-моделями;
* проверяется целостность связей (слоты программ → упражнения,
  результаты → сессии/упражнения, цикл расписания → тренировки);
* запись в SQLite выполняется в одной транзакции с откатом при ошибке;
* перед записью создаётся резервная копия целевой БД (если она есть);
* скрипт идемпотентен: повторный запуск не создаёт дублей (upsert по PK);
* исходные JSON не изменяются;
* в конце сверяется количество объектов в JSON и в SQLite.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import shutil
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

# Позволяет запускать скрипт из корня проекта.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from workout_bot.database.engine import Database  # noqa: E402
from workout_bot.database.models import (  # noqa: E402
    ExerciseRow,
    ProgramRow,
    ResultRow,
    ScheduleRow,
    SessionRow,
    SettingsRow,
    UserRow,
    WarmupRow,
)
from workout_bot.repositories.json_store import JsonStore  # noqa: E402
from workout_bot.repositories.interfaces import CorruptedDataError  # noqa: E402

logger = logging.getLogger("migrate")


class MigrationError(Exception):
    """Ошибка миграции, при которой транзакция откатывается."""


@dataclass
class Counts:
    users: int = 0
    settings: int = 0
    exercises: int = 0
    programs: int = 0
    schedules: int = 0
    warmups: int = 0
    sessions: int = 0
    results: int = 0

    def as_dict(self) -> dict[str, int]:
        return {
            "users": self.users,
            "settings": self.settings,
            "exercises": self.exercises,
            "programs": self.programs,
            "schedules": self.schedules,
            "warmups": self.warmups,
            "sessions": self.sessions,
            "results": self.results,
        }


def _dump(model: object) -> str:
    import json

    return json.dumps(model.model_dump(mode="json"), ensure_ascii=False)


async def load_json(data_dir: Path) -> dict[str, list]:
    """Читает и валидирует все JSON-таблицы."""
    store = JsonStore(data_dir)
    await store.init()
    try:
        return {
            "users": await store.users.read(),
            "settings": await store.settings.read(),
            "exercises": await store.exercises.read(),
            "programs": await store.programs.read(),
            "schedules": await store.schedules.read(),
            "warmups": await store.warmups.read(),
            "sessions": await store.sessions.read(),
            "results": await store.results.read(),
        }
    except CorruptedDataError as exc:
        raise MigrationError(f"JSON повреждён: {exc}") from exc


def check_integrity(data: dict[str, list]) -> list[str]:
    """Проверяет ссылки между объектами. Возвращает список предупреждений."""
    warnings: list[str] = []
    user_ids = {u.user_id for u in data["users"]}
    exercise_ids = {e.id for e in data["exercises"]}
    workout_ids = {w.id for p in data["programs"] for w in p.workouts}
    session_ids = {s.id for s in data["sessions"]}

    for settings in data["settings"]:
        if settings.user_id not in user_ids:
            warnings.append(f"Настройки сироты: user_id={settings.user_id}")
    for exercise in data["exercises"]:
        if exercise.user_id not in user_ids:
            warnings.append(f"Упражнение-сирота: {exercise.id}")
    for program in data["programs"]:
        if program.user_id not in user_ids:
            warnings.append(f"Программа-сирота: {program.id}")
        for workout in program.workouts:
            for slot in workout.exercises:
                if slot.exercise_id not in exercise_ids:
                    warnings.append(
                        f"Слот {slot.slot_id} ссылается на несуществующее "
                        f"упражнение {slot.exercise_id}"
                    )
    for schedule in data["schedules"]:
        if schedule.user_id not in user_ids:
            warnings.append(f"Расписание-сирота: user_id={schedule.user_id}")
        for workout_id in schedule.cycle:
            if workout_id not in workout_ids:
                warnings.append(
                    f"Цикл расписания ссылается на несуществующую "
                    f"тренировку {workout_id}"
                )
    for warmup in data["warmups"]:
        if warmup.user_id not in user_ids:
            warnings.append(f"Разминка-сирота: {warmup.id}")
    for session in data["sessions"]:
        if session.user_id not in user_ids:
            warnings.append(f"Сессия-сирота: {session.id}")
    for result in data["results"]:
        if result.session_id not in session_ids:
            warnings.append(f"Результат ссылается на несуществующую сессию {result.session_id}")
        if result.exercise_id not in exercise_ids:
            warnings.append(f"Результат ссылается на несуществующее упражнение {result.exercise_id}")
    return warnings


def source_counts(data: dict[str, list]) -> Counts:
    return Counts(
        users=len(data["users"]),
        settings=len(data["settings"]),
        exercises=len(data["exercises"]),
        programs=len(data["programs"]),
        schedules=len(data["schedules"]),
        warmups=len(data["warmups"]),
        sessions=len(data["sessions"]),
        results=len(data["results"]),
    )


def backup_target(sqlite_path: Path) -> Path | None:
    if not sqlite_path.exists():
        return None
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = sqlite_path.with_name(f"{sqlite_path.name}.backup-{stamp}")
    shutil.copy2(sqlite_path, backup)
    return backup


async def write_sqlite(db: Database, data: dict[str, list]) -> None:
    """Записывает все объекты в SQLite одной транзакцией (upsert)."""
    session = db.session()
    try:
        for user in data["users"]:
            await session.merge(
                UserRow(
                    user_id=user.user_id,
                    is_active=1 if user.is_active else 0,
                    created_at=user.created_at.isoformat(),
                    data=_dump(user),
                )
            )
        for settings in data["settings"]:
            await session.merge(
                SettingsRow(user_id=settings.user_id, data=_dump(settings))
            )
        for exercise in data["exercises"]:
            await session.merge(
                ExerciseRow(
                    id=exercise.id,
                    user_id=exercise.user_id,
                    name=exercise.name,
                    is_archived=1 if exercise.is_archived else 0,
                    data=_dump(exercise),
                )
            )
        for program in data["programs"]:
            await session.merge(
                ProgramRow(
                    id=program.id,
                    user_id=program.user_id,
                    is_active=1 if program.is_active else 0,
                    created_at=program.created_at.isoformat(),
                    data=_dump(program),
                )
            )
        for schedule in data["schedules"]:
            await session.merge(
                ScheduleRow(user_id=schedule.user_id, data=_dump(schedule))
            )
        for warmup in data["warmups"]:
            await session.merge(
                WarmupRow(
                    id=warmup.id,
                    user_id=warmup.user_id,
                    name=warmup.name,
                    data=_dump(warmup),
                )
            )
        for sess in data["sessions"]:
            await session.merge(
                SessionRow(
                    id=sess.id,
                    user_id=sess.user_id,
                    status=sess.status,
                    session_date=sess.session_date.isoformat(),
                    started_at=sess.started_at.isoformat(),
                    data=_dump(sess),
                )
            )
        for result in data["results"]:
            await session.merge(
                ResultRow(
                    id=result.id,
                    user_id=result.user_id,
                    session_id=result.session_id,
                    exercise_id=result.exercise_id,
                    slot_id=result.slot_id,
                    set_number=result.set_number,
                    created_at=result.created_at.isoformat(),
                    data=_dump(result),
                )
            )
        await session.commit()
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()


async def target_counts(db: Database) -> Counts:
    from sqlalchemy import func, select

    counts = Counts()
    async with db.session() as s:
        counts.users = (await s.execute(select(func.count()).select_from(UserRow))).scalar_one()
        counts.settings = (await s.execute(select(func.count()).select_from(SettingsRow))).scalar_one()
        counts.exercises = (await s.execute(select(func.count()).select_from(ExerciseRow))).scalar_one()
        counts.programs = (await s.execute(select(func.count()).select_from(ProgramRow))).scalar_one()
        counts.schedules = (await s.execute(select(func.count()).select_from(ScheduleRow))).scalar_one()
        counts.warmups = (await s.execute(select(func.count()).select_from(WarmupRow))).scalar_one()
        counts.sessions = (await s.execute(select(func.count()).select_from(SessionRow))).scalar_one()
        counts.results = (await s.execute(select(func.count()).select_from(ResultRow))).scalar_one()
    return counts


async def run(data_dir: Path, sqlite_path: Path, *, strict: bool = False) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")

    logger.info("Чтение JSON из %s", data_dir)
    data = await load_json(data_dir)
    src = source_counts(data)
    logger.info("Прочитано из JSON: %s", src.as_dict())

    warnings = check_integrity(data)
    for warning in warnings:
        logger.warning("Целостность: %s", warning)
    if warnings and strict:
        logger.error("Найдены нарушения целостности (--strict). Миграция отменена.")
        return 2

    backup = backup_target(sqlite_path)
    if backup:
        logger.info("Резервная копия целевой БД: %s", backup)

    db = Database(sqlite_path)
    await db.init()
    try:
        logger.info("Запись в SQLite: %s", sqlite_path)
        await write_sqlite(db, data)
        dst = await target_counts(db)
    finally:
        await db.close()

    logger.info("Записано в SQLite: %s", dst.as_dict())
    if src.as_dict() != dst.as_dict():
        logger.error("Количество объектов не совпало после миграции!")
        return 2

    logger.info("Миграция завершена успешно. Исходные JSON не изменялись.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Миграция JSON → SQLite")
    parser.add_argument("--data-dir", default="./data", help="Каталог с JSON-файлами")
    parser.add_argument(
        "--sqlite",
        default=None,
        help="Путь к целевому SQLite-файлу (по умолчанию <data-dir>/gym_diary.sqlite3)",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Прерывать миграцию при нарушениях целостности",
    )
    args = parser.parse_args()

    data_dir = Path(args.data_dir).expanduser().resolve()
    sqlite_path = (
        Path(args.sqlite).expanduser().resolve()
        if args.sqlite
        else data_dir / "gym_diary.sqlite3"
    )
    return asyncio.run(run(data_dir, sqlite_path, strict=args.strict))


if __name__ == "__main__":
    raise SystemExit(main())
