"""Direct download link extractors for file hosters (Sfile, MediaFire, Pixeldrain, Gofile, etc.)."""

from __future__ import annotations

import hashlib
import re
import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qs, urljoin, urlparse

from lxml import html as lxml_html

from .decoders import clean_url, detect_blocker, host_matches, is_http_url
from .http_client import DEFAULT_USER_AGENT, MOBILE_USER_AGENT, safe_json
from .models import FileMetadata

SFILE_DOMAINS = ("sfile.mobi", "sfile.co")
MEDIAFIRE_DOMAINS = ("mediafire.com",)
PIXELDRAIN_DOMAINS = ("pixeldrain.com", "pixeldrain.net")
GOFILE_DOMAINS = ("gofile.io",)
BUZZHEAVIER_DOMAINS = ("buzzheavier.com",)
KRAKENFILES_DOMAINS = ("krakenfiles.com",)
FICHIER_DOMAINS = ("1fichier.com",)

SFILE_DIRECT_SCRIPT_RE = re.compile(
    r"https:(?:\\/|/){2}download\d+\.sfile\.(?:co|mobi)(?:\\/|/)downloadfile(?:\\/|/)\d+(?:\\/|/)\d+(?:\\/|/)[a-z0-9]+(?:\\/|/)[^\s'\"\\]+\.[a-z0-9]+(?:\?[^\"'\s]+)?",
    re.IGNORECASE,
)


@dataclass(slots=True)
class HosterExtraction:
    """Extracted direct download link(s) and file metadata from a file hoster."""

    status: str  # "resolved" | "captcha_required" | "error"
    direct_url: str | None = None
    metadata: FileMetadata | None = None
    detail: str = ""
    blockers: list[str] | None = None


def detect_hoster(url: str) -> str | None:
    """Return canonical hoster key if URL belongs to a supported file hoster."""
    host = (urlparse(url).hostname or "").lower()
    mapping = (
        ("sfile", SFILE_DOMAINS),
        ("mediafire", MEDIAFIRE_DOMAINS),
        ("pixeldrain", PIXELDRAIN_DOMAINS),
        ("gofile", GOFILE_DOMAINS),
        ("buzzheavier", BUZZHEAVIER_DOMAINS),
        ("krakenfiles", KRAKENFILES_DOMAINS),
        ("1fichier", FICHIER_DOMAINS),
    )
    for name, domains in mapping:
        if host_matches(host, domains):
            return name
    return None


def _split_password(url: str) -> tuple[str, str]:
    """Support optional `url::password` syntax for protected archives."""
    if "::" in url:
        base, password = url.rsplit("::", 1)
        return base, password
    return url, ""


def parse_sfile_initial_html(html_text: str, page_url: str) -> tuple[FileMetadata, str | None]:
    """Parse metadata and intermediate download URL (`data-dw-url` or `href`) from Sfile page."""
    doc = lxml_html.fromstring(html_text)
    filename = (
        (doc.xpath("//div[contains(@class,'overflow-hidden')]//img/@alt") or [None])[0]
        or (doc.xpath("//img[contains(@class,'intro')]/@alt") or [None])[0]
        or (doc.xpath("//h1/text()") or [None])[0]
    )
    meta_vals = [t.strip() for t in doc.xpath("//div[contains(@class,'divide-y')]//span[contains(@class,'font-semibold')]/text()") if t.strip()]
    mimetype = (doc.xpath("//div[contains(@class,'divide-y')]//span/text()") or [None])[0]
    size = next((v for v in meta_vals if any(u in v.upper() for u in ("KB", "MB", "GB", "B"))), None)
    if not size:
        list_text = " ".join(doc.xpath("//div[contains(@class,'list')]//text()"))
        if m := re.search(r"\(([\d.,]+\s*(?:KB|MB|GB|B))\)", list_text, re.IGNORECASE):
            size = m.group(1)

    dl_url = (
        (doc.xpath("//*[@id='download']/@data-dw-url") or [None])[0]
        or (doc.xpath("//a[@id='download']/@href") or [None])[0]
    )
    resolved_dl = urljoin(page_url, dl_url.strip()) if dl_url else None
    return (
        FileMetadata(
            hoster="sfile",
            filename=filename.strip() if isinstance(filename, str) else None,
            size=size,
            mimetype=mimetype.strip() if isinstance(mimetype, str) else None,
        ),
        resolved_dl,
    )


