"""Адаптер приёмника поверх библиотеки `yandex-music`.

Тонкий слой поверх чужой библиотеки, которая обёртывает недокументированный
API: когда он изменится, чинить надо будет здесь, в одном месте
(docs/adr/0004-library-source-as-seam.md).

Удостоверение приложения передаётся ЯВНО. У библиотеки есть умолчание —
захардкоженный идентификатор официального клиента Яндекс.Музыки, — и если
положиться на него, самое спорное решение проекта окажется спрятанным
в чужом коде. См. docs/adr/0002-yandex-music-access.md.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from spotify_yandex.credentials import TargetCredentials
from spotify_yandex.crypto import Secret
from spotify_yandex.target.port import (
    CodeExpired,
    DeviceCode,
    TargetAccess,
    TargetUnavailable,
)

DEVICE_NAME = "spotify_yandex"
"""Под каким именем подключение будет видно человеку в списке устройств."""


class YandexTarget:
    """Подключение к Яндекс.Музыке по коду устройства."""

    def __init__(self, client_factory=None) -> None:
        # Клиент библиотеки создаётся лениво: импорт тяжёлый, а в тестах
        # адаптер подменяется целиком.
        self._client_factory = client_factory or self._default_client_factory

    @staticmethod
    def _default_client_factory():
        from yandex_music import Client

        return Client()

    def request_device_code(self, credentials: TargetCredentials) -> DeviceCode:
        client = self._client_factory()
        try:
            код = client.request_device_code(
                device_name=DEVICE_NAME,
                client_id=credentials.client_id,
            )
        except Exception as ошибка:  # библиотека поднимает своё дерево исключений
            raise TargetUnavailable("приёмник не выдал код устройства") from ошибка

        return DeviceCode(
            device_code=Secret(код.device_code),
            user_code=код.user_code,
            verification_url=код.verification_url,
            expires_in=int(код.expires_in),
            interval=int(код.interval),
        )

    def poll(
        self, credentials: TargetCredentials, device_code: Secret
    ) -> TargetAccess | None:
        client = self._client_factory()
        try:
            токен = client.poll_device_token(
                device_code.reveal(),
                credentials.client_id,
                credentials.client_secret.reveal(),
            )
        except Exception as ошибка:
            # Библиотека не различает «ещё ждём» и «код протух» типом,
            # поэтому смотрим на текст. Это цена недокументированного API.
            if "expired" in str(ошибка).lower():
                raise CodeExpired("срок действия кода истёк") from ошибка
            raise TargetUnavailable("приёмник не ответил на опрос") from ошибка

        if токен is None:
            return None

        живёт = getattr(токен, "expires_in", None)
        return TargetAccess(
            access_token=Secret(токен.access_token),
            refresh_token=(
                Secret(токен.refresh_token) if getattr(токен, "refresh_token", None) else None
            ),
            expires_at=(
                datetime.now(UTC) + timedelta(seconds=int(живёт)) if живёт else None
            ),
        )
