"""Яндекс OAuth с явным ограничением прав. SDK 3.0 не передаёт и не возвращает scope."""
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx

from spotify_yandex.credentials import TargetCredentials
from spotify_yandex.crypto import Secret
from spotify_yandex.target.port import (
    CodeExpired, DeviceCode, ScopeMismatch, TargetAccess, TargetUnavailable,
)

MUSIC_SCOPE = "music:content music:read music:write"
VERIFICATION_URLS = {"https://ya.ru/device", "https://oauth.yandex.ru/device"}


class YandexTarget:
    def __init__(self, client: httpx.Client | None = None):
        self.client = client or httpx.Client(timeout=15, follow_redirects=False)

    def _post(self, path: str, data: dict) -> dict:
        try:
            response = self.client.post("https://oauth.yandex.ru" + path, data=data)
            body = response.json()
        except (httpx.HTTPError, ValueError):
            raise TargetUnavailable("Яндекс OAuth не ответил") from None
        if not isinstance(body, dict):
            raise TargetUnavailable()
        if response.status_code == 400:
            error = body.get("error")
            if error == "invalid_scope":
                raise ScopeMismatch()
            if error in ("expired_token", "access_denied", "invalid_grant", "invalid_code"):
                raise CodeExpired()
            if path == "/token" and error == "authorization_pending":
                return {}
        if not response.is_success or "error" in body:
            raise TargetUnavailable()
        return body

    def request_device_code(self, credentials: TargetCredentials) -> DeviceCode:
        data = self._post("/device/code", {
            "client_id": credentials.client_id,
            "device_id": uuid4().hex,
            "device_name": "Пульс",
            "scope": MUSIC_SCOPE,
        })
        try:
            if data["verification_url"] not in VERIFICATION_URLS:
                raise TargetUnavailable()
            return DeviceCode(
                device_code=Secret(data["device_code"]),
                user_code=data["user_code"],
                verification_url=data["verification_url"],
                expires_in=int(data["expires_in"]),
                interval=int(data["interval"]),
            )
        except (KeyError, ValueError, TypeError):
            raise TargetUnavailable() from None

    def poll(self, credentials: TargetCredentials, device_code: Secret) -> TargetAccess | None:
        data = self._post("/token", {
            "grant_type": "device_code",
            "code": device_code.reveal(),
            "client_id": credentials.client_id,
            "client_secret": credentials.client_secret.reveal(),
        })
        if not data:
            return None
        scope = data.get("scope")
        if not isinstance(scope, str) or set(scope.split()) != set(MUSIC_SCOPE.split()):
            raise ScopeMismatch()
        try:
            lifetime = data.get("expires_in")
            if not data.get("access_token"):
                raise TargetUnavailable()
            return TargetAccess(
                access_token=Secret(data["access_token"]),
                refresh_token=None,
                expires_at=datetime.now(UTC) + timedelta(seconds=int(lifetime)) if lifetime else None,
            )
        except (ValueError, TypeError, OverflowError):
            raise TargetUnavailable() from None
