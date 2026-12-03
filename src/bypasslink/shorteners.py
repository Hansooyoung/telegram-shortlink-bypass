"""Shortlink and ad-wall resolution handlers (HTTP Fast Lane)."""

from __future__ import annotations

import json
import re
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable, Literal
from urllib.parse import urljoin, urlparse

from .decoders import (
    clean_url,
    decode_adfly_ysmm,
    decode_base64_url,
    detect_blocker,
    extract_form_data,
    extract_hidden_inputs,
    extract_html_redirect,
    extract_token_tail_url,
    host_matches,
    is_http_url,
)
from .http_client import MOBILE_USER_AGENT, safe_json

OutcomeStatus = Literal["resolved", "captcha_required", "partial", "no_match", "error"]

TIMER_PATTERNS = (
    re.compile(r"(?:var|let|const)\s+(?:timer|seconds|countdown|waitTime|count)\s*=\s*(\d+(?:\.\d+)?)"),
    re.compile(r"data-timer=[\"'](\d+(?:\.\d+)?)[\"']"),
)


@dataclass(slots=True)
class ShortenerOutcome:
    """Result of evaluating a single shortener handler against a URL."""

    status: OutcomeStatus
    target_url: str | None = None
    handler: str = "generic"
    detail: str = ""
    blockers: list[str] = field(default_factory=list)


# Parameterized AdLinkFly / referer-spoofing configs: (front_base_or_None, referer, wait_seconds)
ADLINKFLY_CONFIGS: dict[str, tuple[str | None, str, float]] = {
    "ez4short.com": (None, "https://game5s.com/", 3.5),
    "try2link.com": (None, "https://newforex.online/", 7.0),
    "pkin.me": ("https://go.paisakamalo.in/", "https://techkeshri.com/", 5.0),
    "rocklink.in": ("https://rocklink.in/", "https://rocklink.in/", 7.0),
    "dulink.in": ("https://tekcrypt.in/tek/", "https://tekcrypt.in/tek/", 10.0),
    "tekcrypt.in": ("https://tekcrypt.in/tek/", "https://tekcrypt.in/tek/", 10.0),
    "ser2.crazyblog.in": ("https://ser3.crazyblog.in/", "https://ser3.crazyblog.in/", 7.0),
    "bitshorten.com": ("https://bitshorten.com/", "https://bitshorten.com/", 7.0),
    "gtlinks.me": ("https://gtlinks.me/", "https://gtlinks.me/", 7.0),
    "thinfi.com": ("https://thinfi.com/", "https://thinfi.com/", 7.0),
    "hypershort.com": ("https://hypershort.com/", "https://hypershort.com/", 7.0),
    "shortly.xyz": ("https://www.shortly.xyz/", "https://www.shortly.xyz/", 7.0),
    "shrinkme.click": (None, "https://mrproblogger.com/", 8.0),
    "gplinks.co": (None, "https://mynewsmedia.co/", 8.0),
    "gplinks.in": (None, "https://mynewsmedia.co/", 8.0),
}

KNOWN_SHORTENER_DOMAINS = (
    "ouo.io",
    "ouo.press",
    "sfl.gl",
    "linkvertise.com",
    "link-target.net",
    "link-center.net",
    "link-hub.net",
    "direct-link.net",
    "aylink.co",
    "ay.live",
    "cpmlink.co",
    "cpmlink.pro",
    "adf.ly",
    "boost.ink",
    "mboost.me",
    "shareus.in",
    "oii.la",
    "tpi.li",
    "aii.sh",
    "bit.ly",
    "tinyurl.com",
    "t.co",
    "is.gd",
    "v.gd",
    "cutt.ly",
    "rb.gy",
    "shorturl.at",
    "s.id",
    *ADLINKFLY_CONFIGS.keys(),
)


