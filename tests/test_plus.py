"""PS Plus: tiers, the third-Monday calendar, and the only-on-one-service list."""

import unittest
from pathlib import Path

from harbinger import sheet, store
from harbinger.sheet import FIELDS, norm

from .test_build import TABS


def ps(name, tier, status="Active", added="2025-10-21", removed=None, hours=10.0):
    r = {"title": name, "key": norm(name), "stint": 1, **{f: None for f in FIELDS}}
    r.update(system="PS5/PS4", tier=tier, status=status, added=added, removed=removed, completion_h=hours)
    return r


PS_MASTER = [
    ps("Silent Hill 2 (2024)", "Extra", "Leaving Soon", removed="2026-10-19", hours=16.0),
    ps("Hunt: Showdown 1896", "Essential", "Leaving Soon", added="2026-10-06", removed="2026-11-02"),
    ps("Grand Theft Auto V", "Extra", added="2025-11-18", hours=32.0),     # 12-mo checkpoint Nov 16
    ps("Tekken 3", "Premium (Classics)"),                                   # above an Extra tier
    ps("Assassin's Creed Thing", "Extra (Ubisoft+ Classics)"),
    ps("Old Removed", "Extra", "Removed", removed="2025-01-20"),
    ps("Nine Sols", "Extra", added="2025-06-17"),                           # also on Game Pass
    ps("Evil West", "Extra", added="2025-06-17"),                           # leaving Game Pass, safe on PS
    ps("Owned On Steam", "Extra"),
    ps("Quiet Game", "Extra", "Leaving Soon", removed="2026-10-19"),        # on Game Pass, leaving PS
]


class TwoSheets(unittest.TestCase):
    def test_importing_one_service_leaves_the_other_alone(self):
        db = store.connect(Path(":memory:"))
        numbered = lambda rows: [dict(r, row=i + 3) for i, r in enumerate(rows)]
        xb = {"master": numbered(TABS["master"])}
        sheet.import_rows(db, xb, "2026-10-09T08:00:00", service="xbox")
        sheet.import_rows(db, {"master": numbered(PS_MASTER)}, "2026-10-09T08:01:00", service="playstation")
        sheet.import_rows(db, {"master": numbered(PS_MASTER[:2])}, "2026-10-10T08:01:00", service="playstation")
        xbox, fetched = sheet.load_rows(db, "xbox")
        self.assertEqual((len(xbox["master"]), fetched), (len(xb["master"]), "2026-10-09T08:00:00"))
        dropped = db.execute("SELECT COUNT(*) FROM sheet_change WHERE service = 'playstation' AND kind = 'dropped'")
        self.assertEqual(dropped.fetchone()[0], len(PS_MASTER) - 2)


if __name__ == "__main__":
    unittest.main()
