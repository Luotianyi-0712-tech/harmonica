"""Shared helpers for ``scripts/library/*`` (stdlib only, no new deps)."""
from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.library import db as libdb  # noqa: E402

USER_AGENT = ("HarmonicaTabLibraryBot/1.0 (+https://github.com/; library ingest; "
              "contact: local-admin)")


class FetchError(RuntimeError):
    pass


def open_db(path: str | Path | None, *, mode: str | None = None):
    con = libdb.connect(path)
    libdb.init_db(con)
    if mode:
        con.execute("PRAGMA journal_mode=WAL")
    return con


def http_get(url: str, *, timeout: float = 30.0, retries: int = 2,
             binary: bool = True, headers: dict | None = None) -> bytes:
    """GET with UA, retries and exponential backoff; honours *_proxy env."""
    last: Exception | None = None
    for attempt in range(retries + 1):
        req = urllib.request.Request(url, headers={
            "User-Agent": USER_AGENT,
            "Accept": "*/*",
            **(headers or {}),
        })
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError) as exc:
            last = exc
            if attempt < retries:
                time.sleep(1.0 * (attempt + 1))
    raise FetchError(f"{url}: {last}")


def json_get(url: str, **kw):
    return json.loads(http_get(url, **kw).decode("utf-8", "replace"))


class RateLimiter:
    """At most one request every ``interval`` seconds (Mutopia/IMSLP politeness)."""

    def __init__(self, interval: float):
        self.interval = max(0.0, float(interval))
        self._last = 0.0

    def wait(self) -> None:
        if not self.interval:
            return
        delta = time.monotonic() - self._last
        if delta < self.interval:
            time.sleep(self.interval - delta)
        self._last = time.monotonic()


class Progress:
    def __init__(self, label: str, total: int | None = None, every: int = 200,
                 quiet: bool = False):
        self.label = label
        self.total = total
        self.every = max(1, every)
        self.quiet = quiet
        self.n = 0
        self.t0 = time.monotonic()

    def tick(self, n: int = 1) -> None:
        self.n += n
        if self.n % self.every == 0:
            self.print()

    def print(self) -> None:
        if self.quiet:
            return
        dt = max(1e-6, time.monotonic() - self.t0)
        rate = self.n / dt
        total = f"/{self.total}" if self.total else ""
        print(f"  {self.label}: {self.n}{total} ({rate:.1f}/s)", flush=True)

    def done(self) -> None:
        self.print()


def guard(con, db_path, incoming: int = 0, *, limit: int | None = None) -> None:
    """Raise :class:`StorageLimitError` from the shared capacity check."""
    libdb.ensure_capacity(con, db_path, incoming, limit=limit)


def effective_limit(limit: int | None) -> int | None:
    """``LIBRARY_MODE=lite`` caps ingest at 5,000 pieces (~150MB)."""
    if libdb.library_mode() == "lite":
        return min(limit or libdb.LITE_MAX_PIECES, libdb.LITE_MAX_PIECES)
    return limit


def bundle_dir(*parts: str) -> Path:
    out = libdb.repo_root() / "data" / "bundled" / Path(*parts)
    out.mkdir(parents=True, exist_ok=True)
    return out


def write_sidecar(directory: Path, name: str, text: str) -> Path:
    path = directory / name
    path.write_text(text, encoding="utf-8")
    return path


def human(n: int | float) -> str:
    return libdb.human_bytes(n)
