"""Zero-request URL, parameter, encoding, and HTML payload decoders."""

from __future__ import annotations

import base64
import codecs
import html as html_lib
import ipaddress
import re
from typing import Iterable
from urllib.parse import parse_qs, urlencode, unquote, urljoin, urlparse, urlunparse

from lxml import html as lxml_html

TRACKING_PARAMS = frozenset({
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "fbclid",
    "gclid",
    "dclid",
    "mc_cid",
    "mc_eid",
    "si",
    "_hsenc",
    "_hsmi",
})

REDIRECT_PARAM_KEYS = (
    "url",
    "u",
    "r",
    "dest",
    "destination",
    "target",
    "to",
    "go",
    "link",
    "q",
    "next",
    "data",
    "site",
    "redirect",
    "redir",
    "token",
    "id",
)

BASE64_URL_RE = re.compile(r"aHR0c[A-Za-z0-9+/_=-]{6,}")
URL_IN_TEXT_RE = re.compile(r"https?://[^\s\"'<>\\]+")
META_REFRESH_RE = re.compile(
    r'<meta[^>]+http-equiv=["\']?refresh["\']?[^>]+content=["\'][^"\']*url\s*=\s*([^"\'>\s]+)',
    re.IGNORECASE,
)
JS_LOCATION_RE = re.compile(
    r"(?:window|top|self|document)\.location(?:\.href)?\s*=\s*[\"']([^\"']+)[\"']"
    r"|(?:window|top|self)\.location\.(?:replace|assign)\(\s*[\"']([^\"']+)[\"']\s*\)",
    re.IGNORECASE,
)


def is_http_url(value: str | None) -> bool:
    """Validate that a string is an http(s) URL with a non-empty host."""
    if not value or not isinstance(value, str):
        return False
    parsed = urlparse(value.strip())
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def is_safe_public_url(value: str | None) -> bool:
    """Validate http(s) URL and block loopback, link-local, or private network hosts (SSRF guard)."""
    if not is_http_url(value):
        return False
    host = (urlparse(value.strip()).hostname or "").lower().rstrip(".")
    if not host or host in {"localhost", "metadata.google.internal"} or host.endswith(".local"):
        return False
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified:
            return False
    except ValueError:
        pass
    return True


def clean_url(url: str, strip_tracking: bool = False) -> str:
    """Normalize whitespace, surrounding quotes, and optionally strip tracking query keys."""
    cleaned = html_lib.unescape(url.strip().strip("\"'"))
    if not cleaned:
        return ""
    parsed = urlparse(cleaned)
    if not parsed.scheme:
        return cleaned
    if not strip_tracking or not parsed.query:
        return cleaned
    filtered = [
        (k, v)
        for k, v in parse_qs(parsed.query, keep_blank_values=True).items()
        if k.lower() not in TRACKING_PARAMS
        for v in v
    ]
    return urlunparse(parsed._replace(query=urlencode(filtered)))


def decode_base64_url(raw: str) -> str | None:
    """Decode standard or URL-safe Base64 if the decoded payload starts with an HTTP URL."""
    if not raw:
        return None
    candidate = unquote(raw.strip())
    candidate = candidate.replace("-", "+").replace("_", "/")
    pad = len(candidate) % 4
    if pad:
        candidate += "=" * (4 - pad)
    try:
        decoded = base64.b64decode(candidate, validate=False).decode("utf-8", errors="ignore").strip()
    except Exception:
        return None
    if is_http_url(decoded):
        return clean_url(decoded)
    match = URL_IN_TEXT_RE.search(decoded)
    if match and is_http_url(match.group(0)):
        return clean_url(match.group(0))
    return None


def decode_rot13_url(raw: str) -> str | None:
    """Decode ROT13 payloads when they reveal a valid HTTP(S) URL."""
    if not raw:
        return None
    decoded = codecs.decode(raw.strip(), "rot_13")
    if is_http_url(decoded):
        return clean_url(decoded)
    return None


def decode_adfly_ysmm(ysmm: str) -> str | None:
    """Decode AdF.ly `ysmm` obfuscated URL token (split + XOR + Base64)."""
    if not ysmm:
        return None
    first = ""
    second = ""
    for idx, ch in enumerate(ysmm):
        if idx % 2 == 0:
            first += ch
        else:
            second = ch + second
    chars = list(first + second)
    key = "ABCEDFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
    for idx in range(len(chars) - 1):
        a = key.find(chars[idx])
        b = key.find(chars[idx + 1])
        if a >= 0 and b >= 0:
            xor_val = a ^ b
            if xor_val < len(key):
                chars[idx] = key[xor_val]
    joined = "".join(chars)
    pad = len(joined) % 4
    if pad:
        joined += "=" * (4 - pad)
    try:
        decoded = base64.b64decode(joined).decode("utf-8", errors="replace")
    except Exception:
        return None
    target = decoded[16:]
    return clean_url(target) if is_http_url(target) else None


