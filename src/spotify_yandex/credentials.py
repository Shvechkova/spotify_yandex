"""Через какое приложение работает подключение.

Единственное место, где решается «своё приложение или общее». Места вызова
обязаны спрашивать здесь и НЕ обращаться к настройкам напрямую: иначе второй
путь входа (изменение add-own-spotify-app) потребует переписывания входа,
а не заполнения одного поля.
"""

from __future__ import annotations

from dataclasses import dataclass

from spotify_yandex.config import Settings
from spotify_yandex.crypto import Secret


@dataclass(frozen=True)
class AppCredentials:
    """Удостоверение приложения, под которым идёт обращение к стороне."""

    client_id: str
    is_own: bool
    """True — приложение принадлежит человеку, False — общее приложение сервиса."""


def source_credentials(stored: str | None, settings: Settings) -> AppCredentials:
    """Удостоверение для подключения к источнику.

    Args:
        stored: значение из подключения. Пусто — общее приложение сервиса.
    """
    if stored:
        return AppCredentials(client_id=stored, is_own=True)
    return AppCredentials(client_id=settings.spotify_client_id, is_own=False)


@dataclass(frozen=True)
class TargetCredentials:
    """Удостоверение приложения, под которым идёт подключение приёмника.

    Это НЕ наше приложение. Официального способа подключить сторонний сервис
    к Яндекс.Музыке не существует, поэтому используется идентификатор
    официального клиента — см. docs/adr/0002-yandex-music-access.md.

    Значение приходит из настроек развёртывания, а не из умолчания библиотеки:
    самое спорное решение проекта должно быть видно тому, кто читает код.
    """

    client_id: str
    client_secret: Secret


def target_credentials(settings: Settings) -> TargetCredentials:
    """Удостоверение для подключения приёмника."""
    return TargetCredentials(
        client_id=settings.yandex_client_id,
        client_secret=Secret(settings.yandex_client_secret),
    )
