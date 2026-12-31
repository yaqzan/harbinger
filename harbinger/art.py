"""Cover art for the games on the page, cached on disk and served from our own server.

One row per sheet key in `game_art`. Sources, strictest first (every name match is exact on
`sheet.norm()`, so a sequel never borrows the original's cover):

1. your Steam library (`steam_game`, appid known)      -> Steam CDN
2. your PlayStation library (`psn_game.image_url`)      -> Sony's icon
   the appid `ratings.py` already found (`steam_rating`) -> Steam CDN
3. Steam store search, exact name                      -> Steam CDN
4. Microsoft Store search (Games), exact name           -> store icon
5. 3 and 4 again on the title minus its edition ("Premium Edition", "GOTY", ...)

Network runs only in `fetch()` (ingest and steam, never build) and is capped per run by
`[art] budget`; a miss is retried after `[art] retry_days`. Files live in `state/art/`, are named
by a hash of the key, and are shrunk with Pillow when it is installed (optional).
"""

from __future__ import annotations

import hashlib
import http.client
import io
import json
import re
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta

from . import STATE_DIR, progress
from .sheet import norm, strip_edition

ART_DIR = STATE_DIR / "art"
URL_PREFIX = "/art/"
FILE_RE = re.compile(r"^[0-9a-f]{16}\.(jpg|png)$")
STEAM_CDN = "https://cdn.cloudflare.steamstatic.com/steam/apps/{appid}/{name}"
STEAM_IMAGES = ("library_600x900.jpg", "header.jpg")   # portrait cover, then the wide banner
STEAM_DETAILS = "https://store.steampowered.com/api/appdetails?appids={appid}&filters=basic"
STEAM_SEARCH = "https://store.steampowered.com/api/storesearch/?term={q}&cc=us&l=en"
MS_SEARCH = ("https://displaycatalog.mp.microsoft.com/v7.0/productFamilies/autosuggest"
             "?market=US&languages=en-US&query={q}&productFamilyNames=games")
UA = "harbinger (github.com/yaqzan/harbinger)"
DEFAULTS = {"enabled": True, "budget": 150, "give_up": 3, "retry_days": 14, "max_px": 240, "pause_s": 0.2}

SCHEMA = """
CREATE TABLE IF NOT EXISTS game_art (
  key TEXT PRIMARY KEY, name TEXT NOT NULL,
  source TEXT,                    -- steam | psn | steam search | microsoft store
  file TEXT,                      -- name inside state/art/, NULL = looked and found nothing
  checked_at TEXT NOT NULL
);
"""


def settings(cfg: dict) -> dict:
    return {**DEFAULTS, **cfg.get("art", {})}


def file_for(key: str, ext: str) -> str:
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:16] + "." + ext


def clean(name: str) -> str:
    """The title a store knows: no "(2020)" release year or "(Game Preview)" tag."""
    return re.sub(r"\s*\((?:(?:19|20)\d\d|game preview|xbox game preview|preview)\)", "", name, flags=re.I).strip()


# ── network ────────────────────────────────────────────────────────────

def _get(url: str, timeout: int = 20) -> tuple[bytes, str]:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read(), r.headers.get("Content-Type", "")
    except http.client.HTTPException as e:  # an answer cut off half way is not an OSError and ended the whole ingest
        raise OSError(f"broken answer: {e!r}") from e


class CallFailed(Exception):
    """A store didn't answer (throttled, offline, not the API's answer): it says nothing about the game."""


def _ask(url: str, none=(400, 404, 410)) -> tuple[bytes, str] | None:
    """_get(), with None when the server says there is no such thing (the statuses in `none`)."""
    try:
        return _get(url)
    except (OSError, ValueError) as e:
        if isinstance(e, urllib.error.HTTPError) and e.code in none:
            return None
        raise CallFailed(f"{urllib.parse.urlsplit(url).netloc}: {e}") from e


def _image(url: str) -> tuple[bytes, str] | None:
    """The image at url as (bytes, extension), or None for anything that isn't a picture."""
    got = _ask(url, none=(400, 403, 404, 410))  # image hosts answer 403 for a file they don't have
    if not got:
        return None
    body, ctype = got
    ctype = ctype.split(";")[0].strip().lower()
    if not ctype.startswith("image/"):
        raise CallFailed(f"{urllib.parse.urlsplit(url).netloc}: sent {ctype or 'no type'} for a picture")
    if ctype not in ("image/jpeg", "image/png") or not body:
        return None
    return body, "png" if ctype == "image/png" else "jpg"


def _shrink(body: bytes, ext: str, max_px: int) -> tuple[bytes, str]:
    try:
        from PIL import Image
    except ImportError:
        return body, ext
    try:
        im = Image.open(io.BytesIO(body))
        im.thumbnail((max_px, max_px))
        out = io.BytesIO()
        if ext == "png" and im.mode in ("RGBA", "LA", "P"):
            im.save(out, "PNG", optimize=True)
            return out.getvalue(), "png"
        im.convert("RGB").save(out, "JPEG", quality=82, optimize=True)
        return out.getvalue(), "jpg"
    except Exception:  # a file Pillow can't read is still a picture the browser may
        return body, ext


