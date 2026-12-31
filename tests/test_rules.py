"""The page counts days, hours and start-by dates in the browser (web/rules.js) with the same rules as
harbinger/model.py (AGENTS.md: change both together). This runs both over the same cases."""

import json
import shutil
import subprocess
import unittest
from datetime import date, timedelta

from harbinger import WEB_DIR, load_config, model

PLAY = load_config(local=None)["play"]
TODAY = date(2026, 12, 31)
FIT = {"Doable": "ok", "Tight": "tight", "Too late for 100%": "late", "Hours unknown": "unk"}

JS = """
const fs = require("fs"), { rules, play, today, cases } = JSON.parse(fs.readFileSync(0, "utf8"));
globalThis.window = {}; (0, eval)(fs.readFileSync(rules, "utf8"));
const r = window.playRules(play, Date.parse(today));
process.stdout.write(JSON.stringify(cases.map(([exit, h]) => { const x = Date.parse(exit); return [
  r.avail(x), r.fit(x, h), r.urgency(x, h), h == null ? null : new Date(r.startBy(x, h)).toISOString().slice(0, 10)]; })));
"""


@unittest.skipUnless(shutil.which("node"), "needs Node to run web/rules.js")
class PageRules(unittest.TestCase):
    def test_browser_and_model_agree(self):
        exits = [TODAY + timedelta(days=d) for d in (-3, 0, 1, 7, 13, 15, 28, 56, 90, 181)]
        cases = [(e, h) for e in exits for h in (None, 0, 1, 6.75, 9, 9.5, 18, 27, 40, 116, 300)]
        ask = {"rules": str(WEB_DIR / "rules.js"), "play": PLAY, "today": TODAY.isoformat(),
               "cases": [(e.isoformat(), h) for e, h in cases]}
        out = subprocess.run(["node", "-e", JS], input=json.dumps(ask), capture_output=True, text=True, check=True,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        for (e, h), (avail, fit, urgency, start) in zip(cases, json.loads(out.stdout), strict=True):
            with self.subTest(exit=e, hours=h):
                have = model.hours_available(TODAY, e, PLAY["hours_per_week"])
                self.assertAlmostEqual(avail, have)
                self.assertEqual(fit, FIT[model.verdict(h, have, PLAY)])
                self.assertEqual(urgency, model.urgency(TODAY, e, h, PLAY))
                if h is not None:
                    self.assertEqual(start, model.start_by(e, h, PLAY).isoformat())


if __name__ == "__main__":
    unittest.main()
