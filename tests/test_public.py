import base64
import hashlib
import json
import re
import unittest
from pathlib import Path

from render import DEFAULT_FOLDERS, render_page, share_snapshot, store_metadata
from store_io import ART, STORES, StoreRedirect, checked

PAGE = Path(__file__).resolve().parents[1] / "HybridCasualRadar.html"


def embedded(text):
    return json.loads(text.split('id="radarData">')[1].split("</script>")[0])


class PublicPageTests(unittest.TestCase):
    def test_localized_listing(self):
        game = dict(embedded(PAGE.read_text("utf8"))["games"][0])
        game.update(
            genre="Jogos, Ação, Quebra-cabeça",
            tags=["Diğer"],
            reasons=["Temel mekanik"],
            name="Örnek",
        )
        row = store_metadata(game)
        self.assertEqual(row["genre"], "Action, Puzzle")
        self.assertEqual(row["name"], game["name"])
        self.assertEqual(row["tags"], ["Other"])
        self.assertEqual(row["reasons"], ["Core mechanic"])
        game["genre"] = "Spiele, Brettspiele, Karten"
        self.assertEqual(store_metadata(game)["genre"], "Board, Card")

    def test_metadata_only(self):
        payload = embedded(PAGE.read_text("utf8"))
        self.assertEqual(payload["scans"], [])
        self.assertEqual(payload["folders"], DEFAULT_FOLDERS)
        self.assertGreater(len(payload["games"]), 0)
        for g in payload["games"]:
            self.assertTrue(g["tags"])
            self.assertEqual(g["desc"], "")
            self.assertFalse({"note", "boards", "star", "email", "path"} & set(g))
            self.assertTrue(not g["stats"]["at"] or len(g["stats"]["at"]) == 10)
            for url in [g["icon"], *g["shots"]]:
                if url:
                    self.assertEqual(checked(url, ART), url)
        self.assertEqual(share_snapshot(payload), payload)

    def test_no_profile_or_history_export(self):
        payload = embedded(PAGE.read_text("utf8"))
        payload["folders"] = ["private-folder"]
        payload["scans"] = [{"info": {"issues": ["private-log"]}}]
        game = payload["games"][0]
        game.update(
            note="private-note", boards=["private-folder"], star=1, desc="private-desc"
        )
        game["stats"]["at"] = "2026-12-19T03:30:59"
        self.assertNotIn("private-", json.dumps(share_snapshot(payload)))
        self.assertEqual(
            share_snapshot(payload)["games"][0]["stats"]["at"], "2026-12-19"
        )

    def test_json_is_data(self):
        sample = {"name": '<label> & "Café" </script>'}
        page = render_page(sample)
        self.assertEqual(page.count("</script>"), 2)
        self.assertEqual(embedded(page), sample)

    def test_single_allowed_script(self):
        page = PAGE.read_text("utf8")
        self.assertEqual(render_page(embedded(page)), page)
        scripts = re.findall("<script>(.*?)</script>", page, re.S)
        self.assertEqual(len(scripts), 1)
        digest = base64.b64encode(hashlib.sha256(scripts[0].encode()).digest()).decode()
        self.assertIn("script-src 'sha256-" + digest + "';", page)
        self.assertIn("default-src 'none'", page)
        self.assertNotRegex(page, r' on(?:error|focus|load|click)="')

    def test_restrict_hosts(self):
        for url in (
            "http://itunes.apple.com/",
            "https://example.org/",
            "file:///local",
            "https://play.google.com.example.org/",
            "https://play.google.com:81/",
        ):
            with self.assertRaises(ValueError):
                checked(url, STORES)
        with self.assertRaises(ValueError):
            StoreRedirect(ART).redirect_request(
                None, None, 302, "", {}, "https://example.org/"
            )
        url = "https://play.google.com/store/apps/details?id=demo.game"
        self.assertEqual(checked(url, STORES), url)


if __name__ == "__main__":
    unittest.main()
