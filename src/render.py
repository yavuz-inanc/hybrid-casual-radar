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
    "Prototypes",
    "Mechanics",
    "UI",
    "Level design",
    "Competitors",
    "To review",
]


# Older local databases use these labels. Only normalize fields the app owns.
LEGACY_LABELS = {
    "Temel mekanik": "Core mechanic",
    "Basit kontrol": "Simple controls",
    "Geliştirme veya kilit açma": "Upgrades or unlocks",
    "Kademeli bölümler": "Level progression",
    "Günlük içerik veya rekabet": "Daily content or competition",
    "Takip edilen yayıncı": "Tracked publisher",
    "Uygulama içi satın alma": "In-app purchases",
    "Reklam": "Ads",
    "Diğer": "Other",
    "Tamamlandı": "Completed",
    "Kısmi": "Partial",
    "Başarısız": "Failed",
    "Kesildi": "Interrupted",
}

# Storefronts can return localized labels even when queried in English.
GENRES = {
    "Board": ("Jogos de tabuleiro", "Brettspiele", "Masa Oyunları"),
    "Action": ("Ação", "Aksiyon"),
    "Adventure": ("Abenteuer", "Aventura", "Macera"),
    "Education": ("Bildung", "Educação", "Eğitim"),
    "Entertainment": ("Entretenimento", "Unterhaltung", "Eğlence"),
    "Family": ("Família", "Familie", "Aile"),
    "Casual": ("Gelegenheitsspiele", "Gündelik"),
    "Card": ("Karten", "Cartas", "Kart"),
    "Puzzle": ("Quebra-cabeça", "Bulmaca"),
    "Racing": ("Corridas", "Rennsport", "Yarış"),
    "Role-Playing": ("RPG", "Role_Playing", "Roleplaying", "Rollenspiel", "Rol Yapma"),
    "Simulation": ("Simulação", "Simülasyon"),
    "Sports": ("Esportes", "Spor"),
    "Strategy": ("Strategie", "Estratégia", "Strateji"),
    "Trivia": ("Quiz- und Denkspiele", "Trívia", "Bilgi Yarışması"),
    "Travel": ("Reisen", "Viagens", "Seyahat"),
    "Word": ("Palavras", "Wortspiele", "Kelime"),
    "Music": ("Música", "Musik", "Müzik"),
}
GENRE_NAMES = {name: en for en, variants in GENRES.items() for name in variants}


def english_genre(value):
    labels = (label.strip() for label in value.replace("\xad", "").split(","))
    genres = dict.fromkeys(
        GENRE_NAMES.get(label, label)
        for label in labels
        if label not in {"", "Games", "Spiele", "Jogos", "Oyunlar"}
    )
    return ", ".join(genres) or "Games"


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
        raise ValueError("Invalid region")
    if re.fullmatch(r"i[0-9]{1,20}", key):
        store = "iOS"
        url = f"https://apps.apple.com/{cc}/app/id{key[1:]}"
    elif re.fullmatch(r"a[A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+)+", key):
        store = "Android"
        url = f"https://play.google.com/store/apps/details?id={key[1:]}&gl={cc}"
    else:
        raise ValueError("Invalid store ID")
    result = {
        k: game[k]
        for k in (
            "id",
            "name",
            "pub",
            "score",
            "palette",
            "bundle",
        )
        if k in game
    }
    for field in ("tags", "reasons"):
        result[field] = [LEGACY_LABELS.get(tag, tag) for tag in game.get(field, [])]
    result.update(
        genre=english_genre(game.get("genre", "")),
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
        raise ValueError("Invalid HTML template")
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