def parse_sfile_process_html(html_text: str, page_url: str) -> str | None:
    """Extract the final `downloadXX.sfile.../downloadfile/...` URL from Sfile's step-2 page."""
    if m := SFILE_DIRECT_SCRIPT_RE.search(html_text):
        return clean_url(m.group(0).replace("\\/", "/"))

    doc = lxml_html.fromstring(html_text)
    for xpath_expr in ("//a[@id='download']/@href", "//a[contains(@href, 'downloadfile')]/@href"):
        if links := doc.xpath(xpath_expr):
            candidate = clean_url(urljoin(page_url, links[0]))
            if is_http_url(candidate):
                return candidate
    return None


def extract_sfile(url: str, session: Any) -> HosterExtraction:
    """Extract direct download URL from sfile.mobi / sfile.co."""
    headers = {
        "User-Agent": MOBILE_USER_AGENT,
        "Referer": url,
        "sec-fetch-site": "same-origin",
        "sec-fetch-mode": "cors",
    }
    init_resp = session.get(url, headers=headers, allow_redirects=True)
    kind, blockers = detect_blocker(init_resp.status_code, init_resp.text, init_resp.url)
    if kind == "captcha_required":
        return HosterExtraction("captcha_required", detail="Sfile blocked by challenge", blockers=blockers)

    meta, step2_url = parse_sfile_initial_html(init_resp.text, init_resp.url)
    if not step2_url:
        return HosterExtraction("error", metadata=meta, detail="Sfile download trigger URL not found")

    if "downloadfile" in step2_url:
        return HosterExtraction("resolved", direct_url=step2_url, metadata=meta, detail="Direct link on page")

    proc_resp = session.get(
        step2_url,
        headers={**headers, "Referer": init_resp.url},
        allow_redirects=False,
    )
    if proc_resp.status_code in (301, 302, 303, 307, 308):
        loc = clean_url(urljoin(step2_url, proc_resp.headers.get("Location", "")))
        if is_http_url(loc):
            return HosterExtraction("resolved", direct_url=loc, metadata=meta, detail="Sfile Location resolved")

    final_url = parse_sfile_process_html(proc_resp.text, proc_resp.url)
    if final_url and is_http_url(final_url):
        return HosterExtraction("resolved", direct_url=final_url, metadata=meta, detail="Sfile direct link extracted")
    return HosterExtraction("error", metadata=meta, detail="Final Sfile download URL not found")


def parse_mediafire_html(html_text: str, page_url: str) -> tuple[FileMetadata, str | None, str | None]:
    """Parse MediaFire HTML returning `(metadata, direct_url, error_msg)`."""
    doc = lxml_html.fromstring(html_text)
    if errors := doc.xpath("//p[@class='notranslate']/text()"):
        return FileMetadata(hoster="mediafire"), None, errors[0].strip()

    filename = (
        (doc.xpath("//div[contains(@class,'dl-btn-label')]/@title") or [None])[0]
        or (doc.xpath("//div[contains(@class,'filename')]/text()") or [None])[0]
    )
    btn_text = " ".join(doc.xpath("//a[@aria-label='Download file']//text()")).strip()
    size = None
    if m := re.search(r"\(([^)]+)\)", btn_text):
        size = m.group(1).strip()

    meta = FileMetadata(
        hoster="mediafire",
        filename=filename.strip() if isinstance(filename, str) else None,
        size=size,
    )
    links = doc.xpath("//a[@aria-label='Download file']/@href")
    if not links:
        return meta, None, None
    href = links[0].strip()
    if href.startswith("//"):
        href = f"https:{href}"
    elif href.startswith("/"):
        href = urljoin(page_url, href)
    return meta, clean_url(href), None


