"""Build the Pages site from the public archive using a disposable database."""

import argparse
import json
import logging
import os
import tempfile
from datetime import date, timedelta
from pathlib import Path

import markets
from render import render_page, share_snapshot, store_metadata

ROOT = Path(__file__).resolve().parents[1]


def read_archive(path):
    text = path.read_text(encoding="utf8")
    raw = text.split('id="radarData">', 1)[1].split("</script>", 1)[0]
    archive = json.loads(raw)
    if not archive["games"] or share_snapshot(archive) != archive:
        raise ValueError("Expected a public archive without account or scan data")
    return archive


def restore(db, archive, today):
    """Keep only real measurements. Unknown countries must not become absences."""
    cutoff = (today - timedelta(days=29)).isoformat()
    for game in archive["games"]:
        row = store_metadata(game)
        if row["released"] < cutoff:
            continue
        row["desc"] = ""
        key = row["id"]
        palette = row.pop("palette", None)
        db.execute(
            "INSERT INTO games(id,released,found,info) VALUES (?,?,?,?)",
            (key, row["released"], row["found"], json.dumps(row)),
        )
        if key.startswith("a"):
            db.execute(
                "INSERT INTO cache VALUES(?,?,?,?,?)",
                (key, row["found"], row["found"], 0, row["market"].lower()),
            )
        if palette and row["shots"]:
            db.execute(
                "INSERT INTO palette VALUES(?,?,?)",
                (key, row["shots"][0], json.dumps(palette)),
            )
        stats = game["stats"]
        for stamp, value in stats["series"]:
            if stamp >= cutoff and stats["region"]:
                db.execute(
                    "INSERT INTO observations VALUES(?,?,?,?,?,?)",
                    (
                        key,
                        stamp,
                        stamp,
                        stats["region"],
                        value,
                        stats["tier"] if stamp == stats["at"] else None,
                    ),
                )
        geo = game.get("geo")
        if not geo:
            continue
        for stamp, seen, count in geo["timeline"]:
            known = set(seen)
            if count == len(markets.COUNTRIES):
                known.update(markets.COUNTRIES)
            elif stamp == geo["stamp"]:
                known.update(geo["missing"])
            db.executemany(
                "INSERT INTO presence VALUES(?,?,?,?)",
                [
                    (key, country, stamp, int(country in seen))
                    for country in known
                    if country in markets.COUNTRIES
                ],
            )


def refresh(archive, folder):
    os.environ["RADAR_HOME"] = folder
    import daily
    import radar

    today = date.today()
    if archive["day"] > today.isoformat():
        raise RuntimeError("Cannot overwrite a newer snapshot")
    with radar.db() as db:
        restore(db, archive, today)
    if radar.scan(True):
        raise RuntimeError("No store responded. Leaving the published site unchanged.")
    state = daily.snapshot()
    scan = state["scans"][0]["info"]
    if not scan["ios"] and not scan["android"]:
        raise RuntimeError("No game data returned. Keeping the previous archive.")
    print(
        "Store records: iOS {ios}, Android {android}, new candidates {new}, warnings {failed}".format(
            **scan
        )
    )
    return share_snapshot(state)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()
    archive = read_archive(ROOT / "HybridCasualRadar.html")
    if args.refresh:
        with tempfile.TemporaryDirectory() as folder:
            try:
                archive = refresh(archive, folder)
            finally:
                logging.shutdown()
    site = ROOT / "_site"
    site.mkdir(exist_ok=True)
    index = site / "index.html"
    index.write_text(render_page(archive), encoding="utf8", newline="\n")
    if read_archive(index) != archive:
        raise RuntimeError("Invalid generated site")
    print(f"Published data: {archive['day']} · {len(archive['games'])} games")
