"""Оценка кандидатов без сетевых обращений."""

import re
import unicodedata
from difflib import SequenceMatcher

LAT = dict(
    zip(
        "абвгдеёжзийклмнопрстуфхцчшщъыьэюя",
        "a b v g d e yo zh z i y k l m n o p r s t u f kh ts ch sh shch _ y _ e yu ya".split(),
        strict=True,
    )
)


def norm(value):
    return " ".join(re.findall(r"\w+", unicodedata.normalize("NFKC", value).casefold()))


def latin(value):
    return "".join(LAT.get(c, c) for c in norm(value)).replace("_", "")


def label(t):
    return f"{', '.join(t['artists'])} — {t['title']} {t.get('version') or ''}".strip()


def key(t):
    return (
        norm(t["title"]),
        tuple(sorted(norm(a) or a.strip() for a in t["artists"])),
        norm(t.get("version") or ""),
    )


def unrelated_cover(track, candidate):
    source = key(track)[1]
    artists = key(candidate)[1]
    if same_artists(source, artists) or set(source).intersection(artists):
        return False
    return bool(re.search(
        r"\b(karaoke|караоке|tribute|трибьют|cover|кавер|originally performed by|in the style of)\b",
        norm(label(candidate)),
    ) and not re.search(r"\b(cover|кавер|tribute|karaoke|караоке|трибьют)\b", norm(label(track))))


def review_options(track, candidates):
    """Ранжирование для человека. Оно никогда не разрешает автоматическую запись."""
    title, artists, version = key(track)
    original = latin(title + " " + version)
    names = {latin(a) for a in artists if a}
    ranked = []
    for candidate in candidates:
        if unrelated_cover(track, candidate):
            continue
        other_title, other_artists, other_version = key(candidate)
        other = latin(other_title + " " + other_version)
        both = track.get("ms") and candidate.get("ms")
        delta = abs(track["ms"] - candidate["ms"]) if both else None
        same_artist = bool(names.intersection(latin(a) for a in other_artists))
        same_title = bool(title and latin(title) == latin(other_title))
        same_record = bool(original and original == other)
        close = delta is not None and delta <= 5000
        similar = min(len(original), len(other)) >= 5 and (
            SequenceMatcher(None, original, other).ratio() >= 0.84
        )
        if not ((same_artist and (same_title or same_record or similar))
                or (close and (same_record or same_title))):
            continue
        reasons = []
        if artists != other_artists:
            reasons.append("разные имена исполнителей")
        if title != other_title or version != other_version:
            reasons.append("различаются название или версия")
        if delta is None:
            reasons.append("не указана длительность")
        elif delta > 2000:
            reasons.append(f"разница {delta / 1000:.1f} с")
        priority = (not same_artist, not same_record, delta if both else float("inf"))
        ranked.append((priority, candidate, ", ".join(reasons) or "несколько похожих изданий"))
    ranked.sort(key=lambda row: row[0])
    return [row[1] for row in ranked], ranked[0][2] if ranked else ""


def closest(track, candidates):
    """Варианты для ручного выбора, включая слабые совпадения."""
    def similarity(a, b):
        return SequenceMatcher(None, latin(a), latin(b)).ratio() if a and b else 0

    def score(other):
        title = similarity(track["title"], other["title"])
        artist = max((similarity(a, b) for a in track["artists"] for b in other["artists"]), default=0)
        duration = 0
        if track.get("ms") and other.get("ms"):
            duration = max(0, 1 - abs(track["ms"] - other["ms"]) / 15000)
        return 6 * title + 3 * artist + duration

    pool = {t["id"]: t for t in candidates if t["id"] and t.get("available", True)}
    return sorted(pool.values(), key=score, reverse=True)[:3]


# Сценические имена, которые не получаются побуквенной транслитерацией.
ARTIST_NAMES = {
    "splean": "сплин",
    "psychea": "психея",
    "dolphin": "дельфин",
    "skryptonite": "скриптонит",
    "boombox": "бумбокс",
    "naik borzov": "найк борзов",
    "nochnye snaipery": "ночные снайперы",
    "roman mints": "роман минц",
    "husky": "хаски",
    "siuzanna": "сюзанна",
}


def artist_variants(name):
    if not name:
        return set()
    if re.search("[а-яё]", name):
        return {name, latin(name), latin(name.replace("х", "h"))} - {""}
    return {name, ARTIST_NAMES.get(name, name)}


