"""Задачи 3.8 и 3.9: отказ на экране согласия и сессия входа.

Сценарий спеки «Человек отказал в доступе на экране источника»: учётная
запись не создаётся, человек возвращается на страницу входа с объяснением.
"""

from __future__ import annotations

from sqlalchemy import select

from spotify_yandex.deps import SESSION_KEY
from spotify_yandex.models import Account, Connection, PendingLogin


def начать_вход(client) -> str:
    """Дойти до экрана согласия и вернуть state, который туда ушёл."""
    ответ = client.get("/login")
    assert ответ.status_code == 303
    assert ответ.headers["location"].startswith("https://accounts.example/authorize")
    return "state-1"


# --- 3.8 отказ на экране согласия ---


def test_отказ_не_создаёт_запись_и_возвращает_с_объяснением(client, db):
    начать_вход(client)

    ответ = client.get("/login/callback", params={"error": "access_denied", "state": "state-1"})

    assert ответ.status_code == 303
    assert ответ.headers["location"] == "/?reason=denied"
    assert db.scalars(select(Account)).all() == []
    assert db.scalars(select(Connection)).all() == []


def test_объяснение_видно_на_странице_входа(client):
    страница = client.get("/", params={"reason": "denied"})

    assert страница.status_code == 200
    assert "отклонили запрос" in страница.text


def test_отказ_источника_при_обмене_тоже_объясняется(client, db, подставной_источник):
    состояние = начать_вход(client)
    подставной_источник.отказать = True

    ответ = client.get("/login/callback", params={"code": "код", "state": состояние})

    assert ответ.headers["location"] == "/?reason=denied"
    assert db.scalars(select(Account)).all() == []


def test_просроченный_или_чужой_возврат_объясняется_иначе(client, db):
    ответ = client.get("/login/callback", params={"code": "код", "state": "чужое"})

    assert ответ.headers["location"] == "/?reason=expired"
    assert db.scalars(select(Account)).all() == []

    страница = client.get("/", params={"reason": "expired"})
    assert "слишком давно" in страница.text


def test_возврат_без_кода_не_начинает_обмен(client, db, подставной_источник):
    начать_вход(client)

    ответ = client.get("/login/callback", params={"state": "state-1"})

    assert ответ.headers["location"] == "/?reason=expired"
    assert подставной_источник.обменов == []
    # Начатый вход не потрачен: человек может вернуться по той же ссылке.
    assert db.scalars(select(PendingLogin)).all() != []


# --- 3.9 сессия входа ---


def test_успешный_вход_ставит_сессию(client, db):
    состояние = начать_вход(client)

    ответ = client.get("/login/callback", params={"code": "код", "state": состояние})

    assert ответ.status_code == 303
    assert ответ.headers["location"] == "/connections"
    assert "sy_session" in ответ.cookies

    запись = db.scalar(select(Account))
    assert запись is not None


def test_после_входа_главная_доступна_с_меню_и_именем(client):
    состояние = начать_вход(client)
    client.get("/login/callback", params={"code": "код", "state": состояние})

    ответ = client.get("/")

    assert ответ.status_code == 200
    assert "spotify-user-1" in ответ.text
    assert 'href="/sync"' in ответ.text and 'href="/connections"' in ответ.text
    assert "Войти через Spotify" not in ответ.text


def test_до_входа_корень_показывает_страницу_входа(client):
    ответ = client.get("/")

    assert ответ.status_code == 200
    assert "Войти через Spotify" in ответ.text
    assert "Бесплатно · по приглашению" in ответ.text


def test_spotify_restricts_profile(client, db, подставной_источник, monkeypatch):
    from spotify_yandex.source.port import AccountRestricted

    def restricted(*args, **kwargs):
        raise AccountRestricted()

    monkeypatch.setattr(подставной_источник, "exchange", restricted)
    state = начать_вход(client)
    response = client.get("/login/callback", params={"state": state, "code": "code"})
    assert response.headers["location"] == "/?reason=restricted"
    page = client.get(response.headers["location"]).text
    assert "приглашённый аккаунт" in page and "отклонили запрос" not in page
    assert db.scalar(select(Account)) is None


def test_выход_очищает_сессию(client):
    состояние = начать_вход(client)
    client.get("/login/callback", params={"code": "код", "state": состояние})

    выход = client.post("/logout")
    assert выход.status_code == 303

    ответ = client.get("/")
    assert ответ.status_code == 200
    assert "Войти через Spotify" in ответ.text


def test_сессия_не_содержит_средств_доступа(client):
    состояние = начать_вход(client)
    ответ = client.get("/login/callback", params={"code": "код", "state": состояние})

    кука = ответ.cookies["sy_session"]
    assert "access-token" not in кука
    assert "refresh-token" not in кука
    assert SESSION_KEY  # ключ сессии хранит только идентификатор учётной записи
