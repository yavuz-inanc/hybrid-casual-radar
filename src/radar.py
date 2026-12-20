import concurrent.futures
import html
import json
import logging
import os
import re
import sqlite3
import sys
import threading
import time
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import quote_plus

import markets
import metrics
import studio
from store_io import download

if os.name == "nt":
    import msvcrt
else:
    import fcntl

ROOT = Path(os.environ.get("RADAR_HOME", Path(__file__).resolve().parent / "data"))
ROOT.mkdir(exist_ok=True, parents=True)
ASSETS = Path(__file__).resolve().parent
logging.basicConfig(
    filename=ROOT / "radar.log",
    level=logging.INFO,
    encoding="utf8",
    format="%(asctime)s %(message)s",
)


def now():
    return datetime.now().isoformat(timespec="seconds")


def day():
    return date.today().isoformat()


def ago(n):
    return (date.today() - timedelta(days=n)).isoformat()


@contextmanager
def db():
    c = sqlite3.connect(ROOT / "radar.sqlite", timeout=12)
    c.row_factory = sqlite3.Row
    try:
        with c:
            yield c
    finally:
        c.close()


with db() as c:
    c.executescript(metrics.DDL)
    c.executescript(markets.DDL)
    studio.prepare(c)
    c.executescript("""
 CREATE TABLE IF NOT EXISTS games(id TEXT PRIMARY KEY,released TEXT,found TEXT,star INTEGER DEFAULT 0,info TEXT);
 CREATE TABLE IF NOT EXISTS cache(id TEXT PRIMARY KEY,firstday TEXT,checked TEXT,priority INTEGER,market TEXT);
 CREATE TABLE IF NOT EXISTS scans(id INTEGER PRIMARY KEY,start TEXT,finish TEXT,status TEXT,info TEXT);
 """)


@contextmanager
def lock():
    with open(ROOT / "scan.lock", "a+b") as f:
        f.seek(0)
        try:
            if os.name == "nt":
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            yield False
            return
        try:
            yield True
        finally:
            f.seek(0)
            if os.name == "nt":
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(f, fcntl.LOCK_UN)


def busy():
    with lock() as ok:
        return not ok


PUBLISHERS = [
    "Spyke Games",
    "Fortune Mine Games",
    "FOMO GAMES",
    "Unico Studio",
    "Aden Games",
    "Rollic Games",
    "VOODOO",
    "SayGames Ltd",
    "Homa",
    "Supersonic Studios LTD",
    "CrazyLabs LTD",
    "Lion Studios",
    "Zego Studio",
    "Kwalee Ltd",
    "Ketchapp",
    "BoomBit Games",
    "TapNation",
    "Grand Games A.Ş.",
    "Popcore Games",
    "Supercent, Inc.",
    "ABI GAMES PTE. LTD.",
]
ARTISTS = [
    1452111779,
    1499845738,
    1742757639,
    1483575279,
    6820112887,
    714804730,
    1610194568,
    1468099707,
    1551847165,
    1469957859,
    1467451326,
    1637372610,
    1733274635,
    528065807,
    1296347323,
    476160947,
    1362220666,
    1482255322,
    1571435385,
    1482155846,
    1375461777,
    1508492426,
    721307559,
    1688429920,
]
WORDS = [
    "jam",
    "sort puzzle",
    "idle arcade",
    "screw puzzle",
    "color match",
    "merge defense",
    "hole io",
    "block escape",
    "yarn puzzle",
    "tower rush",
    "arrow puzzle",
    "bus game",
    "hexasort",
    "survivor idle",
    "packing puzzle",
    "traffic puzzle",
    "idle tycoon",
    "rope puzzle",
]
PATTERNS = [
    (
        "Jam",
        r"(?:traffic|parking|bus|car|color|block|sizzle|screw|yarn|puzzle|arrow|bird|rope|food) jam|jam puzzle|jam 3d",
    ),
    ("Sort", r"\bsort(?:ing)?\b|tidy up|sorting|organize the|sıralama"),
    ("Screw", r"screw|nuts (?:and|&) bolts|unscrew|bolt puzzle"),
    ("Yarn", r"yarn|knit|wool|thread puzzle|unravel"),
    ("Rope", r"\bropes?\b|untangle|knot puzzle"),
    ("Hexa", r"hexa|hex sort"),
    ("Arrow", r"arrow[s ]|arrow\b"),
    ("Hole", r"black hole|hole\.io|hole master|\bhole\b"),
    ("Merge", r"\bmerge|\bmerging|birleştir"),
    ("Idle", r"\bidle\b|tycoon|automate your|incremental"),
    ("Block", r"\bblocks?\b|bricks?\b|tile slide|sliding puzzle"),
    (
        "Match",
        r"\bmatch(?:ing)? (?:3|three|the|colors|pairs|tiles|shapes|items|objects|identical)|matching puzzle|tile match|match-3|pair identical|triple tile|color connect|eşleştir",
    ),
    (
        "Packing",
        r"packing|pack the|fill (?:the |all )?(?:boxes|slots|grid|containers)|fit (?:all|the) (?:pieces|blocks)|tetris",
    ),
    (
        "Runner",
        r"\brunner|endless run|dodge obstacles|avoid obstacles|collect and grow",
    ),
    ("Defense", r"tower defen[sc]e|defend your|defense|survive waves"),
    ("Shooter", r"shoot(?:er|ing)?\b|cannon|bullet|fire balls"),
    ("Survivor", r"survivors?\b|horde[s ]|waves of enemies"),
    ("Stack", r"\bstack(?:ing)?\b|pile up"),
    ("Physics", r"physics|ragdoll|bounce|slingshot"),
    ("Flow", r"connect the|connect dots|flow puzzle|water flow|draw lines|pipe puzzle"),
    (
        "Arcade",
        r"\b(?:arcade|smash|slice|digging|conveyor|sand puzzle|tap away|tap out|dig your|evolve|crowd|drill|shred)\b",
    ),
]


