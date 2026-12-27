import json
import re
from collections import Counter
from datetime import timedelta
from uuid import UUID

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse, Response
from sqlalchemy import func, select

from ..audience import LOCAL, check_form, csrf, event, notify, public_key, valid_subscription
from ..crypto import Secret
from ..deps import get_db
from ..models import AccessRequest, Account, Connection, Service, SyncItem, SyncRun, Visit
from ..sync import now
from .admin import require_admin

router = APIRouter()
PRIVATE = {"Cache-Control": "private, no-store", "Referrer-Policy": "no-referrer"}


def render(request, name, **values):
    return request.app.state.templates.TemplateResponse(
        request, name, dict(token=csrf(request), **values), headers=PRIVATE)


def own_request(db, request):
    key = request.session.get("application")
    return db.get(AccessRequest, UUID(key)) if key else None


@router.get("/access")
def access(request: Request, db=Depends(get_db)):
    return render(request, "access.html", entry=own_request(db, request), push=public_key())


@router.post("/access")
def apply(request: Request, token: str = Form(), email: str = Form(""), telegram: str = Form(""),
          consent: str = Form(""), db=Depends(get_db)):
    check_form(request, token)
    if own_request(db, request):
        return RedirectResponse("/access", 303)
    email, telegram = email.strip(), telegram.strip().removeprefix("@")
    if (len(email) > 254 or not re.fullmatch(r"[^@\s<>]+@[^@\s<>]+\.[^@\s<>]+", email)
            or not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_]{3,31}", telegram) or consent != "yes"):
        return render(request, "access.html", entry=None, error="Проверь почту, ник Telegram и согласие.")
    if db.scalar(select(func.count()).select_from(AccessRequest).where(
            AccessRequest.created > now() - timedelta(hours=1))) >= 100:
        raise HTTPException(429, "Слишком много заявок. Попробуйте позже.")
    contact = request.app.state.secret_box.encrypt(Secret(json.dumps([email, telegram])))
    row = AccessRequest(contact=contact)
    db.add(row)
    db.flush()
    request.session["application"] = str(row.id)
    event(db, request, "request")
    return RedirectResponse("/access", 303)


@router.get("/access/status")
def status(request: Request, db=Depends(get_db)):
    row = own_request(db, request)
    return Response("approved" if row and row.approved else "waiting" if row else "none", headers=PRIVATE)


@router.post("/access/cancel")
def cancel(request: Request, token: str = Form(), db=Depends(get_db)):
    check_form(request, token)
    row = own_request(db, request)
    if row:
        db.delete(row)
    request.session.pop("application", None)
    return RedirectResponse("/", 303)


@router.post("/access/push")
def subscribe(request: Request, token: str = Form(), subscription: str = Form(max_length=4096),
              db=Depends(get_db)):
    check_form(request, token)
    row = own_request(db, request)
    if not row or row.approved or not public_key():
        raise HTTPException(409)
    try:
        data = json.loads(subscription)
    except ValueError:
        raise HTTPException(400) from None
    if not valid_subscription(data):
        raise HTTPException(400)
    row.subscription = request.app.state.secret_box.encrypt(Secret(subscription))
    return Response(status_code=204)


@router.get("/access/sw.js")
def service_worker():
    return Response("""
self.addEventListener('push', e => e.waitUntil(self.registration.showNotification('Пульс', {
  body: e.data.text(), tag:'pulse-access'
})));
self.addEventListener('notificationclick', e => {
  e.notification.close();
  e.waitUntil(clients.openWindow('/access'));
});
""", media_type="application/javascript")


@router.get("/admin")
def dashboard(request: Request, admin=Depends(require_admin), db=Depends(get_db)):
    today = now().astimezone(LOCAL).date()
    daily = Counter()
    for day, kind, n in db.execute(select(Visit.day, Visit.event, func.count()).where(
            Visit.day >= today - timedelta(days=6)).group_by(Visit.day, Visit.event)):
        daily[day, kind] = n
    days = [today - timedelta(days=i) for i in reversed(range(7))]
    maximum = max(1, *(daily[d, "visit"] for d in days))
    requests = []
    for row in db.scalars(select(AccessRequest).order_by(
            AccessRequest.approved.is_not(None), AccessRequest.created.desc())):
        email, tg = json.loads(request.app.state.secret_box.decrypt(row.contact).reveal())
        requests.append((row, email, tg))
    accounts = db.execute(select(Connection.display_name, Account.created_at)
        .join(Account).where(Connection.service == Service.SOURCE)
        .order_by(Account.created_at.desc())).all()
    return render(request, "dashboard.html", days=days, today=today, daily=daily, maximum=maximum,
                  origin=request.app.state.settings.spotify_redirect_uri.split("/login/")[0],
                  applications=requests, accounts=accounts, local=LOCAL,
                  users=db.scalar(select(func.count(func.distinct(SyncRun.owner))).where(
                      SyncRun.phase.in_(("apply", "done")))),
                  added=db.scalar(select(func.count()).select_from(SyncItem).where(SyncItem.status == "added")))


@router.post("/admin/access/{rid}")
def manage(rid: UUID, request: Request, token: str = Form(), action: str = Form(),
           admin=Depends(require_admin), db=Depends(get_db)):
    check_form(request, token)
    row = db.get(AccessRequest, rid, with_for_update=True)
    if not row:
        raise HTTPException(404)
    if action == "delete":
        db.delete(row)
    elif (action == "approve" and not row.approved) or (action == "retry" and row.delivery == "failed"):
        row.approved = row.approved or now()
        origin = request.app.state.settings.spotify_redirect_uri.split("/login/")[0]
        row.delivery = notify(row, request.app.state.secret_box, origin)
        if row.delivery == "sent":
            row.subscription = None
    else:
        raise HTTPException(409)
    return RedirectResponse("/admin#requests", 303)
