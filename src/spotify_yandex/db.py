"""Хранилище.

PostgreSQL выбран по docs/adr/0005-postgresql-storage.md: потолок в пять
пользователей временный, а состояние переносов пишется поэлементно из
параллельных обработчиков.
"""

from __future__ import annotations

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from spotify_yandex.config import Settings


class Base(DeclarativeBase):
    """Общий предок таблиц."""


def build_engine(settings: Settings) -> Engine:
    """Подключение к хранилищу по настройкам развёртывания."""
    return create_engine(settings.database_url, future=True, pool_pre_ping=True)


def build_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Фабрика сессий поверх подключения."""
    return sessionmaker(bind=engine, expire_on_commit=False, future=True)