def same_artists(left, right):
    if len(left) != len(right):
        return False
    remaining = list(right)
    for name in left:
        if name in remaining:
            remaining.remove(name)
            continue
        variants = artist_variants(name)
        matches = [other for other in remaining
                   if bool(re.search("[а-яё]", name)) != bool(re.search("[а-яё]", other))
                   and variants.intersection(artist_variants(other))]
        if len(matches) != 1:
            return False
        remaining.remove(matches[0])
    return True


def spelling(value):
    value = value.replace("&", " and ").casefold().replace("ё", "е")
    # Убираем диакритику только у латинских букв, чтобы не смешать й и и.
    return norm("".join(
        unicodedata.normalize("NFD", ch)[0] if "LATIN" in unicodedata.name(ch, "") else ch
        for ch in value
    )) or value.strip()


def match_kind(track, candidate):
    title, artists, version = key(track)
    other, names, edition = key(candidate)
    if not (title and other and artists and names and all(artists) and all(names)
            and track.get("ms") and candidate.get("ms")):
        return None
    delta = abs(candidate["ms"] - track["ms"])
    if delta > 5000:
        if delta <= 10000 and (title, artists, version) == (other, names, edition):
            return "long_delta"
        return None
    left = (title + " " + version).strip()
    right = (other + " " + edition).strip()
    if not same_artists(artists, names):
        if (delta <= 2000 and left == right
                and sorted(map(spelling, track["artists"])) == sorted(map(spelling, candidate["artists"]))):
            return "spelling"
        # Дополнительные участники допустимы только при том же основном исполнителе.
        if (delta <= 1000 and (title, version) == (other, edition)
                and norm(track["artists"][0]) == norm(candidate["artists"][0])
                and len(names) > len(artists) and set(artists) < set(names)):
            return "credits"
        return None
    if (title, version) == (other, edition):
        return "same"
    if left == right:
        return "format"
    if title == other and not version and edition in ("explicit", "explicit version"):
        return "explicit"
    if spelling(title) == spelling(other) and version == edition:
        return "spelling"
    if (bool(re.search("[а-яё]", title)) != bool(re.search("[а-яё]", other))
            and latin(left) and latin(left) == latin(right)):
        return "transliteration"
    suffix = r" ([0-9]{4}) remaster(?:ed)?(?: version)?$"
    if (re.search(suffix, left) and re.search(suffix, right)
            and re.sub(suffix, r" \1", left) == re.sub(suffix, r" \1", right)):
        return "same_remaster"
    if delta > 2000:
        return None
    if title != other or version:
        return None
    if re.fullmatch(r'из фильма «[^»]+»', (candidate.get("version") or "").strip(), re.I):
        return "film"
    if edition.startswith("feat ") and edition[5:] in names and len(names) > 1:
        return "feat"
    if re.fullmatch(r"(?:(?:[0-9]+th anniversary|[0-9]{4}) )?remaster(?:ed)?(?: [0-9]{4})?(?: edition)?", edition):
        return "remaster"
    return None


def best_match(track, candidates, liked=()):
    options = []
    original = False
    longer = set()
    for t in candidates:
        if not t.get("id") or not t.get("available", True):
            continue
        if key(t) == key(track):
            original = True
        kind = match_kind(track, t)
        if kind == "long_delta":
            longer.add(t["id"])
        if kind:
            priority = {"explicit": 3, "remaster": 2, "long_delta": 1}.get(kind, 0)
            options.append((priority, t["id"] not in liked,
                            abs(t["ms"] - track["ms"]), t["id"], kind))
    if not options:
        return None, None
    _, _, _, target, kind = min(options)
    if kind == "long_delta" and len(longer) != 1:
        return None, None
    if kind in ("explicit", "remaster") and original:
        return None, None
    return target, kind


def choose(track, candidates, liked=()):
    pool = {t["id"]: t for t in candidates if t["id"] and t.get("available", True)}
    query = latin(label(track))
    ranked = sorted(
        pool.values(),
        key=lambda t: SequenceMatcher(None, query, latin(label(t))).ratio(),
        reverse=True,
    )
    if track.get("from_file"):
        # В архиве нет длительности. При нескольких изданиях выбор остаётся за человеком.
        exact = [t for t in ranked if key(t) == key(track) and all(key(track)[1]) and key(track)[0]]
        target = next((t["id"] for t in exact if t["id"] in liked), None)
        if not target and len(exact) == 1:
            target = exact[0]["id"]
    else:
        target, _ = best_match(track, ranked, liked)
    if target:
        return "ready", target, ranked
    return ("review" if ranked else "missing"), None, ranked