def is_known_shortener_host(hostname: str) -> bool:
    """Check whether `hostname` belongs to a known shortener or ad-wall family."""
    return host_matches(hostname, KNOWN_SHORTENER_DOMAINS)


def _extract_timer(html: str, default: float = 5.0) -> float:
    for pattern in TIMER_PATTERNS:
        if m := pattern.search(html):
            val = float(m.group(1))
            if 0 < val <= 20:
                return val
    return default


def _resolve_ouo(url: str, session: Any) -> ShortenerOutcome:
    """Resolve ouo.io / ouo.press via 3-step CSRF POST dance with curl_cffi."""
    normalized = url.replace("ouo.press", "ouo.io")
    parsed = urlparse(normalized)
    short_id = parsed.path.strip("/").rsplit("/", 1)[-1]
    if not short_id:
        return ShortenerOutcome("error", handler="ouo", detail="Empty ouo ID segment")

    base = f"{parsed.scheme}://{parsed.netloc}"
    go_url = f"{base}/go/{short_id}"
    final_url = f"{base}/xreallcygo/{short_id}"

    r1 = session.get(normalized, allow_redirects=True)
    kind, blockers = detect_blocker(r1.status_code, r1.text, r1.url)
    if kind:
        return ShortenerOutcome(
            "captcha_required" if kind == "captcha_required" else "error",
            handler="ouo",
            detail=f"ouo blocked at entry ({r1.status_code})",
            blockers=blockers,
        )

    tok1 = extract_hidden_inputs(r1.text).get("_token", "")
    if not tok1:
        return ShortenerOutcome("error", handler="ouo", detail="Missing _token on ouo landing")

    r2 = session.post(
        go_url,
        data={"_token": tok1, "x-token": "", "v-token": "vm"},
        headers={"Origin": base, "Referer": normalized},
        allow_redirects=False,
    )
    if r2.status_code != 200:
        return ShortenerOutcome("error", handler="ouo", detail=f"ouo /go/ status {r2.status_code}")

    tok2 = extract_hidden_inputs(r2.text).get("_token", "")
    if not tok2:
        return ShortenerOutcome("error", handler="ouo", detail="Missing _token on ouo /go/ step")

    r3 = session.post(
        final_url,
        data={"_token": tok2, "x-token": ""},
        headers={"Origin": base, "Referer": go_url},
        allow_redirects=False,
    )
    location = clean_url(r3.headers.get("Location", ""))
    if r3.status_code in (301, 302, 303, 307, 308) and is_http_url(location):
        return ShortenerOutcome("resolved", target_url=location, handler="ouo", detail="3-step CSRF resolved")
    return ShortenerOutcome("error", handler="ouo", detail=f"ouo /xreallcygo/ returned {r3.status_code}")


