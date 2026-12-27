"""Локальный запуск веб-приложения и обработчика очереди на одном компьютере."""
import os
import re
import secrets
import subprocess
import sys
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from alembic import command
from alembic.config import Config
from dotenv import dotenv_values, load_dotenv, set_key
from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from spotify_yandex.app import create_app
from spotify_yandex.crypto import generate_key

ROOT = Path(__file__).resolve().parents[1]
ENV = ROOT / ".env"
PORT = 8765
ORIGIN = f"http://127.0.0.1:{PORT}"
CALLBACK = ORIGIN + "/login/callback"


def configure():
    if not ENV.exists():
        values = dotenv_values(ROOT / ".env.example")
        values.update(ENCRYPTION_KEY=generate_key(), SESSION_SECRET=secrets.token_urlsafe(48),
                      SPOTIFY_REDIRECT_URI=CALLBACK)
        with ENV.open("x", encoding="utf-8") as file:
            for name, value in values.items():
                file.write(f"{name}={value or ''}\n")
    load_dotenv(ENV, override=True)
    if not all(os.environ.get(key) for key in ("YANDEX_CLIENT_ID", "YANDEX_CLIENT_SECRET")):
        raise SystemExit("Заполните YANDEX_CLIENT_ID и YANDEX_CLIENT_SECRET в .env, затем повторите запуск. См. docs/setup.md")
    if os.environ.get("DATABASE_URL") != dotenv_values(ROOT / ".env.example")["DATABASE_URL"]:
        raise SystemExit("Для внешней базы используйте ручной запуск из docs/setup.md.")
    if os.environ.get("SPOTIFY_REDIRECT_URI") != CALLBACK:
        raise SystemExit(f"Для локального запуска задайте SPOTIFY_REDIRECT_URI={CALLBACK} в .env")
    subprocess.run(["docker", "compose", "up", "-d", "--wait", "db"], check=True)
    command.upgrade(Config("alembic.ini"), "head")


def local_app():
    token = secrets.token_urlsafe(32)
    worker = None

    def activate():
        nonlocal worker
        service = create_app()
        worker = subprocess.Popen([sys.executable, "-m", "spotify_yandex.worker"])
        app.mount("/", service)

    @asynccontextmanager
    async def lifespan(app):
        if os.environ.get("SPOTIFY_CLIENT_ID"):
            activate()
        try:
            yield
        finally:
            if worker and worker.poll() is None:
                worker.terminate()
                worker.wait()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1"])

    @app.middleware("http")
    async def setup(request: Request, call_next):
        if worker is None and request.url.path != "/local-setup":
            return RedirectResponse("/local-setup", 303)
        return await call_next(request)

    @app.get("/local-setup")
    async def form():
        if worker is not None:
            return RedirectResponse("/", 303)
        return HTMLResponse(f"""<!doctype html><html lang="ru"><meta charset="utf-8">
        <meta name="viewport" content="width=device-width, initial-scale=1">
        <title>Подключение Spotify</title>
        <style>body{{max-width:620px;margin:6% auto;padding:20px;font:17px/1.6 system-ui}}
        code{{display:block;overflow-wrap:anywhere;background:#eee;padding:10px}}
        input,button{{font:inherit;padding:10px;display:block;margin:10px 0;width:100%;box-sizing:border-box}}
        button{{background:#43dc84;border:none;border-radius:8px;cursor:pointer}}</style>
        <h1>Подключение Spotify</h1>
        <p>Откройте <a href="https://developer.spotify.com/dashboard" target="_blank" rel="noopener">Spotify Dashboard</a>.
        Создайте приложение для Web API или откройте настройки существующего.</p>
        <p>В Redirect URIs добавьте и сохраните адрес</p><code>{CALLBACK}</code>
        <p>Скопируйте Client ID. Client Secret и пароль здесь не нужны.</p>
        <form method="post"><input type="hidden" name="token_value" value="{token}">
        <label>Client ID<input name="client_id" required pattern="[a-zA-Z0-9]{{32}}" autocomplete="off"></label>
        <button>Сохранить на этом компьютере и продолжить</button></form></html>""",
        headers={"Cache-Control":"no-store", "X-Frame-Options":"DENY"})

    @app.post("/local-setup")
    async def save(request: Request, client_id: str = Form(), token_value: str = Form()):
        if worker is not None or request.headers.get("origin") != ORIGIN or token_value != token:
            raise HTTPException(403)
        if not re.fullmatch("[a-zA-Z0-9]{32}", client_id):
            raise HTTPException(422)
        set_key(str(ENV), "SPOTIFY_CLIENT_ID", client_id, quote_mode="never")
        os.environ["SPOTIFY_CLIENT_ID"] = client_id
        activate()
        return RedirectResponse("/", 303)

    return app


if __name__ == "__main__":
    os.chdir(ROOT)
    configure()
    uvicorn.run(local_app(), host="127.0.0.1", port=PORT)
