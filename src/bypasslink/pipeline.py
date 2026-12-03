"""Unified multi-hop pipeline combining decoders, shortlink handlers, hosters, and CDP."""

from __future__ import annotations

import os
import time
from urllib.parse import urlparse

from .cdp_lane import resolve_via_brave_cdp
from .decoders import clean_url, extract_url_from_params, is_http_url, is_safe_public_url
from .hosters import detect_hoster, extract_hoster_direct
from .http_client import create_session
from .models import BypassResult, HopTrace
from .shorteners import is_known_shortener_host, resolve_shortener_step

DEFAULT_MAX_HOPS = int(os.getenv("BYPASS_MAX_HOPS", "8"))
DEFAULT_TIMEOUT = int(os.getenv("BYPASS_TIMEOUT", "25"))


def resolve_url(
    url: str,
    *,
    resolve_hoster: bool = True,
    use_browser: bool = False,
    max_hops: int = DEFAULT_MAX_HOPS,
    timeout: int = DEFAULT_TIMEOUT,
) -> BypassResult:
    """Resolve shortlinks/ad-walls recursively and optionally extract direct file hoster URLs."""
    started = time.perf_counter()
    current = clean_url(url)
    if not is_safe_public_url(current):
        return BypassResult(
            status="error",
            input_url=url,
            message="URL tidak valid atau mengarah ke jaringan privat/lokal.",
            elapsed_ms=int((time.perf_counter() - started) * 1000),
        )

    hops: list[HopTrace] = []
    seen: set[str] = set()
    blockers: list[str] = []

    with create_session(timeout=timeout) as session:
        for step_idx in range(1, max_hops + 1):
            if current in seen:
                hops.append(
                    HopTrace(step=step_idx, url=current, handler="cycle_guard", status="stopped", detail="Redirect loop detected")
                )
                break
            seen.add(current)

            # Layer 1: 0ms URL/param/Base64 unwrap before any network call
            unwrapped = extract_url_from_params(current)
            if unwrapped and unwrapped != current and unwrapped not in seen and is_safe_public_url(unwrapped):
                hops.append(
                    HopTrace(
                        step=step_idx,
                        url=current,
                        handler="param_decode",
                        status="resolved",
                        next_url=unwrapped,
                        detail="Extracted target from URL parameter/fragment",
                    )
                )
                current = unwrapped
                continue

            if not is_safe_public_url(current):
                return BypassResult(
                    status="error",
                    input_url=url,
                    final_url=current,
                    hops=hops,
                    message="Redirect mengarah ke host privat/lokal yang diblokir.",
                    elapsed_ms=int((time.perf_counter() - started) * 1000),
                )

            # If already on a target file hoster, stop shortlink hopping and move to Layer 3
            if detect_hoster(current):
                break

            # Layer 2: Shortlink handler / single HTTP hop
            try:
                outcome = resolve_shortener_step(current, session)
            except Exception as exc:
                hops.append(
                    HopTrace(step=step_idx, url=current, handler="http_fast", status="error", detail=str(exc))
                )
                return BypassResult(
                    status="error",
                    input_url=url,
                    final_url=current,
                    hops=hops,
                    message=f"Gagal memproses hop {step_idx}: {exc}",
                    elapsed_ms=int((time.perf_counter() - started) * 1000),
                )

            if outcome.status == "resolved" and outcome.target_url and outcome.target_url != current:
                hops.append(
                    HopTrace(
                        step=step_idx,
                        url=current,
                        handler=outcome.handler,
                        status="resolved",
                        next_url=outcome.target_url,
                        detail=outcome.detail,
                    )
                )
                current = outcome.target_url
                continue

            if outcome.status == "captcha_required":
                blockers = outcome.blockers
                hops.append(
                    HopTrace(
                        step=step_idx,
                        url=current,
                        handler=outcome.handler,
                        status="captcha_required",
                        detail=outcome.detail,
                    )
                )
                if use_browser:
                    cdp = resolve_via_brave_cdp(current)
                    hops.append(
                        HopTrace(
                            step=step_idx,
                            url=current,
                            handler="brave_cdp",
                            status=cdp.status,
                            next_url=cdp.final_url,
                            detail=cdp.detail,
                        )
                    )
                    if cdp.status == "resolved" and cdp.final_url and cdp.final_url != current:
                        current = cdp.final_url
                        blockers = []
                        continue
                    if cdp.blockers:
                        blockers = cdp.blockers

                return BypassResult(
                    status="captcha_required",
                    input_url=url,
                    final_url=current,
                    hops=hops,
                    message="Terhalang CAPTCHA/Cloudflare — selesaikan manual di browser.",
                    blockers=blockers,
                    elapsed_ms=int((time.perf_counter() - started) * 1000),
                )

            if outcome.status == "no_match":
                # If known shortener domain didn't resolve, try optional Brave CDP before reporting partial
                host = (urlparse(current).hostname or "").lower()
                if is_known_shortener_host(host) and use_browser:
                    cdp = resolve_via_brave_cdp(current)
                    hops.append(
                        HopTrace(
                            step=step_idx,
                            url=current,
                            handler="brave_cdp",
                            status=cdp.status,
                            next_url=cdp.final_url,
                            detail=cdp.detail,
                        )
                    )
                    if cdp.status == "resolved" and cdp.final_url and cdp.final_url != current:
                        current = cdp.final_url
                        continue

                hops.append(
                    HopTrace(
                        step=step_idx,
                        url=current,
                        handler=outcome.handler,
                        status="settled",
                        detail=outcome.detail,
                    )
                )
                break

            hops.append(
                HopTrace(step=step_idx, url=current, handler=outcome.handler, status=outcome.status, detail=outcome.detail)
            )
            return BypassResult(
                status="partial" if current != clean_url(url) else "error",
                input_url=url,
                final_url=current,
                hops=hops,
                message=outcome.detail or "Handler gagal mengekstrak link berikutnya.",
                elapsed_ms=int((time.perf_counter() - started) * 1000),
            )

        # Layer 3: File hoster direct download extraction (Sfile, MediaFire, Pixeldrain, Gofile, etc.)
        hoster_name = detect_hoster(current)
        if resolve_hoster and hoster_name:
            try:
                ext = extract_hoster_direct(current, session)
            except Exception as exc:
                ext = None
                hops.append(
                    HopTrace(step=len(hops) + 1, url=current, handler=f"hoster:{hoster_name}", status="error", detail=str(exc))
                )
            if ext:
                hops.append(
                    HopTrace(
                        step=len(hops) + 1,
                        url=current,
                        handler=f"hoster:{hoster_name}",
                        status=ext.status,
                        next_url=ext.direct_url,
                        detail=ext.detail,
                    )
                )
                if ext.status == "captcha_required":
                    return BypassResult(
                        status="captcha_required",
                        input_url=url,
                        final_url=current,
                        hoster=ext.metadata,
                        hops=hops,
                        message=ext.detail,
                        blockers=ext.blockers or [],
                        elapsed_ms=int((time.perf_counter() - started) * 1000),
                    )
                return BypassResult(
                    status="resolved" if ext.status == "resolved" else "partial",
                    input_url=url,
                    final_url=current,
                    direct_download_url=ext.direct_url,
                    hoster=ext.metadata,
                    hops=hops,
                    message=ext.detail,
                    elapsed_ms=int((time.perf_counter() - started) * 1000),
                )

    elapsed = int((time.perf_counter() - started) * 1000)
    final_clean = clean_url(current, strip_tracking=True)
    host = (urlparse(final_clean).hostname or "").lower()
    if final_clean == clean_url(url, strip_tracking=True) and is_known_shortener_host(host):
        return BypassResult(
            status="unsupported",
            input_url=url,
            final_url=final_clean,
            hops=hops,
            message="Shortlink belum berhasil dibypass tanpa browser/CAPTCHA.",
            elapsed_ms=elapsed,
        )

    return BypassResult(
        status="resolved",
        input_url=url,
        final_url=final_clean,
        hops=hops,
        message="Link asli berhasil ditemukan.",
        elapsed_ms=elapsed,
    )
