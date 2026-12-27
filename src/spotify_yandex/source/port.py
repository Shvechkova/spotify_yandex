"""Интерфейс источника.

Движок не знает, откуда пришли элементы: Spotify — один из источников,
а не основание системы (docs/adr/0004-library-source-as-seam.md). Здесь
описан контракт, который реализуют настоящий адаптер и подставной в тестах.

В этом изменении от источника нужно только подключение: получить доступ,
понять, чей он, обновить его. Чтение библиотеки придёт отдельно.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from spotify_yandex.credentials import AppCredentials
from spotify_yandex.crypto import Secret


@dataclass(frozen=True)
class AuthorizationRequest:
    """Куда отправить человека и что запомнить до его возвращения."""

    url: str
    state: str
    """Сверяется при возврате: защищает от чужого перехода на наш адрес."""

    code_verifier: Secret
    """Проверочный код. Хранится у нас до возврата, наружу не уходит."""


@dataclass(frozen=True)
class GrantedAccess:
    """То, что сторона выдала после согласия человека."""

    external_account_id: str
    """Устойчивый идентификатор аккаунта. Не почта: она меняется."""

    access_token: Secret
    refresh_token: Secret | None
    expires_at: datetime | None
    library_read: bool = False
    display_name: str | None = None


class AccessDenied(Exception):
    """Человек отказал на экране согласия."""


class AccountRestricted(AccessDenied):
    """Сервис запретил приложению доступ к профилю."""


class AccessExpired(Exception):
    """Доступ больше не действует: истёк или отозван."""


class SourceUnavailable(Exception):
    """Источник не ответил или ответил непонятным."""


class Source(Protocol):
    """Контракт стороны, из которой читается библиотека."""

    def build_authorization(
        self, credentials: AppCredentials, redirect_uri: str, *, library: bool = False
    ) -> AuthorizationRequest:
        """Собрать переход на экран согласия."""
        ...

    def exchange(
        self,
        credentials: AppCredentials,
        redirect_uri: str,
        code: str,
        code_verifier: Secret,
    ) -> GrantedAccess:
        """Обменять возврат с экрана согласия на доступ."""
        ...

    def refresh(self, credentials: AppCredentials, refresh_token: Secret) -> GrantedAccess:
        """Обновить истекающий доступ."""
        ...
