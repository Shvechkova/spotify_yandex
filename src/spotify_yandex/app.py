"""Сборка веб-приложения.

Страницы отдаёт сервер: экранов немного, отдельное клиентское приложение
здесь дороже, чем даёт.
"""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware

from spotify_yandex.config import Settings, load_settings
from spotify_yandex.crypto import SecretBox
from spotify_yandex.db import build_engine, build_session_factory
from spotify_yandex.source.spotify import SpotifySource
from spotify_yandex.target.yandex import YandexTarget
from spotify_yandex.web import admin as admin_routes
from spotify_yandex.web import audience, files
from spotify_yandex.web import connections as connection_routes
from spotify_yandex.web import login as login_routes
from spotify_yandex.web import target as target_routes
from spotify_yandex.web import sync as sync_routes

TEMPLATES_DIR = Path(__file__).parent / "templates"


def create_app(settings: Settings | None = None) -> FastAPI:
    """Собрать приложение.

    Настройки читаются из окружения, если не переданы явно. Отсутствие
    обязательной настройки поднимает исключение здесь же — сервис не должен
    стартовать без ключа шифрования.
    """
    settings = settings or load_settings()

    app = FastAPI(title="spotify_yandex", docs_url=None, redoc_url=None)
    app.state.settings = settings
    # Сейф собирается здесь, а не при первом использовании: негодный ключ
    # должен останавливать запуск, а не всплыть посреди подключения.
    app.state.secret_box = SecretBox(settings.encryption_key)
    app.state.templates = Jinja2Templates(directory=str(TEMPLATES_DIR))
    counter = os.getenv("YANDEX_METRIKA_ID", "").strip()
    if counter.isascii() and counter.isdecimal() and len(counter) <= 15 and int(counter):
        app.state.templates.env.globals["metrika_id"] = int(counter)
    app.state.engine = build_engine(settings)
    app.state.session_factory = build_session_factory(app.state.engine)
    app.state.source = SpotifySource()
    app.state.target = YandexTarget()

    app.add_middleware(
        SessionMiddleware,
        secret_key=settings.session_secret,
        session_cookie="sy_session",
        same_site="lax",
        https_only=settings.spotify_redirect_uri.startswith("https://"),
    )

    app.include_router(login_routes.router)
    app.include_router(connection_routes.router)
    app.include_router(target_routes.router)
    app.include_router(sync_routes.router)
    app.include_router(admin_routes.router)
    app.include_router(audience.router)
    app.include_router(files.router)

    return app
