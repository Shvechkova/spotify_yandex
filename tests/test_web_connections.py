"""Группа 5: страница подключений и отключение.

Требования спеки «Человек видит состояние своих подключений»,
«Отключение сервиса удаляет доступ», «Истёкший доступ объясняется человеку».
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from spotify_yandex.models import Connection, Service, TargetLink


def подключить_приёмник(клиент) -> None:
    клиент.post("/connections/target/warning")
    клиент.get("/connections/target/code")
    клиент.get("/connections/target/status")


# --- 5.1 состояние обоих сервисов ---


def test_приёмник_ещё_не_подключён(вошедший):
    страница = вошедший.get("/connections")

    assert страница.status_code == 200
    assert "Отключить Spotify" in страница.text
    assert "Подключить Яндекс.Музыку" in страница.text


def test_оба_сервиса_подключены(вошедший):
    подключить_приёмник(вошедший)

    страница = вошедший.get("/connections")

    assert "Отключить Spotify" in страница.text
    assert "Отключить Яндекс.Музыку" in страница.text


def test_страница_только_для_вошедших(client):
    ответ = client.get("/connections")

    assert ответ.status_code == 303
    assert ответ.headers["location"] == "/"


# --- 5.2 отключение удаляет доступ ---


def test_отключение_приёмника_удаляет_доступ_немедленно(вошедший, db):
    подключить_приёмник(вошедший)
    assert db.scalar(select(Connection).where(Connection.service == Service.TARGET))

    вошедший.post("/connections/target/disconnect")

    assert db.scalars(select(Connection).where(Connection.service == Service.TARGET)).all() == []
    assert "Подключить Яндекс.Музыку" in вошедший.get("/connections").text


def test_отключение_источника_удаляет_доступ(вошедший, db):
    вошедший.post("/connections/source/disconnect")

    assert db.scalars(select(Connection).where(Connection.service == Service.SOURCE)).all() == []


def test_отключение_приёмника_убирает_незавершённые_попытки(вошедший, db):
    вошедший.post("/connections/target/warning")
    assert db.scalars(select(TargetLink)).all() != []

    вошедший.post("/connections/target/disconnect")

    assert db.scalars(select(TargetLink)).all() == []


# --- 5.3 предупреждение показывается заново ---


def test_повторное_подключение_снова_требует_подтверждения(вошедший, подставной_приёмник):
    подключить_приёмник(вошедший)
    вошедший.post("/connections/target/disconnect")

    ответ = вошедший.get("/connections/target/code")

    assert ответ.headers["location"] == "/connections/target/warning"
    assert подставной_приёмник.выдано_кодов == 1


# --- 5.4 отозванный снаружи доступ ---


def test_недействительный_доступ_приёмника_показан_неподключённым(вошедший, db):
    подключить_приёмник(вошедший)
    подключение = db.scalar(select(Connection).where(Connection.service == Service.TARGET))
    подключение.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    db.flush()

    страница = вошедший.get("/connections")

    assert "Подключить Яндекс.Музыку" in страница.text
    assert "Отключить Яндекс.Музыку" not in страница.text


def test_истёкший_доступ_источника_объясняется_как_срок_а_не_поломка(вошедший, db):
    подключение = db.scalar(select(Connection).where(Connection.service == Service.SOURCE))
    подключение.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    db.flush()

    страница = вошедший.get("/connections")

    assert "так и задумано" in страница.text
    assert "ошибк" not in страница.text.lower()
    assert "Войти через Spotify ещё раз" in страница.text
