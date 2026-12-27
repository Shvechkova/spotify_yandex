"""Страница подключений и отключение сервисов."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.orm import Session

from spotify_yandex.access import ОБЪЯСНЕНИЯ, ConnectionState, connection_state
from spotify_yandex.deps import get_db, get_templates, require_account
from spotify_yandex.models import Account, Connection, LinkStatus, Service, TargetLink

router = APIRouter(prefix="/connections")

ПРИЧИНЫ = {
    "target_scope": "Яндекс не подтвердил доступ только к музыке. Новый доступ не сохранён.",
    "target_unavailable": "Яндекс.Музыка сейчас не отвечает. Попробуйте ещё раз.",
    "target_expired": "Код перестал действовать. "
    "Начните подключение заново.",
}


def описание(db: Session, account: Account, service: Service) -> dict:
    """Что показать про одну сторону."""
    подключение = db.scalar(
        select(Connection).where(
            Connection.account_id == account.id, Connection.service == service
        )
    )
    состояние = connection_state(подключение)

    # Для приёмника истёкший доступ показывается как «не подключено»:
    # подключаться заново придётся с нуля, а не «войти ещё раз».
    if service is Service.TARGET and состояние is ConnectionState.NEEDS_RECONNECT:
        состояние = ConnectionState.NOT_CONNECTED

    return {
        "состояние": состояние,
        "объяснение": ОБЪЯСНЕНИЯ[состояние],
        "подключено": состояние is ConnectionState.CONNECTED,
        "granted_at": подключение.granted_at if подключение else None,
        "expires_at": подключение.expires_at if подключение else None,
    }


@router.get("", response_class=HTMLResponse)
def connections(
    request: Request,
    account: Account = Depends(require_account),
    db: Session = Depends(get_db),
    templates: Jinja2Templates = Depends(get_templates),
) -> HTMLResponse:
    причина = request.query_params.get("reason")
    return templates.TemplateResponse(
        request,
        "connections.html",
        {
            "источник": описание(db, account, Service.SOURCE),
            "приёмник": описание(db, account, Service.TARGET),
            "причина": ПРИЧИНЫ.get(причина or ""),
        },
    )


@router.post("/{service}/disconnect")
def disconnect(
    service: Service,
    account: Account = Depends(require_account),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    """Отключить сторону. Доступ удаляется немедленно, а не помечается."""
    подключение = db.scalar(
        select(Connection).where(
            Connection.account_id == account.id, Connection.service == service
        )
    )
    if подключение is not None:
        db.delete(подключение)

    if service is Service.TARGET:
        # Незавершённые попытки подключения тоже ни к чему: следующее
        # подключение начнётся с предупреждения, как с чистого листа.
        for связь in db.scalars(
            select(TargetLink).where(
                TargetLink.account_id == account.id,
                TargetLink.status.in_([LinkStatus.WARNING_ACCEPTED, LinkStatus.AWAITING]),
            )
        ).all():
            db.delete(связь)

    db.flush()
    return RedirectResponse("/connections", status_code=303)
