"""До настройки Spotify сервер показывает только состояние развёртывания."""
import os

from fastapi import FastAPI
from fastapi.responses import HTMLResponse

from spotify_yandex.app import create_app

if os.getenv("SPOTIFY_CLIENT_ID"):
    app = create_app()
else:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @app.get("/", response_class=HTMLResponse)
    def setup():
        return """<!doctype html><html lang="ru"><meta charset="utf-8">
        <meta name="viewport" content="width=device-width, initial-scale=1">
        <title>Перенос лайков</title><main style="max-width:38rem;margin:10% auto;padding:1rem;font:18px system-ui">
        <h1>Spotify → Яндекс Музыка</h1><p>Настраиваем вход через Spotify. Перенос лайков пока недоступен.</p></main></html>"""
