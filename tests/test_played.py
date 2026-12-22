"""Played / playing / dropped marks: the notes import, manual marks winning, and where they land."""

import sqlite3
import tempfile
import unittest
from pathlib import Path

from harbinger import played


TYPES = {"PC", "PS5", "Xbox Series X", "Switch"}


def note(folder: Path, name: str, body: str) -> None:
    (folder / f"{name}.md").write_text(body, encoding="utf-8")


def mark(title, status, source="notes"):
    return {"source": source, "title": title, "status": status, "platform": None}


class Notes(unittest.TestCase):


    def test_import_replaces_notes_and_keeps_manual(self):
        db = sqlite3.connect(":memory:")
        db.executescript(played.SCHEMA)
        played.mark(db, "Hades", "played")
        with tempfile.TemporaryDirectory() as d:
            note(Path(d), "Nine Sols", '---\nType: "PC"\nStatus: "Current"\n---\n')
            cfg = {"played": {"notes_dir": d, "types": list(TYPES), "status": {"Current": "playing"}}}
            self.assertIn("1 playing", played.import_notes(db, cfg))
            Path(d, "Nine Sols.md").unlink()
            played.import_notes(db, cfg)
        self.assertEqual([(m["source"], m["title"]) for m in played.load(db)], [("manual", "Hades")])


    def test_missing_folder_keeps_the_last_import(self):
        db = sqlite3.connect(":memory:")
        db.executescript(played.SCHEMA)
        db.execute("INSERT INTO played_mark (source, key, title, status, platform, updated_at) VALUES ('notes', 'x', 'X', 'played', 'PC', 'now')")
        msg = played.import_notes(db, {"played": {"notes_dir": "C:/no/such/folder"}})
        self.assertIn("kept the last import", msg)
        self.assertEqual(len(played.load(db)), 1)


class Resolve(unittest.TestCase):
    key = staticmethod(lambda t: {"hades": "h", "hades 2": "h2"}.get(t.lower()))

    def test_manual_beats_notes_and_unplayed_clears(self):
        got = played.resolve([mark("Hades", "played"), mark("hades", "unplayed", "manual"),
                              mark("Hades 2", "played", "config"), mark("Hades 2", "playing", "manual")], self.key)
        self.assertEqual(got, {"h2": "playing"})


if __name__ == "__main__":
    unittest.main()
