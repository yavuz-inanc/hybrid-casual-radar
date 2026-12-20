import json
import sqlite3
import unittest

import markets
import studio


class StoreTests(unittest.TestCase):
    def test_partial(self):
        sample = [
            dict(
                stamp="2026-12-20", cc=cc, seen=int(cc == "US") if cc != "GB" else None
            )
            for cc in markets.COUNTRIES
        ]
        p = markets.describe(sample, "2026-12-20")
        self.assertEqual(p["status"], "Eksik ölçüm")
        self.assertNotIn("GB", p["missing"])
        self.assertFalse(p["added"])
        self.assertIsNone(p["since"])

    def test_expansion(self):
        hist = [
            dict(stamp=stamp, cc=cc, seen=int(cc in visible))
            for stamp, visible in [
                ("2026-12-18", ["US"]),
                ("2026-12-19", markets.COUNTRIES[1:]),
            ]
            for cc in markets.COUNTRIES
        ]
        hist.append(dict(stamp="2026-12-20", cc="US", seen=None))
        p = markets.describe(hist, "2026-12-20")
        self.assertEqual(p["lost"], ["US"])
        self.assertEqual(len(p["added"]), 5)
        self.assertTrue(p["expanded"])
        self.assertFalse(p["fresh"])
        self.assertEqual(p["since"], "2026-12-18")

    def test_android(self):
        html = (
            '<script type="application/ld+json">'
            + json.dumps(
                dict(
                    url="https://play.google.com/store/apps/details?id=game.demo",
                    offers={"availability": "https://schema.org/InStock"},
                )
            )
            + "</script>"
        )
        self.assertEqual(markets.google(html, "game.demo"), 1)
        self.assertIsNone(markets.google(html, "other"))
        self.assertIsNone(markets.google("timeout", "game.demo"))

    def setUp(self):
        self.c = sqlite3.connect(":memory:")
        self.c.executescript(
            "CREATE TABLE games(id TEXT PRIMARY KEY);INSERT INTO games VALUES ('a1');"
        )
        studio.prepare(self.c)

    def tearDown(self):
        self.c.close()

    def test_boards(self):
        g = [dict(id="a1")]
        studio.save(self.c, "a1", "Örnek <not>", ["Arayüz", " Demo ", "demo"])
        folders = studio.decorate(self.c, g)
        self.assertIn("Demo", folders)
        self.assertEqual(g[0]["boards"], ["Arayüz", "Demo"])
        self.assertEqual(g[0]["note"], "Örnek <not>")
        studio.save(self.c, "a1", "", [])
        self.assertEqual(
            self.c.execute("SELECT count(*) FROM library").fetchone()[0], 0
        )

    def test_peers(self):
        games = [
            dict(id=k, name=name, tags=tags)
            for k, name, tags in [
                ("a1", "Apple Sort", ["Sort"]),
                ("a2", "Banana", ["Sort"]),
                ("a3", "Drift", ["Race"]),
                ("i4", "Apple Sort", ["Sort"]),
            ]
        ]
        result = studio.similar(self.c, "a1", games)
        self.assertEqual([r["id"] for r in result], ["a2"])
        self.assertIsNone(result[0]["visual"])
        for g in games:
            self.c.execute(
                "INSERT INTO palette VALUES(?, '', ?)",
                (g["id"], json.dumps([768] + [0] * 63)),
            )
        self.assertEqual(studio.similar(self.c, "a1", games)[0]["visual"], 100)
        with self.assertRaises(ValueError):
            studio.fetch_image("file:///photo.jpg")


if __name__ == "__main__":
    unittest.main()
