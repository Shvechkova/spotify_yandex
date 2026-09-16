"""Настройки развёртывания.

Читаются из окружения один раз при старте. Обязательные настройки, которых
нет, останавливают запуск с указанием имени — молча работать без ключа
шифрования нельзя (см. docs/adr/0002-yandex-music-access.md).
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Mapping


class MissingSetting(Exception):
    """Обязательная настройка не задана."""

    def __init__(self, name: str, why: str) -> None:
        self.name = name
        super().__init__(f"Не задана обязательная настройка {name}: {why}")


@dataclass(frozen=True)
class Settings:
    """Всё, что сервис берёт из окружения."""

    database_url: str
    """Подключение к хранилищу."""

    encryption_key: str
    """Ключ шифрования сохранённых доступов. Хранится вне базы."""

    session_secret: str
    """Секрет для подписи сессионных кук."""

    spotify_client_id: str
    """Удостоверение общего приложения сервиса у источника."""

    spotify_redirect_uri: str
    """Адрес возврата с экрана согласия источника."""

    yandex_client_id: str
    """Удостоверение приложения, под которым идёт подключение приёмника.

    Передаётся явно, а не берётся из умолчания библиотеки: это самое спорное
    решение проекта, и оно должно быть видно в настройках, а не спрятано
    в чужом коде. См. docs/adr/0002-yandex-music-access.md.
    """

    yandex_client_secret: str
    """Парный секрет того же приложения, нужен для получения токена."""

    admin_account_id: str | None = None
    """Учётная запись администратора площадки. Пусто — администратора нет."""


_REQUIRED: dict[str, str] = {
    "DATABASE_URL": "без хранилища сервис не работает",
    "ENCRYPTION_KEY": "без него сохранённые доступы легли бы в базу открытыми",
    "SESSION_SECRET": "без него нельзя подписать сессию входа",
    "SPOTIFY_CLIENT_ID": "без него не построить запрос к источнику",
    "SPOTIFY_REDIRECT_URI": "источник должен знать, куда возвращать человека",
    "YANDEX_CLIENT_ID": "передаётся явно, умолчание библиотеки не используется",
    "YANDEX_CLIENT_SECRET": "нужен, чтобы забрать токен после подтверждения кода",
}


def load_settings(env: Mapping[str, str] | None = None) -> Settings:
    """Собрать настройки из окружения.

    Raises:
        MissingSetting: если обязательной настройки нет или она пустая.
    """
    source = os.environ if env is None else env

    values: dict[str, str] = {}
    for name, why in _REQUIRED.items():
        raw = (source.get(name) or "").strip()
        if not raw:
            raise MissingSetting(name, why)
        values[name] = raw

    admin = (source.get("ADMIN_ACCOUNT_ID") or "").strip() or None

    return Settings(
        database_url=values["DATABASE_URL"],
        encryption_key=values["ENCRYPTION_KEY"],
        session_secret=values["SESSION_SECRET"],
        spotify_client_id=values["SPOTIFY_CLIENT_ID"],
        spotify_redirect_uri=values["SPOTIFY_REDIRECT_URI"],
        yandex_client_id=values["YANDEX_CLIENT_ID"],
        yandex_client_secret=values["YANDEX_CLIENT_SECRET"],
        admin_account_id=admin,
    )
