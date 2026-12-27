"""Запуск через python -m spotify_yandex.worker."""

import time

import httpx
from sqlalchemy.exc import SQLAlchemyError

from .access import AccessUnusable, ensure_source_access, mark_unusable, mark_used
from .app import create_app
from .audience import cleanup
from .library import Library, ReadError
from .models import SyncRun, SyncSettings
from .source.port import AccessDenied, AccessExpired, SourceUnavailable
from .sync import LostLease, claim, connections, execute, guard, now


def process(db, state, http):
    run = claim(db)
    if not run:
        return False
    lease, rid = run.lease, run.id
    try:
        guard(db, run, lease)
        source, target, _ = connections(db, run.owner)
        if target.expires_at and target.expires_at <= now():
            raise AccessUnusable()
        token = state.secret_box.decrypt(target.access_token).reveal()
        db.commit()

        def spotify_token(force):
            guard(db, run, lease)
            if force:
                mark_unusable(db, source)
            for attempt in range(3):
                try:
                    value = ensure_source_access(db, state.source, state.settings, state.secret_box, source)
                except SourceUnavailable as error:
                    if attempt == 2:
                        raise
                    run.stage = "spotify_retry"
                    db.commit()
                    print(f"Spotify retry {attempt + 1}: {type(error.__cause__).__name__}", flush=True)
                    time.sleep(2 ** attempt)
                    guard(db, run, lease)
                else:
                    if run.stage == "spotify_retry":
                        run.stage = "spotify"
                    db.commit()
                    return value.reveal()

        def on_page(checked, total):
            guard(db, run, lease)
            run.checked, run.total = checked, total
            db.commit()

        library = Library(http, spotify_token, token)
        library.on_page = on_page
        execute(db, run, library)
        mark_used(db, target)
        db.commit()
    except LostLease:
        db.rollback()
    except Exception as error:
        db.rollback()
        run = db.get(SyncRun, rid, with_for_update=True)
        if run and run.lease == lease:
            cfg = db.get(SyncSettings, run.owner, with_for_update=True)
            before_write = run.phase == "apply" and run.stage in ("spotify", "spotify_retry", "yandex")
            if isinstance(error, (AccessUnusable, AccessDenied, AccessExpired)):
                cfg.minutes, cfg.due = 0, None
                run.message = "Проверьте подключения и заново разрешите чтение Spotify."
            elif isinstance(error, SourceUnavailable) or (
                isinstance(error, ReadError) and run.stage in ("spotify", "spotify_retry")
            ):
                run.message = "Не удалось связаться со Spotify. Повторите попытку через минуту."
            elif isinstance(error, ReadError) and run.stage == "yandex":
                run.message = "Не удалось проверить лайки Яндекс Музыки. Попробуйте ещё раз."
            else:
                run.message = "Прогон прерван. Проверьте подключения и повторите."
            run.phase = "plan" if before_write else "failed"
            if before_write:
                run.message += " План сохранён. Лайки не добавлялись."
            run.lease = run.until = None
            db.commit()
            print(f"Прогон {rid}: {type(error).__name__}", flush=True)
    return True


def main():
    state = create_app().state
    next_cleanup = 0
    with httpx.Client(timeout=15) as http:
        while True:
            try:
                with state.session_factory() as db:
                    if time.monotonic() >= next_cleanup:
                        cleanup(db)
                        next_cleanup = time.monotonic() + 300
                    if process(db, state, http):
                        continue
            except SQLAlchemyError:
                print("Хранилище недоступно", flush=True)
            time.sleep(5)


if __name__ == "__main__":
    main()
