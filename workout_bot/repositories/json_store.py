"""Инфраструктура JSON-хранилища.

Каждая «таблица» — отдельный JSON-файл вида::

    {"schema_version": 1, "items": [...]}

Гарантии:

* **атомарная запись** — данные пишутся во временный файл и подменяют
  целевой через ``os.replace``, поэтому оборванная запись не ломает файл;
* **сериализация доступа** — каждая таблица защищена ``asyncio.Lock``;
* **резервные копии** — перед перезаписью создаётся ``*.bak``;
* **валидация Pydantic** — при чтении каждый документ проверяется моделью;
* **защита от потери данных** — повреждённый файл никогда не перезаписывается
  пустым содержимым, а копируется в ``*.corrupt-<время>``.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import shutil
import uuid
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, AsyncIterator, Generic, TypeVar

from pydantic import BaseModel, ValidationError

from workout_bot.models.base import SCHEMA_VERSION

from .interfaces import CorruptedDataError

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)


class JsonTable(Generic[T]):
    """Одна JSON-«таблица» с документами одного типа."""

    def __init__(self, path: Path, model: type[T]) -> None:
        self.path = Path(path)
        self.model = model
        self._lock = asyncio.Lock()
        self._corrupted = False
        self._corrupt_backup: Path | None = None

    # --- публичное API ---------------------------------------------------
    @property
    def corrupted(self) -> bool:
        return self._corrupted

    async def read(self) -> list[T]:
        """Читает и валидирует все документы таблицы."""
        async with self._lock:
            return await asyncio.to_thread(self._read_sync)

    async def write(self, items: list[T]) -> None:
        """Атомарно записывает документы."""
        async with self._lock:
            await asyncio.to_thread(self._write_sync, items)

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[list[T]]:
        """Чтение-изменение-запись под единым локом.

        Если тело блока выбрасывает исключение, запись не выполняется.
        """
        async with self._lock:
            items = await asyncio.to_thread(self._read_sync)
            yield items
            await asyncio.to_thread(self._write_sync, items)

    # --- синхронная реализация ------------------------------------------
    def _read_sync(self) -> list[T]:
        if not self.path.exists():
            return []
        try:
            raw = self.path.read_text(encoding="utf-8")
        except OSError as exc:
            raise CorruptedDataError(
                f"Не удалось прочитать {self.path.name}: {exc}"
            ) from exc
        if not raw.strip():
            self._mark_corrupted("файл пуст")
            raise CorruptedDataError(f"Файл {self.path.name} пуст")
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError as exc:
            self._mark_corrupted(f"некорректный JSON: {exc}")
            raise CorruptedDataError(
                f"Файл {self.path.name} содержит некорректный JSON: {exc}"
            ) from exc
        if not isinstance(payload, dict) or not isinstance(payload.get("items"), list):
            self._mark_corrupted("нет массива items")
            raise CorruptedDataError(
                f"Файл {self.path.name} имеет неверную структуру (ожидался объект с items)"
            )
        items: list[T] = []
        for index, item in enumerate(payload["items"]):
            try:
                items.append(self.model.model_validate(item))
            except ValidationError as exc:
                self._mark_corrupted(f"ошибка валидации элемента #{index}: {exc}")
                raise CorruptedDataError(
                    f"Файл {self.path.name}: элемент #{index} не прошёл валидацию"
                ) from exc
        # Успешное чтение снимает признак повреждения.
        self._corrupted = False
        return items

    def _write_sync(self, items: list[T]) -> None:
        if self._corrupted:
            raise CorruptedDataError(
                f"Файл {self.path.name} повреждён — перезапись запрещена. "
                f"Резервная копия: {self._corrupt_backup}. "
                "Восстановите файл вручную или обратитесь к резервной копии."
            )
        payload: dict[str, Any] = {
            "schema_version": SCHEMA_VERSION,
            "items": [self._serialize(item) for item in items],
        }
        data = json.dumps(payload, ensure_ascii=False, indent=2)

        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.exists():
            try:
                shutil.copy2(self.path, self._backup_path())
            except OSError:  # pragma: no cover - не критично
                logger.warning("Не удалось создать резервную копию %s", self.path)

        tmp_path = self.path.with_name(f".{self.path.name}.{uuid.uuid4().hex}.tmp")
        try:
            with open(tmp_path, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_path, self.path)
        finally:
            if tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:  # pragma: no cover
                    pass

    def _serialize(self, item: T) -> dict[str, Any]:
        if not isinstance(item, self.model):
            raise TypeError(
                f"Ожидался {self.model.__name__}, получен {type(item).__name__}"
            )
        return item.model_dump(mode="json")

    def _backup_path(self) -> Path:
        return self.path.with_name(self.path.name + ".bak")

    def _mark_corrupted(self, reason: str) -> None:
        self._corrupted = True
        if self._corrupt_backup is not None or not self.path.exists():
            logger.error("Данные %s повреждены: %s", self.path.name, reason)
            return
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        backup = self.path.with_name(f"{self.path.name}.corrupt-{stamp}")
        try:
            shutil.copy2(self.path, backup)
            self._corrupt_backup = backup
        except OSError:  # pragma: no cover
            self._corrupt_backup = None
        logger.error(
            "Данные %s повреждены (%s). Копия сохранена в %s",
            self.path.name,
            reason,
            self._corrupt_backup,
        )


class JsonStore:
    """Набор JSON-таблиц приложения."""

    def __init__(self, data_dir: Path) -> None:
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

        self.data_dir = Path(data_dir)
        self.users = JsonTable(self.data_dir / "users.json", User)
        self.settings = JsonTable(self.data_dir / "settings.json", UserSettings)
        self.exercises = JsonTable(self.data_dir / "exercises.json", Exercise)
        self.programs = JsonTable(self.data_dir / "programs.json", WorkoutProgram)
        self.schedules = JsonTable(self.data_dir / "schedules.json", Schedule)
        self.warmups = JsonTable(self.data_dir / "warmups.json", Warmup)
        self.sessions = JsonTable(self.data_dir / "sessions.json", WorkoutSession)
        self.results = JsonTable(self.data_dir / "results.json", ExerciseResult)

    @property
    def tables(self) -> list[JsonTable[Any]]:
        return [
            self.users,
            self.settings,
            self.exercises,
            self.programs,
            self.schedules,
            self.warmups,
            self.sessions,
            self.results,
        ]

    async def init(self) -> None:
        """Готовит каталог данных (файлы создаются лениво)."""
        await asyncio.to_thread(self.data_dir.mkdir, parents=True, exist_ok=True)
