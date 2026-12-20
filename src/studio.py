"""Local reference boards, thumbnails and comparisons."""

import io
import json
import math
import re
import time
from collections import Counter

DDL = """
CREATE TABLE IF NOT EXISTS library(game TEXT PRIMARY KEY, note TEXT, boards TEXT);
CREATE TABLE IF NOT EXISTS folders(name TEXT PRIMARY KEY COLLATE NOCASE);
CREATE TABLE IF NOT EXISTS palette(game TEXT PRIMARY KEY, source TEXT, bins TEXT);
INSERT OR IGNORE INTO folders VALUES ('Prototipler'),('Mekanikler'),('Arayüz'),('Bölüm tasarımı'),('Rakipler'),('İncelenecekler');
"""


def prepare(c):
    c.executescript(DDL)


def save(c, key, note, names):
    if not isinstance(note, str) or len(note) > 10000 or not isinstance(names, list):
        raise ValueError("Geçersiz kayıt")
    if not c.execute("select 1 from games where id=?", (key,)).fetchone():
        raise ValueError("Oyun bulunamadı")
    names = list(
        dict.fromkeys(
            v.strip() for v in names if isinstance(v, str) and 0 < len(v.strip()) <= 50
        )
    )
    canonical = {r[0].casefold(): r[0] for r in c.execute("select name from folders")}
    for v in names:
        canonical.setdefault(v.casefold(), v)
    names = list(dict.fromkeys(canonical[v.casefold()] for v in names))
    c.executemany("INSERT OR IGNORE INTO folders VALUES(?)", [(v,) for v in names])
    if not names and not note.strip():
        c.execute("DELETE FROM library WHERE game=?", (key,))
    else:
        c.execute(
            "INSERT OR REPLACE INTO library VALUES(?,?,?)",
            (key, note, json.dumps(names)),
        )
    return True


def fetch_image(url):
    from store_io import download

    b = download(url, image=True)
    from PIL import Image

    img = Image.open(io.BytesIO(b), formats=("JPEG", "PNG", "WEBP"))
    if img.width * img.height > 32000000:
        raise ValueError("Piksel sınırı")
    return img.convert("RGB")


def colors(db, limit=60):
    with db() as c:
        rows = c.execute("""SELECT g.id,g.info,p.source FROM games g LEFT JOIN palette p ON p.game=g.id
        WHERE g.star=1 OR json_extract(g.info,'$.score')>=50 OR g.id IN (SELECT game FROM library)
        ORDER BY g.star DESC,g.released DESC""").fetchall()
    errors = 0
    for row in rows:
        item = json.loads(row["info"])
        if not item.get("shots"):
            continue
        url = item["shots"][0]
        if url == row["source"]:
            continue
        if limit <= 0:
            break
        try:
            img = fetch_image(url).resize((24, 32))
            bins = [0] * 64
            for y in range(32):
                for x in range(24):
                    r, g, b = img.getpixel((x, y))
                    bins[(r // 64) * 16 + (g // 64) * 4 + b // 64] += 1
            with db() as c:
                c.execute(
                    "INSERT OR REPLACE INTO palette VALUES(?,?,?)",
                    (row[0], url, json.dumps(bins)),
                )
            errors = 0
        except Exception as e:
            errors += 1
            if errors >= 4 or getattr(e, "code", 0) == 429:
                break
        limit -= 1
        time.sleep(0.22)


def similar(c, source, pool):
    vectors = {k: json.loads(b) for k, b in c.execute("SELECT game,bins FROM palette")}
    words = {}
    freq = Counter()
    for g in pool:
        tokens = re.findall(r"[a-z]{4,}", (g["name"] + " " + g.get("desc", "")).lower())
        weights = Counter(tokens)
        words[g["id"]] = weights
        freq.update(weights.keys())
    features = {}
    for k, weights in words.items():
        vector = {
            w: (1 + math.log(n)) * math.log((len(words) + 1) / freq[w])
            for w, n in weights.items()
            if freq[w] > 1
        }
        norm = math.sqrt(sum(v * v for v in vector.values())) or 1
        features[k] = {w: v / norm for w, v in vector.items()}
    a = next((g for g in pool if g["id"] == source), None)
    if not a:
        return []
    result = []
    for b in pool:
        k = b["id"]
        if (
            k == source
            or a["name"].casefold() == b["name"].casefold()
            or (a.get("bundle") or a["id"][1:]) == (b.get("bundle") or k[1:])
        ):
            continue
        tags = set(a["tags"]).intersection(b["tags"]) - {"Diğer"}
        text = sum(v * features[k].get(w, 0) for w, v in features[source].items())
        if not tags and text < 0.15:
            continue
        visual = None
        if source in vectors and k in vectors:
            visual = round(
                100 * sum(min(x, y) for x, y in zip(vectors[source], vectors[k])) / 768
            )
        rank = 24 * len(tags) + min(text * 110, 50) + (visual or 0) * 0.18
        result.append(
            dict(
                id=k,
                shared=sorted(tags),
                text=round(100 * text),
                visual=visual,
                rank=round(rank, 2),
            )
        )
    return sorted(result, key=lambda x: -x["rank"])[:10]


def decorate(c, games):
    saved = {
        k: (n, json.loads(b))
        for k, n, b in c.execute("SELECT game,note,boards FROM library")
    }
    for g in games:
        g["note"], g["boards"] = saved.get(g["id"], ("", []))
    return [r[0] for r in c.execute("SELECT name FROM folders ORDER BY rowid")]