def _resolve_linkvertise(url: str, session: Any) -> ShortenerOutcome:
    """Resolve Linkvertise links via public GraphQL detail mutation sequence."""
    parsed = urlparse(url)
    parts = [p for p in parsed.path.strip("/").split("/") if p]
    if len(parts) < 2:
        return ShortenerOutcome("error", handler="linkvertise", detail="URL missing userId/slug path")

    endpoint = "https://publisher.linkvertise.com/graphql"
    ident = {"userIdAndUrl": {"user_id": parts[0], "url": parts[1]}}
    headers = {
        "Origin": "https://linkvertise.com",
        "Referer": "https://linkvertise.com/",
        "Content-Type": "application/json",
    }
    q1 = (
        "mutation getDetailPageContent($a:PublicLinkIdentificationInput!,$o:String,"
        "$ad:CustomAdOfferProviderAdditionalData!){getDetailPageContent("
        "linkIdentificationInput:$a,origin:$o,additional_data:$ad){access_token}}"
    )
    q2 = (
        "mutation completeDetailPageContent($a:PublicLinkIdentificationInput!,"
        "$c:CompleteDetailPageContentInput!){completeDetailPageContent("
        "linkIdentificationInput:$a,completeDetailPageContentInput:$c){TARGET}}"
    )
    q3 = (
        "mutation getDetailPageTarget($a:PublicLinkIdentificationInput!,$t:String!)"
        "{getDetailPageTarget(linkIdentificationInput:$a,token:$t){url}}"
    )

    r1 = safe_json(
        session.post(
            endpoint,
            json={
                "operationName": "getDetailPageContent",
                "variables": {
                    "a": ident,
                    "o": "sharing",
                    "ad": {"taboola": {"user_id": "fallbackUserId", "url": url}},
                },
                "query": q1,
            },
            headers=headers,
        )
    )
    token = (((r1.get("data") or {}).get("getDetailPageContent") or {}).get("access_token"))
    if not token:
        return ShortenerOutcome("error", handler="linkvertise", detail="GraphQL getDetailPageContent failed")

    r2 = safe_json(
        session.post(
            endpoint,
            json={
                "operationName": "completeDetailPageContent",
                "variables": {"a": ident, "c": {"access_token": token}},
                "query": q2,
            },
            headers=headers,
        )
    )
    target_tok = (((r2.get("data") or {}).get("completeDetailPageContent") or {}).get("TARGET"))
    if not target_tok:
        return ShortenerOutcome("error", handler="linkvertise", detail="GraphQL completeDetailPageContent failed")

    r3 = safe_json(
        session.post(
            endpoint,
            json={
                "operationName": "getDetailPageTarget",
                "variables": {"a": ident, "t": target_tok},
                "query": q3,
            },
            headers=headers,
        )
    )
    final = clean_url((((r3.get("data") or {}).get("getDetailPageTarget") or {}).get("url")) or "")
    if is_http_url(final):
        return ShortenerOutcome("resolved", target_url=final, handler="linkvertise", detail="GraphQL target fetched")
    return ShortenerOutcome("error", handler="linkvertise", detail="GraphQL getDetailPageTarget returned empty URL")


def _resolve_safelinku(url: str, session: Any) -> ShortenerOutcome:
    """Resolve SafelinkU (sfl.gl) form -> article -> /api/session -> /api/verify -> /api/go."""
    entry = session.get(url, allow_redirects=True)
    kind, blockers = detect_blocker(entry.status_code, entry.text, entry.url)
    if kind == "captcha_required":
        return ShortenerOutcome("captcha_required", handler="safelinku", detail="Blocked at entry", blockers=blockers)

    action, hidden = extract_form_data(entry.text, entry.url)
    if not action or not hidden:
        if token_url := extract_token_tail_url(entry.text, hidden):
            return ShortenerOutcome("resolved", target_url=token_url, handler="safelinku", detail="Token tail decoded")
        return ShortenerOutcome("error", handler="safelinku", detail="Entry redirect form not found")

    from urllib.parse import urlencode

    redir_url = f"{action}?{urlencode(hidden)}"
    redir = session.get(redir_url, allow_redirects=False, headers={"Referer": entry.url})
    article_url = urljoin(action, redir.headers.get("Location", ""))
    if not is_http_url(article_url):
        return ShortenerOutcome("error", handler="safelinku", detail="Missing SafelinkU article redirect")

    article = session.get(article_url, allow_redirects=True, headers={"Referer": redir_url})
    parsed_art = urlparse(article.url)
    app_base = f"{parsed_art.scheme}://{parsed_art.netloc}"
    api_headers = {
        "Accept": "application/json, text/plain, */*",
        "Content-Type": "application/json",
        "Origin": app_base,
        "Referer": article.url,
    }

    sess_payload = safe_json(session.post(f"{app_base}/api/session", json={}, headers=api_headers))
    if sess_payload.get("captcha"):
        return ShortenerOutcome(
            "captcha_required",
            handler="safelinku",
            detail="SafelinkU requested interactive CAPTCHA",
            blockers=[f"SafelinkU CAPTCHA: {sess_payload.get('captcha')}"],
        )

    wait_sec = 10.0 if int(sess_payload.get("step") or 1) == 1 else 3.0
    time.sleep(wait_sec)

    session.post(
        f"{app_base}/api/verify",
        json={"_a": True, "captcha": None, "passcode": None},
        headers={**api_headers, "Idempotency-Key": str(uuid.uuid4())},
    )
    go_payload = safe_json(
        session.post(
            f"{app_base}/api/go",
            json={"key": hidden.get("alias"), "size": 0, "_dvc": "desktop"},
            headers={**api_headers, "Idempotency-Key": str(uuid.uuid4())},
        )
    )
    ready_url = clean_url(str(go_payload.get("url") or ""))
    if not is_http_url(ready_url):
        return ShortenerOutcome("error", handler="safelinku", detail="SafelinkU /api/go returned no ready URL")

    ready = session.get(ready_url, allow_redirects=True, headers={"Referer": article.url})
    target = extract_html_redirect(ready.text, ready.url) or extract_token_tail_url(ready.text)
    if target and is_http_url(target):
        return ShortenerOutcome("resolved", target_url=target, handler="safelinku", detail="SafelinkU API flow completed")
    return ShortenerOutcome("error", handler="safelinku", detail="Final redirect not found on ready page")