def extract_mediafire(url: str, session: Any) -> HosterExtraction:
    """Extract MediaFire single file or folder direct links."""
    clean_input, password = _split_password(url)
    if re.match(r"^https?://download\d+\.mediafire\.com/", clean_input):
        return HosterExtraction("resolved", direct_url=clean_input, metadata=FileMetadata(hoster="mediafire"), detail="Already direct URL")

    parsed = urlparse(clean_input)
    if "/folder/" in parsed.path:
        folder_key = parsed.path.split("/folder/", 1)[1].split("/", 1)[0]
        api_url = (
            "https://www.mediafire.com/api/1.5/folder/get_content.php"
            f"?content_type=files&filter=all&order_by=name&order_direction=asc"
            f"&chunk=1&version=1.5&folder_key={folder_key}&response_format=json"
        )
        data = safe_json(session.get(api_url))
        files = (((data.get("response") or {}).get("folder_content") or {}).get("files")) or []
        items = [
            {
                "filename": f.get("filename") or "",
                "size": str(f.get("size") or ""),
                "url": (f.get("links") or {}).get("normal_download") or "",
            }
            for f in files
            if (f.get("links") or {}).get("normal_download")
        ]
        if items:
            return HosterExtraction(
                "resolved",
                direct_url=items[0]["url"],
                metadata=FileMetadata(hoster="mediafire", filename=f"Folder ({len(items)} files)", items=items),
                detail=f"Extracted {len(items)} MediaFire folder entries",
            )
        return HosterExtraction("error", detail="MediaFire folder returned no files")

    normalized = f"{parsed.scheme}://{parsed.netloc}{parsed.path}"
    resp = session.get(normalized, allow_redirects=True)
    doc = lxml_html.fromstring(resp.text)

    if doc.xpath("//div[contains(@class,'passwordPrompt')]"):
        if not password:
            return HosterExtraction("error", detail="MediaFire link requires password (use url::password)")
        resp = session.post(normalized, data={"downloadp": password})
        doc = lxml_html.fromstring(resp.text)
        if doc.xpath("//div[contains(@class,'passwordPrompt')]"):
            return HosterExtraction("error", detail="MediaFire password rejected")

    meta, direct, err = parse_mediafire_html(resp.text, resp.url)
    if err:
        return HosterExtraction("error", metadata=meta, detail=err)

    if not direct:
        if retry := doc.xpath("//a[contains(@class,'retry')]/@href"):
            repair_page = session.get(urljoin(resp.url, retry[0]))
            repair_doc = lxml_html.fromstring(repair_page.text)
            if cont := repair_doc.xpath("//a[@id='continue-btn']/@href"):
                return extract_mediafire(urljoin("https://www.mediafire.com/", cont[0]), session)

    if direct and is_http_url(direct):
        return HosterExtraction("resolved", direct_url=direct, metadata=meta, detail="MediaFire direct download extracted")
    return HosterExtraction("error", metadata=meta, detail="MediaFire download anchor not found")


