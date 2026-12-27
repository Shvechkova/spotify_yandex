from datetime import timedelta
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import select

from spotify_yandex.access import AccessUnusable
from spotify_yandex.crypto import Secret
from spotify_yandex.library import Library, ReadError
from spotify_yandex.matching import choose, closest, review_options
from spotify_yandex.models import (
    Account,
    Connection,
    Service,
    SyncItem,
    SyncRecord,
    SyncRun,
    SyncSettings,
)
from spotify_yandex.sync import LostLease, claim, enqueue, execute, guard, items, now
from spotify_yandex.worker import process


def song(id="1", **changes):
    return dict(
        dict(id=id, title="Луна", artists=["Пример"], version="", ms=120000, available=True),
        **changes,
    )


@pytest.mark.parametrize(
    "changes,expected",
    [
        ({}, "ready"),
        ({"title": " ЛУНА! ", "ms": 122000}, "ready"),
        ({"ms": 125000}, "ready"),
        ({"ms": 130000}, "ready"),
        ({"ms": 130001}, "review"),
        ({"ms": None}, "review"),
        ({"version": "Live"}, "review"),
        ({"title": "Luna"}, "ready"),
        ({"artists": ["Другой"]}, "review"),
        ({"title": "Луна (Remix)"}, "review"),
        ({"available": False}, "missing"),
    ],
)
def test_golden(changes, expected):
    assert choose(song(), [song("2", **changes)])[0] == expected
    assert choose(song(), [song("2"), song("3")])[1] == "2"


@pytest.fixture
def pair(db, app, вошедший):
    owner = db.scalar(select(Account)).id
    db.scalar(select(Connection)).library_read = True
    db.add(
        Connection(
            service=Service.TARGET,
            account_id=owner,
            external_account_id=str(owner),
            access_token=app.state.secret_box.encrypt(Secret("ya")),
        )
    )
    db.flush()
    assert вошедший.get("/sync").status_code == 200
    return db.get(SyncSettings, owner)


class Fake:
    def __init__(self):
        self.tracks = {"1": song(), "2": song("2")}
        self.likes = set()
        self.writes = []
        self.uid = "123"

    def identify(self):
        return self.uid

    def source(self):
        return self.tracks

    def liked(self):
        return self.likes.copy()

    def catalog(self, ids):
        return [song(k) for k in ids]

    def search(self, item):
        return [song("99")]

    def like(self, target):
        self.writes.append(target)
        self.likes.add(target)


def plan(db, pair, api):
    enqueue(db, pair, "preview")
    run = claim(db)
    execute(db, run, api)
    assert run.phase == "plan"
    assert not api.writes
    return run


def test_preview_apply_schedule_and_revoke(db, pair, вошедший):
    api = Fake()
    run = plan(db, pair, api)
    assert not pair.minutes
    data = {"action": "confirm", "rid": str(run.id)}
    assert вошедший.post("/sync", data=data).status_code == 303
    execute(db, claim(db), api)
    assert api.writes == ["99"]
    assert вошедший.post("/sync", data=data).status_code == 409
    assert "Перенесён" in вошедший.get("/sync").text
    вошедший.post("/sync", data={"action": "schedule", "minutes": 30})
    assert pair.minutes == 30
    api.likes.clear()
    pair.due = now()
    run = claim(db)
    assert run.phase == "auto"
    assert not enqueue(db, pair, "preview")
    assert not claim(db)
    execute(db, run, api)
    assert api.writes == ["99"]
    assert all(r.status == "revoked" for r in db.scalars(select(SyncRecord)))
    вошедший.post("/sync", data={"action": "schedule", "minutes": 0})
    assert not pair.due


def test_stale_owner_and_lease(db, pair, вошедший):
    api = Fake()
    run = plan(db, pair, api)
    assert вошедший.get(f"/sync?rid={uuid4()}").status_code == 404
    run.phase = "apply"
    claim(db)
    lease = run.lease
    run.until = now() - timedelta(seconds=1)
    claim(db)
    with pytest.raises(LostLease):
        guard(db, run, lease)
    api.uid = "456"
    with pytest.raises(AccessUnusable):
        execute(db, run, api)
    assert not api.writes


