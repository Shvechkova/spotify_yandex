"""Экраны подключения приёмника.

Порядок жёсткий: предупреждение → подтверждение → код → ожидание. Обойти
первый шаг нельзя: подтверждение предупреждения создаёт саму сущность,
без которой запрашивать код не у чего.
"""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Request
from fastapi import Response
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from spotify_yandex.config import Settings
from spotify_yandex.crypto import SecretBox
from spotify_yandex.deps import get_db, get_secret_box, get_settings, get_target, get_templates, require_account
from spotify_yandex.linking import (
    ПИСЬМО_О_ВХОДЕ,
    ПРЕДУПРЕЖДЕНИЕ,
    NoActiveLink,
    WarningNotAccepted,
    accept_warning,
    active_link,
    poll_link,
    request_code,
)
from spotify_yandex.models import Account, LinkStatus
from spotify_yandex.target.port import CodeExpired, ScopeMismatch, Target, TargetUnavailable

router = APIRouter(prefix="/connections/target")

ПОКАЗАТЬ_ПРО_ПИСЬМО = "target_notice"
"""Отметка в сессии: предупреждение про письмо ещё не показано."""


@router.get("/warning", response_class=HTMLResponse)
def warning(
    request: Request,
    account: Account = Depends(require_account),
    templates: Jinja2Templates = Depends(get_templates),
) -> HTMLResponse:
    """Честный экран перед экраном согласия приёмника."""
    return templates.TemplateResponse(
        request, "target_warning.html", {"пункты": ПРЕДУПРЕЖДЕНИЕ}
    )


@router.post("/warning")
def accept(
    account: Account = Depends(require_account),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    """Человек подтвердил, что прочитал."""
    accept_warning(db, account)
    return RedirectResponse("/connections/target/code", status_code=303)


@router.get("/code", response_class=HTMLResponse)
def code(
    request: Request,
    account: Account = Depends(require_account),
    db: Session = Depends(get_db),
    target: Target = Depends(get_target),
    settings: Settings = Depends(get_settings),
    secret_box: SecretBox = Depends(get_secret_box),
    templates: Jinja2Templates = Depends(get_templates),
) -> Response:
    """Показать код и ждать подтверждения."""
    try:
        связь = request_code(db, target, settings, secret_box, account)
    except WarningNotAccepted:
        # Прямой заход по адресу минуя предупреждение.
        return RedirectResponse("/connections/target/warning", status_code=303)
    except ScopeMismatch:
        return RedirectResponse("/connections?reason=target_scope", status_code=303)
    except (CodeExpired, TargetUnavailable):
        return RedirectResponse("/connections?reason=target_unavailable", status_code=303)

    return templates.TemplateResponse(
        request,
        "target_code.html",
        {
            "код": связь.user_code,
            "адрес": связь.verification_url,
            "секунд": max(0, int((связь.code_expires_at - datetime.now(UTC)).total_seconds())),
            "интервал": связь.poll_interval,
        },
        headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"},
    )


@router.get("/status")
def status(
    request: Request,
    account: Account = Depends(require_account),
    db: Session = Depends(get_db),
    target: Target = Depends(get_target),
    settings: Settings = Depends(get_settings),
    secret_box: SecretBox = Depends(get_secret_box),
) -> JSONResponse:
    """Страница ожидания спрашивает сюда, подтвердил ли человек доступ."""
    try:
        состояние = poll_link(db, target, settings, secret_box, account)
    except NoActiveLink:
        return JSONResponse({"status": "none"})
    except ScopeMismatch:
        return JSONResponse({"status": "scope_mismatch"})
    except TargetUnavailable:
        return JSONResponse({"status": "unavailable"})

    if состояние is LinkStatus.CONNECTED:
        # Про письмо о подозрительном входе говорим ровно один раз.
        request.session[ПОКАЗАТЬ_ПРО_ПИСЬМО] = True

    return JSONResponse({"status": str(состояние)})


@router.get("/notice")
def notice(request: Request, account: Account = Depends(require_account)) -> JSONResponse:
    """Текст про письмо о подозрительном входе, если он ещё не показан."""
    if request.session.pop(ПОКАЗАТЬ_ПРО_ПИСЬМО, False):
        return JSONResponse({"текст": ПИСЬМО_О_ВХОДЕ})
    return JSONResponse({"текст": None})
