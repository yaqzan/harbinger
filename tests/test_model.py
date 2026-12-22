import unittest
from datetime import date

from harbinger import load_config, model

CFG = load_config(local=None)
PLAY = CFG["play"]


class Resolve(unittest.TestCase):
    KEYS = ["clover pit", "keeper 2025", "sopa tale of the stolen potato", "total chaos 2025",
            "halo infinite", "halo wars 2"]


    def test_ambiguous_prefix_is_none(self):
        from harbinger.sheet import resolve
        self.assertIsNone(resolve("Halo", self.KEYS))


class Play(unittest.TestCase):
    TODAY, WAVE = date(2026, 10, 9), date(2026, 10, 15)


    def test_verdicts_for_oct_15(self):
        avail = model.hours_available(self.TODAY, self.WAVE, 9)
        got = {h: model.verdict(h, avail, PLAY) for h in (2, 6, 7, 11, 26)}
        self.assertEqual(got, {2: "Doable", 6: "Tight", 7: "Tight", 11: "Too late for 100%", 26: "Too late for 100%"})
        self.assertEqual(model.verdict(None, avail, PLAY), "Hours unknown")


if __name__ == "__main__":
    unittest.main()
