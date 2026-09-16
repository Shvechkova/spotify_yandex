"""Задачи 3.4 и 3.5: переход на экран согласия и обновление доступа.

Проверяется главное из задач: запрашиваются ровно заявленные права
и ни одного лишнего, секрет приложения в потоке не участвует.
"""

from __future__ import annotations

import base64
import hashlib
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from spotify_yandex.credentials import AppCredentials
from spotify_yandex.crypto import Secret
from spotify_yandex.source.port import AccessExpired
from spotify_yandex.source.spotify import SCOPES, SpotifySource

ОБЩЕЕ = AppCredentials(client_id="shared-app-id", is_own=False)
ВОЗВРАТ = "http://localhost:8000/login/callback"


def параметры_перехода(source: SpotifySource) -> tuple[dict, str]:
    запрос = source.build_authorization(ОБЩЕЕ, ВОЗВРАТ)
    разобрано = parse_qs(urlparse(запрос.url).query)
    return {k: v[0] for k, v in разобрано.items()}, запрос.code_verifier.reveal()


def test_запрошены_ровно_заявленные_права_и_ни_одного_лишнего():
    параметры, _ = параметры_перехода(SpotifySource())

    запрошено = параметры.get("scope", "").split() if параметры.get("scope") else []
    assert запрошено == list(SCOPES)


def test_секрет_приложения_в_переходе_не_участвует():
    параметры, _ = параметры_перехода(SpotifySource())

    assert "client_secret" not in параметры
    assert параметры["client_id"] == ОБЩЕЕ.client_id


def test_переход_использует_проверочный_код():
    параметры, проверочный = параметры_перехода(SpotifySource())

    assert параметры["code_challenge_method"] == "S256"
    ожидаемый = base64.urlsafe_b64encode(
        hashlib.sha256(проверочный.encode("ascii")).digest()
    ).decode("ascii").rstrip("=")
    assert параметры["code_challenge"] == ожидаемый
    # Сам проверочный код наружу не уходит.
    assert проверочный not in параметры.values()


def test_каждый_переход_неповторим():
    source = SpotifySource()
    первый = source.build_authorization(ОБЩЕЕ, ВОЗВРАТ)
    второй = source.build_authorization(ОБЩЕЕ, ВОЗВРАТ)

    assert первый.state != второй.state
    assert первый.code_verifier.reveal() != второй.code_verifier.reveal()


def test_обновление_доступа_идёт_без_секрета():
    отправлено: dict[str, str] = {}

    def перехват(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/api/token"):
            отправлено.update(
                dict(pair.split("=", 1) for pair in request.content.decode().split("&"))
            )
            return httpx.Response(
                200, json={"access_token": "new-access-token", "expires_in": 3600}
            )
        return httpx.Response(200, json={"id": "spotify-user-1"})

    source = SpotifySource(httpx.Client(transport=httpx.MockTransport(перехват)))

    выдано = source.refresh(ОБЩЕЕ, Secret("refresh-token-abc123"))

    assert "client_secret" not in отправлено
    assert отправлено["grant_type"] == "refresh_token"
    assert отправлено["client_id"] == ОБЩЕЕ.client_id
    assert выдано.external_account_id == "spotify-user-1"
    assert выдано.expires_at is not None


def test_отклонённое_обновление_читается_как_истёкший_доступ():
    def перехват(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"error": "invalid_grant"})

    source = SpotifySource(httpx.Client(transport=httpx.MockTransport(перехват)))

    with pytest.raises(AccessExpired):
        source.refresh(ОБЩЕЕ, Secret("stale-refresh-token"))