def extract_pixeldrain(url: str, session: Any) -> HosterExtraction:
    """Resolve Pixeldrain `/u/<id>` file or `/l/<id>` list via official JSON API."""
    parsed = urlparse(url.rstrip("/"))
    parts = [p for p in parsed.path.split("/") if p]
    if len(parts) >= 2 and parts[0] == "l":
        list_id = parts[1]
        data = safe_json(session.get(f"https://pixeldrain.com/api/list/{list_id}"))
        files = data.get("files") or []
        items = [
            {
                "filename": f.get("name") or f.get("id") or "",
                "size": str(f.get("size") or ""),
                "url": f"https://pixeldrain.com/api/file/{f['id']}?download",
            }
            for f in files
            if f.get("id")
        ]
        if items:
            return HosterExtraction(
                "resolved",
                direct_url=items[0]["url"],
                metadata=FileMetadata(hoster="pixeldrain", filename=data.get("title") or "Pixeldrain List", items=items),
                detail=f"Extracted {len(items)} Pixeldrain list files",
            )
        return HosterExtraction("error", detail="Pixeldrain list empty or unavailable")

    file_id = parts[-1] if parts else ""
    if not file_id:
        return HosterExtraction("error", detail="Missing Pixeldrain file ID")

    info = safe_json(session.get(f"https://pixeldrain.com/api/file/{file_id}/info"))
    meta = FileMetadata(
        hoster="pixeldrain",
        filename=info.get("name"),
        size=str(info["size"]) if info.get("size") is not None else None,
        mimetype=info.get("mime_type"),
    )
    return HosterExtraction(
        "resolved",
        direct_url=f"https://pixeldrain.com/api/file/{file_id}?download",
        metadata=meta,
        detail="Pixeldrain direct download URL constructed",
    )


def extract_gofile(url: str, session: Any) -> HosterExtraction:
    """Extract Gofile direct link(s) using guest token + X-Website-Token content API."""
    clean_input, password = _split_password(url)
    content_id = urlparse(clean_input).path.rstrip("/").rsplit("/", 1)[-1]
    if not content_id:
        return HosterExtraction("error", detail="Missing Gofile content ID")

    acc = safe_json(session.post("https://api.gofile.io/accounts", headers={"User-Agent": DEFAULT_USER_AGENT}))
    token = (acc.get("data") or {}).get("token")
    if acc.get("status") != "ok" or not token:
        return HosterExtraction("error", detail="Failed to obtain Gofile guest account token")

    time_slot = int(time.time()) // 14400
    wt = hashlib.sha256(f"{DEFAULT_USER_AGENT}::en-US::{token}::{time_slot}::gf2026x".encode()).hexdigest()
    api_url = f"https://api.gofile.io/contents/{content_id}?cache=true"
    if password:
        api_url += f"&password={hashlib.sha256(password.encode()).hexdigest()}"

    data = safe_json(
        session.get(
            api_url,
            headers={
                "User-Agent": DEFAULT_USER_AGENT,
                "Authorization": f"Bearer {token}",
                "X-Website-Token": wt,
                "X-BL": "en-US",
            },
        )
    )
    if data.get("status") != "ok":
        return HosterExtraction("error", detail=f"Gofile error: {data.get('status')}")

    root = data.get("data") or {}
    children = list((root.get("children") or {}).values())
    items = [
        {
            "filename": c.get("name") or "",
            "size": str(c.get("size") or ""),
            "url": c.get("link") or "",
        }
        for c in children
        if c.get("link")
    ]
    if not items and root.get("link"):
        items = [{"filename": root.get("name") or "", "size": str(root.get("size") or ""), "url": root["link"]}]
    if not items:
        return HosterExtraction("error", detail="Gofile returned no downloadable files")

    return HosterExtraction(
        "resolved",
        direct_url=items[0]["url"],
        metadata=FileMetadata(
            hoster="gofile",
            filename=items[0]["filename"] if len(items) == 1 else f"{root.get('name', 'Gofile')} ({len(items)} files)",
            size=items[0]["size"] if len(items) == 1 else None,
            items=items if len(items) > 1 else [],
        ),
        detail="Gofile content API resolved",
    )


