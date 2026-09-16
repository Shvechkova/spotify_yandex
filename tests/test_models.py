"""Группа 3, задачи 3.1–3.3: учётная запись, подключение, удостоверение приложения."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy.exc import IntegrityError

from spotify_yandex.credentials import source_credentials
from spotify_yandex.models import Account, Connection, Service

ROOT = Path(__file__).resolve().parents[1]


def сделать_подключение(**поля) -> Connection:
    по_умолчанию = dict(
        service=Service.SOURCE,
        external_account_id="spotify-user-1",
        access_token="зашифровано",
    )
    return Connection(**{**по_умолчанию, **поля})


# --- 3.1 учётная запись как самостоятельная сущность ---


def test_учётная_запись_существует_без_единого_подключения(db):
    запись = Account()
    db.add(запись)
    db.flush()

    assert запись.id is not None
    assert запись.connections == []


# --- 3.2 подключение ---


def test_подключение_создаётся_читается_и_связывается(db):
    запись = Account()
    выдан = datetime.now(UTC)
    подключение = сделать_подключение(
        account=запись,
        granted_at=выдан,
        expires_at=выдан + timedelta(days=180),
        last_used_at=None,
    )
    db.add_all([запись, подключение])
    db.flush()
    db.refresh(запись)

    assert [c.id for c in запись.connections] == [подключение.id]
    assert подключение.account_id == запись.id
    assert подключение.expires_at is not None
    assert подключение.last_used_at is None


def test_одна_учётная_запись_одно_подключение_к_стороне(db):
    запись = Account()
    db.add(запись)
    db.add(сделать_подключение(account=запись, external_account_id="a"))
    db.flush()

    db.add(сделать_подключение(account=запись, external_account_id="b"))
    with pytest.raises(IntegrityError):
        db.flush()


def test_один_внешний_аккаунт_не_у_двух_учётных_записей(db):
    первая, вторая = Account(), Account()
    db.add_all([первая, вторая])
    db.add(сделать_подключение(account=первая, external_account_id="общий"))
    db.flush()

    db.add(сделать_подключение(account=вторая, external_account_id="общий"))
    with pytest.raises(IntegrityError):
        db.flush()


# --- 3.3 удостоверение приложения ---


def test_пустое_удостоверение_означает_общее_приложение(settings):
    удостоверение = source_credentials(None, settings)

    assert удостоверение.client_id == settings.spotify_client_id
    assert удостоверение.is_own is False


def test_непустое_удостоверение_используется_как_есть(settings):
    удостоверение = source_credentials("приложение-человека", settings)

    assert удостоверение.client_id == "приложение-человека"
    assert удостоверение.is_own is True


def test_места_вызова_не_читают_настройку_приложения_напрямую():
    """Дисциплина из design: удостоверение спрашивают у credentials.

    Иначе второй путь входа потребует переписывания, а не заполнения поля.
    """
    разрешено = {"config.py", "credentials.py"}

    нарушители = [
        файл.name
        for файл in (ROOT / "src" / "spotify_yandex").rglob("*.py")
        if файл.name not in разрешено
        and "spotify_client_id" in файл.read_text(encoding="utf-8")
    ]

    assert нарушители == []
