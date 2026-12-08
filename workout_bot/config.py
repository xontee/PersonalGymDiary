"""Загрузка и проверка конфигурации приложения.

Конфигурация читается из переменных окружения и файла ``.env``
(см. ``.env.example``). Валидация выполняется через pydantic-settings,
поэтому ошибка конфигурации поднимается сразу при старте приложения.
"""

from __future__ import annotations

import logging
import re
import sys
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

TimeMode = Literal["json", "sqlite"]

_TIME_RE = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")

logger = logging.getLogger(__name__)

#: Значения ADMIN_IDS, о которых уже предупреждали (не спамим в лог).
_WARNED_BAD_ADMIN_IDS: set[str] = set()


class Config(BaseSettings):
    """Настройки приложения."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    BOT_TOKEN: str = Field(default="", description="Токен Telegram-бота")
    ADMIN_IDS: str = Field(default="", description="ID администраторов через запятую")
    STORAGE_BACKEND: TimeMode = Field(default="json", description="json | sqlite")
    DATA_DIR: Path = Field(default=Path("./data"), description="Каталог данных")
    DEFAULT_REMINDER_TIME: str = Field(default="18:00", description="ЧЧ:ММ")
    DEFAULT_TIMEZONE: str = Field(
        default="Europe/Moscow", description="Часовой пояс по умолчанию"
    )
    LOG_LEVEL: str = Field(default="INFO", description="Уровень логирования")
    PROXY_URL: str = Field(
        default="",
        description="Прокси для Telegram API, например http://127.0.0.1:10809 "
        "или socks5://127.0.0.1:10808 (пусто = без прокси)",
    )

    @field_validator("STORAGE_BACKEND", mode="before")
    @classmethod
    def _normalize_backend(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().lower()
        return value

    @field_validator("DEFAULT_REMINDER_TIME")
    @classmethod
    def _validate_reminder_time(cls, value: str) -> str:
        if not _TIME_RE.match(value.strip()):
            raise ValueError(
                "DEFAULT_REMINDER_TIME должен иметь формат ЧЧ:ММ (например, 18:00)"
            )
        return value.strip()

    @field_validator("LOG_LEVEL", mode="before")
    @classmethod
    def _normalize_log_level(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().upper()
        return value

    # --- Удобные производные свойства ------------------------------------
    @property
    def admin_ids(self) -> frozenset[int]:
        """Множество числовых ID администраторов.

        Некорректные значения не роняют приложение: о них сообщается в
        лог, но бот продолжает работать.
        """
        result: set[int] = set()
        for chunk in self.ADMIN_IDS.split(","):
            chunk = chunk.strip()
            if not chunk:
                continue
            try:
                result.add(int(chunk))
            except ValueError:
                if chunk not in _WARNED_BAD_ADMIN_IDS:
                    _WARNED_BAD_ADMIN_IDS.add(chunk)
                    logger.warning(
                        "ADMIN_IDS: пропущено нечисловое значение %r "
                        "(числовой ID можно узнать у @userinfobot)",
                        chunk,
                    )
        return frozenset(result)

    @property
    def admin_usernames(self) -> frozenset[str]:
        """Имена пользователей администраторов (из ADMIN_IDS, без @, в нижнем регистре)."""
        names: set[str] = set()
        for chunk in self.ADMIN_IDS.split(","):
            chunk = chunk.strip().lstrip("@")
            if chunk and not chunk.lstrip("-").isdigit():
                names.add(chunk.lower())
        return frozenset(names)

    @property
    def reminder_hour(self) -> int:
        return int(self.DEFAULT_REMINDER_TIME.split(":")[0])

    @property
    def reminder_minute(self) -> int:
        return int(self.DEFAULT_REMINDER_TIME.split(":")[1])

    @property
    def data_dir(self) -> Path:
        """Абсолютный путь к каталогу данных."""
        return Path(self.DATA_DIR).expanduser().resolve()

    def is_admin(self, user_id: int, username: str | None = None) -> bool:
        """Проверяет, администратор ли пользователь (по числовому ID или @username)."""
        if user_id in self.admin_ids:
            return True
        if username and username.lower() in self.admin_usernames:
            return True
        return False

    def validate_runtime(self, *, require_token: bool = True) -> None:
        """Проверяет конфигурацию перед запуском бота.

        Поднимает ``ValueError`` с человекочитаемым сообщением, если
        конфигурация неполная.
        """
        if require_token and not self.BOT_TOKEN.strip():
            raise ValueError(
                "BOT_TOKEN не задан. Скопируйте .env.example в .env и укажите "
                "токен, полученный у @BotFather."
            )
        self.data_dir.mkdir(parents=True, exist_ok=True)


def setup_logging(level: str = "INFO") -> None:
    """Настраивает корневой логгер приложения."""
    numeric = getattr(logging, level.upper(), logging.INFO)
    logging.basicConfig(
        level=numeric,
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        stream=sys.stdout,
        force=True,
    )
    # Приглушаем болтливые библиотеки.
    logging.getLogger("aiogram").setLevel(max(numeric, logging.INFO))
    logging.getLogger("apscheduler").setLevel(logging.WARNING)
    logging.getLogger("asyncio").setLevel(logging.WARNING)


@lru_cache(maxsize=1)
def get_config() -> Config:
    """Возвращает закэшированный экземпляр конфигурации."""
    return Config()
