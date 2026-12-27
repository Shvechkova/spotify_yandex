"""Страница доступов для администратора площадки."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from spotify_yandex.admin import is_admin, list_accounts
from spotify_yandex.config import Settings
from spotify_yandex.deps import current_account, get_db, get_settings, get_templates
from spotify_yandex.models import Account

router = APIRouter(prefix="/admin")


def require_admin(
    request: Request,
    account: Account | None = Depends(current_account),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Account:
    """Страница только для того, кто развернул сервис."""
    if account is None:
        location = "/login?admin=1" if request.method == "GET" else "/"
        raise HTTPException(status_code=303, headers={"Location": location})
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
