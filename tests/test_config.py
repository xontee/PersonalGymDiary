"""Конфигурация: разбор ADMIN_IDS (числовые ID и @username)."""

from __future__ import annotations

from workout_bot.config import Config


def make_config(**kwargs) -> Config:
    return Config(_env_file=None, BOT_TOKEN="42:TEST", **kwargs)


def test_numeric_admin_ids():
    cfg = make_config(ADMIN_IDS="111, 222")
    assert cfg.admin_ids == frozenset({111, 222})
    assert cfg.is_admin(111)
    assert not cfg.is_admin(999)


def test_username_admin_ids():
    cfg = make_config(ADMIN_IDS="@Denis_jnr")
    # Нечисловое значение не роняет приложение.
    assert cfg.admin_ids == frozenset()
    assert cfg.admin_usernames == frozenset({"denis_jnr"})
    assert cfg.is_admin(555, "Denis_jnr")
    assert cfg.is_admin(555, "DENIS_JNR")  # регистронезависимо
    assert not cfg.is_admin(555, "SomeoneElse")
    assert not cfg.is_admin(555, None)


def test_mixed_admin_ids():
    cfg = make_config(ADMIN_IDS="111,@root,")
    assert cfg.admin_ids == frozenset({111})
    assert cfg.admin_usernames == frozenset({"root"})
    assert cfg.is_admin(111)
    assert cfg.is_admin(777, "root")


def test_empty_admin_ids():
    cfg = make_config(ADMIN_IDS="")
    assert cfg.admin_ids == frozenset()
    assert not cfg.is_admin(1, "anyone")