def _resolve_aylink_family(url: str, session: Any) -> ShortenerOutcome:
    """Resolve aylink.co / ay.live / cpmlink.pro token + /get/tk + /links/go2 flow."""
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if "ay.live" in host:
        probe = session.get(url, allow_redirects=True)
        slug = probe.url.rstrip("/").rsplit("/", 1)[-1]
        base = "https://aylink.co"
        target_url = f"{base}/{slug}"
    else:
        base = f"{parsed.scheme}://{parsed.netloc}"
        target_url = url

    page = session.get(target_url, allow_redirects=True)
    html = page.text
    _a = re.search(r"_a\s*=\s*'([^']+)'", html)
    _t = re.search(r"_t\s*=\s*'([^']+)'", html)
    _d = re.search(r"_d\s*=\s*'([^']+)'", html)
    csrf = extract_hidden_inputs(html).get("csrf") or ""
    tok = re.search(r"\['token'\]\s*=\s*'([^']+)'", html)
    alias_m = re.search(r"app\['alias'\]\s*=\s*'([^']+)'", html)
    slug = alias_m.group(1) if alias_m else page.url.rstrip("/").rsplit("/", 1)[-1]

    if not (_a and _t and _d and csrf and tok):
        return ShortenerOutcome("error", handler="aylink", detail="Missing aylink/cpmlink token variables")

    ajax_headers = {
        "Origin": base,
        "Referer": page.url,
        "X-Requested-With": "XMLHttpRequest",
        "Accept": "application/json, text/javascript, */*; q=0.01",
    }
    tk_json = safe_json(
        session.post(
            f"{base}/get/tk",
            data={"_a": _a.group(1), "_t": _t.group(1), "_d": _d.group(1)},
            headers=ajax_headers,
        )
    )
    th = tk_json.get("th")
    if not th:
        return ShortenerOutcome("error", handler="aylink", detail="/get/tk did not return th token")

    signal = json.dumps({
        "t": int(time.time()),
        "d": 5,
        "m": {"move": 5, "click": 1, "scroll": 1, "key": 0, "touch": 0, "focus": 1},
        "f": {"webdriver": False, "headless": False, "noPlugins": False, "mobile": False},
    })
    go2_json = safe_json(
        session.post(
            f"{base}/links/go2",
            data={
                "alias": slug,
                "csrf": csrf,
                "tkn": th,
                "visitor_token": tok.group(1),
                "signal": signal,
            },
            headers=ajax_headers,
        )
    )
    final = clean_url(str(go2_json.get("url") or ""))
    if "bildirim.online" in final:
        b_html = session.get(final, headers={"Referer": page.url}).text
        if m := re.search(r"url\s*=\s*'([^']+)'", b_html):
            final = clean_url(m.group(1))
    if is_http_url(final):
        return ShortenerOutcome("resolved", target_url=final, handler="aylink", detail="Token flow completed")
    return ShortenerOutcome("error", handler="aylink", detail="/links/go2 returned no URL")


