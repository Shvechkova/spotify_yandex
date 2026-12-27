"""Зависимости обработчиков.

Собраны в одном месте, чтобы тесты подменяли источник и приёмник, не трогая
маршруты.
"""

from __future__ import annotations

from collections.abc import Iterator

from fastapi import Depends, Request
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from spotify_yandex.config import Settings
from spotify_yandex.crypto import SecretBox
from spotify_yandex.models import Account, FileLibrary, Service
from spotify_yandex.source.port import Source
from spotify_yandex.target.port import Target

SESSION_KEY = "account_id"


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_secret_box(request: Request) -> SecretBox:
    return request.app.state.secret_box


def get_templates(request: Request) -> Jinja2Templates:
    return request.app.state.templates


def get_source(request: Request) -> Source:
    return request.app.state.source


def get_db(request: Request) -> Iterator[Session]:
    """Сессия хранилища на один запрос. Фиксируется, если обработчик не упал."""
    session: Session = request.app.state.session_factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def current_account(
    request: Request, db: Session = Depends(get_db)
) -> Account | None:
    """Кто сейчас вошёл. None — никто."""
    сохранённое = request.session.get(SESSION_KEY)
    if not сохранённое:
        return None
    account = db.get(Account, сохранённое)
    if account:
        sides = {c.service: c for c in account.connections}
        source = sides.get(Service.SOURCE)
        target = sides.get(Service.TARGET)
        imported = not source and db.get(FileLibrary, account.id) is not None
        admin_id = request.app.state.settings.admin_account_id
        request.state.viewer = {
            "admin": bool(source and admin_id and source.external_account_id == admin_id),
            "file": imported,
            "spotify": (source.display_name or source.external_account_id) if source else None,
            "yandex": target.display_name if target else None,
            "linked": bool((source or imported) and target),
        }
    return account


def require_account(account: Account | None = Depends(current_account)) -> Account:
    """Страница только для вошедших."""
    if account is None:
        from fastapi import HTTPException, status

        raise HTTPException(
            status_code=status.HTTP_303_SEE_OTHER,
            detail="нужно войти",
            headers={"Location": "/"},
        )
    return account


def get_target(request: Request) -> Target:
    return request.app.state.target
