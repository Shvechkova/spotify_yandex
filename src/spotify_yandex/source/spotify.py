"""Адаптер источника поверх Spotify.

Используется поток с проверочным кодом (PKCE). Секрет приложения в нём
не участвует ни при входе, ни при обновлении доступа — это техническое
основание для второго пути входа, где приложение приносит сам человек
(изменение add-own-spotify-app).

Прав не запрашивается ни одного: для входа достаточно понять, чей это
аккаунт, а связывание идёт по устойчивому идентификатору, не по почте.
Права на чтение библиотеки добавит то изменение, которое начнёт читать.
"""

from __future__ import annotations

import base64
import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode

import httpx

from spotify_yandex.credentials import AppCredentials
from spotify_yandex.crypto import Secret
from spotify_yandex.source.port import (
    AccessExpired,
    AccountRestricted,
    AuthorizationRequest,
    GrantedAccess,
    SourceUnavailable,
)

AUTHORIZE_URL = "https://accounts.spotify.com/authorize"
TOKEN_URL = "https://accounts.spotify.com/api/token"
PROFILE_URL = "https://api.spotify.com/v1/me"

SCOPES: tuple[str, ...] = ()


def _random_verifier() -> str:
    """Проверочный код: 43–128 допустимых символов."""
    return base64.urlsafe_b64encode(secrets.token_bytes(64)).decode("ascii").rstrip("=")


def _challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")


class SpotifySource:
    """Подключение к Spotify."""

    def __init__(self, client: httpx.Client | None = None) -> None:
        self._client = client or httpx.Client(timeout=15.0)

    def build_authorization(
        self, credentials: AppCredentials, redirect_uri: str, *, library: bool = False
    ) -> AuthorizationRequest:
        verifier = _random_verifier()
        state = secrets.token_urlsafe(24)

        параметры = {
            "client_id": credentials.client_id,
            "response_type": "code",
            "redirect_uri": redirect_uri,
            "state": state,
            "code_challenge_method": "S256",
            "code_challenge": _challenge(verifier),
        }
        if library:
            параметры["scope"] = "user-library-read"

        return AuthorizationRequest(
            url=f"{AUTHORIZE_URL}?{urlencode(параметры)}",
            state=state,
            code_verifier=Secret(verifier),
        )

    def exchange(
        self,
        credentials: AppCredentials,
        redirect_uri: str,
        code: str,
        code_verifier: Secret,
    ) -> GrantedAccess:
        выдано = self._token_request(
            {
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": redirect_uri,
                "client_id": credentials.client_id,
                "code_verifier": code_verifier.reveal(),
            }
        )
        return self._granted(выдано, *self._who(выдано["access_token"]))

    def refresh(
        self, credentials: AppCredentials, refresh_token: Secret
    ) -> GrantedAccess:
        выдано = self._token_request(
            {
                "grant_type": "refresh_token",
                "refresh_token": refresh_token.reveal(),
                "client_id": credentials.client_id,
            }
        )
        return self._granted(выдано, *self._who(выдано["access_token"]))

    # --- внутреннее ---

    def _token_request(self, data: dict[str, str]) -> dict:
        try:
            ответ = self._client.post(TOKEN_URL, data=data)
        except httpx.HTTPError as ошибка:
            raise SourceUnavailable("источник не ответил") from ошибка

        if ответ.status_code == 400:
            # invalid_grant — код или средство обновления больше не годятся.
            raise AccessExpired("источник отклонил обмен: доступ больше не действует")
        if ответ.status_code >= 400:
            raise SourceUnavailable(f"источник ответил {ответ.status_code}")

        return ответ.json()

    def _who(self, access_token: str) -> tuple[str, str | None]:
        try:
            ответ = self._client.get(
                PROFILE_URL, headers={"Authorization": f"Bearer {access_token}"}
            )
        except httpx.HTTPError as ошибка:
            raise SourceUnavailable("источник не ответил") from ошибка

        if ответ.status_code == 401:
            raise AccessExpired("доступ не принят источником")
        if ответ.status_code == 403:
            raise AccountRestricted("источник не пустил этот аккаунт в приложение")
        if ответ.status_code >= 400:
            raise SourceUnavailable(f"источник ответил {ответ.status_code}")

        профиль = ответ.json()
        # account_id устойчив и рекомендован источником для связывания.
        стойкий = профиль.get("account_id") or профиль.get("id")
        if not стойкий:
            raise SourceUnavailable("источник не вернул идентификатор аккаунта")
        return str(стойкий), профиль.get("display_name") or профиль.get("id")

    @staticmethod
    def _granted(выдано: dict, external_account_id: str, display_name: str | None) -> GrantedAccess:
        живёт = выдано.get("expires_in")
        return GrantedAccess(
            display_name=display_name,
            library_read="user-library-read" in выдано.get("scope", "").split(),
            external_account_id=external_account_id,
            access_token=Secret(выдано["access_token"]),
            refresh_token=(
                Secret(выдано["refresh_token"]) if выдано.get("refresh_token") else None
            ),
            expires_at=(
                datetime.now(UTC) + timedelta(seconds=int(живёт)) if живёт else None
            ),
        )