def _resolve_adfly(url: str, session: Any) -> ShortenerOutcome:
    resp = session.get(url, allow_redirects=True)
    if m := re.search(r"var\s+ysmm\s*=\s*'([^']+)'", resp.text):
        if decoded := decode_adfly_ysmm(m.group(1)):
            return ShortenerOutcome("resolved", target_url=decoded, handler="adfly", detail="ysmm XOR decoded")
    return ShortenerOutcome("error", handler="adfly", detail="ysmm variable not found")


def _resolve_boost(url: str, session: Any) -> ShortenerOutcome:
    resp = session.get(url, allow_redirects=True)
    if m := re.search(r'kekw\s*=\s*["\']([^"\']+)["\']', resp.text):
        if decoded := decode_base64_url(m.group(1)):
            return ShortenerOutcome("resolved", target_url=decoded, handler="boost", detail="kekw base64 decoded")
    if redir := extract_html_redirect(resp.text, resp.url):
        return ShortenerOutcome("resolved", target_url=redir, handler="boost", detail="HTML redirect extracted")
    return ShortenerOutcome("error", handler="boost", detail="Boost target not found")


def _resolve_shareus(url: str, session: Any) -> ShortenerOutcome:
    token = url.split("=")[-1].strip()
    if not token:
        return ShortenerOutcome("error", handler="shareus", detail="Missing shareus shortid")
    resp = session.get(f"https://us-central1-my-apps-server.cloudfunctions.net/r?shortid={token}")
    candidate = clean_url(resp.text)
    if is_http_url(candidate):
        return ShortenerOutcome("resolved", target_url=candidate, handler="shareus", detail="Cloud function resolved")
    return ShortenerOutcome("error", handler="shareus", detail="Invalid response from shareus endpoint")


def _resolve_adlinkfly_form(
    url: str,
    session: Any,
    front_base: str | None = None,
    referer: str | None = None,
    default_wait: float = 5.0,
    handler_name: str = "adlinkfly",
) -> ShortenerOutcome:
    """Shared solver for AdLinkFly clones using referer spoofing and `form#go-link`."""
    parsed = urlparse(url)
    slug = parsed.path.strip("/").rsplit("/", 1)[-1]
    target = urljoin(front_base, slug) if front_base and slug else url

    headers = {"Referer": referer} if referer else {}
    if handler_name == "pkin.me":
        headers["User-Agent"] = MOBILE_USER_AGENT

    entry = session.get(target, headers=headers, allow_redirects=True)

    # Check if an embedded token or redirect already exposes the destination
    if tok := extract_token_tail_url(entry.text):
        return ShortenerOutcome("resolved", target_url=tok, handler=handler_name, detail="Token tail decoded")
    if redir := extract_html_redirect(entry.text, entry.url):
        if urlparse(redir).netloc != urlparse(entry.url).netloc:
            return ShortenerOutcome("resolved", target_url=redir, handler=handler_name, detail="HTML redirect extracted")

    kind, blockers = detect_blocker(entry.status_code, entry.text, entry.url)
    if kind == "captcha_required":
        return ShortenerOutcome("captcha_required", handler=handler_name, detail="Blocked by CAPTCHA", blockers=blockers)

    action, form_data = extract_form_data(
        entry.text,
        entry.url,
        form_xpath="//form[@id='go-link'] | //form[contains(@action, 'links/go')]",
    )
    if not action or not form_data:
        return ShortenerOutcome(
            "error" if front_base else "no_match",
            handler=handler_name,
            detail="form#go-link not found",
        )

    wait_sec = min(_extract_timer(entry.text, default=default_wait) + 0.3, 15.0)
    time.sleep(wait_sec)

    entry_parsed = urlparse(entry.url)
    origin = f"{entry_parsed.scheme}://{entry_parsed.netloc}"
    post_resp = session.post(
        action,
        data=form_data,
        headers={
            "Origin": origin,
            "Referer": entry.url,
            "X-Requested-With": "XMLHttpRequest",
            "Accept": "application/json, text/javascript, */*; q=0.01",
        },
        allow_redirects=False,
    )
    payload = safe_json(post_resp)
    final = clean_url(str(payload.get("url") or post_resp.headers.get("Location") or ""))
    if is_http_url(final):
        return ShortenerOutcome(
            "resolved",
            target_url=final,
            handler=handler_name,
            detail=f"Submitted go-link after {wait_sec:.1f}s timer",
        )
    return ShortenerOutcome("error", handler=handler_name, detail=payload.get("message") or "Empty go-link response")