def test_lost_response(db, pair):
    api = Fake()

    def lost(target):
        api.writes.append(target)
        raise ReadError

    api.like = lost
    run = plan(db, pair, api)
    run.phase = "apply"
    execute(db, claim(db), api)
    assert all(i.status == "pending" for i in items(db, run))
    enqueue(db, pair, "auto")
    execute(db, claim(db), api)
    assert api.writes == ["99"]


def test_review_and_skip(db, pair, вошедший):
    api = Fake()
    api.search = lambda t: [song("88"), song("99")]
    run = plan(db, pair, api)
    for sid, choice in [("1", "88"), ("2", "skip")]:
        result = вошедший.post(
            "/sync", data=dict(action="choose", rid=str(run.id), sid=sid, choice=choice)
        )
        assert result.status_code == 303
    run.phase = "apply"
    execute(db, claim(db), api)
    assert api.writes == ["88"]
    enqueue(db, pair, "auto")
    execute(db, claim(db), api)
    assert api.writes == ["88"]


def test_retry_and_disappeared(db, pair):
    api = Fake()
    api.search = lambda t: []
    run = plan(db, pair, api)
    assert all(i.status == "missing" for i in items(db, run))
    for r in db.scalars(select(SyncRecord)):
        r.retry_at = now()
    api = Fake()
    enqueue(db, pair, "auto")
    execute(db, claim(db), api)
    assert api.writes == ["99"]


def test_read_backoff(monkeypatch):
    sleeps, refresh = [], []
    monkeypatch.setattr("spotify_yandex.library.time.sleep", sleeps.append)
    replies = iter(
        [
            httpx.Response(401),
            httpx.Response(429, headers={"Retry-After": "4"}),
            httpx.Response(200, json={"items": [{"track": {"id": "a"}}], "next": "yes"}),
            httpx.Response(200, json={"items": [{"track": {"id": "b"}}], "next": None}),
        ]
    )
    with httpx.Client(transport=httpx.MockTransport(lambda req: next(replies))) as http:
        api = Library(http, lambda force: refresh.append(force) or "x", "y")
        pages = []
        api.on_page = lambda checked, total: pages.append(checked)
        assert list(api.source()) == ["a", "b"]
        assert pages == [1, 2]
        assert sleeps == [4] and refresh.count(True) == 1


def test_write_progress_shows_unique_tracks(db, pair, вошедший):
    api = Fake()
    api.search = lambda t: [song("9" + t["id"])]
    run = plan(db, pair, api)
    run.phase = "apply"
    observations = []
    def like(tid):
        state = вошедший.get(f"/sync/progress/{run.id}").json()
        observations.append((state["checked"], state["total"], state["counts"]["remaining"],
                             state["counts"].get("added", 0), state["current"]))
        api.likes.add(tid)
    api.like = like
    execute(db, claim(db), api)
    assert observations == [(0, 2, 2, 0, "Пример — Луна"), (1, 2, 1, 1, "Пример — Луна")]
    assert run.phase == "done" and not run.message
    assert "Добавлено лайков · 2" in вошедший.get("/sync").text


def test_worker(db, pair, app, вошедший):
    writes = []
    liked = []
    result = {"id": "99", "artists": [{"name": "Example"}], "title": "Moon", "durationMs": 123000}

    def handle(req):
        path = req.url.path
        if path == "/v1/me/tracks":
            assert req.method == "GET"
            return httpx.Response(
                200, json={"items": [{"track": dict(result, id="abc")}], "next": None}
            )
        if path == "/account/status":
            value = {"account": {"uid": 123}}
        elif path == "/users/123/likes/tracks":
            value = {"library": {"tracks": liked}}
        elif path == "/search":
            value = {"tracks": {"results": [result]}}
        elif path == "/tracks":
            value = [result]
        else:
            assert path == "/users/123/likes/tracks/add-multiple" and req.content == b"track-ids=99"
            writes.append(path)
            liked.append(result)
            value = {"revision": 1}
        return httpx.Response(200, json={"result": value})

    with httpx.Client(transport=httpx.MockTransport(handle)) as http:
        вошедший.post("/sync", data={"action": "preview"})
        assert process(db, app.state, http)
        run = db.scalar(select(SyncRun))
        assert run.phase == "plan" and not writes
        assert "Moon" in вошедший.get("/sync").text
        вошедший.post("/sync", data={"action": "confirm", "rid": str(run.id)})
        assert process(db, app.state, http)
        assert run.phase == "done" and len(writes) == 1