def extract_buzzheavier(url: str, session: Any) -> HosterExtraction:
    """Extract Buzzheavier direct link via `hx-get` and `Hx-Redirect` response header."""
    def _hx_fetch(dl_endpoint: str) -> str | None:
        base = dl_endpoint.split("/download")[0]
        r = session.get(
            dl_endpoint,
            headers={
                "Referer": base,
                "hx-current-url": base,
                "hx-request": "true",
                "priority": "u=1, i",
            },
            allow_redirects=False,
        )
        loc = clean_url(r.headers.get("Hx-Redirect") or r.headers.get("Location") or "")
        return loc if is_http_url(loc) else None

    resp = session.get(url, allow_redirects=True)
    doc = lxml_html.fromstring(resp.text)
    if hx := doc.xpath("//a[contains(@class,'link-button')]/@hx-get"):
        direct = _hx_fetch(urljoin("https://buzzheavier.com", hx[0]))
        if direct:
            title = (doc.xpath("//span[contains(@class,'text-2xl')]/text()") or doc.xpath("//title/text()") or [None])[0]
            return HosterExtraction(
                "resolved",
                direct_url=direct,
                metadata=FileMetadata(hoster="buzzheavier", filename=title.strip() if title else None),
                detail="Buzzheavier Hx-Redirect resolved",
            )
    return HosterExtraction("error", detail="Buzzheavier hx-get download trigger not found")


def extract_krakenfiles(url: str, session: Any) -> HosterExtraction:
    """Extract Krakenfiles direct link via `#dl-form` and `#dl-token` POST."""
    resp = session.get(url, allow_redirects=True)
    doc = lxml_html.fromstring(resp.text)
    actions = doc.xpath("//form[@id='dl-form']/@action")
    tokens = doc.xpath("//input[@id='dl-token']/@value")
    if not actions or not tokens:
        return HosterExtraction("error", detail="Krakenfiles download form/token missing")

    filename = (doc.xpath("//div[contains(@class,'coin-name')]//h5/text()") or [None])[0]
    post_url = urljoin("https://krakenfiles.com", actions[0])
    payload = safe_json(session.post(post_url, data={"token": tokens[0]}))
    if payload.get("status") == "ok" and is_http_url(payload.get("url")):
        return HosterExtraction(
            "resolved",
            direct_url=clean_url(payload["url"]),
            metadata=FileMetadata(hoster="krakenfiles", filename=filename.strip() if filename else None),
            detail="Krakenfiles direct URL extracted",
        )
    return HosterExtraction("error", detail="Krakenfiles POST returned no download URL")


def extract_1fichier(url: str, session: Any) -> HosterExtraction:
    """Extract 1fichier direct link via POST or report wait limit cleanly."""
    clean_input, password = _split_password(url)
    data = {"pass": password} if password else None
    resp = session.post(clean_input, data=data, allow_redirects=True)
    doc = lxml_html.fromstring(resp.text)
    if links := doc.xpath("//a[contains(@class,'ok') and contains(@class,'btn-orange')]/@href"):
        return HosterExtraction(
            "resolved",
            direct_url=clean_url(links[0]),
            metadata=FileMetadata(hoster="1fichier"),
            detail="1fichier direct link extracted",
        )
    if warns := doc.xpath("//div[@class='ct_warn']//text()"):
        msg = " ".join(w.strip() for w in warns if w.strip())
        if msg:
            return HosterExtraction("error", detail=f"1fichier notice: {msg[:180]}")
    return HosterExtraction("error", detail="1fichier direct link not found")


HOSTER_HANDLERS = {
    "sfile": extract_sfile,
    "mediafire": extract_mediafire,
    "pixeldrain": extract_pixeldrain,
    "gofile": extract_gofile,
    "buzzheavier": extract_buzzheavier,
    "krakenfiles": extract_krakenfiles,
    "1fichier": extract_1fichier,
}


def extract_hoster_direct(url: str, session: Any) -> HosterExtraction | None:
    """Dispatch URL to matching file hoster extractor, or return None if not a supported hoster."""
    hoster = detect_hoster(url)
    if not hoster:
        return None
    return HOSTER_HANDLERS[hoster](url, session)
