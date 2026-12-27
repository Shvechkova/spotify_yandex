"""Группа 6: страница доступов для администратора площадки.

Требование спеки «Администратор площадки видит состояние всех доступов»
и сценарий «Страница доступов у администратора» из требования о том, что
средства доступа не попадают в наблюдаемые данные.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from spotify_yandex.access import ConnectionState
from spotify_yandex.admin import is_admin, list_accounts
from spotify_yandex.config import load_settings
from spotify_yandex.models import Account, Connection, Service

АДМИН = "spotify-user-1"
"""Идентификатор аккаунта источника, который в тестах считается администратором."""


@pytest.fixture
def настройки_с_админом(full_env):
    full_env["ADMIN_ACCOUNT_ID"] = АДМИН
    return load_settings(full_env)


@pytest.fixture
def клиент_админа(full_env, db, подставной_источник, подставной_приёмник):
    """Вошедший клиент, чей аккаунт объявлен администратором."""
    from fastapi.testclient import TestClient

    from spotify_yandex.app import create_app
    from spotify_yandex.deps import get_db

    full_env["ADMIN_ACCOUNT_ID"] = АДМИН
    приложение = create_app(load_settings(full_env))
    приложение.state.source = подставной_источник
    приложение.state.target = подставной_приёмник
    приложение.dependency_overrides[get_db] = lambda: db

    клиент = TestClient(приложение, follow_redirects=False)
    клиент.get("/login")
    клиент.get("/login/callback", params={"code": "код", "state": "state-1"})
    return клиент


# --- 6.1 определение администратора ---


def test_указанная_учётная_запись_признаётся_администратором(
    db, настройки_с_админом, вошедший
):
    запись = db.scalar(select(Account))

    assert is_admin(db, запись, настройки_с_админом) is True


def test_любая_другая_не_признаётся(db, настройки_с_админом, вошедший):
    чужая = Account()
    db.add(чужая)
    db.add(
        Connection(
            account=чужая,
            service=Service.SOURCE,
            external_account_id="кто-то-ещё",
            access_token="зашифровано",
        )
    )
    db.flush()

    assert is_admin(db, чужая, настройки_с_админом) is False


def test_без_настройки_администратора_нет(db, settings, вошедший):
    запись = db.scalar(select(Account))

    assert settings.admin_account_id is None
    assert is_admin(db, запись, settings) is False


# --- 6.2 сведения на странице ---


def test_страница_показывает_все_учётные_записи_и_даты(клиент_админа, db):
    страница = клиент_админа.get("/admin/accesses")

    assert страница.status_code == 200
    запись = db.scalar(select(Account))
    assert str(запись.id) in страница.text
    for столбец in ("состояние", "выдан", "истекает", "использован"):
        assert столбец in страница.text


def test_список_содержит_обе_стороны(db, вошедший):
    строки = list_accounts(db)

    assert len(строки) == 1
    assert строки[0].source.state is ConnectionState.CONNECTED
    assert строки[0].target.state is ConnectionState.NOT_CONNECTED
    assert строки[0].source.granted_at is not None


# --- 6.3 доступ к странице ---


def test_обычный_человек_страницу_не_получает(вошедший):
    ответ = вошедший.get("/admin/accesses")

    assert ответ.status_code == 404


def test_невошедший_страницу_не_получает(client):
    ответ = client.get("/admin/accesses")

    assert ответ.status_code in (303, 404)


# --- 6.4 истёкшие и истекающие ---


def test_истёкший_доступ_присутствует_и_помечен(клиент_админа, db):
    подключение = db.scalar(select(Connection).where(Connection.service == Service.SOURCE))
    подключение.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    db.flush()

    строки = list_accounts(db)

    assert len(строки) == 1
    assert строки[0].source.state is ConnectionState.NEEDS_RECONNECT
    assert "needs_reconnect" in клиент_админа.get("/admin/accesses").text


def test_истекающий_скоро_доступ_помечен(клиент_админа, db):
    подключение = db.scalar(select(Connection).where(Connection.service == Service.SOURCE))
    подключение.expires_at = datetime.now(UTC) + timedelta(days=3)
    db.flush()

    строки = list_accounts(db)

    assert строки[0].source.expiring_soon is True
    assert "истекает скоро" in клиент_админа.get("/admin/accesses").text


def test_доступ_с_запасом_не_помечен(db, вошедший):
    подключение = db.scalar(select(Connection).where(Connection.service == Service.SOURCE))
    подключение.expires_at = datetime.now(UTC) + timedelta(days=100)
    db.flush()

    assert list_accounts(db)[0].source.expiring_soon is False


# --- 6.5 средств доступа на странице нет ---


def test_страница_не_содержит_средств_доступа(клиент_админа, db):
    клиент_админа.post("/connections/target/warning")
    клиент_админа.get("/connections/target/code")
    клиент_админа.get("/connections/target/status")

    страница = клиент_админа.get("/admin/accesses").text

    assert "access-token" not in страница
    assert "refresh-token" not in страница
    assert "yandex-access-token" not in страница
    # И зашифрованных значений тоже нет: их незачем показывать.
    for подключение in db.scalars(select(Connection)).all():
        assert подключение.access_token not in страница
