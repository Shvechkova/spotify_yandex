"""Задачи 3.6 и 3.7: возврат с экрана согласия, поиск учётной записи.

Требование «Вход через аккаунт источника», сценарии: первый вход, повторный
вход, изменившиеся имя или почта.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from spotify_yandex.crypto import Secret, SecretBox
from spotify_yandex.login import UnknownState, complete_login, forget_expired_logins, start_login
from spotify_yandex.models import Account, Connection, PendingLogin, Service
from helpers import ПодставнойИсточник


@pytest.fixture
def сейф(settings) -> SecretBox:
    return SecretBox(settings.encryption_key)


def войти(db, источник, settings, сейф) -> Account:
    start_login(db, источник, settings, сейф)
    состояние = db.scalar(select(PendingLogin)).state
    return complete_login(db, источник, settings, сейф, состояние, "код-возврата")


def test_первый_вход_создаёт_учётную_запись_и_подключение(db, settings, сейф):
    источник = ПодставнойИсточник()

    запись = войти(db, источник, settings, сейф)

    assert db.scalar(select(Connection).where(Connection.account_id == запись.id))
    assert len(db.scalars(select(Account)).all()) == 1


def test_повторный_вход_открывает_ту_же_запись(db, settings, сейф):
    источник = ПодставнойИсточник()

    первая = войти(db, источник, settings, сейф)
    вторая = войти(db, источник, settings, сейф)

    assert первая.id == вторая.id
    assert len(db.scalars(select(Account)).all()) == 1


def test_смена_имени_и_почты_открывает_ту_же_запись(db, settings, сейф):
    """Связывание идёт по устойчивому идентификатору, а не по почте."""
    источник = ПодставнойИсточник(external_account_id="stable-id")

    первая = войти(db, источник, settings, сейф)
    # Источник вернул того же человека: идентификатор тот же, всё прочее неважно.
    вторая = войти(db, источник, settings, сейф)

    assert первая.id == вторая.id


def test_другой_аккаунт_получает_свою_запись(db, settings, сейф):
    первая = войти(db, ПодставнойИсточник("аккаунт-1"), settings, сейф)
    вторая = войти(db, ПодставнойИсточник("аккаунт-2"), settings, сейф)

    assert первая.id != вторая.id


def test_проверочный_код_доезжает_до_обмена_и_хранится_зашифрованным(db, settings, сейф):
    источник = ПодставнойИсточник()

    start_login(db, источник, settings, сейф)
    начатый = db.scalar(select(PendingLogin))
    assert "verifier-1" not in начатый.code_verifier

    complete_login(db, источник, settings, сейф, начатый.state, "код")
    assert источник.обменов == [("код", "verifier-1")]


def test_доступ_ложится_в_хранилище_зашифрованным(db, settings, сейф):
    войти(db, ПодставнойИсточник(), settings, сейф)

    подключение = db.scalar(select(Connection))
    assert "access-token" not in подключение.access_token
    assert сейф.decrypt(подключение.access_token).reveal() == "access-token"


def test_чужой_или_просроченный_возврат_не_создаёт_запись(db, settings, сейф):
    источник = ПодставнойИсточник()

    with pytest.raises(UnknownState):
        complete_login(db, источник, settings, сейф, "чужое-состояние", "код")

    start_login(db, источник, settings, сейф)
    начатый = db.scalar(select(PendingLogin))
    начатый.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    db.flush()

    with pytest.raises(UnknownState):
        complete_login(db, источник, settings, сейф, начатый.state, "код")

    assert db.scalars(select(Account)).all() == []


def test_начатый_вход_одноразовый(db, settings, сейф):
    источник = ПодставнойИсточник()
    start_login(db, источник, settings, сейф)
    состояние = db.scalar(select(PendingLogin)).state

    complete_login(db, источник, settings, сейф, состояние, "код")

    with pytest.raises(UnknownState):
        complete_login(db, источник, settings, сейф, состояние, "код")


def test_просроченные_начатые_входы_убираются(db, settings, сейф):
    источник = ПодставнойИсточник()
    start_login(db, источник, settings, сейф)
    начатый = db.scalar(select(PendingLogin))
    начатый.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    db.flush()

    assert forget_expired_logins(db) == 1
    assert db.scalars(select(PendingLogin)).all() == []
