"""Сетевые адаптеры. Повторяем только чтение, включая POST /tracks."""

import time

import httpx

from .access import AccessUnusable
from .matching import latin


class ReadError(Exception):
    pass


def track(raw):
    return dict(
        id=str(raw.get("id") or ""),
        title=raw.get("name") or raw.get("title") or "",
        artists=[a["name"] for a in raw.get("artists") or [] if a and a.get("name")],
        version=raw.get("version") or "",
        ms=raw.get("duration_ms") or raw.get("durationMs"),
        available=not raw.get("is_local") and raw.get("available", raw.get("is_playable", True)),
    )


class Library:
    def __init__(self, http, spotify_token, yandex_token):
        self.http = http
        self.spotify_token = spotify_token
        self.yandex_token = yandex_token
        self.on_page = None

    def request(self, path, *, spotify=False, params=None, data=None, write=False):
        root = "https://api.spotify.com/v1" if spotify else "https://api.music.yandex.net"
        refreshed = False
        for attempt in range(5):
            token = (
                ("Bearer " + self.spotify_token(False))
                if spotify
                else ("OAuth " + self.yandex_token)
            )
            try:
                response = self.http.request(
                    "POST" if data else "GET",
                    root + path,
                    headers={"Authorization": token},
                    params=params,
                    data=data,
                )
            except httpx.TransportError:
                if write or attempt >= 3:
                    raise ReadError from None
                time.sleep(2**attempt)
                continue
            status = response.status_code
            if status in (401, 403):
                if spotify and status == 401 and not refreshed:
                    self.spotify_token(True)
                    refreshed = True
                    continue
                raise AccessUnusable()
            if status == 429 or status >= 500:
                if status == 429:
                    delay = response.headers.get("Retry-After", "")
                    time.sleep(int(delay) if delay.isdigit() else 60)
                if write or attempt >= 3:
                    raise ReadError
                if status != 429:
                    time.sleep(2**attempt)
                continue
            if not response.is_success:
                raise ReadError
            try:
                body = response.json()
                return body if spotify else body["result"]
            except (ValueError, KeyError, TypeError):
                raise ReadError from None
        raise ReadError

    def source(self):
        tracks = {}
        offset = 0
        while True:
            page = self.request("/me/tracks", spotify=True, params={"limit": 50, "offset": offset})
            for index, row in enumerate(page["items"], offset):
                item = track(row.get("track") or {})
                if not item["id"]:
                    item.update(id=f"unavailable:{index}", available=False)
                tracks[item["id"]] = item
            if self.on_page:
                self.on_page(offset + len(page["items"]), page.get("total"))
            if not page["next"]:
                return tracks
            if not page["items"]:
                raise ReadError
            offset += len(page["items"])

    def identify(self):
        account = self.request("/account/status")["account"]
        uid = account["uid"]
        self.display_name = account.get("displayName") or account.get("login") or f"ID {uid}"
        if not str(uid).isdigit() or int(uid) <= 0:
            raise AccessUnusable()
        self.path = f"/users/{uid}/likes/tracks"
        return str(uid)

    def liked(self):
        return {str(t["id"]) for t in self.request(self.path)["library"]["tracks"]}

    def catalog(self, ids):
        for i in range(0, len(ids), 50):
            for raw in self.request("/tracks", data={"track-ids": ids[i : i + 50]}):
                if raw:
                    yield track(raw)

    def search(self, item):
        query = " ".join([*item["artists"], item["title"]])
        for q in dict.fromkeys([query, latin(query)]):
            result = self.request("/search", params={"text": q, "type": "track", "page": 0})
            for raw in (result.get("tracks") or {}).get("results") or []:
                yield track(raw)

    def like(self, target):
        result = self.request(self.path + "/add-multiple", data={"track-ids": target}, write=True)
        if not isinstance(result, dict) or "revision" not in result:
            raise ReadError
