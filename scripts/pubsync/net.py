"""Small polite HTTP client: per-host delays, retries, caching and bot-challenge detection."""
from __future__ import annotations

import time
from urllib.parse import urlparse

import requests

from .settings import site

UA = f"pubsync/1.0 (+https://github.com/{site()['repo']})"
BROWSER_UA = "Mozilla/5.0 (X11; Linux x86_64; rv:130.0) Gecko/20100101 Firefox/130.0"

CHALLENGE_MARKERS = (
    "Making sure you&#39;re not a bot", "Making sure you're not a bot",  # Anubis (dblp)
    "<title>Just a moment...</title>",                                     # Cloudflare (dfki.de)
    "ChallengeRequiredError",                                              # OpenReview
    "gs_captcha", "Please show you&#39;re not a robot",                    # Google Scholar
)

HOST_DELAY = {
    "export.arxiv.org": 3.5,
    "scholar.google.com": 6.0,
    "api.semanticscholar.org": 1.5,
    "dblp.org": 1.5,
}


class Blocked(RuntimeError):
    """The site answered with a bot challenge / captcha instead of content."""


class Unavailable(RuntimeError):
    """The source cannot be queried (missing credentials, not implemented, ...)."""


class Http:
    def __init__(self) -> None:
        self.session = requests.Session()
        self.session.headers["User-Agent"] = UA
        self._last: dict[str, float] = {}
        self._cache: dict[tuple, object] = {}

    def _throttle(self, host: str) -> None:
        wait = HOST_DELAY.get(host, 1.0) - (time.monotonic() - self._last.get(host, 0.0))
        if wait > 0:
            time.sleep(wait)
        self._last[host] = time.monotonic()

    def request(self, method: str, url: str, *, params=None, headers=None, json_body=None,
                as_json: bool = False, allow_404: bool = False, cache: bool = True, binary: bool = False):
        key = (method, url, tuple(sorted((params or {}).items())), tuple(sorted((headers or {}).items())))
        if cache and key in self._cache:
            return self._cache[key]
        host = urlparse(url).netloc
        resp = None
        for attempt in range(4):
            self._throttle(host)
            try:
                resp = self.session.request(method, url, params=params, headers=headers,
                                            json=json_body, timeout=40)
            except requests.RequestException:
                if attempt == 3:
                    raise
                time.sleep(5 * (attempt + 1))
                continue
            if resp.status_code in (429, 500, 502, 503, 504):
                time.sleep(int(resp.headers.get("Retry-After", 0) or 0) or 10 * (attempt + 1))
                continue
            break
        assert resp is not None
        if binary and resp.status_code == 200 and resp.content[:5] == b"%PDF-":
            return resp.content
        head = resp.text[:6000]
        if any(m in head for m in CHALLENGE_MARKERS) or resp.status_code == 403:
            raise Blocked(f"{host} refused automated access (HTTP {resp.status_code}, bot protection / rate limit)")
        if resp.status_code == 404 and allow_404:
            return None
        resp.raise_for_status()
        if binary:  # asked for a PDF but got something else (HTML landing page, login wall, ...)
            return None
        out = resp.json() if as_json else resp.text
        if cache:
            self._cache[key] = out
        return out

    def get(self, url: str, **kw):
        return self.request("GET", url, **kw)

    def get_pdf(self, url: str) -> bytes | None:
        """Download a PDF; None if the URL does not serve one."""
        return self.request("GET", url, cache=False, binary=True, allow_404=True)

    def post(self, url: str, **kw):
        kw.setdefault("cache", False)
        return self.request("POST", url, **kw)
