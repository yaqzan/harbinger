"""py -3.11 -m harbinger ingest|steam|build|show|titles|changes|played|serve

ingest   import the sheets (Game Pass, PS Plus), refresh the forecast (claude subagent), sync Steam, rebuild, snapshot
steam    sync Steam and PSN into the database and rebuild from the imported sheets
build    rebuild data.json from the database (after a config.toml or titles.toml change)
show     print the current summary
titles   re-match titles across sources and list the weak matches and near misses
changes  what the last sheet imports changed (--game narrows it)
played   re-read your played notes and rebuild; `played "Title" played|playing|dropped|unplayed|auto` marks one
serve    the public page on 127.0.0.1:5006 (--port for another one)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from datetime import date, datetime

from . import ADDED_FILE, LIBRARY_FILE, OUTPUT_FILE, STATE_DIR, load_config, progress, store
from . import added as added_mod
from . import library as library_mod
from . import ratings as ratings_mod
from . import taste as taste_mod
from . import art as art_mod
from . import forecast as fc_mod
from . import played as played_mod
from . import plus
from . import psn as psn_mod
from . import sheet as sheet_mod
from . import steam as steam_mod
from . import titles as titles_mod
from .build import alerts_due, arrival_alert, assemble, leaver_alert, new_leavers, queue_alert
from .schedule import ingest_due
from .serve import PORT, serve


def _wanted(data: dict) -> set[str]:
    return {r["key"] for r in data["confirmed"] + data["watchlist"]} | {sheet_mod.norm(r["game"]) for r in data["queue"]}


def _apply_deltas(data: dict, base_at: str | None, base: dict) -> None:
    data["sources"]["baseline"] = base_at
    for r in data["watchlist"]:
        prev = base.get(r["key"])
        if not base_at:
            r["delta"] = None
        elif prev is None or prev[1] != r["wave"]:
            r["delta"] = "new"
        else:
            r["delta"] = round((r["p"] - prev[0]) * 100)


def _ps(db, cfg: dict) -> dict | None:
    """Your PS Plus tier's catalogue, or None when the tier is "none" or no PS sheet is imported."""
    tier = str(cfg.get("playstation", {}).get("tier", "none")).lower()
    if plus.TIERS.get(tier, 0) == 0:
        return None
    tabs, fetched = sheet_mod.load_rows(db, "playstation")
    if not fetched:
        return None
    kw = dict(first_party=plus.first_party(cfg), hide_vr=not cfg["playstation"].get("vr", False),
              vr_only=plus.vr_only(cfg))
    games = plus.catalogue(tabs, tier, **kw)
    # every tier, for the library's tier breakdown; the board uses only yours
    every = games if tier == "premium" else plus.catalogue(tabs, "premium", **kw)
    return {"games": games, "all": every, "fetched": fetched, "tier": tier.title()}


def paced(cfg: dict, *, backfill: bool = False, fill: bool = False) -> dict:
    """cfg with the cover and rating fetches set for a backfill (every miss now, no cap, cooldown
    ignored) or a fill (small batches, one call a second, so the hourly task never trips Steam)."""
    over = {}
    if backfill:
        over = {"art": {"retry_days": 0, "budget": 100000},
                "ratings": {"retry_days": 0, "budget": 100000, "respect_cooldown": False}}
    elif fill:
        over = {"art": {"budget": 40, "pause_s": 1.0}, "ratings": {"budget": 120, "pause_s": 1.0}}
    return {**cfg, **{k: {**cfg.get(k, {}), **v} for k, v in over.items()}}


