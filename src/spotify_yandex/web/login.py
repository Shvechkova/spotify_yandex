"""Экраны входа."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from spotify_yandex.admin import is_admin
from spotify_yandex.config import Settings
from spotify_yandex.audience import event
from spotify_yandex.crypto import SecretBox
from spotify_yandex.deps import (
    SESSION_KEY,
    current_account,
    get_db,
    get_secret_box,
    get_settings,
    get_source,
    get_templates,
)
from spotify_yandex.login import UnknownState, complete_login, start_login
from spotify_yandex.models import Account
from spotify_yandex.source.port import AccessDenied, AccountRestricted, Source, SourceUnavailable

router = APIRouter()

# Что показать человеку, когда вход не состоялся. Формулировки разные:
# отказ на экране согласия — это не поломка, и говорить о нём надо иначе.
ОБЪЯСНЕНИЯ = {
    "restricted": "Spotify не разрешил доступ к этому аккаунту. Проверь, что вошёл "
    "через приглашённый аккаунт. Если всё верно, попроси владельца Пульса проверить список доступа.",
    "denied": "Вход не состоялся: вы отклонили запрос на экране Spotify. "
    "Без этого доступа сервису нечего переносить.",
    "expired": "Вход не состоялся: страница согласия была открыта слишком давно. "
    "Начните заново.",
    "unavailable": "Spotify сейчас не отвечает. Попробуйте ещё раз через минуту.",
}


@router.get("/", response_class=HTMLResponse)
def index(
    request: Request,
    db: Session = Depends(get_db),
    account: Account | None = Depends(current_account),
    templates: Jinja2Templates = Depends(get_templates),
) -> HTMLResponse:
    причина = request.query_params.get("reason")
    event(db, request, "visit")
    return templates.TemplateResponse(
        request,
        "index.html",
        {"объяснение": ОБЪЯСНЕНИЯ.get(причина or "")},
    )


@router.get("/login")
def login(
    request: Request,
    db: Session = Depends(get_db),
    source: Source = Depends(get_source),
    settings: Settings = Depends(get_settings),
    secret_box: SecretBox = Depends(get_secret_box),
) -> RedirectResponse:
    """Отправить человека на экран согласия источника."""
    адрес = start_login(db, source, settings, secret_box)
    request.session["admin_return"] = request.query_params.get("admin") == "1"
    event(db, request, "login")
    return RedirectResponse(адрес, status_code=303)


@router.get("/login/callback")
def callback(
    request: Request,
    db: Session = Depends(get_db),
    source: Source = Depends(get_source),
    settings: Settings = Depends(get_settings),
    secret_box: SecretBox = Depends(get_secret_box),
) -> RedirectResponse:
    """Возврат с экрана согласия."""
    admin_return = request.session.pop("admin_return", False)
    # Человек отказал: учётная запись не создаётся, обмен не начинается.
    if request.query_params.get("error"):
        return RedirectResponse("/?reason=denied", status_code=303)

    state = request.query_params.get("state") or ""
    code = request.query_params.get("code") or ""
    if not state or not code:
        return RedirectResponse("/?reason=expired", status_code=303)

    try:
        account = complete_login(db, source, settings, secret_box, state, code)
    except UnknownState:
        return RedirectResponse("/?reason=expired", status_code=303)
    except AccountRestricted:
        event(db, request, "restricted")
        return RedirectResponse("/?reason=restricted", status_code=303)
    except AccessDenied:
        return RedirectResponse("/?reason=denied", status_code=303)
    except SourceUnavailable:
        return RedirectResponse("/?reason=unavailable", status_code=303)

    request.session[SESSION_KEY] = str(account.id)
    event(db, request, "success")
    if admin_return and is_admin(db, account, settings):
        return RedirectResponse("/admin", status_code=303)
    return RedirectResponse("/connections", status_code=303)


@router.post("/logout")
def logout(request: Request) -> RedirectResponse:
    request.session.clear()
    return RedirectResponse("/", status_code=303)