def steam_art(appid: int) -> tuple[bytes, str] | None:
    for name in STEAM_IMAGES:
        got = _image(STEAM_CDN.format(appid=appid, name=name))
        if got:
            return got
    got = _ask(STEAM_DETAILS.format(appid=appid))  # newer apps keep art under a hashed path the fixed names don't reach
    if not got:
        return None
    try:
        url = (json.loads(got[0])[str(appid)].get("data") or {}).get("header_image") or ""
    except (ValueError, KeyError, TypeError, AttributeError) as e:  # Steam answers "null" when it is throttling
        raise CallFailed(f"appdetails: {e!r}") from e
    return _image(url) if url.startswith("https://") else None


def steam_search(name: str) -> int | None:
    """Appid of the Steam app whose name is exactly this title, None when Steam has none. Raises
    CallFailed when Steam didn't answer."""
    name = clean(name)
    body, _ = _ask(STEAM_SEARCH.format(q=urllib.parse.quote(name)), none=())
    try:
        items = json.loads(body)["items"]  # "none" is an empty list; no list means it didn't answer
    except (ValueError, KeyError, TypeError) as e:
        raise CallFailed(f"Steam search: {e!r}") from e
    want = norm(name)
    for it in items:
        if it.get("type") == "app" and norm(it.get("name") or "") == want:
            return int(it["id"])
    return None


def microsoft_art(name: str) -> tuple[bytes, str] | None:
    name = clean(name)
    body, _ = _ask(MS_SEARCH.format(q=urllib.parse.quote(name)), none=())
    try:
        groups = json.loads(body)["Results"]
    except (ValueError, KeyError, TypeError) as e:
        raise CallFailed(f"Microsoft search: {e!r}") from e
    want = norm(name)
    for grp in groups:
        for p in grp.get("Products", []):
            icon = p.get("Icon") or ""
            if norm(p.get("Title") or "") == want and icon:
                return _image("https:" + icon if icon.startswith("//") else icon)
    return None


# ── resolving ──────────────────────────────────────────────────────────

def _local_source(db: sqlite3.Connection, key: str) -> tuple[str, int | str] | None:
    """A source we already hold an id or url for: (kind, appid or image url)."""
    r = db.execute("SELECT appid FROM steam_game WHERE key = ? AND owned = 1 LIMIT 1", (key,)).fetchone()
    if r:
        return "steam", r[0]
    r = db.execute("SELECT image_url FROM psn_game WHERE key = ? AND present = 1 AND COALESCE(image_url, '') != ''"
                   " LIMIT 1", (key,)).fetchone()
    if r:
        return "psn", r[0]
    # the appid the ratings lookup already settled (same strict title rule, or a titles.toml alias)
    r = db.execute("SELECT appid FROM steam_rating WHERE key = ? AND appid IS NOT NULL", (key,)).fetchone()
    if r:
        return "steam", r[0]
    return None


def aliases(cfg: dict) -> dict[str, list[str]]:
    """{sheet key: [store titles]} from the [art] table of titles.toml."""
    return {norm(k): [v] if isinstance(v, str) else list(v) for k, v in cfg.get("titles", {}).get("art", {}).items()}


class Stores:
    """The stores as one run finds them: after `give_up` failed calls a store isn't asked again this run."""

    def __init__(self, give_up: int):
        self.give_up, self.failed, self.why = give_up, {}, ""

    def down(self) -> bool:
        return any(n >= self.give_up for n in self.failed.values())

    def ask(self, store: str, fn, *args):
        """(fn's answer, True), or (None, False) when the store is down or this call fails."""
        if self.failed.get(store, 0) >= self.give_up:
            return None, False
        try:
            return fn(*args), True
        except CallFailed as e:
            self.failed[store], self.why = self.failed.get(store, 0) + 1, str(e)
            return None, False


def resolve(db: sqlite3.Connection, key: str, name: str, names: list[str] | None, stores: Stores) -> tuple[str, bytes, str] | None:
    """(source, bytes, ext) for a game, or None when every source answered and none has it. A source that
    fails doesn't stop the next one; CallFailed is raised only when none of the others has it either.
    `names` are the titles the stores use for it when they differ from the sheet's."""
    sure = True

    def ask(store, fn, *args):
        nonlocal sure
        got, ok = stores.ask(store, fn, *args)
        sure = sure and ok
        return got

    local = _local_source(db, key)
    if local:
        got = ask(local[0], steam_art if local[0] == "steam" else _image, local[1])
        if got:
            return local[0], *got
    for n in names or [name]:
        appid = ask("steam", steam_search, n)
        if appid:
            got = ask("steam", steam_art, appid)
            if got:
                return "steam search", *got
        got = ask("microsoft", microsoft_art, n)
        if got:
            return "microsoft store", *got
    # last try: the same game without its edition ("Battlefield 4: Premium Edition" -> "battlefield 4");
    # a sequel number is never touched, so a sequel still never borrows the original's cover
    for n in names or [name]:
        base = strip_edition(norm(clean(n)))
        if base and base != norm(clean(n)):
            appid = ask("steam", steam_search, base)
            got = ask("steam", steam_art, appid) if appid else ask("microsoft", microsoft_art, base)
            if got:
                return ("steam search" if appid else "microsoft store"), *got
    if not sure:
        raise CallFailed(stores.why)
    return None


