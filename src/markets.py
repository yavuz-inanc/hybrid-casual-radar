"""Independent, best-effort storefront observations, not proof of installability."""

import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from urllib.parse import parse_qs, urlparse

COUNTRIES = ("US", "CA", "GB", "TR", "AU", "PH")
DDL = """
CREATE TABLE IF NOT EXISTS presence(game TEXT,cc TEXT,stamp TEXT,seen INTEGER,
 PRIMARY KEY(game,cc,stamp));
CREATE INDEX IF NOT EXISTS presence_days ON presence(stamp,game);
"""


def google(page, pkg):
    m = re.search(r"<script[^>]+application/ld\+json[^>]*>(.*?)</script>", page, re.S)
    if not m:
        return None
    obj = json.loads(m[1])
    if parse_qs(urlparse(obj.get("url", "")).query).get("id") != [pkg]:
        return None
    if "not available in your country" in page.lower():
        return 0
    offers = obj.get("offers") or []
    if isinstance(offers, dict):
        offers = [offers]
    if any(a.get("availability", "").endswith("/InStock") for a in offers):
        return 1
    if any(a.get("availability", "").endswith("/OutOfStock") for a in offers):
        return 0
    return None


def survey(db, fetch, notify):
    today = date.today().isoformat()
    with db() as c:
        c.execute(
            "DELETE FROM presence WHERE stamp<?",
            ((date.today() - timedelta(days=120)).isoformat(),),
        )
        rows = c.execute(
            """SELECT g.id, g.info, g.star, max(p.stamp) last
        FROM games g LEFT JOIN presence p ON p.game=g.id
        WHERE g.star=1 OR g.released>=?
        GROUP BY g.id ORDER BY last ASC,g.star DESC,g.released DESC""",
            ((date.today() - timedelta(days=29)).isoformat(),),
        ).fetchall()
        done = {
            (x[0], x[1])
            for x in c.execute(
                "SELECT game,cc FROM presence WHERE stamp=? AND seen IS NOT NULL",
                (today,),
            )
        }

    def run(prefix):
        keys = [
            r["id"]
            for r in rows
            if r["id"].startswith(prefix)
            and (r["star"] or json.loads(r["info"])["score"] >= 50)
        ]
        keys = [k for k in keys if any((k, cc) not in done for cc in COUNTRIES)]
        n = 0
        errs = 0
        failures = 0

        def batches():
            if prefix == "i":
                for cc in COUNTRIES:
                    group = [k for k in keys if (k, cc) not in done]
                    for i in range(0, min(180, len(group)), 45):
                        yield cc, group[i : i + 45]
            else:
                for k in keys[:32]:
                    for cc in COUNTRIES:
                        if (k, cc) not in done:
                            yield cc, [k]

        for cc, part in batches():
            result = {}
            stop = False
            try:
                if prefix == "i":
                    url = (
                        "https://itunes.apple.com/lookup?id="
                        + ",".join(k[1:] for k in part)
                        + "&country="
                        + cc.lower()
                    )
                    response = json.loads(fetch(url))
                    found = {
                        "i" + str(x["trackId"])
                        for x in response["results"]
                        if x.get("trackId")
                    }
                    if response.get("resultCount") != len(found):
                        raise ValueError("Incomplete Apple response")
                    result = {k: int(k in found) for k in part}
                else:
                    pkg = part[0][1:]
                    if not re.fullmatch(r"[\w.]+", pkg):
                        continue
                    page = fetch(
                        "https://play.google.com/store/apps/details?id="
                        + pkg
                        + "&hl=en&gl="
                        + cc.lower()
                    )
                    result[part[0]] = google(page, pkg)
                failures = 0
            except Exception as exc:
                code = getattr(exc, "code", 0)
                if code == 404 and prefix == "a":
                    result[part[0]] = 0
                    failures = 0
                else:
                    failures += 1
                    stop = code == 429 or failures >= 4
            with db() as c:
                for k in part:
                    v = result.get(k)
                    c.execute(
                        "INSERT OR REPLACE INTO presence VALUES(?,?,?,?)",
                        (k, cc, today, v),
                    )
                    if v is None:
                        errs += 1
                    else:
                        n += 1
            if stop:
                break
            time.sleep(3.3 if prefix == "i" else 0.72)
        return n, errs

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(run, ["i", "a"]))
    with db() as c:
        count = c.execute(
            "SELECT count(*) FROM presence WHERE stamp=? AND seen IS NOT NULL", (today,)
        ).fetchone()[0]
    notify(markets=count, marketErrors=sum(v[1] for v in results))


def describe(records, today):
    daily = {}
    for r in records:
        if r["seen"] is not None:
            daily.setdefault(r["stamp"], {})[r["cc"]] = r["seen"]
    if not daily:
        return None
    last = max(daily)
    curr = daily[last]
    earlier = [d for d in daily if d < last and len(daily[d]) == len(COUNTRIES)]
    prev = daily[max(earlier)] if earlier and len(curr) == len(COUNTRIES) else {}
    seen = [cc for cc in COUNTRIES if curr.get(cc) == 1]
    added = [cc for cc in seen if prev.get(cc) == 0]
    lost = [cc for cc in COUNTRIES if prev.get(cc) == 1 and curr.get(cc) == 0]
    count = len(seen)
    status = (
        "Incomplete"
        if len(curr) < len(COUNTRIES)
        else "Not visible"
        if count == 0
        else "Limited"
        if count <= 2
        else "Partial"
        if count <= 4
        else "Widespread"
    )
    limited = [
        d
        for d in daily
        if len(daily[d]) == len(COUNTRIES) and 1 <= sum(daily[d].values()) <= 2
    ]
    return dict(
        stamp=last,
        prior=max(earlier) if prev else None,
        seen=seen,
        missing=[cc for cc in COUNTRIES if curr.get(cc) == 0],
        added=added,
        lost=lost,
        status=status,
        since=min(limited) if limited else None,
        expanded=bool(limited and count >= 5 and status == "Widespread"),
        fresh=last == today,
        timeline=[
            [d, [cc for cc in COUNTRIES if daily[d].get(cc) == 1], len(daily[d])]
            for d in sorted(daily, reverse=True)[:30]
        ],
    )


def attach(c, games, today):
    grouped = {}
    for r in c.execute("SELECT * FROM presence ORDER BY stamp DESC"):
        grouped.setdefault(r["game"], []).append(r)
    for g in games:
        g["geo"] = describe(grouped.get(g["id"], []), today)
