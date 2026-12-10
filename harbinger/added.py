"""The Added page's list: what joined Game Pass or PS Plus lately, and what is dated to join.

One row per game per service per date. A Game Pass game that reaches a cheaper tier later gets a
second row for that day (`joined`), because that is the day it became yours to play. Pure: sheet
rows in, rows out.
"""

from __future__ import annotations

from datetime import date, timedelta

from .plus import TIERS, family, vr_only
from .sheet import GP_TIERS, LIVE, gp_rank, norm

LISTED = (*LIVE, "Coming Soon")
_GP_NAMES = {v: k.title() for k, v in GP_TIERS.items()}


def _day(v) -> date | None:
    """A full 'YYYY-MM-DD' only: a month-only date has no place on a day timeline."""
    try:
        return date.fromisoformat(str(v or ""))
    except ValueError:
        return None


def _year(release) -> int | None:
    s = str(release or "")[:4]
    return int(s) if s.isdigit() and 1970 <= int(s) <= 2100 else None


def rows(tabs: dict[str, dict], cfg: dict, today: date, owned_gp=frozenset(), owned_ps=frozenset()) -> list[dict]:
    """`tabs` is {"xbox": rows by tab, "playstation": rows by tab} as sheet.load_rows gives them.
    Newest first. `above` marks a tier higher than yours."""
    since = today - timedelta(days=round(cfg["added"]["months"] * cfg["sheet"]["days_per_month"]))
    out: dict[tuple, dict] = {}

    def add(svc: str, r: dict, day: date, tier: str, above: bool, joined: bool, owned: bool) -> None:
        if day < since:
            return
        key = norm(r["title"])
        row = {"game": r["title"], "key": key, "svc": svc, "date": day.isoformat(), "tier": tier,
               "above": above, "joined": joined, "owned": owned, "system": r.get("system") or "",
               "hours": r.get("completion_h") if isinstance(r.get("completion_h"), float) else None,
               "genre": r.get("genre") or "", "year": _year(r.get("release"))}
        if isinstance(r.get("metacritic"), float):
            row["mc"] = r["metacritic"]
        out[(svc, key, row["date"])] = row

    xbox = tabs.get("xbox") or {}
    skip = set(cfg.get("scope", {}).get("skip_systems", ()))
    mine = gp_rank(cfg.get("gamepass", {}).get("tier"))
    essential = {norm(r["title"]) for r in xbox.get("essential", []) if r.get("status") in LIVE}
    for r in xbox.get("master", []):
        if r.get("status") not in LISTED or (r.get("system") or "") in skip:
            continue
        first = _day(r.get("added"))
        if not first:
            continue
        days = {first: GP_TIERS["ultimate"]}
        cheaper = [("premium_added", "premium", r.get("premium_status") in LISTED),
                   ("essential_added", "essential", norm(r["title"]) in essential)]
        for fld, tier, on in cheaper:
            d = _day(r.get(fld))
            if on and d and d >= first:
                days[d] = min(days.get(d, GP_TIERS[tier]), GP_TIERS[tier])
        for d, rank in days.items():
            add("xbox", r, d, _GP_NAMES[rank], rank > mine, d != first, norm(r["title"]) in owned_gp)

    ps = cfg["playstation"]
    yours = TIERS.get(str(ps.get("tier", "none")).lower(), 0)
    no_vr = not ps.get("vr", False)
    hidden = vr_only(cfg) if no_vr else set()
    for r in (tabs.get("playstation") or {}).get("master", []) if yours else []:
        f, d = family(r.get("tier")), _day(r.get("added"))
        if r.get("status") not in LISTED or not f or not d:
            continue
        if no_vr and ("(vr)" in r["tier"].lower() or norm(r["title"]) in hidden):
            continue
        add("ps", r, d, f.title(), TIERS[f] > yours, False, norm(r["title"]) in owned_ps)

    return sorted(out.values(), key=lambda r: (-date.fromisoformat(r["date"]).toordinal(), r["above"], r["game"].lower()))


SHARED = ("mc", "us", "rating", "reviews", "taste", "genre", "year", "appid", "trailer", "art", "gp_leaves", "ps_leaves")


def annotate(added: list[dict], library: list[dict]) -> None:
    """Borrow each game's scores and exit dates from its library row (a game not out yet has none)."""
    by_key = {r["key"]: r for r in library}
    for x in added:
        r = by_key.get(x["key"])
        if r:
            x.update({f: r[f] for f in SHARED if r.get(f) not in (None, "")})
