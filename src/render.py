"""Serialize data as inert JSON. Only the bundled script may run."""

import base64
import hashlib
import json
import re
from datetime import date
from pathlib import Path

from store_io import ART, checked

TEMPLATE = Path(__file__).with_name("page.html")
DEFAULT_FOLDERS = [
    "Prototipler",
    "Mekanikler",
    "Arayüz",
    "Bölüm tasarımı",
    "Rakipler",
    "İncelenecekler",
]


def artwork(url):
    try:
        return checked(url, ART)
    except ValueError:
        return ""


def store_metadata(game):
    """Rebuild web links from typed IDs. Never include local library state."""
    key = game["id"]
    cc = game["market"].lower()
    if not re.fullmatch("[a-z]{2}", cc):
        raise ValueError("Geçersiz bölge")
    if re.fullmatch(r"i[0-9]{1,20}", key):
        store = "iOS"
        url = f"https://apps.apple.com/{cc}/app/id{key[1:]}"
    elif re.fullmatch(r"a[A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+)+", key):
        store = "Android"
        url = f"https://play.google.com/store/apps/details?id={key[1:]}&gl={cc}"
    else:
        raise ValueError("Geçersiz mağaza kimliği")
    result = {
        k: game[k]
        for k in (
            "id",
            "name",
            "pub",
            "genre",
            "tags",
            "score",
            "reasons",
            "palette",
            "bundle",
        )
        if k in game
    }
    result.update(
        store=store,
        market=cc.upper(),
        url=url,
        icon=artwork(game.get("icon")),
        shots=[u for u in map(artwork, game.get("shots", [])[:6]) if u],
        found=date.fromisoformat(game["found"]).isoformat(),
        released=date.fromisoformat(game["released"]).isoformat(),
    )
    return result


def share_snapshot(snapshot):
    """Package public store fields and daily counters, with no device timestamps or scan logs."""
    out = {
        "day": snapshot["day"],
        "running": False,
        "games": [],
        "scans": [],
        "folders": DEFAULT_FOLDERS,
    }
    for g in snapshot["games"]:
        row = store_metadata(g)
        row["desc"] = ""
        stats = g["stats"]
        row["stats"] = {
            k: stats[k] for k in ("total", "tier", "region", "series", "d1", "d7")
        }
        row["stats"]["at"] = stats["at"][:10] if stats.get("at") else None
        p = g["geo"]
        row["geo"] = (
            {
                k: p[k]
                for k in (
                    "stamp",
                    "prior",
                    "seen",
                    "missing",
                    "added",
                    "lost",
                    "status",
                    "since",
                    "expanded",
                    "fresh",
                    "timeline",
                )
            }
            if p
            else None
        )
        out["games"].append(row)
    return out


def render_page(snapshot):
    html = TEMPLATE.read_text(encoding="utf8")
    scripts = re.findall(r"<script>(.*?)</script>", html, re.S)
    if (
        len(scripts) != 1
        or html.count("RADAR_SNAPSHOT_HERE") != 1
        or html.count("RADAR_POLICY_HERE") != 1
    ):
        raise ValueError("Geçersiz HTML şablonu")
    digest = base64.b64encode(
        hashlib.sha256(scripts[0].encode("utf8")).digest()
    ).decode("ascii")
    hosts = " ".join("https://" + h for h in sorted(ART))
    policy = (
        f"default-src 'none'; script-src 'sha256-{digest}'; style-src 'unsafe-inline'; "
        f"img-src {hosts}; base-uri 'none'; form-action 'none'; object-src 'none'"
    )
    payload = json.dumps(
        snapshot, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    )
    payload = (
        payload.replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e")
    )
    return html.replace("RADAR_POLICY_HERE", policy).replace(
        "RADAR_SNAPSHOT_HERE", payload
    )