def run(kind: str, *, fetch: bool, refresh_forecast: bool, sync_steam: bool, today: date | None = None,
        backfill: bool = False, fill: bool = False) -> dict:
    cfg = paced(load_config(), backfill=backfill, fill=fill)
    STATE_DIR.mkdir(exist_ok=True)
    today = today or date.today()
    notes = []
    db = store.connect()
    if fetch:
        progress("downloading the spreadsheets")
        notes.append(sheet_mod.ingest(db, cfg))
        if sheet_mod.sheet_id(cfg, "playstation"):
            notes.append(sheet_mod.ingest(db, cfg, "playstation"))
    sh = sheet_mod.load(db, cfg)
    ps = _ps(db, cfg)
    as_of = datetime.fromisoformat(sh.fetched).date()
    from .model import next_waves
    if refresh_forecast:
        fc, note = fc_mod.refresh(today, next_waves(today, cfg["waves"]["horizon"]))
        notes.append(note)
    else:
        fc = fc_mod.load()
    if sync_steam:
        progress("syncing Steam and PlayStation, if connected")
        # Achievements for what the page shows plus every played Steam game still on Game Pass
        draft = assemble(cfg, sh, fc, {"games": {}}, today, as_of)
        keys = _wanted(draft) | {g.key for g in sh.games if g.status in ("Active", "Leaving Soon")}
        match = titles_mod.Matcher((g.key for g in sh.games), cfg.get("titles"), sh.out_of_scope)
        notes.append(steam_mod.sync(db, cfg, lambda name: match.key(name, loose=False) in keys))
        note, outcome = psn_mod.sync(db, cfg)
        if note:
            notes.append(note)
        last = db.execute("SELECT at FROM psn_sync ORDER BY id DESC LIMIT 1").fetchone()
        pushed = psn_mod.alert(outcome, last[0] if last else None,
                               _pharos(cfg) if cfg.get("push", {}).get("enabled", True) else None)
        if pushed:
            notes.append(pushed)
    if sync_steam or kind == "played":
        if note := played_mod.import_notes(db, cfg):
            notes.append(note)
    notes.append(titles_mod.reconcile(db, sh, fc, cfg, ps["games"] if ps else ()))
    arrived = store.arrivals(db, cfg["alerts"]["arrival_days"]) if kind == "ingest" and cfg["alerts"]["arrivals"] else []
    data = assemble(cfg, sh, fc, steam_mod.load(db), today, as_of, ps, psn_mod.load(db, cfg), arrived,
                    sheet_mod.scores(db), played_mod.load(db, cfg),
                    {s: sheet_mod.load_rows(db, s)[0] for s in ("xbox", "playstation")})
    before = db.total_changes
    if sync_steam or fill:  # network lookups only on ingest, steam and fill; build shows what is already cached
        progress("getting covers")
        notes.append(art_mod.fetch(db, art_mod.wanted(data), cfg))
    art_mod.attach(data, art_mod.load(db))
    if sync_steam or fill:
        known = {r["key"] for r in data["library"]}  # plus the dated arrivals no catalogue holds yet
        coming = [r for r in data["added"] if r["key"] not in known]
        progress("getting scores and trailers")
        notes.append(ratings_mod.fetch(db, ratings_mod.wanted(data["library"] + coming), cfg))
        if pushed := ratings_mod.alert(db, cfg, _pharos(cfg) if cfg.get("push", {}).get("enabled", True) else None):
            notes.append(pushed)
    if fill and db.total_changes == before:  # nothing was due: leave the published files and the run log alone
        data["notes"] = notes
        return data
    rated = ratings_mod.load(db, ratings_mod.settings(cfg)["min_reviews"])
    ratings_mod.attach(data["library"], rated)
    ratings_mod.attach(data["added"], rated)
    ratings_mod.attach_trailers(data, ratings_mod.trailers(db))
    data["taste"] = taste_mod.attach(data["library"], cfg)  # needs the Steam scores above
    library_mod.annotate(data["one_service"], data["library"])
    added_mod.annotate(data["added"], data["library"])
    base_at, base = store.baseline(db, kind)
    _apply_deltas(data, base_at, base)
    # what the push alerts on: verified leavers the previous ingest didn't have
    data["new_confirmed"] = [r for r in new_leavers(data["confirmed"], store.confirmed_keys(db), data["beaten"])
                             if (r["key"], r["wave"]) not in store.leavers_sent(db)] if kind == "ingest" else []
    # queued games whose heads-up or start push is due (marked sent only once Pharos delivers it)
    data["queue_alerts"] = (alerts_due(data["queue"], today, cfg, store.alerts_sent(db),
                                       {r["key"] for r in data["new_confirmed"]}) if kind == "ingest" else [])
    rows = ([{"game": r["game"], "key": r["key"], "list": "confirmed", "wave": r["wave"], "hours": r["hours"],
              "owned": int(r["owned"])} for r in data["confirmed"] if r["verified"]] +
            [{"game": r["game"], "key": r["key"], "list": "watchlist", "wave": r["wave"], "cohort": r["cohort"],
              "p": r["p"], "band": r["band"], "hours": r["hours"], "urgency": r["urgency"], "owned": int(r["owned"])}
             for r in data["watchlist"]])
    store.record(db, kind, as_of.isoformat(), "; ".join(notes), rows)
    data["history"] = store.history(db)
    data["generated_at"] = datetime.now().isoformat(timespec="seconds")
    data["notes"] = notes
    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    # the library is its own file: the leaving page doesn't need to download it
    lib = data.pop("library")
    unmatched = data.pop("played_unmatched")  # your notes' titles: printed by `played`, never published
    recent = data.pop("added")  # its own file too, for /added
    for path, body, indent in ((LIBRARY_FILE, {"generated_at": data["generated_at"], "ps_tier": data["one_service"]["ps_tier"],
                                               "gp_tier": data["sources"]["gp_tier"].title(),
                                               "play": data["play"], "taste": data["taste"], "rows": lib}, None),
                               (ADDED_FILE, {"generated_at": data["generated_at"], "months": cfg["added"]["months"],
                                             "taste": data["taste"], "rows": recent}, None), (OUTPUT_FILE, data, 1)):
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(body, indent=indent, separators=(",", ":") if indent is None else None), encoding="utf-8")
        tmp.replace(path)
    data["played_unmatched"] = unmatched
    data["gaps"] = _gaps(lib)  # printed by --backfill, never published
    return data


