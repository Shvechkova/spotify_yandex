"""Интерфейс приёмника.

Приёмник, в отличие от источника, взаимозаменяемым не делается: Яндекс.Музыка
зашита в продукт по смыслу (docs/adr/0004-library-source-as-seam.md). Контракт
здесь нужен не ради замены стороны, а ради тестов: он позволяет прогнать
подключение целиком без живого аккаунта.

В этом изменении от приёмника нужно только подключение по коду устройства.
Поиск в каталоге и запись придут отдельно.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from spotify_yandex.credentials import TargetCredentials
from spotify_yandex.crypto import Secret


@dataclass(frozen=True)
class DeviceCode:
    """Выданный код устройства: что показать человеку и чем потом спрашивать."""

    device_code: Secret
    """Чем мы опрашиваем приёмник. Человеку не показывается."""

    user_code: str
    """Короткий код, который человек вводит на странице приёмника."""

    verification_url: str
    expires_in: int
    """Сколько секунд код действует."""

    interval: int
    """Как часто приёмник разрешает спрашивать."""


@dataclass(frozen=True)
class TargetAccess:
    """Доступ, выданный приёмником после подтверждения человеком."""

    access_token: Secret
    refresh_token: Secret | None
    expires_at: datetime | None


class ScopeMismatch(Exception):
    """Яндекс не подтвердил точный набор музыкальных прав."""


class CodeExpired(Exception):
    """Срок действия кода истёк, подтверждения не дождались."""


class TargetUnavailable(Exception):
    """Приёмник не ответил или ответил непонятным."""


class Target(Protocol):
    """Контракт стороны, в которую переносится библиотека."""

    def request_device_code(self, credentials: TargetCredentials) -> DeviceCode:
        """Запросить код устройства."""
        ...

    def poll(
        self, credentials: TargetCredentials, device_code: Secret
    ) -> TargetAccess | None:
        """Спросить, подтвердил ли человек.

        Returns:
            Доступ, если подтвердил. None — ещё нет, спрашиваем дальше.

        Raises:
            CodeExpired: срок кода истёк.
        """
        ...
