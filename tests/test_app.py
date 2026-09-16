"""Задача 1.5: приложение поднимается и отвечает на корневой адрес.

Задача 2.2 / требование «Доступ хранится зашифрованным и не попадает
в наблюдаемые данные»: без ключа шифрования запуск прерывается.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from spotify_yandex.app import create_app
from spotify_yandex.config import MissingSetting, load_settings


def test_корневой_адрес_отвечает_страницей(full_env):
    app = create_app(load_settings(full_env))

    with TestClient(app) as client:
        ответ = client.get("/")

    assert ответ.status_code == 200
    assert ответ.headers["content-type"].startswith("text/html")
    assert "Яндекс.Музыку" in ответ.text


def test_без_ключа_шифрования_приложение_не_собирается(full_env, monkeypatch):
    for имя, значение in full_env.items():
        monkeypatch.setenv(имя, значение)
    monkeypatch.delenv("ENCRYPTION_KEY", raising=False)

    with pytest.raises(MissingSetting) as поймано:
        create_app()

    assert поймано.value.name == "ENCRYPTION_KEY"
