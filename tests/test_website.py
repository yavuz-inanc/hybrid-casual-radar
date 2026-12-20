import sqlite3
import unittest
from datetime import date, timedelta

import markets
import metrics
import studio
from website import ROOT, read_archive, restore


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        self.archive = read_archive(ROOT / "HybridCasualRadar.html")
        self.day = date.fromisoformat(self.archive["day"])
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript(
            """
            CREATE TABLE games(id PRIMARY KEY, released, found, info);
            CREATE TABLE cache(id PRIMARY KEY, firstday, checked, priority, market);
            """
            + metrics.DDL
            + markets.DDL
            + studio.DDL
        )

    def test_restore_measurements(self):
        restore(self.db, self.archive, self.day)
        expected = sorted(
            (game["id"], stamp, value)
            for game in self.archive["games"]
            for stamp, value in game["stats"]["series"]
            if game["stats"]["region"]
            and stamp >= (self.day - timedelta(days=29)).isoformat()
        )
        self.assertEqual(
            self.db.execute(
                "SELECT game,stamp,value FROM observations ORDER BY game,stamp"
            ).fetchall(),
            expected,
        )

    def test_expired_games_are_removed(self):
        restore(self.db, self.archive, self.day + timedelta(days=30))
        self.assertEqual(self.db.execute("SELECT count(*) FROM games").fetchone()[0], 0)

    def test_partial_survey_preserves_unknown_markets(self):
        game = self.archive["games"][0]
        game["geo"] = {
            "stamp": self.archive["day"],
            "timeline": [[self.archive["day"], ["US"], 2]],
            "missing": ["GB"],
        }
        restore(self.db, {"games": [game]}, self.day)
        self.assertEqual(
            sorted(self.db.execute("SELECT cc,seen FROM presence")),
            [("GB", 0), ("US", 1)],
        )
