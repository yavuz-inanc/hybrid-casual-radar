"""Refresh the public HTML snapshot without a web server."""

import json
import logging
import os
import sys
import tempfile
from pathlib import Path

import markets
import metrics
import radar
from render import (
    LEGACY_LABELS,
    DEFAULT_FOLDERS,
    render_page,
    share_snapshot,
    store_metadata,
)

HERE = Path(__file__).resolve().parent
TARGET = HERE.parent / "outputs" / "HybridCasualRadar.html"


def snapshot():
    with radar.db() as c:
        c.execute("BEGIN")
        latest = c.execute(
            "SELECT finish FROM scans WHERE status IN ('Completed','Partial','Tamamlandı','Kısmi') AND finish IS NOT NULL ORDER BY id DESC LIMIT 1"
        ).fetchone()
        today = latest[0][:10] if latest else radar.day()
        history = []
        for r in c.execute(
            "SELECT * FROM scans WHERE finish IS NOT NULL ORDER BY id DESC LIMIT 14"
        ):
            info = json.loads(r["info"])
            clean = {k: v for k, v in info.items() if type(v) in (int, float)}
            clean["issues"] = []
            history.append(
                dict(
                    id=r["id"],
                    start=r["start"],
                    finish=r["finish"],
                    status=LEGACY_LABELS.get(r["status"], r["status"]),
                    info=clean,
                )
            )
        games = []
        for row in c.execute(
            "SELECT info,found FROM games WHERE released BETWEEN date(?,'-29 days') AND ? ORDER BY released DESC,id",
            (today, today),
        ):
            raw = json.loads(row["info"])
            item = store_metadata(dict(raw, found=row["found"]))
            item["desc"] = raw.get("desc", "")
            games.append(item)
        metrics.attach(c, games, today)
        markets.attach(c, games, today)
        palettes = {
            key: json.loads(bins)
            for key, bins in c.execute("SELECT game,bins FROM palette")
        }
    if not games:
        raise ValueError("No game data available")
    for item in games:
        if item["id"] in palettes:
            item["palette"] = palettes[item["id"]]
    return dict(
        games=games, scans=history, running=False, day=today, folders=DEFAULT_FOLDERS
    )


def publish(*, share=False):
    state = snapshot()
    html = render_page(share_snapshot(state) if share else state)
    TARGET.parent.mkdir(exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w", encoding="utf8", dir=TARGET.parent, delete=False, suffix=".tmp"
    ) as tmp:
        tmp.write(html)
    os.replace(tmp.name, TARGET)
    logging.info("HTML updated • %s", TARGET.name)


def notice(message):
    if "--open" in sys.argv and os.name == "nt":
        import ctypes

        ctypes.windll.user32.MessageBoxW(0, message, "Hybrid Casual Radar", 64)


if __name__ == "__main__":
    try:
        if "--publish" not in sys.argv:
            if radar.busy():
                notice("A scan is in progress. Reload the HTML file when it finishes.")
                sys.exit(0)
            if radar.scan(True):
                notice("Could not reach the stores. The previous file is unchanged.")
                sys.exit(1)
        publish(share="--share" in sys.argv)
        if "--open" in sys.argv:
            import webbrowser

            webbrowser.open(TARGET.resolve().as_uri())
    except Exception:
        print(
            "Could not update the HTML file. See data/radar.log for details.",
            file=sys.stderr,
        )
        logging.exception("HTML update")
        notice("Update failed. See data/radar.log for details.")
        sys.exit(1)