def test_library_scope_and_denial(db, app, pair, вошедший):
    from urllib.parse import parse_qs, urlparse

    from spotify_yandex.source.spotify import SpotifySource

    source = db.scalar(select(Connection).filter_by(service=Service.SOURCE))
    source.library_read = False
    old = source.access_token
    db.flush()
    app.state.source = SpotifySource()
    redirect = вошедший.post("/sync/allow")
    params = parse_qs(urlparse(redirect.headers["location"]).query)
    assert params["scope"] == ["user-library-read"]
    assert params["code_challenge_method"] == ["S256"] and "client_secret" not in params
    вошедший.get("/login/callback", params={"state": params["state"][0], "error": "access_denied"})
    assert source.access_token == old and not source.library_read
    assert вошедший.post("/sync", data={"action": "preview"}).status_code == 409


def test_relogin_keeps_scope(db, pair, вошедший):
    source = db.scalar(select(Connection).filter_by(service=Service.SOURCE))
    old = source.access_token
    вошедший.get("/login")
    вошедший.get("/login/callback", params={"code": "code", "state": "state-2"})
    assert source.library_read and source.access_token == old


def test_old_plan_after_skip(db, pair, вошедший):
    api = Fake()
    api.tracks.pop("2")
    old = plan(db, pair, api)
    new = plan(db, pair, api)
    вошедший.post("/sync", data=dict(action="choose", rid=str(new.id), sid="1", choice="skip"))
    for run in (new, old):
        run.phase = "apply"
        execute(db, claim(db), api)
    assert not api.writes


def test_existing_and_removed_before_confirm(db, pair):
    api = Fake()
    api.likes.add("99")
    run = plan(db, pair, api)
    assert all(i.status == "existing" for i in items(db, run))
    api.tracks.pop("1")
    run.phase = "apply"
    execute(db, claim(db), api)
    assert {i.status for i in items(db, run)} == {"gone", "existing"}
    assert not api.writes


def test_search_error_is_not_empty(db, pair):
    api = Fake()

    def broken(track):
        raise ReadError

    api.search = broken
    run = plan(db, pair, api)
    assert all(i.status == "error" for i in items(db, run))
    assert not db.scalar(select(SyncRecord))


def test_foreign_plan_and_relink(db, pair, вошедший):
    api = Fake()
    run = plan(db, pair, api)
    foreign = Account()
    db.add(foreign)
    db.flush()
    cfg = SyncSettings(owner=foreign.id, generation=pair.generation)
    db.add(cfg)
    db.flush()
    other = enqueue(db, cfg, "plan")
    assert вошедший.get(f"/sync?rid={other.id}").status_code == 404
    for target in (other, run):
        if target is run:
            db.scalar(select(Connection).filter_by(service=Service.TARGET)).granted_at = now()
            db.flush()
        assert (
            вошедший.post("/sync", data={"action": "confirm", "rid": str(target.id)}).status_code
            == 409
        )
    assert not api.writes


def test_two_workers_skip_locked(engine):
    from spotify_yandex.db import build_session_factory

    session = build_session_factory(engine)
    with session() as first, session() as second:
        owner = Account()
        first.add(owner)
        first.flush()
        cfg = SyncSettings(owner=owner.id, generation="test")
        first.add(cfg)
        first.flush()
        run = enqueue(first, cfg, "preview")
        first.commit()
        try:
            first.refresh(run, with_for_update=True)
            assert claim(second) is None
            first.commit()
            assert claim(second).id == run.id
            assert claim(first) is None
        finally:
            first.rollback()
            first.delete(owner)
            first.commit()


def test_failed_second_page_does_not_apply_partial_list(monkeypatch):
    sleeps = []
    monkeypatch.setattr("spotify_yandex.library.time.sleep", sleeps.append)

    def handler(req):
        if req.url.params["offset"] == "0":
            return httpx.Response(200, json={"items": [{"track": {"id": "a"}}], "next": "yes"})
        return httpx.Response(503)

    with httpx.Client(transport=httpx.MockTransport(handler)) as http:
        with pytest.raises(ReadError):
            Library(http, lambda force: "x", "y").source()
    assert sleeps == [1, 2, 4]


