"""Store counters, sampled by local calendar date. No invented history."""

import json
import re
import time
from collections import defaultdict
from datetime import date, datetime, timedelta

DDL = """
CREATE TABLE IF NOT EXISTS observations(
  game TEXT NOT NULL, stamp TEXT NOT NULL, observed TEXT NOT NULL,
  market TEXT NOT NULL, value INTEGER, floor INTEGER,
  PRIMARY KEY(game,stamp)
);
CREATE INDEX IF NOT EXISTS observations_by_date ON observations(stamp);
"""


def parse_play(page):
    # Unofficial cumulative field next to the public threshold. Require
    # the visible store label to match when available, ignore suggestions.
    visible = re.search(r">([0-9.,]+[KMB]?\+)</div><div[^>]*>Downloads</div>", page)
    tuples = re.findall(r'\["([\d,]+)\+",(\d+),(\d+|null),"([\d.,]+[KMB]?\+)"\]', page)
    for raw, low, n, short in tuples:
        if visible and short != visible[1]:
            continue
        if int(raw.replace(",", "")) != int(low):
            continue
        if not visible and len(tuples) != 1:
            continue
        return (int(n) if n.isdigit() and int(n) >= int(low) else None, int(low))
    if visible:
        tag = visible[1][:-1].replace(",", "")
        factor = {"K": 1000, "M": 10**6, "B": 10**9}
        return None, int(float(tag.rstrip("KMB")) * factor.get(tag[-1], 1))
    return None, None


def record(c, key, market, value, floor=None, observed=None):
    if value is None and floor is None:
        return False
    if value is not None and (type(value) != int or value < 0):
        return False
    ts = observed or datetime.now().isoformat(timespec="seconds")
    c.execute(
        """INSERT INTO observations(game,stamp,observed,market,value,floor)
    VALUES(?,?,?,?,?,?) ON CONFLICT(game,stamp) DO UPDATE SET
    observed=excluded.observed, market=excluded.market,
    value=excluded.value, floor=excluded.floor
    WHERE excluded.observed>=observations.observed AND
    (excluded.value IS NOT NULL OR observations.value IS NULL)""",
        (key, ts[:10], ts, market.upper(), value, floor),
    )
    return True


def summarize(points, today):
    # points are sorted ascending. No cross-market comparisons for iOS.
    last = points[-1] if points else {}
    byday = {p["stamp"]: p for p in points}
    result = dict(
        total=last.get("value"),
        tier=last.get("floor"),
        at=last.get("observed"),
        region=last.get("market"),
        series=[[p["stamp"], p["value"]] for p in points],
    )
    for days in (1, 7):
        start = (date.fromisoformat(today) - timedelta(days=days)).isoformat()
        old = byday.get(start, {})
        valid = (
            last.get("stamp") == today
            and old.get("market") == last.get("market")
            and last.get("value") is not None
            and old.get("value") is not None
        )
        result["d" + str(days)] = last["value"] - old["value"] if valid else None
    return result


def attach(c, games, today):
    hist = defaultdict(list)
    cutoff = (date.fromisoformat(today) - timedelta(days=29)).isoformat()
    for row in c.execute(
        "SELECT * FROM observations WHERE stamp BETWEEN ? AND ? ORDER BY stamp",
        (cutoff, today),
    ):
        hist[row["game"]].append(dict(row))
    for g in games:
        g["stats"] = summarize(hist[g["id"]], today)


def collect(platform, db, fetch, notify, error, force=False):
    today = date.today()
    cutoff = (today - timedelta(days=29)).isoformat()
    with db() as c:
        rows = c.execute(
            """SELECT g.id,g.info,o.stamp,o.value,
          (SELECT market FROM observations WHERE game=g.id ORDER BY stamp DESC LIMIT 1) region
          FROM games g LEFT JOIN observations o ON o.game=g.id AND o.stamp=?
          WHERE (g.star=1 OR g.released>=? OR g.id IN (SELECT game FROM library)) AND substr(g.id,1,1)=?
          ORDER BY g.star DESC, g.released DESC""",
            (today.isoformat(), cutoff, platform),
        ).fetchall()
    groups = defaultdict(list)
    for row in rows:
        if not force and row["stamp"] and row["value"] is not None:
            continue
        region = row["region"] or json.loads(row["info"]).get("market", "US")
        if re.fullmatch("[a-zA-Z]{2}", region):
            groups[region.lower()].append(row["id"][1:])
    count = 0
    for cc, ids in groups.items():
        batch = 1 if platform == "a" else 45
        for i in range(0, len(ids), batch):
            part = ids[i : i + batch]
            try:
                if platform == "a":
                    k = part[0]
                    if not re.fullmatch(r"[\w.]+", k):
                        continue
                    page = fetch(
                        "https://play.google.com/store/apps/details?id="
                        + k
                        + "&hl=en&gl="
                        + cc
                    )
                    value, floor = parse_play(page)
                    if value is None and floor is None:
                        raise ValueError("Sayaç bulunamadı")
                    with db() as c:
                        count += record(c, "a" + k, cc, value, floor)
                else:
                    data = json.loads(
                        fetch(
                            "https://itunes.apple.com/lookup?id="
                            + ",".join(part)
                            + "&country="
                            + cc
                        )
                    )
                    with db() as c:
                        for x in data["results"]:
                            k = str(x.get("trackId"))
                            if k in part:
                                count += record(
                                    c, "i" + k, cc, x.get("userRatingCount")
                                )
                notify(platform, count)
            except Exception as e:
                error(
                    (
                        "Play sayacı " + part[0]
                        if platform == "a"
                        else "Apple değerlendirme " + cc.upper()
                    ),
                    e,
                )
                if getattr(e, "code", 0) == 429:
                    return
            time.sleep(0.9 if platform == "a" else 3.25)