def _pharos(cfg: dict):
    """Pharos if it's installed or sits next to this repo; None means no pushes."""
    try:
        import pharos
        return pharos
    except ImportError:
        pass
    from . import ROOT
    where = cfg.get("push", {}).get("dir") or str(ROOT.parent / "Pharos")
    if (Path(where) / "pharos").is_dir():
        sys.path.insert(0, where)
        import pharos
        return pharos
    return None


def push(data: dict, cfg: dict) -> str:
    """Alert the phone via Pharos: newly confirmed leavers, queued games to start soon, and new
    Game Pass Premium / PS Plus arrivals (one push each). Quiet when there's none."""
    p = cfg.get("push", {})
    if not p.get("enabled", True):
        return "push disabled in config"
    new, due, arrived = data.get("new_confirmed", []), data.get("queue_alerts", []), data.get("arrivals", [])
    if not new and not due and not arrived:
        return "push: nothing new"
    pharos = _pharos(cfg)
    if pharos is None:
        return "push skipped: Pharos not found"
    today = date.fromisoformat(data["today"])
    link = {"url": p["url"], "url_title": "Open the radar"} if p.get("url") else {}
    added_link = {"url": p["url"].rstrip("/") + "/added", "url_title": "See what was added"} if p.get("url") else {}
    out = []
    if new:
        result = pharos.send(*leaver_alert(new, today), source="harbinger", channel="digest", **link)
        if pharos.delivered(result.status):
            store.mark_leavers(store.connect(), new)
        out.append(f"leavers {result.status}")
    if due:
        result = pharos.send(*queue_alert(due, today), source="harbinger", channel="digest", **link)
        if pharos.delivered(result.status):  # sent or muted: latch, so a mute doesn't pile up retries
            store.mark_alerts(store.connect(), due)
        out.append(f"queue {result.status}")
    if arrived:
        result = pharos.send(*arrival_alert(arrived), source="harbinger", channel="digest", **added_link)
        if pharos.delivered(result.status):
            store.mark_arrivals(store.connect(), arrived)
        out.append(f"arrivals {result.status}")
    return "push: " + ", ".join(out)


def _due(cfg: dict, today: date) -> tuple[bool, str]:
    """For `ingest --if-due`: has today had an ingest, and is a leaving list still expected?"""
    from .model import next_waves
    db = store.connect()
    ran = db.execute("SELECT 1 FROM runs WHERE kind = 'ingest' AND substr(at, 1, 10) = ?",
                     (today.isoformat(),)).fetchone() is not None
    announced = set()
    if OUTPUT_FILE.exists():
        data = json.loads(OUTPUT_FILE.read_text(encoding="utf-8"))
        announced = {date.fromisoformat(r["wave"]) for r in data["confirmed"] if r["verified"]}
    w = cfg["waves"]
    return ingest_due(today, next_waves(today, w["horizon"]), announced, ran, w["notice_window"])


def _changes(game: str | None, imports: int = 5) -> int:
    db = store.connect()
    q = ("SELECT i.fetched_at, c.service || ' ' || c.tab, c.title, c.kind, c.field, c.old, c.new FROM sheet_change c"
         " JOIN sheet_import i ON i.id = c.import_id WHERE c.import_id IN"
         " (SELECT id FROM sheet_import ORDER BY id DESC LIMIT ?)")
    args: list = [imports]
    if game:
        q += " AND c.key = ?"
        args.append(sheet_mod.norm(game))
    rows = db.execute(q + " ORDER BY c.import_id DESC, c.tab, c.title", args).fetchall()
    if not rows:
        print("no sheet changes recorded" + (f" for {game}" if game else ""))
    for at, tab, title, kind, fld, old, new in rows:
        what = f"{fld}: {old!r} -> {new!r}" if kind == "changed" else kind
        print(f"{at[:10]}  {tab:<26} {title}  {what}")
    return 0


