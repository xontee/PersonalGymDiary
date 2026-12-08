"""ORM-модели SQLAlchemy (SQLite).

Спроектировано по принципу «документ + индексируемые поля»: полная
Pydantic-модель хранится в колонке ``data`` (JSON), а поля, по которым
выполняются фильтры (``user_id``, ``status``, ``session_date``,
``exercise_id``, ``session_id``), вынесены в отдельные колонки с
индексами. Это сохраняет те же доменные модели и guarantees изоляции по
``user_id`` на уровне SQL.
"""

from __future__ import annotations

from sqlalchemy import (
    BigInteger,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class UserRow(Base):
    __tablename__ = "users"

    user_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    is_active: Mapped[int] = mapped_column(Integer, default=1, index=True)
    created_at: Mapped[str] = mapped_column(String(32), default="")
    data: Mapped[str] = mapped_column(Text)


class SettingsRow(Base):
    __tablename__ = "settings"

    user_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    data: Mapped[str] = mapped_column(Text)


class ExerciseRow(Base):
    __tablename__ = "exercises"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    name: Mapped[str] = mapped_column(String(120), default="")
    is_archived: Mapped[int] = mapped_column(Integer, default=0)
    data: Mapped[str] = mapped_column(Text)

    __table_args__ = (Index("ix_exercises_user_name", "user_id", "name"),)


class ProgramRow(Base):
    __tablename__ = "programs"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    is_active: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[str] = mapped_column(String(32), default="")
    data: Mapped[str] = mapped_column(Text)


class ScheduleRow(Base):
    __tablename__ = "schedules"

    user_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    data: Mapped[str] = mapped_column(Text)


class WarmupRow(Base):
    __tablename__ = "warmups"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    name: Mapped[str] = mapped_column(String(120), default="")
    data: Mapped[str] = mapped_column(Text)


class SessionRow(Base):
    __tablename__ = "sessions"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    status: Mapped[str] = mapped_column(String(16), index=True)
    session_date: Mapped[str] = mapped_column(String(10), index=True)
    started_at: Mapped[str] = mapped_column(String(32), default="")
    data: Mapped[str] = mapped_column(Text)

    __table_args__ = (Index("ix_sessions_user_status", "user_id", "status"),)


class ResultRow(Base):
    __tablename__ = "results"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    session_id: Mapped[str] = mapped_column(String(32), index=True)
    exercise_id: Mapped[str] = mapped_column(String(32), index=True)
    slot_id: Mapped[str] = mapped_column(String(32), default="")
    set_number: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[str] = mapped_column(String(32), default="")
    data: Mapped[str] = mapped_column(Text)

    __table_args__ = (Index("ix_results_user_exercise", "user_id", "exercise_id"),)
