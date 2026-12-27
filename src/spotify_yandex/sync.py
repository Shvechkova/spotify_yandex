"""Один активный прогон на владельца. Сетевые вызовы вне блокировки очереди."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from .access import AccessUnusable
from .library import ReadError
from .matching import best_match, choose, key, label, review_options
from .models import (
    Connection,
    FileLibrary,
    MatchCache,
    Service,
    SyncItem,
    SyncRecord,
    SyncRun,
    SyncSettings,
)

ACTIVE = ("preview", "auto", "apply")
DONE = ("added", "existing", "revoked")


def now():
    return datetime.now(UTC)


def connections(db, owner):
    sides = {
        c.service: c
        for c in db.scalars(
            select(Connection).filter_by(account_id=owner).execution_options(populate_existing=True)
        )
    }
    source, target = sides.get(Service.SOURCE), sides.get(Service.TARGET)
    if source is None:
        source = db.get(FileLibrary, owner)
    generation = (
        f"{source.id}/{target.id}/{target.granted_at.isoformat()}" if source and target else ""
    )
    return source, target, generation


def settings_for(db, owner, generation):
    db.execute(
        insert(SyncSettings).values(owner=owner, generation=generation).on_conflict_do_nothing()
    )
    cfg = db.get(SyncSettings, owner, with_for_update=True, populate_existing=True)
    if cfg.generation != generation:
        cfg.generation, cfg.pair, cfg.imported = generation, None, False
        cfg.minutes, cfg.due = 0, None
    return cfg


def busy(db, owner):
    return db.scalar(select(SyncRun).filter_by(owner=owner).where(SyncRun.phase.in_(ACTIVE)))


def enqueue(db, cfg, phase):
    if busy(db, cfg.owner):
        return None
    run = SyncRun(owner=cfg.owner, generation=cfg.generation, pair=cfg.pair, phase=phase)
    db.add(run)
    db.flush()
    return run


def claim(db):
    instant = now()
    cfg = db.scalar(
        select(SyncSettings)
        .where(SyncSettings.due <= instant)
        .order_by(SyncSettings.due)
        .with_for_update(skip_locked=True)
        .limit(1)
    )
    if cfg:
        enqueue(db, cfg, "auto")
        cfg.due = instant + timedelta(minutes=cfg.minutes)
    run = db.scalar(
        select(SyncRun)
        .where(SyncRun.phase.in_(ACTIVE), SyncRun.until.is_(None) | (SyncRun.until <= instant))
        .order_by(SyncRun.created)
        .with_for_update(skip_locked=True)
        .limit(1)
    )
    if run:
        run.lease, run.until = uuid4(), instant + timedelta(minutes=3)
    db.commit()
    return run


class LostLease(Exception):
    pass


def guard(db, run, lease):
    db.refresh(run, with_for_update=True)
    if not lease or run.lease != lease or not run.until or run.until <= now():
        raise LostLease
    source, target, generation = connections(db, run.owner)
    if (
        generation != run.generation
        or not source
        or not source.library_read
        or not target
        or (target.expires_at and target.expires_at <= now())
    ):
        raise AccessUnusable()
    run.until = now() + timedelta(minutes=3)


def items(db, run):
    return db.scalars(select(SyncItem).filter_by(run=run.id)).all()


def checkpoint(db, run, lease, stage, total=None):
    guard(db, run, lease)
    run.stage, run.total, run.checked = stage, total, 0
    db.commit()


def progress(db, run, lease, stage, rows):
    checkpoint(db, run, lease, stage, len(rows))
    for index, row in enumerate(rows, 1):
        yield row
        # Пропущенные позиции тоже проверены. Не открываем транзакцию на каждую.
        if index % 100 == 0:
            guard(db, run, lease)
            run.checked = index
            db.commit()


def prepare(db, run, api, lease, tracks, liked):
    # Загрузка метаданных лайков нужна только при первом импорте.
    existing = {}
    if run.phase == "preview" and not db.get(SyncSettings, run.owner).imported:
        for t in api.catalog(sorted(liked)):
            existing.setdefault(key(t), []).append(t)
    history = {
        r.source: r
        for r in db.scalars(select(SyncRecord).filter_by(owner=run.owner, pair=run.pair))
    }
    for index, track in enumerate(progress(db, run, lease, "matching", tracks.values()), 1):
        sid = track["id"]
        record = history.get(sid)
        if record and record.status in DONE:
            if record.target not in liked:
                if record.status != "revoked":
                    record.status = "revoked"
                    if not db.get(SyncItem, (run.id, sid)):
                        db.add(
                            SyncItem(
                                run=run.id,
                                source=sid,
                                track=track,
                                target=record.target,
                                status="revoked",
                            )
                        )
            continue
        if record and record.status == "pending":
            if record.target in liked:
                record.status = "existing"
            elif run.phase == "preview" and not db.get(SyncItem, (run.id, sid)):
                db.add(
                    SyncItem(
                        run=run.id, source=sid, track=track, target=record.target, status="pending"
                    )
                )
            continue
        if record and (
            record.status == "skip"
            or (record.status == "review" and run.phase == "auto")
            or (record.retry_at and record.retry_at > now())
        ):
            continue
        if db.get(SyncItem, (run.id, sid)):
            continue
        item = SyncItem(run=run.id, source=sid, track=track, status="error")
        try:
            if track.get("available", True):
                imported = track.get("from_file")
                cached = None if imported else db.get(MatchCache, sid)
                candidates = existing.get(key(track), [])
                if not candidates and cached:
                    candidates = list(api.catalog([cached.target]))
                # Кэш может указывать на ремастер. Проверяем, не появился ли оригинал.
                if best_match(track, existing.get(key(track), []), liked)[1] != "same":
                    candidates = [*candidates, *api.search(track)]
                item.status, item.target, item.candidates = choose(track, candidates, liked)
                if item.status == "ready":
                    if not imported:
                        db.execute(
                            insert(MatchCache)
                            .values(source=sid, target=item.target)
                            .on_conflict_do_nothing()
                        )
                    if item.target in liked:
                        item.status = "existing"
        except ReadError:
            item.status = "error"
        guard(db, run, lease)
        run.checked = index
        db.add(item)
        if item.status == "missing":
            db.merge(
                SyncRecord(
                    owner=run.owner,
                    pair=run.pair,
                    source=sid,
                    status="missing",
                    retry_at=now() + timedelta(days=7),
                )
            )
        db.commit()


def apply_items(db, run, api, lease, tracks, liked):
    records = {
        r.source: r
        for r in db.scalars(select(SyncRecord).filter_by(owner=run.owner, pair=run.pair))
    }
    known = {r.target for r in records.values() if r.status in DONE}
    pending = {r.target for r in records.values() if r.status == "pending"}
    rows = items(db, run)
    remaining = {i.target for i in rows if i.status in ("ready", "retry") and i.target}
    total = len(remaining)
    checkpoint(db, run, lease, "preparing")
    # Сначала сверяем историю. В прогресс записи входят только выбранные треки без дублей.
    rows.sort(key=lambda i: i.status in ("ready", "retry"))
    for item in rows:
        if item.status not in ("ready", "existing", "skip", "pending", "review", "retry"):
            continue
        guard(db, run, lease)
        sid, tid = item.source, item.target
        if item.status in ("ready", "retry") and tid in remaining:
            run.stage, run.total, run.checked = "writing", total, total - len(remaining)
            run.message = label(item.track)
            remaining.remove(tid)
        previous = records.get(sid)
        if previous and previous.status in (*DONE, "skip"):
            item.status = previous.status
            db.commit()
            continue
        if previous and previous.status == "pending" and item.status not in ("retry", "skip"):
            item.target = previous.target
            item.status = previous.status = "existing" if previous.target in liked else "pending"
            db.commit()
            continue
        if sid not in tracks:
            item.status = "gone"
            if previous and previous.status == "review":
                db.delete(previous)
            db.commit()
            continue
        record = previous or SyncRecord(owner=run.owner, pair=run.pair, source=sid, status="error")
        record.target, record.retry_at = tid, None
        db.add(record)
        if item.status == "review" and not review_options(item.track, item.candidates)[0]:
            record.status = "missing"
            record.retry_at = now() + timedelta(days=7)
        elif item.status in ("skip", "review"):
            record.status = item.status
        elif tid in liked:
            item.status = record.status = "existing"
        elif item.status == "existing" or tid in known:
            item.status = record.status = "revoked"
        elif item.status == "pending" or (tid in pending and item.status != "retry"):
            item.status = record.status = "pending"
        else:
            db.commit()
            try:
                available = any(t["id"] == tid and t["available"] for t in api.catalog([tid]))
            except ReadError:
                available = False
            if not available:
                guard(db, run, lease)
                item.status = record.status = "error"
                db.commit()
                continue
            guard(db, run, lease)
            item.status = record.status = "pending"
            pending.add(tid)
            db.commit()  # намерение должно пережить потерю ответа
            try:
                api.like(tid)
            except ReadError:
                continue
            guard(db, run, lease)
            item.status = record.status = "added"
            known.add(tid)
            liked.add(tid)
        db.commit()


def execute(db, run, api):
    lease = run.lease
    uid = api.identify()
    guard(db, run, lease)
    source, target, _ = connections(db, run.owner)
    pair = f"{source.external_account_id}/{uid}"
    if run.pair and run.pair != pair:
        raise AccessUnusable()
    run.pair = pair
    target.display_name = getattr(api, "display_name", None) or f"ID {uid}"
    run.stage, run.total, run.checked = "spotify", None, 0
    run.message = ""
    db.commit()
    tracks = ({t["id"]: t for t in source.tracks}
              if isinstance(source, FileLibrary) else api.source())
    checkpoint(db, run, lease, "yandex")
    liked = api.liked()
    if run.phase in ("preview", "auto"):
        prepare(db, run, api, lease, tracks, liked)
    if run.phase != "preview":
        if run.phase == "auto":
            checkpoint(db, run, lease, "recheck")
            tracks, liked = api.source(), api.liked()
        apply_items(db, run, api, lease, tracks, liked)
    guard(db, run, lease)
    cfg = db.get(SyncSettings, run.owner, with_for_update=True, populate_existing=True)
    if cfg.generation != run.generation:
        raise AccessUnusable()
    cfg.pair = pair
    if run.phase != "preview":
        cfg.imported = True
    run.phase = "plan" if run.phase == "preview" else "done"
    run.message = ""
    run.checked = run.total
    run.until = run.lease = None
    db.commit()
