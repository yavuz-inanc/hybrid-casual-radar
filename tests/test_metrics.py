"""Offline tests. These do not touch the live database."""

import sqlite3
import unittest

from metrics import DDL, attach, parse_play, record


class MetricTests(unittest.TestCase):
    def setUp(self):
        self.c = sqlite3.connect(":memory:")
        self.addCleanup(self.c.close)
        self.c.row_factory = sqlite3.Row
        self.c.executescript(DDL)

    def sample(self, n, d, value, cc="us", floor=None):
        record(self.c, "atest", cc, value, floor, "2026-12-%02dT%02d:00:00" % (d, n))

    def summary(self):
        data = [{"id": "atest"}]
        attach(self.c, data, "2026-12-19")
        return data[0]["stats"]

    def test_growth_and_rescan(self):
        self.sample(9, 12, 80)
        self.sample(9, 18, 100)
        self.sample(9, 19, 110)
        self.sample(11, 19, 128)
        self.sample(10, 19, 122)
        self.sample(12, 19, None, floor=100)
        m = self.summary()
        self.assertEqual(
            (m["total"], m["d1"], m["d7"], len(m["series"])), (128, 28, 48, 3)
        )

    def test_missing_date(self):
        self.sample(9, 17, 0)
        self.sample(9, 19, 500)
        self.assertIsNone(self.summary()["d1"])
        self.assertIsNone(self.summary()["d7"])

    def test_market_change(self):
        self.sample(9, 18, 40, "gb")
        self.sample(9, 19, 50, "ca")
        self.assertIsNone(self.summary()["d1"])

    def test_no_data(self):
        self.assertIsNone(self.summary()["total"])
        self.sample(9, 19, None, floor=10)
        self.assertIsNone(self.summary()["total"])
        self.assertEqual(self.summary()["tier"], 10)

    def test_down_and_flat(self):
        self.sample(9, 18, 500)
        self.sample(9, 19, 490)
        self.assertEqual(self.summary()["d1"], -10)
        self.sample(10, 19, 500)
        self.assertEqual(self.summary()["d1"], 0)

    def test_play(self):
        self.assertEqual(parse_play('["1,000+",1000,1012,"1K+"]'), (1012, 1000))
        self.assertEqual(parse_play('["0+",0,0,"0+"]'), (0, 0))
        self.assertEqual(parse_play(">10K+</div><div>Downloads</div>"), (None, 10000))
        self.assertEqual(parse_play("not a counter"), (None, None))


if __name__ == "__main__":
    unittest.main()