def fetch(db: sqlite3.Connection, wanted: dict[str, str], cfg: dict, now: datetime | None = None) -> str:
    """Look up art for `wanted` ({key: name}, most important first) that isn't cached yet.
    At most [art] budget lookups a run. A game whose stores didn't all
    answer is left unrecorded, to be asked again. When a store gave out or nothing got through, covers cool
    down like the scores do; that cooldown is their own, so a dead search never holds up the scores."""
    from . import ratings  # it imports this module
    s = settings(cfg)
    if not s["enabled"]:
        return "art: disabled"
    now = now or datetime.now()
    rs = ratings.settings(cfg)
    until = max(filter(None, (ratings.cooldown_until(db), ratings.cooldown_until(db, "art_"))), default=None)
    if rs["respect_cooldown"] and until and until > now:
        return f"art: cooling down until {until:%H:%M}"
    ART_DIR.mkdir(parents=True, exist_ok=True)
    cached = {k: (f, at) for k, f, at in db.execute("SELECT key, file, checked_at FROM game_art")}
    retry_before = (now - timedelta(days=s["retry_days"])).isoformat(timespec="seconds")
    todo = [(k, n) for k, n in wanted.items()
            if k not in cached or (cached[k][0] is None and cached[k][1] < retry_before)
            or (cached[k][0] and not (ART_DIR / cached[k][0]).exists())]
    alias = aliases(cfg)
    got = miss = failed = 0
    stores = Stores(s["give_up"])
    batch = todo[: s["budget"]]
    for i, (key, name) in enumerate(batch):
        if i and i % 25 == 0:
            progress(f"covers: {i} of {len(batch)}")
        try:
            found = resolve(db, key, name, alias.get(key) or alias.get(norm(name)), stores)
        except CallFailed:
            failed += 1
            time.sleep(s["pause_s"])
            continue
        if found:
            source, body, ext = found
            body, ext = _shrink(body, ext, s["max_px"])
            fname = file_for(key, ext)
            (ART_DIR / fname).write_bytes(body)
            row = (key, name, source, fname)
            got += 1
        else:
            row = (key, name, None, None)
            miss += 1
        db.execute("INSERT OR REPLACE INTO game_art (key, name, source, file, checked_at) VALUES (?, ?, ?, ?, ?)",
                   (*row, now.isoformat(timespec="seconds")))
        db.commit()
        time.sleep(s["pause_s"])
    if got or miss:
        ratings.end_back_off(db, "art_")
    if stores.down() or (failed and not got and not miss):
        ratings.back_off(db, now, rs, "art_")
    left = len(todo) - got - miss
    return f"art: {got} found, {miss} missing" + (f", {failed} unanswered ({stores.why})" if failed else "") + (f", {left} left for the next run" if left else "")


def load(db: sqlite3.Connection) -> dict[str, str]:
    """{key: "/art/<file>"} for every game whose picture is on disk."""
    return {k: URL_PREFIX + f for k, f in db.execute("SELECT key, file FROM game_art WHERE file IS NOT NULL")
            if FILE_RE.match(f) and (ART_DIR / f).exists()}


def wanted(data: dict) -> dict[str, str]:
    """Every game the page shows, keyed by sheet key, in the order the page cares about them."""
    out: dict[str, str] = {}
    for section in ("confirmed", "queue", "watchlist", "owned"):
        for r in data.get(section, []):
            key = r.get("key") or norm(r["game"])
            out.setdefault(key, r["game"])
    one = data.get("one_service", {})
    # soonest exit first, dimmed backups included: the shelf shows them side by side
    for r in sorted(one.get("rows", []) + one.get("backups", []), key=lambda r: r.get("wave") or "9999"):
        out.setdefault(r.get("key") or norm(r["game"]), r["game"])
    # the library page, after everything that can leave soon
    for r in sorted(data.get("library", []), key=lambda r: -(r.get("mc") or 0)):
        out.setdefault(r["key"], r["game"])
    for r in data.get("added", []):
        out.setdefault(r["key"], r["game"])
    return out


def rows(data: dict) -> list[dict]:
    """Every game row the page can show a cover or trailer on."""
    out = [r for s in ("confirmed", "queue", "watchlist", "owned") for r in data.get(s, [])]
    one = data.get("one_service", {})
    return out + one.get("rows", []) + one.get("backups", []) + data.get("library", []) + data.get("added", [])


def attach(data: dict, art: dict[str, str]) -> None:
    """Put `art` on every row whose game has a picture."""
    for r in rows(data):
        url = art.get(r.get("key") or norm(r["game"]))
        if url:
            r["art"] = url