def classify(g):
    t = g["name"].lower()
    s = t + " " + g["desc"].lower()
    hits = [name for name, p in PATTERNS if re.search(p, t)]
    hits += [name for name, p in PATTERNS if name not in hits and re.search(p, s)]
    simple = bool(
        re.search(
            r"\btap\b|drag|swipe|one.touch|one.finger|easy to (?:play|learn)|simple controls|pick.up.and.play|one.tap|slide the|dokun|sürükle",
            s,
        )
    )
    meta = bool(
        re.search(
            r"upgrad|unlock|progression|level up|skill tree|new areas|improve your|expand your|build your|customize|power.up|booster|collectible|skins\b|geliştir|kilidini",
            s,
        )
    )
    live = bool(
        re.search(
            r"daily (?:challenge|reward|quest|mission)|leaderboard|tournament|season pass|special events|weekly challenge|streak",
            s,
        )
    )
    stages = bool(
        re.search(
            r"\blevels|stages|worlds|wave[s ]|missions|increasingly|harder|more challenging|bölüm",
            s,
        )
    )
    known = any(
        p.lower().split(" games")[0] in g["pub"].lower()
        for p in PUBLISHERS
        if len(p.split()[0]) >= 4
    ) or bool(
        re.search(
            r"rollic|supersonic|saygames|crazy labs|unico |loop games|lion studios|voodoo|hypercell|fomo games|popcore|spyke|fortune mine",
            g["pub"],
            re.I,
        )
    )
    reasons = []
    points = 0
    for test, score, label in [
        (hits, 28, "Temel mekanik"),
        (simple, 14, "Basit kontrol"),
        (meta, 20, "Geliştirme veya kilit açma"),
        (stages, 10, "Kademeli bölümler"),
        (live, 9, "Günlük içerik veya rekabet"),
        (known, 12, "Takip edilen yayıncı"),
        (g.get("iap"), 6, "Uygulama içi satın alma"),
        (g.get("ads"), 5, "Reklam"),
    ]:
        if test:
            points += score
            reasons.append(label)
    if re.search(
        r"\b(backgammon|rummy|card|board game|golf|bmx|word|words|sports|role playing|music|casino|poker|slots|crossword|sudoku|solitaire|trivia|quiz|chess|bingo|mahjong|word search|mmorpg|color by number|jigsaw|word puzzle)\b",
        t + " " + g["genre"].lower(),
    ):
        points -= 42
    if (
        (
            not simple
            and not known
            and not g.get("iap")
            and not any(re.search(p, t) for _, p in PATTERNS)
        )
        or not hits
        or not (meta or live or known or g.get("iap"))
    ):
        points = min(points, 49)
    g.update(
        tags=hits[:3] or ["Diğer"], score=max(0, min(100, points)), reasons=reasons
    )
    return g


