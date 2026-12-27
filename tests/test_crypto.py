"""Группа 2: шифрование доступа и защита от утечки в вывод.

Задача 2.1 — зашифрованное расшифровывается обратно, без ключа не читается.
Задача 2.3 — намеренная ошибка с доступом в контексте не выводит его в журнал.

Обязательства из docs/adr/0002-yandex-music-access.md, поэтому покрыты
обязательно, а не по желанию.
"""

from __future__ import annotations

import json
import logging

import pytest

from spotify_yandex.crypto import (
    MASK,
    BadEncryptionKey,
    CannotDecrypt,
    Secret,
    SecretBox,
    generate_key,
)

ДОСТУП = "y0_AgAAAAB-очень-секретный-токен-1234567890"


def test_зашифрованное_расшифровывается_обратно(full_env):
    сейф = SecretBox(full_env["ENCRYPTION_KEY"])

    хранимое = сейф.encrypt(Secret(ДОСТУП))

    assert ДОСТУП not in хранимое
    assert сейф.decrypt(хранимое).reveal() == ДОСТУП


def test_другим_ключом_не_читается(full_env):
    хранимое = SecretBox(full_env["ENCRYPTION_KEY"]).encrypt(Secret(ДОСТУП))

    чужой = SecretBox(generate_key())

    with pytest.raises(CannotDecrypt):
        чужой.decrypt(хранимое)


def test_негодный_ключ_отвергается():
    with pytest.raises(BadEncryptionKey):
        SecretBox("не-ключ")


def test_секрет_не_печатается_ни_одним_способом():
    секрет = Secret(ДОСТУП)

    assert ДОСТУП not in repr(секрет)
    assert ДОСТУП not in str(секрет)
    assert ДОСТУП not in f"{секрет}"
    assert ДОСТУП not in "{}".format(секрет)
    assert ДОСТУП not in f"{секрет!r}"
    assert ДОСТУП not in f"{секрет!s}"
    assert ДОСТУП not in str([секрет])
    assert ДОСТУП not in str({"доступ": секрет})
    assert MASK in str(секрет)

    # Добраться до значения можно только явно.
    assert секрет.reveal() == ДОСТУП


def test_ошибка_с_доступом_в_контексте_не_выводит_его_в_журнал(caplog):
    секрет = Secret(ДОСТУП)

    with caplog.at_level(logging.ERROR):
        try:
            raise RuntimeError(f"приёмник ответил отказом, доступ {секрет}")
        except RuntimeError:
            logging.getLogger("spotify_yandex").exception(
                "обращение к приёмнику не удалось: доступ=%s, контекст=%r",
                секрет,
                {"доступ": секрет},
            )

    записано = caplog.text
    assert ДОСТУП not in записано
    assert MASK in записано


def test_секрет_не_утекает_через_сериализацию():
    секрет = Secret(ДОСТУП)

    # json не умеет сериализовать Secret — и это правильное поведение:
    # доступ не должен случайно оказаться в ответе или в записи журнала.
    with pytest.raises(TypeError):
        json.dumps({"доступ": секрет})
