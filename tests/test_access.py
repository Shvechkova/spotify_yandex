"""Задачи 3.10 и 3.11: дата последнего использования и истёкший доступ.

Сценарий спеки «Доступ к источнику истёк»: источник показывается требующим
повторного входа, и человеку объясняется, что это нормальный срок жизни
доступа, а не поломка.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from helpers import ПодставнойИсточник
from spotify_yandex.access import (
    ОБЪЯСНЕНИЯ,
    AccessUnusable,
    ConnectionState,
    connection_state,
    ensure_source_access,
    mark_used,
)
from spotify_yandex.crypto import SecretBox
from spotify_yandex.login import complete_login, start_login
from spotify_yandex.models import Connection, PendingLogin
from spotify_yandex.source.port import AccessExpired


@pytest.fixture
def сейф(settings) -> SecretBox:
    return SecretBox(settings.encryption_key)


@pytest.fixture
def подключение(db, settings, сейф) -> Connection:
    источник = ПодставнойИсточник()
    start_login(db, источник, settings, сейф)
    состояние = db.scalar(select(PendingLogin)).state
    complete_login(db, источник, settings, сейф, состояние, "код")
    return db.scalar(select(Connection))


# --- 3.10 дата последнего успешного использования ---


def test_успешное_обращение_двигает_дату(db, settings, сейф, подключение):
    assert подключение.last_used_at is None

    ensure_source_access(db, ПодставнойИсточник(), settings, сейф, подключение)

    assert подключение.last_used_at is not None


def test_неуспешное_обращение_дату_не_двигает(db, settings, сейф, подключение):
    mark_used(db, подключение)
    было = подключение.last_used_at

    подключение.expires_at = datetime.now(UTC) - timedelta(days=1)
    db.flush()

    class ИсточникОтказывает(ПодставнойИсточник):
        def refresh(self, credentials, refresh_token):
            raise AccessExpired("средство обновления больше не годится")

    with pytest.raises(AccessUnusable):
        ensure_source_access(db, ИсточникОтказывает(), settings, сейф, подключение)

    assert подключение.last_used_at == было


def test_истекающий_доступ_обновляется_и_отмечается(db, settings, сейф, подключение):
    подключение.expires_at = datetime.now(UTC) + timedelta(minutes=1)
    подключение.last_used_at = None
    db.flush()

    доступ = ensure_source_access(db, ПодставнойИсточник(), settings, сейф, подключение)

    assert доступ.reveal() == "access-token"
    assert подключение.last_used_at is not None
    assert подключение.expires_at > datetime.now(UTC) + timedelta(days=1)


# --- 3.11 истёкший доступ ---


def test_истёкший_доступ_показывает_требование_подключиться_заново(подключение):
    подключение.expires_at = datetime.now(UTC) - timedelta(seconds=1)

    assert connection_state(подключение) is ConnectionState.NEEDS_RECONNECT


def test_действующий_доступ_показан_подключённым(подключение):
    assert connection_state(подключение) is ConnectionState.CONNECTED


def test_отсутствие_подключения_отличается_от_истёкшего():
    assert connection_state(None) is ConnectionState.NOT_CONNECTED


def test_объяснение_говорит_о_сроке_а_не_о_поломке():
    текст = ОБЪЯСНЕНИЯ[ConnectionState.NEEDS_RECONNECT].lower()

    assert "ошибк" not in текст
    assert "сбой" not in текст
    assert "не удалось" not in текст
    assert "срок" in текст


def test_невозможность_обновить_переводит_в_требование_подключиться_заново(
    db, settings, сейф, подключение
):
    подключение.expires_at = datetime.now(UTC) - timedelta(days=1)
    подключение.refresh_token = None
    db.flush()

    with pytest.raises(AccessUnusable):
        ensure_source_access(db, ПодставнойИсточник(), settings, сейф, подключение)

    assert connection_state(подключение) is ConnectionState.NEEDS_RECONNECT
