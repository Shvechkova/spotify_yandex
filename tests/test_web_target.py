"""Задачи 4.3, 4.5, 4.6, 4.8: экраны подключения приёмника.

Требование спеки «Предупреждение перед подключением приёмника» и
«Подключение приёмника по коду устройства».
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from spotify_yandex.linking import ПРЕДУПРЕЖДЕНИЕ
from spotify_yandex.models import Connection, Service, TargetLink


# --- 4.3 страница предупреждения ---


def test_страница_предупреждения_содержит_все_четыре_пункта(вошедший):
    страница = вошедший.get("/connections/target/warning")

    assert страница.status_code == 200
    for заголовок, текст in ПРЕДУПРЕЖДЕНИЕ:
        assert заголовок in страница.text
        assert текст[:40] in страница.text


def test_предупреждение_называет_чужое_имя_платежи_и_способ_отзыва(вошедший):
    текст = вошедший.get("/connections/target/warning").text.lower()

    assert "яндекс.музыка" in текст
    assert "платеж" in текст
    assert "id.yandex.ru" in текст


def test_предупреждение_только_для_вошедших(client):
    ответ = client.get("/connections/target/warning")

    assert ответ.status_code == 303
    assert ответ.headers["location"] == "/"


# --- 4.4 обход предупреждения ---


def test_прямой_заход_на_код_возвращает_к_предупреждению(вошедший, подставной_приёмник):
    ответ = вошедший.get("/connections/target/code")

    assert ответ.status_code == 303
    assert ответ.headers["location"] == "/connections/target/warning"
    assert подставной_приёмник.выдано_кодов == 0


# --- 4.5 страница ожидания с кодом ---


def test_после_подтверждения_показывается_код_и_адрес(вошедший):
    подтверждение = вошедший.post("/connections/target/warning")
    assert подтверждение.headers["location"] == "/connections/target/code"

    страница = вошедший.get("/connections/target/code")

    assert страница.status_code == 200
    assert "whdhyzpt" in страница.text
    assert "https://ya.ru/device" in страница.text
    assert "Не закрывайте эту страницу" in страница.text


def test_страница_ожидания_предупреждает_про_чужое_имя(вошедший):
    вошедший.post("/connections/target/warning")

    страница = вошедший.get("/connections/target/code")

    assert "Приложение Яндекс.Музыка" in страница.text


# --- 4.6 подтверждение ---


def test_подтверждение_подключает_приёмник(вошедший, db):
    вошедший.post("/connections/target/warning")
    вошедший.get("/connections/target/code")

    ответ = вошедший.get("/connections/target/status")

    assert ответ.json()["status"] == "connected"
    подключение = db.scalar(
        select(Connection).where(Connection.service == Service.TARGET)
    )
    assert подключение is not None


def test_пока_не_подтвердил_состояние_ожидания(вошедший, db, подставной_приёмник):
    подставной_приёмник.подтвердить_после = 5
    вошедший.post("/connections/target/warning")
    вошедший.get("/connections/target/code")

    assert вошедший.get("/connections/target/status").json()["status"] == "awaiting"
    assert db.scalars(select(Connection).where(Connection.service == Service.TARGET)).all() == []


# --- 4.7 просрочка кода ---


def test_истёкший_код_прекращает_ожидание(вошедший, подставной_приёмник):
    вошедший.post("/connections/target/warning")
    вошедший.get("/connections/target/code")
    подставной_приёмник.код_протух = True

    assert вошедший.get("/connections/target/status").json()["status"] == "expired"


def test_после_просрочки_предложено_начать_заново(вошедший, db, подставной_приёмник):
    вошедший.post("/connections/target/warning")
    вошедший.get("/connections/target/code")
    связь = db.scalar(select(TargetLink))
    связь.code_expires_at = datetime.now(UTC) - timedelta(seconds=1)
    db.flush()
    вошедший.get("/connections/target/status")

    страница = вошедший.get("/connections?reason=target_expired")

    assert "Код перестал действовать" in страница.text


# --- 4.8 письмо о подозрительном входе ---


def test_про_письмо_сообщается_после_первого_подключения(вошедший):
    вошедший.post("/connections/target/warning")
    вошедший.get("/connections/target/code")
    вошедший.get("/connections/target/status")

    ответ = вошедший.get("/connections/target/notice")

    assert "подозрительном входе" in ответ.json()["текст"]


def test_про_письмо_сообщается_ровно_один_раз(вошедший):
    вошедший.post("/connections/target/warning")
    вошедший.get("/connections/target/code")
    вошедший.get("/connections/target/status")

    первый = вошедший.get("/connections/target/notice").json()["текст"]
    второй = вошедший.get("/connections/target/notice").json()["текст"]

    assert первый is not None
    assert второй is None


def test_без_подключения_про_письмо_не_сообщается(вошедший):
    assert вошедший.get("/connections/target/notice").json()["текст"] is None


def test_страница_кода_копирование_и_защита_от_частого_опроса(вошедший, db, подставной_приёмник):
    подставной_приёмник.подтвердить_после = 2
    вошедший.post("/connections/target/warning")
    page = вошедший.get("/connections/target/code")
    assert page.headers["cache-control"] == "no-store"
    assert 'data-interval="1"' in page.text
    assert "Скопировать код" in page.text
    assert "device-code-1" not in page.text
    assert вошедший.get("/connections/target/status").json()["status"] == "awaiting"
    link = db.scalar(select(TargetLink))
    link.next_poll_at = datetime.now(UTC) + timedelta(seconds=30)
    db.flush()
    assert вошедший.get("/connections/target/status").json()["status"] == "awaiting"
    assert подставной_приёмник.опросов == 1
    link.next_poll_at = datetime.now(UTC) - timedelta(seconds=1)
    db.flush()
    assert вошедший.get("/connections/target/status").json()["status"] == "connected"


def test_лишние_права_не_сохраняются(вошедший, db, подставной_приёмник, monkeypatch):
    from spotify_yandex.target.port import ScopeMismatch

    def reject(*args):
        raise ScopeMismatch()

    monkeypatch.setattr(подставной_приёмник, "poll", reject)
    вошедший.post("/connections/target/warning")
    вошедший.get("/connections/target/code")
    assert вошедший.get("/connections/target/status").json()["status"] == "scope_mismatch"
    assert db.scalar(select(Connection).where(Connection.service == Service.TARGET)) is None
    assert db.scalar(select(TargetLink)).device_code is None
