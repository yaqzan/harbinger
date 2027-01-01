"""A whole run pinned to Oct 9, 2026: the sanity check for the first real output."""

import unittest
from datetime import date, datetime

from harbinger import load_config
from harbinger.build import alerts_due, assemble
from harbinger.sheet import FIELDS, norm, parse

CFG = load_config(local=None)
CFG["queue"] = {"gone": ["Frostpunk 2"], "tracking": ["Nine Sols"]}
TODAY = date(2026, 10, 9)
def ym(s):
    return datetime.strptime(s, "%b %Y").strftime("%Y-%m") if s else None


def row(name, status, added, months, hours, removed="", notes="", prem="", prem_added=""):
    """A sheet_row as the import stores it ('Oct 2025' -> '2025-10')."""
    r = {"title": name, "key": norm(name), "stint": 1, **{f: None for f in FIELDS}}
    r.update(system="Xbox / PC", status=status, added=ym(added), removed=ym(removed), months=months,
             completion_h=hours, owner_notes=notes or None, premium_status=prem or None, premium_added=ym(prem_added))
    return r


def title(name):
    return {"title": name, "key": norm(name)}


LEAVING = [
    row("Nova Roma (Game Preview)", "Leaving Soon", "Mar 2026", 6.63, 7, "Oct 2026"),
    row("Pacific Drive", "Leaving Soon", "Oct 2025", 11.73, 20, "Oct 2026"),
    row("Evil West", "Leaving Soon", "Oct 2025", 11.80, 11, "Oct 2026"),
    row("The Casting of Frank Stone", "Leaving Soon", "Oct 2025", 12.03, 6, "Oct 2026"),
    row("Clair Obscur: Expedition 33", "Leaving Soon", "Apr 2025", 17.70, 26, "Oct 2026"),
    row("Crime Scene Cleaner", "Leaving Soon", "Apr 2025", 17.93, 13, "Oct 2026"),
    row("Donut County", "Leaving Soon", "Oct 2024", 23.93, 2, "Oct 2026"),
    row("A Plague Tale: Requiem", "Leaving Soon", "Oct 2022", 47.90, 15, "Oct 2026"),
]
ACTIVE = [
    row("Forecast Game", "Active", "Nov 2025", 11.2, 10),        # 12-mo wave Oct 31, on the forecast
    row("Quiet Game", "Active", "Oct 2025", 11.4, 10),           # Oct 28 anniversary, Oct 31 wave, missing from the forecast
    row("Far Game", "Active", "Nov 2025", 10.7, 40),             # 12-mo wave Nov 15, no forecast for Nov
    row("Halo Something", "Active", "Nov 2025", 11.2, 10),       # first-party
    row("Assassin's Creed Thing", "Active", "Oct 2025", 12.27, 30, notes="Ubisoft games joining with price increase"),
    row("Survivor Game", "Active", "Oct 2025", 11.8, 8),         # 12-mo wave Oct 15, not named
    row("Nine Sols", "Active", "Nov 2024", 22.7, 25),
    row("Frostpunk 2", "Removed", "Sep 2024", 24.0, 20, "Sep 2026"),
]
TABS = {
    "master": LEAVING + ACTIVE,
    "leaving_soon": LEAVING,
    "removed": [ACTIVE[-1]],
    "premium": [],
    "first_party": [title("Halo Something")],
    "ea_play": [],
}
FORECAST = {"checked_at": "2026-10-09T08:46:00", "covers": ["2026-10"], "sources": [], "confirmed": [],
            "listed": [{"game": "Forecast Game", "month": "2026-10", "unlikely": False}]}


def run(steam=None):
    sheet = parse(TABS, "2026-10-09T08:46:00")
    return assemble(CFG, sheet, FORECAST, steam or {"games": {}}, TODAY, TODAY)


class SanityCheck(unittest.TestCase):
    def setUp(self):
        self.d = run()
        self.watch = {r["game"]: r for r in self.d["watchlist"]}


    def test_forecast_listed_is_likely(self):
        self.assertEqual(self.watch["Forecast Game"]["band"], "Likely")
        self.assertAlmostEqual(self.watch["Forecast Game"]["p"], 0.53, delta=0.01)
        self.assertEqual(self.watch["Quiet Game"]["band"], "Thin")
        self.assertAlmostEqual(self.watch["Far Game"]["p"], CFG["base_rates"]["12"], delta=0.001)