def test_crash_after_like_before_checkpoint(db, pair):
    api = Fake()
    run = plan(db, pair, api)
    run.phase = "apply"

    def interrupt(tid):
        api.likes.add(tid)
        api.writes.append(tid)
        raise InterruptedError

    api.like = interrupt
    with pytest.raises(InterruptedError):
        execute(db, claim(db), api)
    db.rollback()
    run.until = now() - timedelta(seconds=1)
    execute(db, claim(db), api)
    assert api.writes == ["99"]
    assert all(i.status == "existing" for i in items(db, run))


def test_retry_spotify_before_writing(db, pair, app, вошедший, monkeypatch):
    from sqlalchemy.orm import Session

    from spotify_yandex import worker
    from spotify_yandex.source.port import SourceUnavailable

    run = plan(db, pair, Fake())
    page = вошедший.get("/sync").text
    assert 'id="selected">1<' in page
    assert page.index("Добавить лайки в Яндекс Музыку") < page.index('id="find"')
    attempts = []
    def offline(*args):
        attempts.append(1)
        raise SourceUnavailable("private")

    def request(req):
        assert req.url.path == "/account/status"
        return httpx.Response(200, json={"result": {"account": {"uid": 123}}})

    monkeypatch.setattr(worker, "ensure_source_access", offline)
    monkeypatch.setattr(worker.time, "sleep", lambda _: None)
    data = {"action": "confirm", "rid": str(run.id)}
    assert вошедший.post("/sync", data=data).status_code == 303
    db.flush()
    # Откат попытки в worker не должен откатывать внешнюю транзакцию фикстуры.
    with Session(bind=db.connection(), join_transaction_mode="create_savepoint",
                 expire_on_commit=False) as worker_db:
        with httpx.Client(transport=httpx.MockTransport(request)) as http:
            assert process(worker_db, app.state, http)
    db.expire_all()
    assert len(attempts) == 3 and run.phase == "plan" and not run.lease
    page = вошедший.get("/sync").text
    assert "План сохранён" in page and "private" not in page
    assert вошедший.post("/sync", data=data).status_code == 303
    assert run.message == ""
    api = Fake()
    execute(db, claim(db), api)
    assert api.writes == ["99"]


def test_single_refresh_and_pause(db, pair, app):
    pair.minutes = 30
    enqueue(db, pair, "preview")
    with httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(401))) as http:
        assert process(db, app.state, http)
    assert not pair.minutes
    run = db.scalar(select(SyncRun))
    assert run.phase == "failed" and "ya" not in run.message


def test_wrong_spotify_account_does_not_replace_connection(
    db, pair, app, вошедший, подставной_источник
):
    from dataclasses import replace

    source = подставной_источник
    old_build = source.build_authorization
    old_exchange = source.exchange
    source.build_authorization = lambda credentials, redirect_uri, library: old_build(
        credentials, redirect_uri
    )
    source.exchange = lambda *args: replace(
        old_exchange(*args), library_read=True, external_account_id="another"
    )
    вошедший.post("/sync/allow")
    вошедший.get("/login/callback", params={"state": "state-2", "code": "new"})
    assert len(db.scalars(select(Account)).all()) == 1
    assert (
        db.scalar(select(Connection).filter_by(service=Service.SOURCE)).external_account_id
        != "another"
    )


def test_live_progress(db,pair,вошедший):
    api=Fake()
    run=enqueue(db,pair,"preview")
    path=f"/sync/progress/{run.id}"
    assert вошедший.get(path).json()["stage"] == "В очереди"
    claim(db)
    run.stage, run.total, run.checked = "matching", 100, 25
    db.flush()
    info=вошедший.get(path).json()
    assert info["active"] and info["percent"]==25
    assert info["checked"]==25 and info["total"]==100
    page=вошедший.get("/sync").text
    assert "25 из 100" in page and "Ищем совпадения" in page
    assert "Обновить разрешение" not in page
    execute(db,run,api)
    assert run.total==2 and run.checked==2
    assert not вошедший.get(path).json()["active"]
    assert "ID 123" in вошедший.get("/connections").text
    other=Account()
    db.add(other)
    db.flush()
    cfg=SyncSettings(owner=other.id,generation="other")
    db.add(cfg)
    db.flush()
    private=enqueue(db,cfg,"preview")
    assert вошедший.get(f"/sync/progress/{private.id}").status_code==404


