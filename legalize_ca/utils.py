"""Shared utilities: HTTP client, rate limiting, file I/O."""

from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Optional

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# HTTP client with retry & rate-limiting
# ---------------------------------------------------------------------------

DEFAULT_THROTTLE = 0.3  # seconds between requests


def create_session(
    retries: int = 3,
    backoff_factor: float = 0.5,
    timeout: float = 30.0,
) -> requests.Session:
    """Create a requests session with automatic retries."""
    session = requests.Session()
    retry = Retry(
        total=retries,
        backoff_factor=backoff_factor,
        status_forcelist=[429, 500, 502, 503, 504],
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    session.headers.update({
        "User-Agent": "legalize-ca-pipeline/0.1 (https://github.com/legalize-ca)"
    })
    return session


class ThrottledClient:
    """HTTP client that respects rate limits."""

    def __init__(self, throttle: float = DEFAULT_THROTTLE, timeout: float = 30.0):
        self.session = create_session(timeout=timeout)
        self.throttle = throttle
        self.timeout = timeout
        self._last_request = 0.0

    def get(self, url: str, **kwargs) -> requests.Response:
        """GET with throttling."""
        elapsed = time.time() - self._last_request
        if elapsed < self.throttle:
            time.sleep(self.throttle - elapsed)

        logger.debug(f"GET {url}")
        kwargs.setdefault("timeout", self.timeout)
        resp = self.session.get(url, **kwargs)
        self._last_request = time.time()
        resp.raise_for_status()
        return resp

    def get_xml(self, url: str) -> bytes:
        """GET and return raw XML bytes."""
        return self.get(url).content


    def get_bytes(self, url: str) -> bytes:
        """GET request returning raw bytes (for zip downloads)."""
        self._throttle()
        resp = self.session.get(url, timeout=60)
        resp.raise_for_status()
        return resp.content

    def get_text(self, url: str) -> str:
        """GET and return text."""
        return self.get(url).text

    def get_json(self, url: str, params: dict | None = None) -> dict:
        """GET and return parsed JSON."""
        resp = self.get(url, params=params)
        return resp.json()


# ---------------------------------------------------------------------------
# Atomic file writes
# ---------------------------------------------------------------------------

def atomic_write(path: Path, content: str, encoding: str = "utf-8") -> None:
    """Write content to a file atomically (write to temp, then rename)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    try:
        tmp.write_text(content, encoding=encoding)
        tmp.replace(path)
    except Exception:
        tmp.unlink(missing_ok=True)
        raise


def ensure_dir(path: Path) -> Path:
    """Ensure directory exists and return it."""
    path.mkdir(parents=True, exist_ok=True)
    return path
