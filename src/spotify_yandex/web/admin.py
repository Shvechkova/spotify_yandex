"""Страница доступов для администратора площадки."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from spotify_yandex.admin import is_admin, list_accounts
from spotify_yandex.config import Settings
from spotify_yandex.deps import get_db, get_settings, get_templates, require_account
from spotify_yandex.models import Account

router = APIRouter(prefix="/admin")


def require_admin(
    account: Account = Depends(require_account),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Account:
    """Страница только для того, кто развернул сервис."""
    if not is_admin(db, account, settings):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
    return account


@router.get("/accesses", response_class=HTMLResponse)
def accesses(
    request: Request,
    account: Account = Depends(require_admin),
    db: Session = Depends(get_db),
    templates: Jinja2Templates = Depends(get_templates),
) -> HTMLResponse:
    return templates.TemplateResponse(
        request, "admin_accesses.html", {"строки": list_accounts(db)}
    )
