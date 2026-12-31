"""Covers: what a store that doesn't answer may and may not leave behind."""

import tempfile
import unittest
import urllib.error
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

from harbinger import art, ratings, store

NOW = datetime(2026, 12, 31, 14, 0)
WANTED = {f"game {i}": f"Game {i}" for i in range(8)}


class Throttled(unittest.TestCase):
    def test_a_failed_search_is_never_recorded_as_a_miss(self):
        """A throttled search used to write "no store has it", which hid the game for retry_days (found 2026-10-13)."""
        db = store.connect(Path(":memory:"))
        cfg = {"art": {"pause_s": 0}, "ratings": {"pause_s": 0}}
        asked = []

        def throttle(url, timeout=20):
            asked.append(url)
            raise urllib.error.HTTPError(url, 429, "Too Many Requests", {}, None)

        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(art, "ART_DIR", Path(tmp)):
            with mock.patch.object(art, "_get", throttle):
                art.fetch(db, WANTED, cfg, NOW)
                self.assertEqual(db.execute("SELECT COUNT(*) FROM game_art").fetchone()[0], 0)
                once = len(asked)
                self.assertLess(once, len(WANTED) * 2)  # it stops asking a store that keeps refusing
                art.fetch(db, WANTED, cfg, NOW + timedelta(hours=1))  # cooling down: nobody is asked
                self.assertEqual(len(asked), once)
                self.assertIsNone(ratings.cooldown_until(db))  # the scores still get their turn
                ratings.fetch(db, [("game 0", "Game 0", None, True)], cfg, NOW)
                self.assertEqual(db.execute("SELECT COUNT(*) FROM steam_rating").fetchone()[0], 0)
            with mock.patch.object(art, "_get", lambda url, timeout=20: (b'{"items": [], "Results": []}', "")):
                art.fetch(db, WANTED, cfg, NOW + timedelta(hours=4))
            self.assertEqual(db.execute("SELECT COUNT(*) FROM game_art WHERE file IS NULL").fetchone()[0], len(WANTED))


if __name__ == "__main__":
    unittest.main()
