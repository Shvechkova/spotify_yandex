"""Группа 4: подключение приёмника.

Задачи 4.4, 4.6, 4.7, 4.9 и требования спеки «Предупреждение перед
подключением приёмника» и «Подключение приёмника по коду устройства».
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from helpers import ПодставнойПриёмник
from spotify_yandex.crypto import SecretBox
from spotify_yandex.linking import (
    ПРЕДУПРЕЖДЕНИЕ,
    WarningNotAccepted,
    accept_warning,
    forget_expired_links,
    poll_link,
    request_code,
)
from spotify_yandex.models import Account, Connection, LinkStatus, Service, TargetLink


@pytest.fixture
def сейф(settings) -> SecretBox:
    return SecretBox(settings.encryption_key)


@pytest.fixture
def человек(db) -> Account:
    запись = Account()
    db.add(запись)
    db.flush()
    return запись


# --- 4.4 без подтверждённого предупреждения кода нет ---


def test_без_подтверждения_предупреждения_код_не_выдаётся(
    db, settings, сейф, человек, подставной_приёмник
):
    with pytest.raises(WarningNotAccepted):
        request_code(db, подставной_приёмник, settings, сейф, человек)

    assert подставной_приёмник.выдано_кодов == 0


def test_подтверждение_предупреждения_первый_переход_состояния(db, человек):
    связь = accept_warning(db, человек)

    assert связь.status is LinkStatus.WARNING_ACCEPTED
    assert связь.device_code is None


def test_после_подтверждения_код_выдаётся(
    db, settings, сейф, человек, подставной_приёмник
):
    accept_warning(db, человек)

    связь = request_code(db, подставной_приёмник, settings, сейф, человек)

    assert связь.status is LinkStatus.AWAITING
    assert связь.user_code == "whdhyzpt"
    assert связь.verification_url == "https://ya.ru/device"


def test_повторный_запрос_кода_не_плодит_новые(
    db, settings, сейф, человек, подставной_приёмник
):
    accept_warning(db, человек)
    request_code(db, подставной_приёмник, settings, сейф, человек)
    request_code(db, подставной_приёмник, settings, сейф, человек)

    assert подставной_приёмник.выдано_кодов == 1


# --- 4.6 подтверждение и шифрованное хранение ---


def test_средство_опроса_хранится_зашифрованным(
    db, settings, сейф, человек, подставной_приёмник
):
    accept_warning(db, человек)
    связь = request_code(db, подставной_приёмник, settings, сейф, человек)

    assert "device-code-1" not in (связь.device_code or "")
    assert сейф.decrypt(связь.device_code).reveal() == "device-code-1"


def test_подтверждение_сохраняет_доступ_зашифрованным(
    db, settings, сейф, человек, подставной_приёмник
):
    accept_warning(db, человек)
    request_code(db, подставной_приёмник, settings, сейф, человек)

    статус = poll_link(db, подставной_приёмник, settings, сейф, человек)

    assert статус is LinkStatus.CONNECTED
    подключение = db.scalar(
        select(Connection).where(Connection.service == Service.TARGET)
    )
    assert "yandex-access-token" not in подключение.access_token
    assert сейф.decrypt(подключение.access_token).reveal() == "yandex-access-token"


def test_пока_человек_не_подтвердил_доступа_нет(
    db, settings, сейф, человек, подставной_приёмник
):
    подставной_приёмник.подтвердить_после = 3
    accept_warning(db, человек)
    request_code(db, подставной_приёмник, settings, сейф, человек)

    assert poll_link(db, подставной_приёмник, settings, сейф, человек) is LinkStatus.AWAITING
    assert db.scalars(select(Connection)).all() == []


def test_средство_опроса_стирается_после_подключения(
    db, settings, сейф, человек, подставной_приёмник
):
    accept_warning(db, человек)
    request_code(db, подставной_приёмник, settings, сейф, человек)
    poll_link(db, подставной_приёмник, settings, сейф, человек)

    связь = db.scalar(select(TargetLink))
    assert связь.device_code is None


# --- 4.7 истечение срока действия кода ---


def test_истёкший_по_нашим_часам_код_прекращает_ожидание(
    db, settings, сейф, человек, подставной_приёмник
):
    accept_warning(db, человек)
    связь = request_code(db, подставной_приёмник, settings, сейф, человек)
    связь.code_expires_at = datetime.now(UTC) - timedelta(seconds=1)
    db.flush()

    статус = poll_link(db, подставной_приёмник, settings, сейф, человек)

    assert статус is LinkStatus.EXPIRED
    assert db.scalars(select(Connection)).all() == []


def test_приёмник_сказал_что_код_протух(
    db, settings, сейф, человек, подставной_приёмник
):
    accept_warning(db, человек)
    request_code(db, подставной_приёмник, settings, сейф, человек)
    подставной_приёмник.код_протух = True

    assert poll_link(db, подставной_приёмник, settings, сейф, человек) is LinkStatus.EXPIRED


def test_после_просрочки_можно_начать_заново(
    db, settings, сейф, человек, подставной_приёмник
):
    accept_warning(db, человек)
    связь = request_code(db, подставной_приёмник, settings, сейф, человек)
    связь.code_expires_at = datetime.now(UTC) - timedelta(seconds=1)
    db.flush()
    poll_link(db, подставной_приёмник, settings, сейф, человек)

    # Предупреждение показывается заново — и только после него новый код.
    accept_warning(db, человек)
    новая = request_code(db, подставной_приёмник, settings, сейф, человек)

    assert новая.status is LinkStatus.AWAITING
    assert подставной_приёмник.выдано_кодов == 2


# --- 4.9 уборка просроченных ---


def test_просроченные_незавершённые_подключения_убираются(
    db, settings, сейф, человек, подставной_приёмник
):
    accept_warning(db, человек)
    связь = request_code(db, подставной_приёмник, settings, сейф, человек)
    связь.code_expires_at = datetime.now(UTC) - timedelta(seconds=1)
    db.flush()

    assert forget_expired_links(db) == 1
    assert db.scalars(select(TargetLink)).all() == []


# --- 4.3 четыре обязательных пункта предупреждения ---


def test_предупреждение_состоит_из_четырёх_пунктов():
    assert len(ПРЕДУПРЕЖДЕНИЕ) == 4

    весь_текст = " ".join(f"{з} {т}" for з, т in ПРЕДУПРЕЖДЕНИЕ).lower()

    assert "яндекс.музыка" in весь_текст          # чужое имя на экране
    assert "платеж" in весь_текст                  # права на платежи
    assert "лайки" in весь_текст                   # что используем на самом деле
    assert "id.yandex.ru" in весь_текст            # как отозвать
