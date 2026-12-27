"""Проверки реального формата запросов к Яндекс OAuth через подменный HTTP."""
from urllib.parse import parse_qs

import httpx
import pytest

from spotify_yandex.credentials import target_credentials
from spotify_yandex.crypto import Secret
from spotify_yandex.target.port import CodeExpired, ScopeMismatch, TargetUnavailable
from spotify_yandex.target.yandex import YandexTarget

MUSIC = "music:read music:write music:content"


def adapter(status, body):
    calls = []

    def respond(request):
        calls.append((str(request.url), parse_qs(request.content.decode())))
        return httpx.Response(status, json=body)

    return YandexTarget(httpx.Client(transport=httpx.MockTransport(respond))), calls


def test_music_only_device_request(settings):
    target, calls = adapter(200, dict(device_code="private", user_code="human",
        verification_url="https://ya.ru/device", interval=5, expires_in=300))
    code = target.request_device_code(target_credentials(settings))
    url, args = calls[0]
    assert url == "https://oauth.yandex.ru/device/code"
    assert args["client_id"] == [settings.yandex_client_id]
    assert set(args["scope"][0].split()) == set(MUSIC.split())
    assert "optional_scope" not in args and "client_secret" not in args
    assert code.user_code == "human" and code.device_code.reveal() == "private"
    assert code.interval == 5 and code.expires_in == 300
    assert code.verification_url == "https://ya.ru/device"


def test_token_and_credentials(settings):
    target, calls = adapter(200, dict(access_token="private", scope=MUSIC, expires_in=3600))
    credentials = target_credentials(settings)
    token = target.poll(credentials, Secret("code"))
    url, args = calls[0]
    assert url == "https://oauth.yandex.ru/token"
    assert args["client_id"] == [settings.yandex_client_id]
    assert args["client_secret"] == [settings.yandex_client_secret]
    assert settings.yandex_client_secret not in str(credentials)
    assert token.access_token.reveal() == "private" and token.expires_at


@pytest.mark.parametrize("scope", [None, "", "music:read", MUSIC+" payments:all",
                                  MUSIC+" login:email", MUSIC+" iot:view"])
def test_scope_must_be_explicit_and_exact(settings, scope):
    body = {"access_token": "private"}
    if scope is not None:
        body["scope"] = scope
    target, calls = adapter(200, body)
    with pytest.raises(ScopeMismatch):
        target.poll(target_credentials(settings), Secret("code"))
    assert len(calls) == 1


def test_scope_rejection_never_requests_all_permissions(settings):
    target, calls = adapter(400, {"error":"invalid_scope"})
    with pytest.raises(ScopeMismatch):
        target.request_device_code(target_credentials(settings))
    assert len(calls) == 1


def test_pending(settings):
    target, _ = adapter(400, {"error":"authorization_pending"})
    assert target.poll(target_credentials(settings), Secret("code")) is None


@pytest.mark.parametrize("status,error,expected", [
    (400,"expired_token",CodeExpired), (400,"access_denied",CodeExpired),
    (503,"offline",TargetUnavailable)])
def test_poll_failure(settings, status, error, expected):
    target, _ = adapter(status, {"error":error})
    with pytest.raises(expected):
        target.poll(target_credentials(settings), Secret("code"))
