from datetime import timedelta
from functools import lru_cache
from math import ceil
from types import SimpleNamespace
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..deps import get_db, get_source, require_account
from ..login import start_login
from ..library import track
from ..matching import closest, label, review_options
from ..models import Account, FileLibrary, SyncItem, SyncRun
from ..sync import ACTIVE, busy, connections, enqueue, items, now, settings_for

router = APIRouter(prefix="/sync")

NAMES = dict(
    preview="Подготовка переноса",
    auto="Синхронизация",
    apply="Перенос",
    done="Завершён",
    failed="Ошибка",
    plan="План",
    ready="Найдено",
    existing="Уже в Яндексе",
    review="Спорные совпадения",
    missing="Не найдено",
    unavailable="Недоступно в Spotify",
    error="Ошибки",
    added="Перенесён",
    revoked="Отозван",
    skip="Отклонён",
    gone="Снят в Spotify",
    pending="Результат неизвестен",
    retry="Повтор",
)


def back(run=None):
    return RedirectResponse(f"/sync?rid={run.id}" if run else "/sync", 303)


def display_item(item):
    status, candidates, reason = item.status, item.candidates, ""
    if status == "review":
        candidates, reason = review_options(item.track, candidates)
        if not candidates:
            status, reason = "missing", "поиск вернул только слабые совпадения"
    if status == "error" and not item.track.get("available", True):
        status = "unavailable"
    return SimpleNamespace(status=status, source=item.source, track=item.track,
                           candidates=candidates, target=item.target, reason=reason)


@lru_cache(maxsize=8)
def _classification_cache(run_id):
    # В пределах прогона исходный трек и выдача поиска неизменны.
    # Храним только категории, без метаданных треков и содержимого выдачи.
    return {}


