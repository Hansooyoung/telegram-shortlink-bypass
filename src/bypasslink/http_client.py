"""Shared curl_cffi TLS-impersonating HTTP client helpers."""

from __future__ import annotations

import os
from typing import Any

from curl_cffi import requests as cffi_requests
from lxml import html as lxml_html

DEFAULT_IMPERSONATE = os.getenv("BYPASS_IMPERSONATE", "chrome136")
DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/136.0.0.0 Safari/537.36"
)
MOBILE_USER_AGENT = (
    "Mozilla/5.0 (Linux; Android 13; K) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/136.0.0.0 Mobile Safari/537.36"
)


def create_session(timeout: int = 25, impersonate: str = DEFAULT_IMPERSONATE) -> cffi_requests.Session:
    """Create a curl_cffi Session impersonating Chrome TLS/HTTP2 fingerprints."""
    try:
        session = cffi_requests.Session(impersonate=impersonate, timeout=timeout)
    except Exception:
        session = cffi_requests.Session(impersonate="chrome", timeout=timeout)
    session.headers.update({
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9,id;q=0.8",
    })
    return session


def safe_json(response: Any) -> dict[str, Any]:
    """Parse JSON safely from a curl_cffi response without raising on HTML error bodies."""
    try:
        data = response.json()
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def extract_title(text: str) -> str | None:
    """Extract `<title>` text cleanly using lxml."""
    if not text:
        return None
    try:
        doc = lxml_html.fromstring(text)
        titles = doc.xpath("//title/text()")
        return titles[0].strip() if titles else None
    except Exception:
        return None