@pytest.mark.parametrize("left,right", [
    ("Splean", "Сплин"), ("Luna", "Луна"), ("hmyrov", "Хмыров"),
    ("Пасош", "Pasosh"), ("НаЙк Борзов", "Naik Borzov"), ("Dolphin", "Дельфин"),
])
def test_artist_scripts(left, right):
    source = song(artists=[left, "Би-2"])
    candidate = song("2", artists=["Би-2", right])
    assert choose(source, [candidate])[:2] == ("ready", "2")
    for changes in (dict(version="Live"), dict(ms=125001), dict(artists=[right]),
                    dict(title="Другое"), dict(artists=["Би-2", "Karaoke"])):
        assert choose(source, [dict(candidate, **changes)])[0] == "review"
    assert choose(source, [candidate, dict(candidate, id="3")])[0] == "ready"


def test_editions_and_credits():
    source = song(artists=["Muse", "Guest"])
    def selected(**changes):
        return choose(source, [dict(source, id="2", **changes)])[1]
    assert selected(version="из фильма «Матрица»") == "2"
    assert selected(version="из фильма «Матрица» Live") is None
    assert selected(version="feat. Guest") == "2"
    assert selected(version="feat. Another") is None
    assert selected(artists=["Muse", "Guest", "Matt"], ms=121000) == "2"
    assert selected(artists=["Muse", "Guest", "Matt"], ms=121001) is None
    assert selected(artists=["Matt", "Muse", "Guest"]) is None
    assert selected(version="15th Anniversary Remastered 2023 Edition") == "2"
    assert selected(version="Live Remastered 2011") is None
    assert choose(song(title="Луна - DJ Remix"), [song("2", version="DJ Remix")])[1] == "2"
    assert choose(song(), [song("2", version="DJ Remix")])[1] is None


@pytest.mark.parametrize("left,right", [
    (dict(title="Loshadka - d.v."), dict(title="Лошадка", version="d.v.")),
    (dict(title="Всё еще"), dict(title="Всё ещё")),
    (dict(artists=["Ólöf Arnalds"]), dict(artists=["Olof Arnalds"])),
    (dict(artists=["Peter Bjorn & John"]), dict(artists=["Peter Bjorn and John"])),
    (dict(artists=["#####"]), dict(artists=["#####"])),
    (dict(title="Changes - 2015 Remaster"), dict(title="Changes", version="2015 Remaster", ms=125000)),
    (dict(title="Changes - 2015 Remaster"), dict(title="Changes", version="2015 Remastered Version")),
])
def test_equivalent_metadata(left, right):
    a, b = song(**left), song("2", **right)
    assert choose(a, [b])[0] == "ready"
    assert choose(a, [dict(b, ms=130001)])[0] == "review"


def test_unapproved_or_different_editions():
    for version in ("из сериала «Топи»", "Original Soundtrack", "Single Version"):
        assert choose(song(), [song("2", version=version)])[0] == "review"
    assert choose(song(artists=["#####"]), [song("2", artists=["***"])])[0] == "review"
    assert choose(song(title="Май"), [song("2", title="Маи")])[0] == "review"
    assert choose(song(title="Luna"), [song("2", version="Live")])[0] == "review"
    assert choose(song(version="2012 Remaster"), [song("2", version="2015 Remastered")])[0] == "review"


def test_prefer_original_and_liked_edition():
    copies = [song("a", ms=124000), song("b", ms=120010), song("c", version="Remastered")]
    assert choose(song(), copies)[1] == "b"
    assert choose(song(), copies, {"a", "c"})[1] == "a"
    assert choose(song(), copies, {"c"})[1] == "b"
    assert choose(song(), [copies[2], song("d", ms=131000)])[1] is None
    assert choose(song(), [copies[2], song("d", available=False)])[1] == "c"


def test_duration_and_explicit_fallback():
    explicit = song("e", version="Explicit Version")
    long = song("l", ms=128000)
    assert choose(song(), [explicit])[1] == "e"
    assert choose(song(), [explicit, song("a")], {"e"})[1] == "a"
    assert choose(song(), [explicit, song("a", ms=135000)])[1] is None
    assert choose(song(), [explicit, long])[1] == "l"
    assert choose(song(), [long, song("b", ms=127000)])[1] is None
    assert choose(song(), [long, song("b", ms=121000)], {"l"})[1] == "b"
    assert choose(song(), [dict(long, version="Live")])[1] is None


