"""HTTP with the manners the open APIs ask for: a plain client name, retries and a pause.

filings.xbrl.org is free but asks for restraint; we wait between calls and back off on 429
and 5xx. timeout is longer than usual, since a filing can be a few megabytes.
"""

import json
import os
import ssl
import time
import urllib.error
import urllib.request

AGENT = "borsagent (portfolio project; open data only)"
_last: dict[str, float] = {}

# Python from python.org on a Mac has no certificates of its own; the system's are here.
_MAC = "/etc/ssl/cert.pem"
_CTX = ssl.create_default_context(cafile=_MAC if os.path.exists(_MAC) else None)


def _wait(host: str, gap: float) -> None:
    passed = time.monotonic() - _last.get(host, 0.0)
    if passed < gap:
        time.sleep(gap - passed)
    _last[host] = time.monotonic()


def get(url: str, data: dict | None = None, gap: float = 0.2, tries: int = 6) -> bytes:
    """GET, or POST when `data` is given (as JSON). Retries on 429 and 5xx."""
    host = url.split("/")[2]
    body = json.dumps(data).encode() if data is not None else None
    for attempt in range(tries):
        _wait(host, gap)
        req = urllib.request.Request(url, data=body, headers={"User-Agent": AGENT})
        if body is not None:
            req.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(req, timeout=120, context=_CTX) as res:
                return res.read()
        except urllib.error.HTTPError as exc:
            if exc.code == 429 or exc.code >= 500:
                pause = float(exc.headers.get("Retry-After") or 2 * (attempt + 1))
                time.sleep(pause + 1)
                continue
            raise
        except urllib.error.URLError:
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"Ga opp etter {tries} forsøk: {url}")


def get_json(url: str, data: dict | None = None, gap: float = 0.2) -> dict:
    return json.loads(get(url, data, gap))