def fetch(url):
    return download(url).decode("utf8", "replace")


def plain(s):
    return " ".join(html.unescape(re.sub("<[^>]*>", " ", s)).split())


def recent(r):
    return bool(re.fullmatch(r"\d{4}-\d\d-\d\d", r)) and ago(29) <= r <= day()


def android(pkg, market):
    url = "https://play.google.com/store/apps/details?id=" + pkg
    s = fetch(url + "&hl=en&gl=" + market)
    # The release entry is followed by the installs field. The nested update entry is separate.
    m = re.search(
        r'\["([A-Z][a-z]{2}) (\d{1,2}), (\d{4})",\[\d{9,11}(?:,\d+)?\]\],null,null,\["',
        s,
    )
    if not m and "application/ld+json" in s:
        return "undated"
    if not m:
        raise ValueError("İlk yayın tarihi okunamadı")
    mon, d, y = m.groups()
    released = date(
        int(y),
        "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split().index(mon) + 1,
        int(d),
    ).isoformat()
    if not recent(released):
        return
    data = json.loads(
        re.search(r"<script[^>]+application/ld\+json[^>]*>(.*?)</script>", s, re.S)[1]
    )
    if not data["applicationCategory"].startswith("GAME"):
        return
    desc = re.search(r'data-g-id="description"[^>]*>(.*?)</div>', s, re.S)
    pics = re.findall(
        r'ssk=.6:WWrzxb\d+:(https://play-lh\.googleusercontent\.com/[^\'" ]+)-\d+\'', s
    )
    return classify(
        dict(
            _sample=metrics.parse_play(s),
            id="a" + pkg,
            store="Android",
            name=data["name"],
            pub=data["author"]["name"],
            genre=data["applicationCategory"].replace("GAME_", "").title(),
            icon=data["image"] + "=s160",
            url=url + "&gl=" + market,
            released=released,
            desc=(plain(desc[1]) if desc else data.get("description", ""))[:4000],
            shots=[x + "=w420" for x in pics[:6]],
            market=market.upper(),
            iap=' per item"' in s or ">In-app purchases<" in s,
            ads=">Contains ads<" in s,
        )
    )


def ios(x, cc):
    if x.get("primaryGenreId") != 6014 or not recent(x["releaseDate"][:10]):
        return
    key = str(x["trackId"])
    if not re.fullmatch(r"[0-9]{1,20}", key):
        return
    return classify(
        dict(
            id="i" + key,
            store="iOS",
            name=x["trackName"],
            pub=x["artistName"],
            genre=", ".join(a for a in x.get("genres", []) if a != "Games"),
            icon=x.get("artworkUrl100", ""),
            url=f"https://apps.apple.com/{cc}/app/id{key}",
            released=x["releaseDate"][:10],
            desc=x.get("description", "")[:4000],
            shots=x.get("screenshotUrls", [])[:6],
            market=cc.upper(),
            bundle=x.get("bundleId", ""),
        )
    )


