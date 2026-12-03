"""Optional Brave CDP (:9222) fallback lane for JS-heavy pages and human CAPTCHA pause."""

from __future__ import annotations

import os
import time
from dataclasses import dataclass
from urllib.parse import urlparse

from .decoders import clean_url, detect_blocker, is_http_url

DEFAULT_CDP_URL = os.getenv("BYPASS_CDP_URL", "http://127.0.0.1:9222")


@dataclass(slots=True)
class CdpResult:
    """Outcome of running a page inside an attached Brave CDP session."""

    status: str  # "resolved" | "captcha_required" | "error"
    final_url: str | None = None
    detail: str = ""
    blockers: list[str] | None = None


def resolve_via_brave_cdp(
    url: str,
    cdp_url: str = DEFAULT_CDP_URL,
    wait_seconds: float = 20.0,
) -> CdpResult:
    """Attach to running Brave CDP (:9222), open URL in a temp tab, and watch redirects."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return CdpResult(
            "error",
            detail="Playwright tidak terpasang di .venv (opsional: pip install playwright).",
        )

    start_host = (urlparse(url).hostname or "").lower()
    page = None
    try:
        with sync_playwright() as p:
            try:
                browser = p.chromium.connect_over_cdp(cdp_url)
            except Exception as exc:
                return CdpResult(
                    "error",
                    detail=(
                        f"Brave CDP tidak aktif di {cdp_url} ({exc}). "
                        "Buka Brave lewat shortcut Taskbar dulu supaya port 9222 menyala."
                    ),
                )

            contexts = browser.contexts
            context = contexts[0] if contexts else browser.new_context()
            page = context.new_page()
            page.goto(url, wait_until="domcontentloaded", timeout=25000)

            deadline = time.monotonic() + wait_seconds
            while time.monotonic() < deadline:
                current = clean_url(page.url)
                cur_host = (urlparse(current).hostname or "").lower()
                if is_http_url(current) and cur_host and cur_host != start_host:
                    return CdpResult(
                        "resolved",
                        final_url=current,
                        detail=f"Brave CDP captured redirect to {cur_host}",
                    )
                html_now = page.content()
                kind, blockers = detect_blocker(200, html_now, current)
                if kind == "captcha_required":
                    return CdpResult(
                        "captcha_required",
                        final_url=current,
                        detail="CAPTCHA aktif di tab Brave — silakan centang manual di Brave.",
                        blockers=blockers,
                    )
                time.sleep(1.0)

            current = clean_url(page.url)
            if is_http_url(current) and current != url:
                return CdpResult("resolved", final_url=current, detail="Brave CDP settled on updated URL")
            return CdpResult("error", final_url=current, detail="Timed out waiting for browser redirect")
    except Exception as exc:
        return CdpResult("error", detail=f"Brave CDP failed: {exc}")
    finally:
        if page is not None:
            try:
                page.close()
            except Exception:
                pass
