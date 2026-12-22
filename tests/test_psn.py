"""PlayStation library: PSN import, what counts as owned, discs, and claimed PS Plus games."""

import unittest
from pathlib import Path

from harbinger import psn, store



def bought(eid, name, membership="NONE", preorder=False):
    return {"entitlementId": eid, "name": name, "membership": membership, "isPreOrder": preorder,
            "isActive": True, "isDownloadable": True, "platform": "PS5", "productId": f"P-{eid}", "titleId": f"T-{eid}",
            "conceptId": 1, "image": {"url": "https://image"}}


def played(tid, name, duration, service="none_purchased"):
    return {"titleId": tid, "name": name, "category": "ps5_native_game", "service": service, "playCount": 3,
            "playDuration": duration, "firstPlayedDateTime": "2026-01-01T00:00:00Z",
            "lastPlayedDateTime": "2026-10-01T00:00:00Z", "concept": {"id": 9}, "imageUrl": "https://image"}


def trophies(npid, name, progress, earned, defined):
    return {"npCommunicationId": npid, "trophyTitleName": name, "trophyTitlePlatform": "PS5", "progress": progress,
            "earnedTrophies": {"bronze": earned}, "definedTrophies": {"bronze": defined},
            "lastUpdatedDateTime": "2026-10-01T00:00:00Z"}


RAW = {
    "purchased": [bought("E1", "Evil West"), bought("E2", "Hunt: Showdown 1896", membership="PS_PLUS"),
                  bought("E3", "Some Pre-Order", preorder=True), bought("E4", "Spotify"), bought("E5", "YouTube"),
                  bought("E6", "Kena: Bridge of Spirits Soundtrack"), bought("E7", "NBA LIVE 16 DEMO"),
                  bought("E8", "Call of Duty: Black Ops III Multiplayer Beta")],
    "played": [played("PPSA1", "Evil West", "PT4H30M"), played("PPSA2", "Far Game", "PT1H", service="ps_plus"),
               played("PPSA3", "Elden Ring", "PT200H", service="other"),          # a disc
               played("PPSA4", "Split Fiction", "PT2H", service="none(purchased)")],
    "trophies": [trophies("NPWR1", "Evil West", 50, 10, 20)],
}


class Import(unittest.TestCase):
    def setUp(self):
        self.db = store.connect(Path(":memory:"))
        psn.save(self.db, RAW, "2026-10-09T06:30:00")


    def test_owned_claimed_and_discs(self):
        lib = psn.load(self.db, {"playstation": {"discs": ["Demon's Souls"]}})
        # not the pre-order, not the PS Plus play; the played disc and Sony's "none(purchased)" count
        self.assertEqual(set(lib["games"]), {"evil west", "demon s souls", "elden ring", "split fiction"})
        self.assertEqual(lib["games"]["elden ring"]["where"], "PS disc")
        self.assertEqual(lib["games"]["evil west"], {"name": "Evil West", "where": "PlayStation", "played_h": 4.5,
                                                     "ach_done": 10, "ach_total": 20, "share": 0.5, "hard": ""})
        self.assertEqual(lib["games"]["demon s souls"]["where"], "PS disc")
        self.assertEqual(lib["claimed"], ["Hunt: Showdown 1896"])


if __name__ == "__main__":
    unittest.main()