class Scan:
    def __init__(self, refresh=False):
        self.refresh = refresh
        self.mutex = threading.RLock()
        self.info = dict(
            ios=0,
            android=0,
            playSamples=0,
            appleSamples=0,
            iosCalls=0,
            lists=0,
            details=0,
            new=0,
            issues=[],
            failed=0,
            undated=0,
            step="Başlatılıyor",
            checked=0,
        )
        self.ids = set()
        with db() as c:
            c.execute(
                "UPDATE scans SET finish=?,status='Kesildi' WHERE finish IS NULL",
                (now(),),
            )
            self.id = c.execute(
                "INSERT INTO scans(start,status,info) VALUES(?, 'Taranıyor',?)",
                (now(), json.dumps(self.info)),
            ).lastrowid

    def update(self, **kw):
        with self.mutex, db() as c:
            self.info.update(kw)
            c.execute(
                "UPDATE scans SET info=? WHERE id=?", (json.dumps(self.info), self.id)
            )

    def error(self, src, e):
        logging.warning("%s %s", src, e)
        with self.mutex:
            self.info["failed"] += 1
            if len(self.info["issues"]) < 8:
                self.info["issues"].append(src + " · " + str(e)[:100])
            self.update()

    def save(self, g):
        if not g:
            return
        with self.mutex, db() as c:
            if g["id"] in self.ids:
                return
            self.ids.add(g["id"])
            sample = g.pop("_sample", None)
            if sample:
                metrics.record(c, g["id"], g["market"], *sample)
            old = c.execute("SELECT info FROM games WHERE id=?", (g["id"],)).fetchone()
            if not old and g["score"] >= 50:
                self.info["new"] += 1
            c.execute(
                "INSERT INTO games(id,released,found,info) VALUES(?,?,?,?) ON CONFLICT(id) DO UPDATE SET info=excluded.info,released=excluded.released",
                (g["id"], g["released"], day(), json.dumps(g)),
            )
            self.info["ios" if g["store"] == "iOS" else "android"] += 1

    def apple(self):
        last = 0

        def get(url):
            nonlocal last
            time.sleep(max(0, last + 3.25 - time.monotonic()))
            last = time.monotonic()
            a = json.loads(fetch("https://itunes.apple.com/" + url))
            self.update(iosCalls=self.info["iosCalls"] + 1)
            return a

        seen = set()
        for cc in ["us", "ca", "gb", "au", "ph", "tr", "de", "in", "br", "nz"]:
            try:
                entries = get(cc + "/rss/newfreeapplications/limit=200/json")["feed"][
                    "entry"
                ]
                ids = [
                    x["id"]["attributes"]["im:id"]
                    for x in entries
                    if x["category"]["attributes"].get("im:id") == "6014"
                    and recent(x["im:releaseDate"]["label"][:10])
                    and x["id"]["attributes"]["im:id"] not in seen
                ]
                if not ids:
                    continue
                items = get("lookup?id=" + ",".join(ids) + "&country=" + cc)["results"]
                for x in items:
                    self.save(ios(x, cc))
                    seen.add(str(x.get("trackId")))
            except Exception as e:
                self.error("Apple " + cc.upper(), e)
                if (
                    getattr(e, "code", 0) == 429
                    or self.info["iosCalls"] == 0
                    and cc == "gb"
                ):
                    return
        n = date.today().toordinal()
        queries = [
            "lookup?id="
            + ",".join(map(str, ARTISTS[i : i + 6]))
            + "&entity=software&sort=recent&limit=12&country=us"
            for i in range(0, len(ARTISTS), 6)
        ]
        queries += [
            "search?term="
            + quote_plus(WORDS[(n * 4 + i) % len(WORDS)])
            + "&entity=software&limit=200&country=us"
            for i in range(4)
        ]
        for q in queries:
            try:
                for x in get(q)["results"]:
                    self.save(ios(x, "us"))
            except Exception as e:
                self.error("Apple katalog", e)
                if getattr(e, "code", 0) == 429:
                    return

    def play(self):
        base = "https://play.google.com/store/apps/"

        def enqueue(c, k, prio, market):
            if re.fullmatch(r"[a-zA-Z0-9_]+(?:\.[a-zA-Z0-9_]+)+", k):
                c.execute(
                    "INSERT INTO cache VALUES(?,?,NULL,?,?) ON CONFLICT(id) DO UPDATE SET priority=max(priority,excluded.priority)",
                    (k, day(), prio, market),
                )

        with db() as c:
            for k in [
                "com.spyke.sizzlejam",
                "com.ammo.maze",
                "com.unicogames.rocketrigs",
                "com.unicostudio.brilliantlines",
                "com.smash.voyage",
                "io.blockbustergames.cardominoloop",
            ]:
                enqueue(c, k, 110, "us")
        cc = ["us", "ca", "ph", "au", "gb", "tr"][date.today().toordinal() % 6]
        sources = [("developer?id=" + quote_plus(p), "us") for p in PUBLISHERS] + [
            ("category/GAME_" + x + "?hl=en", cc)
            for x in ["CASUAL", "PUZZLE", "ARCADE"]
        ]
        for q, market in sources:
            try:
                s = fetch(base + q + "&hl=en&gl=" + market)
                items = re.findall(
                    r'href="/store/apps/details\?id=([\w.]+)"[^>]*>(.*?)</a>', s, re.S
                )
                if not items:
                    raise ValueError("Liste okunamadı")
                with db() as c:
                    for k, card in items:
                        t = plain(card).lower()
                        prio = (
                            (40 if " star" not in t else 0)
                            + 15 * any(re.search(p, t) for _, p in PATTERNS)
                            + int(q.startswith("developer")) * 8
                        )
                        enqueue(c, k, prio, market)
                self.update(lists=self.info["lists"] + 1)
            except Exception as e:
                self.error("Play " + q.split("=")[-1], e)
                if (
                    getattr(e, "code", 0) == 429
                    or self.info["lists"] == 0
                    and q == sources[3][0]
                ):
                    return
            time.sleep(0.65)
        with db() as c:
            for row in c.execute(
                "SELECT info FROM games WHERE id LIKE 'i%' AND found>=?", (ago(3),)
            ):
                g = json.loads(row[0])
                if g["score"] >= 50:
                    enqueue(c, g.get("bundle", ""), 58, "us")
            queue = c.execute(
                "SELECT * FROM cache WHERE checked IS NULL OR checked<? ORDER BY firstday DESC,priority DESC,random() LIMIT 60",
                (ago(45),),
            ).fetchall()
        for i, row in enumerate(queue):
            k = row["id"]
            g = None
            try:
                g = android(k, row["market"])
                if g == "undated":
                    self.info["undated"] += 1
                else:
                    self.save(g)
                self.info["details"] += 1
            except Exception as e:
                if getattr(e, "code", 0) != 404:
                    self.error("Play " + k, e)
                    if getattr(e, "code", 0) == 429:
                        break
                    time.sleep(1)
                    continue
            with db() as c:
                c.execute(
                    "UPDATE cache SET checked=? WHERE id=?",
                    (ago(43) if g == "undated" else day(), k),
                )
            self.update(checked=i + 1)
            time.sleep(0.9)

    def monitor(self):
        def progress(platform, count):
            self.update(
                **{("playSamples" if platform == "a" else "appleSamples"): count}
            )

        self.update(step="Sayaçlar güncelleniyor")
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            tasks = [
                pool.submit(
                    metrics.collect, k, db, fetch, progress, self.error, self.refresh
                )
                for k in ["a", "i"]
            ]
            for t in tasks:
                try:
                    t.result()
                except Exception as e:
                    self.error("Sayaç", e)
        with db() as c:
            counts = dict(
                c.execute(
                    "SELECT substr(game,1,1),count(*) FROM observations WHERE stamp=? GROUP BY 1",
                    (day(),),
                ).fetchall()
            )
        self.update(playSamples=counts.get("a", 0), appleSamples=counts.get("i", 0))

    def run(self):
        self.update(step="Mağazalar taranıyor")
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            tasks = [pool.submit(fn) for fn in [self.apple, self.play]]
            for t in tasks:
                try:
                    t.result()
                except Exception as e:
                    self.error("Tarama", e)
        self.monitor()
        self.update(step="Ülkeler kontrol ediliyor")
        try:
            with concurrent.futures.ThreadPoolExecutor(2) as pool:
                pics = pool.submit(studio.colors, db)
                markets.survey(db, fetch, self.update)
                pics.result()
        except Exception as e:
            self.error("Pazar taraması", e)
        a = self.info
        status = (
            "Tamamlandı"
            if a["iosCalls"] and a["lists"] and not a["failed"]
            else ("Kısmi" if a["iosCalls"] or a["lists"] else "Başarısız")
        )
        self.update(step=status)
        with db() as c:
            c.execute(
                "UPDATE scans SET finish=?,status=? WHERE id=?",
                (now(), status, self.id),
            )
            c.execute("DELETE FROM observations WHERE stamp<?", (ago(120),))
            c.execute(
                "DELETE FROM games WHERE released<? AND star=0 AND id NOT IN (SELECT game FROM library)",
                (ago(120),),
            )
        logging.info("%s %s", status, self.info)
        return int(status == "Başarısız")


def scan(refresh=False):
    with lock() as ok:
        if ok:
            return Scan(refresh).run()
    return 0


if __name__ == "__main__":
    sys.exit(scan())
