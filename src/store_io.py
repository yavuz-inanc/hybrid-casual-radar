"""HTTPS reads for known storefronts and artwork hosts, including redirects."""

from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

STORES = frozenset({"itunes.apple.com", "play.google.com"})
ART = frozenset(
    {
        "play-lh.googleusercontent.com",
        "is1-ssl.mzstatic.com",
        "is2-ssl.mzstatic.com",
        "is3-ssl.mzstatic.com",
        "is4-ssl.mzstatic.com",
        "is5-ssl.mzstatic.com",
    }
)


def checked(url, allowed):
    if (
        not isinstance(url, str)
        or len(url) > 8192
        or "\\" in url
        or any(ord(c) < 33 or ord(c) == 127 for c in url)
    ):
        raise ValueError("Geçersiz adres")
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.netloc.lower() not in allowed:
        raise ValueError("Bu mağaza adresine izin verilmiyor")
    return url


class StoreRedirect(HTTPRedirectHandler):
    def __init__(self, hosts):
        self.hosts = hosts

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        checked(newurl, self.hosts)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download(url, *, image=False):
    allowed = ART if image else STORES
    limit = 16_000_000 if image else 12_000_000
    req = Request(
        checked(url, allowed),
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/143.0.0.0 Safari/537.36",
            "Accept-Language": "en-US,en;q=0.8",
        },
    )
    with build_opener(StoreRedirect(allowed)).open(
        req, timeout=9 if image else 14
    ) as r:
        checked(r.geturl(), allowed)
        if image and not r.headers.get_content_type().startswith("image/"):
            raise ValueError("Görsel yanıtı bekleniyordu")
        data = r.read(limit + 1)
        if len(data) > limit:
            raise ValueError("Yanıt boyutu sınırı aşıldı")
        return data
