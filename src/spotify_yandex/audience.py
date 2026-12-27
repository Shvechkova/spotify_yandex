"""Посещения без IP-адресов, разовые заявки и уведомления браузера."""
import base64
import json
import os
import re
import secrets
from datetime import timedelta, timezone
from urllib.parse import urlsplit

import requests
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from fastapi import HTTPException, Request
from py_vapid import Vapid
from pywebpush import webpush
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert

from .models import AccessRequest, Account, FileLibrary, Visit
from .sync import busy, now

LOCAL = timezone(timedelta(hours=4))


def csrf(request):
    return request.session.setdefault("form_token", secrets.token_urlsafe(24))


def check_form(request: Request, token: str):
    if (not token or not token.isascii() or not secrets.compare_digest(
            request.session.get("form_token", ""), token)):
        raise HTTPException(403, "Обновите страницу и повторите попытку.")


def event(db, request, name):
    if re.search(r"bot|crawler|spider|preview|curl/|wget/", request.headers.get("user-agent", ""), re.I):
        return
    visitor = request.session.setdefault("visitor", secrets.token_hex(16))
    day = now().astimezone(LOCAL).date()
    db.execute(insert(Visit).values(day=day, visitor=visitor, event=name).on_conflict_do_nothing())
    if name == "visit":
        try:
            host = urlsplit(request.headers.get("referer", "")).hostname
        except ValueError:
            host = None
        if host in ("t.me", "telegram.me", "web.telegram.org") or request.query_params.get(
                "utm_source", "").lower() in ("telegram", "tg"):
            event(db, request, "telegram")


def cleanup(db):
    instant = now()
    db.execute(delete(Visit).where(Visit.day < instant.astimezone(LOCAL).date() - timedelta(days=29)))
    db.execute(delete(AccessRequest).where(AccessRequest.created < instant - timedelta(days=30)))
    for owner in db.scalars(select(FileLibrary.owner).where(FileLibrary.expires <= instant)):
        if not busy(db, owner):
            db.execute(delete(Account).where(Account.id == owner))
    db.commit()


def public_key():
    private = os.getenv("PULSE_VAPID_KEY")
    if not private:
        return ""
    raw = Vapid.from_string(private).public_key.public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def valid_subscription(data):
    if not isinstance(data, dict) or not isinstance(data.get("keys"), dict):
        return False
    endpoint = data.get("endpoint")
    return (isinstance(endpoint, str) and len(endpoint) <= 2048 and bool(re.fullmatch(
        r"https://(?:fcm\.googleapis\.com|updates\.push\.services\.mozilla\.com|"
        r"web\.push\.apple\.com|[a-z0-9-]+\.notify\.windows\.com)/[a-zA-Z0-9_:/?=.~%&+-]+",
        endpoint)) and all(isinstance(data["keys"].get(k), str) and
                           re.fullmatch(r"[a-zA-Z0-9_=-]{16,160}", data["keys"][k])
                           for k in ("auth", "p256dh")))


class PushSession(requests.Session):
    def post(self, url, **kwargs):
        kwargs["allow_redirects"] = False
        return super().post(url, **kwargs)


def notify(row, box, origin):
    if not row.subscription:
        return "site"
    try:
        info = json.loads(box.decrypt(row.subscription).reveal())
        if not valid_subscription(info):
            return "failed"
        with PushSession() as session:
            result = webpush(
                subscription_info=info, data="Доступ открыт. Войди через приглашённый аккаунт Spotify.",
                vapid_private_key=Vapid.from_string(os.environ["PULSE_VAPID_KEY"]),
                vapid_claims={"sub": origin}, requests_session=session, ttl=86400, timeout=6,
            )
        return "sent" if 200 <= result.status_code < 300 else "failed"
    except Exception:
        # В ошибках провайдера может быть секретный адрес подписки.
        return "failed"
