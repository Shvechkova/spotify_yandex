"""Задача 1.4: отсутствие обязательной настройки даёт понятную ошибку с её именем."""

from __future__ import annotations

import pytest

from spotify_yandex.config import MissingSetting, load_settings

REQUIRED_NAMES = [
    "DATABASE_URL",
    "ENCRYPTION_KEY",
    "SESSION_SECRET",
    "SPOTIFY_CLIENT_ID",
    "SPOTIFY_REDIRECT_URI",
    "YANDEX_CLIENT_ID",
    "YANDEX_CLIENT_SECRET",
]


@pytest.mark.parametrize("missing", REQUIRED_NAMES)
def test_отсутствие_обязательной_настройки_называет_её_имя(full_env, missing):
    del full_env[missing]

    with pytest.raises(MissingSetting) as поймано:
        load_settings(full_env)

    assert поймано.value.name == missing
    assert missing in str(поймано.value)


@pytest.mark.parametrize("missing", REQUIRED_NAMES)
def test_пустая_настройка_считается_отсутствующей(full_env, missing):
    full_env[missing] = "   "

    with pytest.raises(MissingSetting) as поймано:
        load_settings(full_env)

    assert поймано.value.name == missing


def test_полный_набор_читается(full_env):
    settings = load_settings(full_env)

    assert settings.database_url == full_env["DATABASE_URL"]
    assert settings.yandex_client_id == full_env["YANDEX_CLIENT_ID"]


def test_администратор_необязателен(full_env):
    assert load_settings(full_env).admin_account_id is None

    full_env["ADMIN_ACCOUNT_ID"] = "spotify:account:1"
    assert load_settings(full_env).admin_account_id == "spotify:account:1"