def unwrap_candidate_value(value: str) -> str | None:
    """Attempt multi-layer URL unquote, Base64, and ROT13 decoding on a raw token string."""
    current = value.strip()
    for _ in range(3):
        unquoted = unquote(current)
        if unquoted == current:
            break
        current = unquoted

    if is_http_url(current):
        return clean_url(current)

    b64 = decode_base64_url(current)
    if b64:
        return b64

    rot = decode_rot13_url(current)
    if rot:
        return rot

    match = BASE64_URL_RE.search(current)
    if match:
        return decode_base64_url(match.group(0))
    return None


def extract_url_from_params(url: str) -> str | None:
    """Extract an embedded target URL from query parameters or fragment without HTTP calls."""
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    qs = parse_qs(parsed.query)

    # Google redirect wrapper (/url?q=...)
    if host.endswith("google.com") and parsed.path == "/url":
        for key in ("q", "url"):
            if key in qs and qs[key]:
                candidate = unwrap_candidate_value(qs[key][0])
                if candidate and candidate != url:
                    return candidate

    for key in REDIRECT_PARAM_KEYS:
        for raw in qs.get(key, ()):
            candidate = unwrap_candidate_value(raw)
            if candidate and candidate != url:
                return candidate

    if parsed.fragment:
        candidate = unwrap_candidate_value(parsed.fragment)
        if candidate and candidate != url:
            return candidate
    return None


def extract_hidden_inputs(html: str) -> dict[str, str]:
    """Parse `<input>` elements from HTML and return `{name: value}` mapping."""
    if not html:
        return {}
    try:
        doc = lxml_html.fromstring(html)
    except Exception:
        return {}
    data: dict[str, str] = {}
    for inp in doc.xpath("//input[@name]"):
        name = (inp.get("name") or "").strip()
        if name:
            data[name] = inp.get("value") or ""
    return data


def extract_form_data(html: str, base_url: str, form_xpath: str = "//form") -> tuple[str | None, dict[str, str]]:
    """Extract `(resolved_action_url, inputs)` for the first matching form."""
    if not html:
        return None, {}
    try:
        doc = lxml_html.fromstring(html)
    except Exception:
        return None, {}
    forms = doc.xpath(form_xpath)
    if not forms:
        return None, {}
    form = forms[0]
    action = form.get("action") or ""
    resolved_action = urljoin(base_url, action) if action else base_url
    data: dict[str, str] = {}
    for inp in form.xpath(".//input[@name]"):
        name = (inp.get("name") or "").strip()
        if name:
            data[name] = inp.get("value") or ""
    return resolved_action, data


def extract_html_redirect(html: str, base_url: str) -> str | None:
    """Detect deterministic meta-refresh or inline JS `window.location` redirects."""
    if not html:
        return None
    if meta := META_REFRESH_RE.search(html):
        candidate = clean_url(urljoin(base_url, meta.group(1)))
        if is_http_url(candidate):
            return candidate

    for match in JS_LOCATION_RE.finditer(html):
        raw = next((g for g in match.groups() if g), "")
        if not raw or raw.startswith(("javascript:", "#")):
            continue
        candidate = clean_url(urljoin(base_url, raw))
        if is_http_url(candidate):
            return candidate
    return None


def extract_token_tail_url(html: str, hidden_inputs: dict[str, str] | None = None) -> str | None:
    """Extract `aHR0c...` Base64-encoded target URLs embedded in hidden tokens or scripts."""
    inputs = hidden_inputs if hidden_inputs is not None else extract_hidden_inputs(html)
    for key in ("token", "url", "link", "target", "data"):
        if val := inputs.get(key):
            decoded = unwrap_candidate_value(val)
            if decoded:
                return decoded

    for match in BASE64_URL_RE.finditer(html):
        decoded = decode_base64_url(match.group(0))
        if decoded:
            return decoded
    return None


def detect_blocker(status_code: int, html: str, current_url: str = "") -> tuple[str | None, list[str]]:
    """Identify Cloudflare/anti-bot challenges or interactive CAPTCHA gates."""
    lower = html.lower() if html else ""
    blockers: list[str] = []

    if status_code in (403, 503) and any(
        sig in lower
        for sig in (
            "just a moment...",
            "attention required! | cloudflare",
            "cf-browser-verification",
            "cf_chl_opt",
            "__cf_chl",
        )
    ):
        blockers.append("Cloudflare challenge / anti-bot gate")

    if "challenges.cloudflare.com/turnstile" in lower or "cf-turnstile" in lower:
        blockers.append("Cloudflare Turnstile CAPTCHA")
    if "google.com/recaptcha" in lower or "g-recaptcha" in lower or "grecaptcha" in lower:
        blockers.append("Google reCAPTCHA")
    if "hcaptcha.com" in lower or "h-captcha" in lower:
        blockers.append("hCaptcha")
    if "iconcaptcha" in lower or "_iconcaptcha-token" in lower:
        blockers.append("IconCaptcha")

    if blockers:
        return "captcha_required", list(dict.fromkeys(blockers))
    if status_code == 403:
        return "blocked", [f"HTTP 403 Forbidden at {current_url or 'target'}"]
    return None, []


def host_matches(hostname: str, domains: Iterable[str]) -> bool:
    """Return True if `hostname` equals or is a subdomain of any domain in `domains`."""
    host = hostname.lower().rstrip(".")
    return any(host == d or host.endswith(f".{d}") for d in domains)