def _gaps(lib: list[dict]) -> list[str]:
    """What the library page still lacks after a run, so a backfill says what is left and why."""
    miss = {
        "cover": [r["game"] for r in lib if not r.get("art")],
        "Steam app": [r["game"] for r in lib if r.get("appid") is None],
        "Steam reviews": [r["game"] for r in lib if r.get("appid") is not None and r.get("rating") is None],
        "Metacritic": [r["game"] for r in lib if r.get("mc") is None],
        "trailer": [r["game"] for r in lib if r.get("appid") is not None and not r.get("trailer")],
    }
    out = [f"{len(lib)} games, still without: " + ", ".join(f"{len(v)} {k}" for k, v in miss.items())]
    # a cover or Steam app that a store would have under another name is fixed in titles.toml [art]
    if miss["cover"]:
        out.append("no cover (add a store title under [art] in harbinger/titles.toml): " + "; ".join(miss["cover"][:25])
                   + (f"; +{len(miss['cover']) - 25} more" if len(miss["cover"]) > 25 else ""))
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="harbinger", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["ingest", "steam", "fill", "build", "show", "titles", "changes", "played", "serve"])
    ap.add_argument("mark", nargs="*", help='played: "Title" played|playing|dropped|unplayed|auto')
    ap.add_argument("--game", help="changes: only this title")
    ap.add_argument("--no-forecast", action="store_true", help="ingest: keep the last forecast")
    ap.add_argument("--push", action="store_true", help="ingest: push newly confirmed leavers and queued games to start via Pharos (optional, see config.local.example.toml)")
    ap.add_argument("--if-due", action="store_true",
                    help="ingest: skip unless it's the first run today or a leaving list is expected (scheduled task)")
    ap.add_argument("--backfill", action="store_true",
                    help="steam/ingest: retry every game with no cover, Steam score or trailer now, with no per-run cap")
    ap.add_argument("--port", type=int, default=PORT, help=f"serve: listen on this port (default {PORT})")
    ap.add_argument("--today", type=date.fromisoformat, help="score as of this date (testing)")
    a = ap.parse_args(argv)
    if a.command == "serve":
        serve(port=a.port)
        return 0
    if a.command == "titles":
        cfg = load_config()
        db = store.connect()
        ps = _ps(db, cfg)
        print(titles_mod.reconcile(db, sheet_mod.load(db, cfg), fc_mod.load(), cfg, ps["games"] if ps else ()))
        titles_mod.print_report(db)
        return 0
    if a.command == "changes":
        return _changes(a.game)
    if a.command == "played" and a.mark:
        if len(a.mark) != 2 or a.mark[1] not in played_mod.STATUSES + ("auto",):
            ap.error('played: give "Title" and one of ' + ", ".join(played_mod.STATUSES + ("auto",)))
        played_mod.mark(store.connect(), *a.mark)
    if a.command == "show":
        if not OUTPUT_FILE.exists():
            print("no data.json yet")
            return 1
        data = json.loads(OUTPUT_FILE.read_text(encoding="utf-8"))
    elif a.command == "ingest":
        if a.if_due:
            due, why = _due(load_config(), a.today or date.today())
            print(why)
            if not due:
                return 0
        data = run("ingest", fetch=True, refresh_forecast=not a.no_forecast, sync_steam=True, today=a.today,
                   backfill=a.backfill)
    elif a.command == "played":
        data = run("played", fetch=False, refresh_forecast=False, sync_steam=False, today=a.today)
        lost = data["played_unmatched"]
        print(f"{len(lost)} marked games match nothing on a service or in your libraries"
              + (": " + "; ".join(f"{m['title']} ({m['platform'] or m['source']})" for m in lost) if lost else ""))
    elif a.command == "fill":
        data = run("fill", fetch=False, refresh_forecast=False, sync_steam=False, today=a.today, fill=True)
    elif a.command == "steam":
        data = run("steam", fetch=False, refresh_forecast=False, sync_steam=True, today=a.today, backfill=a.backfill)
    else:
        data = run("build", fetch=False, refresh_forecast=False, sync_steam=False, today=a.today)
    s = data["summary"]
    print(s["takeaway"])
    print(f"next wave {s['next_wave']} in {s['days_to_next_wave']}d · {s['hours_available']} h · "
          f"confirmed {s['confirmed_count']} · finishable {s['finishable_count']} · likely {s['likely_count']} · "
          f"next notice {s['next_notice']}")
    for n in data.get("notes", []):
        print(" -", n)
    if a.backfill:
        for line in data["gaps"]:
            print(" -", line)
    if a.command == "ingest" and a.push:
        print(" -", push(data, load_config()))
        if not a.no_forecast and fc_mod.FORECAST_FILE.exists() and not fc_mod.find_claude():
            return 1  # Claude worked here before: fail the scheduled run so it pages
    return 0


if __name__ == "__main__":
    sys.exit(main())
