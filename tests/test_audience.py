import json
from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select
from spotify_yandex.audience import cleanup, valid_subscription
from spotify_yandex.config import load_settings
from spotify_yandex.models import Account, AccessRequest, FileLibrary, Visit, SyncRun, MatchCache
from spotify_yandex.sync import claim, execute, now, items


def test_file_guide_and_public_help(client):
    home = client.get("/").text
    upload = client.get("/import").text
    assert 'id="help"' in home and 'href="/import#instructions"' in home
    for page in (home, upload):
        assert "https://www.spotify.com/account/privacy/" in page
        assert "Account data" in page and "YourLibrary.json" in page
        assert "ZIP" in page and "5 000" in page
    assert 'id="instructions"' in upload and 'id="upload"' in upload
    assert 'href="/#help"' in client.get("/access").text
    assert "User Management" not in home


def test_metrika_guest_only(client, app):
    app.state.templates.env.globals["metrika_id"] = 123456
    home = client.get("/").text
    assert "const id = 123456" in home and "if (choice === 'yes') start()" in home
    for path in ("/access", "/import"):
        assert "mc.yandex.ru" not in client.get(path).text
    client.get("/login")
    client.get("/login/callback?code=ok&state=state-1")
    assert "mc.yandex.ru" not in client.get("/").text


def test_guide_available_after_login(вошедший):
    assert "YourLibrary.json" in вошедший.get("/").text
    page = вошедший.get("/import").text
    assert "Account data" in page and 'type="file"' not in page
    assert 'href="/#help"' in вошедший.get("/connections").text


def test_admin_login_returns_to_dashboard(client, app, full_env):
    app.state.settings = load_settings(dict(full_env, ADMIN_ACCOUNT_ID="spotify-user-1"))
    login = client.get("/admin").headers["location"]
    assert login == "/login?admin=1"
    assert client.get(login).status_code == 303
    result = client.get("/login/callback?code=ok&state=state-1")
    assert result.headers["location"] == "/admin"
    assert client.get("/admin").status_code == 200


def test_visits_and_approval(client, app, db, full_env, monkeypatch):
    client.get("/?utm_source=telegram")
    client.get("/")
    assert sorted(db.scalars(select(Visit.event))) == ["telegram", "visit"]
    assert client.get("/admin").status_code == 303
    token = client.get("/access").context["token"]
    data = dict(token=token, email="a@example.net", telegram="@tester", consent="yes")
    assert client.post("/access", data=dict(data, token="wrong")).status_code == 403
    assert client.post("/access", data=data).status_code == 303
    assert client.post("/access", data=data).status_code == 303
    row = db.scalars(select(AccessRequest)).one()
    assert "example.net" not in row.contact
    assert client.get("/access/status").text == "waiting"
    admin = TestClient(app, follow_redirects=False)
    assert admin.get("/access/status").text == "none"
    admin.get("/login?admin=1")
    assert admin.get("/login/callback?code=ok&state=state-1").headers["location"] == "/connections"
    assert admin.get("/admin").status_code == 404
    app.state.settings = load_settings(dict(full_env, ADMIN_ACCOUNT_ID="spotify-user-1"))
    app.state.templates.env.globals["metrika_id"] = 123456
    dashboard = admin.get("/admin")
    assert "metrika.yandex.ru/dashboard?id=123456" in dashboard.text
    assert "mc.yandex.ru" not in dashboard.text
    assert "a@example.net" in dashboard.text and "Заявки · 1" in dashboard.text
    form = dict(token=dashboard.context["token"], action="approve")
    url = f"/admin/access/{row.id}"
    assert client.post(url, data=form).status_code == 303
    assert client.get("/access/status").text == "waiting"
    assert admin.post(url, data=dict(form, token=token)).status_code == 403
    monkeypatch.setattr("spotify_yandex.web.audience.public_key", lambda: "key")
    sub = dict(endpoint="https://fcm.googleapis.com/fcm/send/item", keys=dict(auth="a"*20,p256dh="b"*88))
    assert client.post("/access/push", data=dict(token=token,subscription=json.dumps(sub))).status_code == 204
    sent = []
    def push(**kwargs):
        sent.append(kwargs["subscription_info"])
        return type("Response", (), {"status_code":201})
    monkeypatch.setattr("spotify_yandex.audience.webpush", push)
    monkeypatch.setattr("spotify_yandex.audience.Vapid.from_string", lambda key: None)
    monkeypatch.setenv("PULSE_VAPID_KEY", "test")
    assert admin.post(url, data=form).status_code == 303
    assert client.get("/access/status").text == "approved"
    assert sent == [sub] and row.delivery == "sent" and not row.subscription
    assert admin.post(url, data=form).status_code == 409
    assert client.post("/access/cancel", data=dict(token=token)).status_code == 303
    assert client.get("/access/status").text == "none"


def test_reject_untrusted_push_hosts():
    for url in ["https://example.net", "https://fcm.googleapis.com.example.net/a",
                "https://fcm.googleapis.com@localhost/a", "http://127.0.0.1/"]:
        assert not valid_subscription(dict(endpoint=url,keys=dict(auth="a"*20,p256dh="b"*88)))


def test_file_transfer(client, db, app):
    assert client.post("/import", json=[]).status_code == 403
    headers = {"x-pulse-token":client.get("/import").context["token"]}
    assert client.post("/import",json=[["x"]],headers=headers).status_code == 422
    assert client.post("/import",json=[["Track","Band"]],headers=headers).json()["count"] == 1
    assert client.get("/admin").status_code == 404
    assert client.post("/sync/allow").status_code == 409
    client.post("/connections/target/warning")
    client.get("/connections/target/code")
    assert client.get("/connections/target/status").json()["status"] == "connected"
    assert "Файл Spotify" in client.get("/connections").text
    assert client.post("/sync",data=dict(action="preview")).status_code == 303
    assert client.post("/import/delete").status_code == 409
    class Api:
        def identify(self): return "999"
        def liked(self): return set()
        def catalog(self, ids): return [dict(id=i,available=True) for i in ids]
        def search(self, song):
            return [dict(id="55",title="Track",artists=["Band"],version="",ms=90000)]
        def like(self, target): writes.append(target)
    writes = []
    run = claim(db)
    execute(db, run, Api())
    assert run.phase == "plan" and not writes and items(db,run)[0].status == "ready"
    assert db.scalar(select(MatchCache)) is None
    assert "Добавить лайки" in client.get("/sync").text
    client.post("/sync",data=dict(action="confirm",rid=str(run.id)))
    execute(db, claim(db), Api())
    assert writes == ["55"]
    assert client.post("/sync",data=dict(action="schedule",minutes=30)).status_code == 409
    assert client.post("/import/delete").status_code == 303
    db.flush()
    assert db.scalar(select(FileLibrary)) is None
    assert db.scalar(select(SyncRun)) is None


def test_cleanup(db):
    account=Account()
    db.add(account)
    db.flush()
    db.add(FileLibrary(owner=account.id,tracks=[],expires=now()-timedelta(days=1)))
    db.add(AccessRequest(contact="expired",created=now()-timedelta(days=31)))
    db.flush()
    cleanup(db)
    assert db.scalar(select(Account)) is None and db.scalar(select(AccessRequest)) is None
