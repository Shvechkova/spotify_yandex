"""Общие приспособления для тестов.

Тестам с хранилищем нужен поднятый PostgreSQL: `docker compose up -d`.
Тесты работают в отдельной базе, чтобы не трогать данные разработки.
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from alembic import command
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from helpers import TEST_DATABASE, TEST_URL, alembic_config, recreate_database
from spotify_yandex.config import Settings, load_settings
from spotify_yandex.db import build_session_factory

# Набор настроек, при котором сервис стартует. Значения выдуманные:
# никуда не ходим, ничего не подписываем по-настоящему.
FULL_ENV: dict[str, str] = {
    "DATABASE_URL": TEST_URL,
    "ENCRYPTION_KEY": "sVJ0mEwqQ0kY7oEt3P2s0vJiG5nO0y1rXk3s0hQ9c4A=",
    "SESSION_SECRET": "секрет-сессии-для-тестов",
    "SPOTIFY_CLIENT_ID": "spotify-app-id",
    "SPOTIFY_REDIRECT_URI": "http://localhost:8000/login/callback",
    "YANDEX_CLIENT_ID": "yandex-app-id",
    "YANDEX_CLIENT_SECRET": "yandex-app-secret",
}


@pytest.fixture
def full_env() -> dict[str, str]:
    """Полный набор обязательных настроек."""
    return dict(FULL_ENV)


@pytest.fixture
def settings(full_env: dict[str, str]) -> Settings:
    return load_settings(full_env)


@pytest.fixture(scope="session")
def migrated_database() -> Iterator[str]:
    """Чистая база с применёнными миграциями на всю сессию тестов."""
    recreate_database(TEST_DATABASE)
    command.upgrade(alembic_config(TEST_URL), "head")
    yield TEST_URL


@pytest.fixture
def engine(migrated_database: str) -> Iterator[Engine]:
    engine = create_engine(migrated_database, future=True)
    yield engine
    engine.dispose()


@pytest.fixture
def db(engine: Engine) -> Iterator[Session]:
    """Сессия, откатываемая после каждого теста."""
    connection = engine.connect()
    transaction = connection.begin()
    session = build_session_factory(engine)(bind=connection)
    try:
        yield session
    finally:
        session.close()
        # Тест мог сам уронить транзакцию, проверяя ограничение целостности.
        if transaction.is_active:
            transaction.rollback()
        connection.close()


@pytest.fixture
def подставной_источник():
    from helpers import ПодставнойИсточник

    return ПодставнойИсточник()


@pytest.fixture
def app(settings: Settings, db: Session, подставной_источник, подставной_приёмник):
    """Приложение на тестовой базе с подставными источником и приёмником."""
    from spotify_yandex.app import create_app
    from spotify_yandex.deps import get_db

    приложение = create_app(settings)
    приложение.state.source = подставной_источник
    приложение.state.target = подставной_приёмник
    # Сессия из фикстуры: изоляция тестов друг от друга через откат.
    приложение.dependency_overrides[get_db] = lambda: db
    return приложение


@pytest.fixture
def client(app):
    from fastapi.testclient import TestClient

    return TestClient(app, follow_redirects=False)


@pytest.fixture
def подставной_приёмник():
    from helpers import ПодставнойПриёмник

    return ПодставнойПриёмник()


@pytest.fixture
def вошедший(client):
    """Клиент, уже вошедший через источник."""
    client.get("/login")
    client.get("/login/callback", params={"code": "код", "state": "state-1"})
    return client
