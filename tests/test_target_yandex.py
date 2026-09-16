"""Задача 4.1: удостоверение приложения читается из настроек,
умолчание библиотеки не используется.

Это обязательство из docs/adr/0002-yandex-music-access.md: решение ходить
под чужим приложением должно быть видно в настройках, а не спрятано
в умолчании чужой библиотеки.
"""

from __future__ import annotations

import pytest

from spotify_yandex.credentials import target_credentials
from spotify_yandex.crypto import Secret
from spotify_yandex.target.port import CodeExpired, TargetUnavailable
from spotify_yandex.target.yandex import YandexTarget


class ЗаписывающийКлиент:
    """Запоминает, с чем к нему пришли."""

    def __init__(self, токен=None, ошибка: Exception | None = None) -> None:
        self.вызовы: list[tuple[str, dict]] = []
        self._токен = токен
        self._ошибка = ошибка

    def request_device_code(self, **kwargs):
        self.вызовы.append(("request_device_code", kwargs))

        class Код:
            device_code = "device-code-1"
            user_code = "whdhyzpt"
            verification_url = "https://ya.ru/device"
            expires_in = 300
            interval = 5

        return Код()

    def poll_device_token(self, device_code, client_id, client_secret):
        self.вызовы.append(
            (
                "poll_device_token",
                {
                    "device_code": device_code,
                    "client_id": client_id,
                    "client_secret": client_secret,
                },
            )
        )
        if self._ошибка is not None:
            raise self._ошибка
        return self._токен


def test_идентификатор_приложения_берётся_из_настроек(settings):
    клиент = ЗаписывающийКлиент()
    приёмник = YandexTarget(client_factory=lambda: клиент)

    приёмник.request_device_code(target_credentials(settings))

    _, аргументы = клиент.вызовы[0]
    assert аргументы["client_id"] == settings.yandex_client_id


def test_умолчание_библиотеки_не_используется(settings):
    """Захардкоженный в библиотеке идентификатор не должен просачиваться."""
    from yandex_music._client.device_auth import _DEFAULT_CLIENT_ID

    клиент = ЗаписывающийКлиент()
    приёмник = YandexTarget(client_factory=lambda: клиент)

    приёмник.request_device_code(target_credentials(settings))

    _, аргументы = клиент.вызовы[0]
    assert аргументы["client_id"] != _DEFAULT_CLIENT_ID
    assert аргументы["client_id"] == settings.yandex_client_id


def test_секрет_приложения_доезжает_до_опроса_и_не_печатается(settings):
    клиент = ЗаписывающийКлиент(токен=None)
    приёмник = YandexTarget(client_factory=lambda: клиент)

    приёмник.poll(target_credentials(settings), Secret("device-code-1"))

    _, аргументы = клиент.вызовы[0]
    assert аргументы["client_secret"] == settings.yandex_client_secret
    # В самом удостоверении секрет остаётся непечатаемым.
    assert settings.yandex_client_secret not in str(target_credentials(settings))


def test_код_устройства_приводится_к_нашему_виду(settings):
    приёмник = YandexTarget(client_factory=lambda: ЗаписывающийКлиент())

    код = приёмник.request_device_code(target_credentials(settings))

    assert код.user_code == "whdhyzpt"
    assert код.verification_url == "https://ya.ru/device"
    assert код.expires_in == 300
    assert код.device_code.reveal() == "device-code-1"


def test_ожидание_подтверждения_отличается_от_отказа(settings):
    приёмник = YandexTarget(client_factory=lambda: ЗаписывающийКлиент(токен=None))

    assert приёмник.poll(target_credentials(settings), Secret("device-code-1")) is None


def test_истёкший_код_распознаётся(settings):
    клиент = ЗаписывающийКлиент(ошибка=RuntimeError("code has expired"))
    приёмник = YandexTarget(client_factory=lambda: клиент)

    with pytest.raises(CodeExpired):
        приёмник.poll(target_credentials(settings), Secret("device-code-1"))


def test_прочая_беда_не_выдаётся_за_истёкший_код(settings):
    клиент = ЗаписывающийКлиент(ошибка=RuntimeError("connection reset"))
    приёмник = YandexTarget(client_factory=lambda: клиент)

    with pytest.raises(TargetUnavailable):
        приёмник.poll(target_credentials(settings), Secret("device-code-1"))
