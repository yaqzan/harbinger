"""The library list (one row per game across Game Pass, PS Plus, Steam, PlayStation) and Steam ratings."""

import sqlite3
import unittest
from datetime import datetime, timedelta
from unittest import mock

from harbinger import ratings



NOW = datetime(2026, 10, 9, 12, 0)


class Ratings(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.executescript(ratings.SCHEMA)
        self.cfg = {"ratings": {"budget": 2, "pause_s": 0}}
        # no network: the store call that finds Metacritic and a trailer answers "neither" unless a test says otherwise
        p = mock.patch.object(ratings, "details", return_value=(None, None))
        self.details = p.start()
        self.addCleanup(p.stop)


    def test_throttled_summary_stops_the_run_and_keeps_the_rest(self):
        with mock.patch.object(ratings, "summary", return_value=None):
            note = ratings.fetch(self.db, [("a", "A", 1, False), ("b", "B", 2, False)], self.cfg, NOW)
        self.assertEqual(note, "ratings: 0 rated, 0 not on Steam, Steam stopped answering, 2 left for the next run")
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM steam_rating").fetchone()[0], 0)

    def test_a_silent_steam_outage_pushes_once(self):
        """Steam switched the review address off on 2026-10-22 and nothing said so for two months."""
        pharos = mock.Mock()
        for answer in (None, (None, None)):  # refused, or answered with nothing for every game
            self.setUp()
            pharos.reset_mock()
            todo = [(str(i), str(i), i, False) for i in range(1, 400)]
            with mock.patch.object(ratings, "summary", return_value=answer):
                for hour in range(24 * 6):
                    now = NOW + timedelta(hours=hour)
                    ratings.fetch(self.db, todo, {"ratings": {"budget": 120, "pause_s": 0}}, now)
                    ratings.alert(self.db, {}, pharos, now)
            self.assertEqual(pharos.send.call_count, 1, answer)


if __name__ == "__main__":
    unittest.main()
