"""Помощники для тестов: подготовка базы и запуск миграций.

Импортируется как `helpers`, БЕЗ префикса `tests.`: библиотека `yandex-music`
ставит в site-packages собственный пакет верхнего уровня `tests`, который
перекрывает наш. Пакетом наш каталог тестов делать нельзя по той же причине.
"""

from __future__ import annotations

import os
from pathlib import Path

from alembic.config import Config
from sqlalchemy import create_engine, text

ROOT = Path(__file__).resolve().parents[1]

MAINTENANCE_URL = "postgresql+psycopg://sy:sy@localhost:55432/sy"
TEST_DATABASE = "sy_test"
TEST_URL = f"postgresql+psycopg://sy:sy@localhost:55432/{TEST_DATABASE}"


def alembic_config(url: str) -> Config:
    """Конфигурация Alembic, направленная на указанную базу."""
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "migrations"))
    # env.py читает адрес из окружения — единственного источника правды.
    os.environ["DATABASE_URL"] = url
    return config


def recreate_database(name: str) -> None:
    """Снести и создать заново базу с указанным именем."""
    engine = create_engine(MAINTENANCE_URL, isolation_level="AUTOCOMMIT", future=True)
    try:
        with engine.connect() as connection:
            connection.execute(
                text(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    "WHERE datname = :name AND pid <> pg_backend_pid()"
                ),
                {"name": name},
            )
            connection.execute(text(f'DROP DATABASE IF EXISTS "{name}"'))
            connection.execute(text(f'CREATE DATABASE "{name}"'))
    finally:
        engine.dispose()


def current_revision(url: str) -> str | None:
    """Ревизия, на которой стоит база. None — миграции не применялись."""
    engine = create_engine(url, future=True)
    try:
        with engine.connect() as connection:
            если_есть = connection.execute(
                text("SELECT to_regclass('public.alembic_version')")
            ).scalar()
            if если_есть is None:
                return None
            return connection.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar()
    finally:
        engine.dispose()


class ПодставнойИсточник:
    """Источник, который ничего не знает о сети.

    Реализует контракт spotify_yandex.source.port.Source.
    """

    def __init__(self, external_account_id: str = "spotify-user-1") -> None:
        from datetime import UTC, datetime, timedelta

        from spotify_yandex.crypto import Secret
        from spotify_yandex.source.port import AuthorizationRequest, GrantedAccess

        self._Secret = Secret
        self._AuthorizationRequest = AuthorizationRequest
        self._GrantedAccess = GrantedAccess
        self._now = lambda: datetime.now(UTC) + timedelta(days=180)

        self.external_account_id = external_account_id
        self.переходов = 0
        self.обменов: list[tuple[str, str]] = []
        self.отказать = False

    def build_authorization(self, credentials, redirect_uri):
        self.переходов += 1
        return self._AuthorizationRequest(
            url=f"https://accounts.example/authorize?n={self.переходов}",
            state=f"state-{self.переходов}",
            code_verifier=self._Secret(f"verifier-{self.переходов}"),
        )

    def exchange(self, credentials, redirect_uri, code, code_verifier):
        if self.отказать:
            from spotify_yandex.source.port import AccessDenied

            raise AccessDenied("источник не пустил")
        self.обменов.append((code, code_verifier.reveal()))
        return self._GrantedAccess(
            external_account_id=self.external_account_id,
            access_token=self._Secret("access-token"),
            refresh_token=self._Secret("refresh-token"),
            expires_at=self._now(),
        )

    def refresh(self, credentials, refresh_token):
        return self.exchange(credentials, "", "", self._Secret("verifier"))


class ПодставнойПриёмник:
    """Приёмник, который ничего не знает о сети.

    Реализует контракт spotify_yandex.target.port.Target.
    """

    def __init__(self, expires_in: int = 300) -> None:
        from datetime import UTC, datetime, timedelta

        from spotify_yandex.crypto import Secret
        from spotify_yandex.target.port import DeviceCode, TargetAccess

        self._Secret = Secret
        self._DeviceCode = DeviceCode
        self._TargetAccess = TargetAccess
        self._when = lambda: datetime.now(UTC) + timedelta(days=30)

        self.expires_in = expires_in
        self.выдано_кодов = 0
        self.опросов = 0
        self.подтвердить_после = 1
        """Сколько опросов подождать, прежде чем отдать доступ."""
        self.код_протух = False

    def request_device_code(self, credentials):
        self.выдано_кодов += 1
        return self._DeviceCode(
            device_code=self._Secret(f"device-code-{self.выдано_кодов}"),
            user_code="whdhyzpt",
            verification_url="https://ya.ru/device",
            expires_in=self.expires_in,
            interval=1,
        )

    def poll(self, credentials, device_code):
        self.опросов += 1
        if self.код_протух:
            from spotify_yandex.target.port import CodeExpired

            raise CodeExpired("срок действия кода истёк")
        if self.опросов < self.подтвердить_после:
            return None
        return self._TargetAccess(
            access_token=self._Secret("yandex-access-token"),
            refresh_token=self._Secret("yandex-refresh-token"),
            expires_at=self._when(),
        )