def snapshot(db, run):
    counts = {}
    cache = _classification_cache(run.id)
    unknown = []
    selected = set()
    for sid, status, tid in db.execute(select(SyncItem.source, SyncItem.status, SyncItem.target).filter_by(run=run.id)):
        if status in ("ready", "retry") and tid:
            selected.add(tid)
        if status in ("review", "error"):
            status = cache.get((sid, status))
            if not status:
                unknown.append(sid)
                continue
        counts[status] = counts.get(status, 0) + 1
    if unknown:
        for item in db.scalars(select(SyncItem).filter_by(run=run.id).where(SyncItem.source.in_(unknown))):
            category = display_item(item).status
            cache[item.source, item.status] = category
            counts[category] = counts.get(category, 0) + 1
    stage = {
        "spotify": "Читаем лайки Spotify",
        "spotify_retry": "Повторяем подключение к Spotify",
        "yandex": "Проверяем библиотеку Яндекса",
        "matching": "Ищем совпадения",
        "recheck": "Сверяем изменения",
        "preparing": "Сверяем план с библиотекой",
        "writing": "Добавляем лайки в Яндекс Музыку",
    }.get(run.stage, "Подключаемся к сервисам")
    if not run.lease:
        stage = "В очереди"
    elif run.until and run.until <= now():
        stage = "Ждём возобновления обработки"
    checked = run.checked or 0
    if run.stage == "matching" and run.checked is None:
        checked = sum(counts.values())
    writing = run.stage == "writing"
    if run.phase in ("apply", "auto"):
        counts["remaining"] = max(0, run.total - checked) if writing and run.total else len(selected)
    current = run.message if writing and run.phase in ACTIVE else ""
    eta = None
    if (run.phase == "preview" and run.stage == "matching" and run.total
            and 0 < checked < run.total and run.lease and run.until and run.until > now()):
        elapsed = (now() - run.created).total_seconds()
        if checked >= 20 and elapsed >= 15:
            eta = max(1, ceil(elapsed * (run.total - checked) / checked / 60))
    return dict(stage=stage, counts=counts, total=run.total, checked=checked, eta=eta, current=current,
                active=run.phase in ACTIVE, percent=min(99, checked * 100 // run.total) if run.total else None)


@router.get("/progress/{rid}")
def progress(rid: UUID, account: Account = Depends(require_account), db: Session = Depends(get_db)):
    run = db.scalar(select(SyncRun).filter_by(id=rid, owner=account.id))
    if not run:
        raise HTTPException(404)
    return snapshot(db, run)


@router.get("")
def page(
    request: Request,
    rid: UUID | None = None,
    account: Account = Depends(require_account),
    db: Session = Depends(get_db),
):
    source, target, generation = connections(db, account.id)
    cfg = settings_for(db, account.id, generation)
    history = db.scalars(
        select(SyncRun).filter_by(owner=account.id).order_by(SyncRun.created.desc())
    ).all()
    run = next((r for r in history if r.id == rid), None) if rid else next(iter(history), None)
    if rid and not run:
        raise HTTPException(404)
    active = busy(db, account.id)
    return request.app.state.templates.TemplateResponse(
        request,
        "sync.html",
        dict(
            source=source,
            target=target,
            cfg=cfg,
            history=history,
            run=run,
            active=active,
            stats=snapshot(db, active) if active else None,
            rows=[display_item(i) for i in items(db, run)] if run and run != active else [],
            label=label,
            names=NAMES,
            editable=run
            and run.generation == generation
            and not active
            and run.phase not in ACTIVE,
        ),
    )


@router.post("/allow")
def allow(
    request: Request,
    account: Account = Depends(require_account),
    db: Session = Depends(get_db),
    source=Depends(get_source),
):
    connection = connections(db, account.id)[0]
    if not connection or isinstance(connection, FileLibrary):
        raise HTTPException(409)
    state = request.app.state
    url = start_login(
        db,
        source,
        state.settings,
        state.secret_box,
        connection.app_credential_id,
        library_owner=account.id,
    )
    return RedirectResponse(url, 303)


def lookup(request, target, path, params):
    token = request.app.state.secret_box.decrypt(target.access_token).reveal()
    try:
        post = path == "/tracks"
        response = httpx.request("POST" if post else "GET", "https://api.music.yandex.net" + path,
                                 data=params if post else None, params=None if post else params,
                                 headers={"Authorization": "OAuth " + token}, timeout=8)
        response.raise_for_status()
        return response.json()["result"]
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        raise HTTPException(502, "Яндекс не ответил. Попробуйте ещё раз.") from None


@router.post("/options")
def options(request: Request, rid: UUID = Form(), sid: str = Form(), query: str = Form("", max_length=300),
            account: Account = Depends(require_account), db: Session = Depends(get_db)):
    run = db.get(SyncRun, rid)
    if not run or run.owner != account.id:
        raise HTTPException(404)
    source, target, generation = connections(db, account.id)
    item = db.get(SyncItem, (rid, sid))
    if (not source or not target or not source.library_read or run.generation != generation
            or busy(db, account.id) or not item or display_item(item).status != "missing"):
        raise HTTPException(409)
    original = item.track
    query = query.strip() or original["title"]
    candidates = list(item.candidates)
    warning = ""
    try:
        data = lookup(request, target, "/search", {"text": query, "type": "track", "page": 0})
        found = [track(t) for t in (data.get("tracks") or {}).get("results") or [] if t]
        candidates = candidates + found if query == original["title"] else found
    except HTTPException as error:
        warning = error.detail
    return request.app.state.templates.TemplateResponse(request, "options.html", dict(
        choices=closest(original, candidates), label=label, warning=warning, query=query,
        rid=rid, sid=sid, original=original,
    ))


@router.post("")
def action(
    request: Request,
    action: str = Form(),
    rid: UUID | None = Form(None),
    minutes: int = Form(0),
    sid: str = Form(""),
    choice: str = Form(""),
    account: Account = Depends(require_account),
    db: Session = Depends(get_db),
):
    source, target, generation = connections(db, account.id)
    if not source or not target or not source.library_read:
        raise HTTPException(409)
    cfg = settings_for(db, account.id, generation)
    if action == "schedule" and isinstance(source, FileLibrary):
        raise HTTPException(409)
    if action == "schedule" and cfg.imported and minutes in (0, 15, 30, 60, 1440):
        cfg.minutes = minutes
        cfg.due = now() + timedelta(minutes=minutes) if minutes else None
        return back()
    active = busy(db, account.id)
    if active:
        return back(active)
    if action == "preview":
        return back(enqueue(db, cfg, action))
    run = db.get(SyncRun, rid) if rid else None
    if not run or run.owner != account.id or run.generation != generation or run.pair != cfg.pair:
        raise HTTPException(409)
    if action == "pick":
        item = db.get(SyncItem, (run.id, sid))
        if not item or display_item(item).status != "missing" or not choice.isascii() or not choice.isdigit():
            raise HTTPException(409)
        found = lookup(request, target, "/tracks", {"track-ids": choice})
        selected = next((track(t) for t in found if t and str(t.get("id")) == choice), None)
        if not selected or not selected["available"]:
            raise HTTPException(422)
        db.refresh(run, with_for_update=True)
        db.refresh(item)
        if busy(db, account.id) or display_item(item).status != "missing":
            raise HTTPException(409)
        item.candidates = [selected] + [t for t in item.candidates if t["id"] != choice]
        item.target, item.status, run.phase = choice, "ready", "plan"
        return {"selected": label(selected)}
    elif action == "choose":
        item = db.get(SyncItem, (run.id, sid))
        if not item or item.status not in ("ready", "review", "pending"):
            raise HTTPException(409)
        if choice == "skip":
            item.status = "skip"
        elif item.status == "pending" and choice == "retry":
            item.status = "retry"
        elif item.status != "pending" and choice in {c["id"] for c in display_item(item).candidates}:
            item.target, item.status = choice, "ready"
        else:
            raise HTTPException(422)
        if run.phase != "plan":
            run.phase = "plan"
    elif action == "confirm" and run.phase == "plan":
        run.phase = "apply"
        run.message = ""
        run.stage = run.total = run.checked = None
    else:
        raise HTTPException(409)
    return back(run)