def resolve_shortener_step(url: str, session: Any) -> ShortenerOutcome:
    """Resolve one hop using dedicated shortener handlers or generic HTTP/HTML extraction."""
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()

    # Exact domain / family dispatch
    if host_matches(host, ("ouo.io", "ouo.press")):
        return _resolve_ouo(url, session)
    if host_matches(host, ("linkvertise.com", "link-target.net", "link-center.net", "link-hub.net", "direct-link.net")):
        return _resolve_linkvertise(url, session)
    if host_matches(host, ("sfl.gl",)):
        return _resolve_safelinku(url, session)
    if host_matches(host, ("aylink.co", "ay.live", "cpmlink.co", "cpmlink.pro")):
        return _resolve_aylink_family(url, session)
    if host_matches(host, ("adf.ly",)):
        return _resolve_adfly(url, session)
    if host_matches(host, ("boost.ink", "mboost.me")):
        return _resolve_boost(url, session)
    if host_matches(host, ("shareus.in",)):
        return _resolve_shareus(url, session)

    for domain, (front_base, referer, wait_sec) in ADLINKFLY_CONFIGS.items():
        if host_matches(host, (domain,)):
            return _resolve_adlinkfly_form(
                url,
                session,
                front_base=front_base,
                referer=referer,
                default_wait=wait_sec,
                handler_name=domain,
            )

    # Generic single-hop HTTP redirect + token-tail + meta/JS + generic AdLinkFly probe
    resp = session.get(url, allow_redirects=False)
    if resp.status_code in (301, 302, 303, 307, 308):
        loc = clean_url(urljoin(url, resp.headers.get("Location", "")))
        if is_http_url(loc) and loc != url:
            return ShortenerOutcome("resolved", target_url=loc, handler="http_redirect", detail=f"HTTP {resp.status_code}")

    if tok := extract_token_tail_url(resp.text):
        return ShortenerOutcome("resolved", target_url=tok, handler="token_tail", detail="Decoded embedded Base64 token")

    if redir := extract_html_redirect(resp.text, resp.url):
        if redir != url:
            return ShortenerOutcome("resolved", target_url=redir, handler="html_redirect", detail="Meta/JS redirect")

    kind, blockers = detect_blocker(resp.status_code, resp.text, resp.url)
    if kind == "captcha_required":
        return ShortenerOutcome("captcha_required", handler="blocker_detect", detail="CAPTCHA/CF gate hit", blockers=blockers)

    action, form_data = extract_form_data(
        resp.text,
        resp.url,
        form_xpath="//form[@id='go-link'] | //form[contains(@action, 'links/go')]",
    )
    if action and form_data:
        return _resolve_adlinkfly_form(url, session, handler_name="adlinkfly_generic")

    return ShortenerOutcome("no_match", handler="generic", detail=f"Settled at HTTP {resp.status_code}")
