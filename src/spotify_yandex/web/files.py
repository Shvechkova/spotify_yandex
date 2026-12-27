"""Временная библиотека без входа в Spotify. Принимаем только отобранные поля."""
import json
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import func, select

from ..audience import check_form, event
from ..deps import SESSION_KEY, current_account, get_db
from ..models import Account, FileLibrary
from ..sync import busy, now
from .audience import render

router = APIRouter()


def parse_tracks(data):
    if not isinstance(data, list) or not 1 <= len(data) <= 5000:
        raise HTTPException(422, "Выбери от 1 до 5 000 треков.")
    result = []
    for row in data:
        if not isinstance(row, list) or len(row) != 2 or not all(
            isinstance(s, str) and 0 < len(s.strip()) <= 300 and s.isprintable() for s in row
        ):
            raise HTTPException(422, "Проверь названия треков и исполнителей.")
        title, artist = row
        result.append(dict(id=f"file:{len(result)}", title=title.strip(), artists=[artist.strip()],
                           version="", ms=None, available=True, from_file=True))
    return result


@router.get("/import")
def upload(request: Request, account=Depends(current_account)):
    return render(request, "import.html", logged_in=bool(account))


@router.post("/import")
async def start(request: Request, account=Depends(current_account), db=Depends(get_db)):
    check_form(request, request.headers.get("x-pulse-token", ""))
    if account:
        raise HTTPException(409, "Для отдельного переноса открой сайт в другом браузере.")
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > 950000:
            raise HTTPException(413, "Список слишком большой. Раздели его на части.")
        body.extend(chunk)
    try:
        tracks = parse_tracks(json.loads(body))
    except (ValueError, RecursionError):
        raise HTTPException(422, "Нужен список сохранённых треков.") from None
    if db.scalar(select(func.count()).select_from(FileLibrary)) >= 50:
        raise HTTPException(429, "Очередь заполнена. Попробуй позже.")
    guest = Account()
    db.add(guest)
    db.flush()
    db.add(FileLibrary(owner=guest.id, tracks=tracks, expires=now()+timedelta(days=1)))
    request.session[SESSION_KEY] = str(guest.id)
    event(db, request, "import")
    return {"count": len(tracks)}


@router.post("/import/delete")
def remove(request: Request, account=Depends(current_account), db=Depends(get_db)):
    if not account or not db.get(FileLibrary, account.id):
        raise HTTPException(404)
    if busy(db, account.id):
        raise HTTPException(409, "Дождись завершения переноса.")
    db.delete(account)
    request.session.pop(SESSION_KEY, None)
    return RedirectResponse("/", 303)