def test_cover_filter_preserves_real_alternatives():
    for artist, version in [("Karaoke", ""), ("Band", "Tribute Version"),
                            ("Другой", "кавер"), ("Band", "Originally performed by Artist")]:
        cover = song("c", artists=[artist], version=version)
        candidate = song("b", artists=["Другое имя"])
        assert review_options(song(), [cover])[0] == []
        assert review_options(song(), [cover, candidate])[0] == [candidate]
    assert review_options(song(), [song("2", version="The xx cover")])[0]


def test_review_options():
    weak = song("2", title="Совсем другое")
    close = song("3", ms=123000)
    options, reason = review_options(song(), [weak, close])
    assert options == [close] and "3.0" in reason
    assert review_options(song(), [song("2", title="Luna")])[0]
    assert review_options(song(), [song("2", version="live")])[0]
    assert "изданий" in review_options(song(), [song("2"), song("3")])[1]
    assert choose(song(), [weak, close])[0] == "ready"


def test_preparation_categories(db, pair, вошедший):
    run = enqueue(db, pair, "preview")
    claim(db)
    run.created = now() - timedelta(seconds=120)
    run.stage, run.total, run.checked = "matching", 100, 25
    for sid, status, candidates in [
        ("1", "review", [song("a", title="Другое")]),
        ("2", "review", [song("b", ms=123000)]),
        ("3", "error", []),
        ("4", "error", []),
    ]:
        db.add(SyncItem(run=run.id, source=sid, track=song(sid, available=sid != "3"),
                        status=status, candidates=candidates))
    db.flush()
    info = вошедший.get(f"/sync/progress/{run.id}").json()
    assert info["counts"] == dict(missing=1, review=1, unavailable=1, error=1)
    assert info["eta"] in (6, 7)
    page = вошедший.get("/sync").text
    assert "Подготовка переноса" in page and "Осталось примерно" in page
    assert "Обновить вручную" not in page and "Без записи" not in page
    run.phase = "plan"
    db.flush()
    page = вошедший.get("/sync").text
    assert "разница 3.0 с" in page and "только слабые совпадения" in page
    assert db.get(SyncItem, (run.id, "1")).status == "review"


def test_closest_is_only_a_shortlist():
    candidates = [song(str(i), title="Другое") for i in range(6)]
    candidates += [song("7", title="Luna"), song("8", available=False), song("7", title="Luna")]
    results = closest(song(), candidates)
    assert results[0]["id"] == "7" and len(results) == 3
    assert all(t["available"] for t in results)


@pytest.mark.parametrize("weak", [True, False])
def test_manual_lookup(db, pair, вошедший, monkeypatch, weak):
    api = Fake()
    api.search = lambda t: [song("77", title="Другое")] if weak else []
    run = plan(db, pair, api)
    data = dict(rid=str(run.id), sid="1")
    raw = dict(id=99, title="Luna", artists=[{"name":"Пример"}], durationMs=121000)
    calls = []

    def request(method, url, **kwargs):
        calls.append((method, url, kwargs))
        result = [raw] if method == "POST" else {"tracks":{"results":[raw]}}
        return httpx.Response(200, json={"result": result}, request=httpx.Request(method, url))

    monkeypatch.setattr(httpx, "request", request)
    assert "Найти похожие" in вошедший.get("/sync").text
    assert вошедший.post("/sync/options", data=dict(data, rid=str(uuid4()))).status_code == 404
    page = вошедший.post("/sync/options", data=data)
    assert "Luna" in page.text and "разница 1.0 с" in page.text
    assert calls[0][2]["params"]["text"] == "Луна"
    assert db.get(SyncItem, (run.id, "1")).target is None
    assert вошедший.post("/sync/options", data=dict(data, query="Luna")).status_code == 200
    assert calls[-1][2]["params"]["text"] == "Luna"
    assert вошедший.post("/sync", data=dict(data, action="pick", choice="55")).status_code == 422
    result = вошедший.post("/sync", data=dict(data, action="pick", choice="99"))
    assert result.json()["selected"] == "Пример — Luna"
    assert not api.writes and run.phase == "plan"
    assert вошедший.post("/sync", data=dict(data, action="pick", choice="99")).status_code == 409
    run.phase = "apply"
    execute(db, claim(db), api)
    assert api.writes == ["99"]
