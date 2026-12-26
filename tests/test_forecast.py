"""The forecast step of an ingest (harbinger/forecast.py)."""

import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from harbinger import forecast


class WithoutClaude(unittest.TestCase):
    def test_a_missing_claude_keeps_the_last_forecast(self):
        """Rule (AGENTS.md): a failed refresh keeps the last good forecast.json. On 2026-12-25 an ingest
        on a computer without Claude Code died here instead, and so did every scheduled one."""
        with tempfile.TemporaryDirectory() as d:
            last = {"checked_at": "2026-12-01T06:30:00", "covers": ["2026-12"], "listed": [], "confirmed": [], "sources": []}
            saved = Path(d) / "forecast.json"
            saved.write_text(json.dumps(last), encoding="utf-8")
            with mock.patch.object(forecast, "FORECAST_FILE", saved), \
                 mock.patch.object(forecast, "RUNS_DIR", Path(d) / "runs"), \
                 mock.patch.object(forecast.shutil, "which", return_value=None), \
                 mock.patch.object(forecast.subprocess, "run", side_effect=AssertionError("started something")):
                got, note = forecast.refresh(date(2026, 12, 25), [date(2026, 12, 31)])
            self.assertEqual(got, last)
            self.assertEqual(json.loads(saved.read_text(encoding="utf-8")), last)
            self.assertIn("skipped", note)


if __name__ == "__main__":
    unittest.main()