class QueuePush(unittest.TestCase):
    """Nine Sols (queued): 25 h before its 24-month wave Nov 15 at 33%, so start by Oct 11 and
    the 14-day heads-up opens Sep 27."""

    def setUp(self):
        self.q = run()["queue"]

    def due(self, day, sent=(), skip=frozenset(), cfg=CFG):
        return [(r["game"], r["stage"]) for r in alerts_due(self.q, day, cfg, set(sent), skip)]


    def test_each_stage_fires_once(self):
        sent = {("nine sols", "2026-11-15", "heads_up")}
        self.assertEqual(self.due(TODAY, sent), [])
        self.assertEqual(self.due(date(2026, 10, 11), sent), [("Nine Sols", "start")])
        self.assertEqual(self.due(date(2026, 10, 12), sent | {("nine sols", "2026-11-15", "start")}), [])


    def test_queue_lookup_skips_the_original_for_a_sequel(self):
        tabs = dict(TABS, master=TABS["master"] + [
            row("The Talos Principle", "Removed", "Nov 2019", 12.1, 16, "Nov 2020"),
            row("The Talos Principle 2: Road to Elysium", "Active", "Jan 2026", 8.4, 20)])
        cfg = {**CFG, "titles": {}, "queue": {"gone": [], "tracking": ["The Talos Principle 2"]}}
        q = lambda c: assemble(c, parse(tabs, "2026-10-09T08:46:00"), FORECAST, {"games": {}}, TODAY, TODAY)["queue"][0]
        self.assertEqual(q(cfg)["game"], "The Talos Principle 2: Road to Elysium")
        # ruled out in titles.toml: the fallback must not grab the 2014 original instead (2026-10-09 bug)
        blocked = {**cfg, "titles": {"different": {"The Talos Principle 2": ["The Talos Principle 2: Road to Elysium"]}}}
        self.assertEqual(q(blocked)["state"], "Not found")


    def test_a_game_above_the_tier_says_so_and_never_becomes_a_lookalike(self):
        """Rule (model.md, Tiers): a queued Ultimate-only game read "Not found" until 2027-01-01, and its
        title could fall through to a similar game the tier does have."""
        tabs = dict(TABS, master=TABS["master"] + [
            row("Starfall", "Active", "Jan 2026", 8.4, 20),
            row("Starfall Racing", "Active", "Jan 2026", 8.4, 20, prem="Active", prem_added="Jan 2026")])
        cfg = {**CFG, "gamepass": {"tier": "premium"}, "queue": {"gone": [], "tracking": ["Starfall"]}}
        d = assemble(cfg, parse(tabs, "2026-10-09T08:46:00"), FORECAST, {"games": {}}, TODAY, TODAY)
        self.assertEqual([(r["game"], r["state"], r["wave"]) for r in d["queue"]], [("Starfall", "Ultimate only", "")])

    def test_games_marked_playing_join_the_queue_once(self):
        """Owner, 2027-01-01: games you're playing are queued by themselves, so they get the alerts.
        Not twice, not when you own them, not once they left."""
        marks = [{"source": "notes", "title": t, "status": s, "platform": None} for t, s in (
            ("Forecast Game", "playing"), ("Nine Sols", "playing"), ("Far Game", "playing"),
            ("Frostpunk 2", "playing"), ("Quiet Game", "played"))]
        steam = {"games": {"far game": {"name": "Far Game", "played_h": 1, "ach_done": 0, "ach_total": 0}}}
        cfg = {**CFG, "queue": {"gone": [], "tracking": ["Nine Sols"]}}
        d = assemble(cfg, parse(TABS, "2026-10-09T08:46:00"), FORECAST, steam, TODAY, TODAY, marks=marks)
        self.assertEqual([r["game"] for r in d["queue"]], ["Nine Sols", "Forecast Game"])
        self.assertIn("Forecast Game", [r["game"] for r in alerts_due(d["queue"], TODAY, cfg, set())])


if __name__ == "__main__":
    unittest.main()


class TrustedSources(unittest.TestCase):
    def test_untrusted_outlet_cannot_confirm(self):
        fc = dict(FORECAST, confirmed=[{"game": "Rumour Game", "wave": "2026-10-15", "source": "Insider Gaming"},
                                       {"game": "Quiet Game", "wave": "2026-10-31", "source": "Xbox Wire"}])
        d = assemble(CFG, parse(TABS, "2026-10-09T08:46:00"), fc, {"games": {}}, TODAY, TODAY)
        conf = {r["game"]: r for r in d["confirmed"]}
        self.assertFalse(conf["Rumour Game"]["verified"])
        self.assertTrue(conf["Quiet Game"]["verified"])
        self.assertEqual(d["summary"]["confirmed_count"], 10)  # 9 + Quiet Game, not Rumour Game
