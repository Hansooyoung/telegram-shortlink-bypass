"""Telegram Bot interface for bypassing ad-gated shortlinks and extracting direct file links."""

from __future__ import annotations

import html
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from curl_cffi import requests as cffi_requests

from .decoders import is_http_url
from .hosters import HOSTER_HANDLERS
from .models import BypassResult
from .pipeline import resolve_url
from .shorteners import KNOWN_SHORTENER_DOMAINS

URL_RE = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)


def load_dotenv_if_present() -> None:
    """Load key=value pairs from workspace `.env` if present without overriding env vars."""
    env_path = Path(__file__).resolve().parents[2] / ".env"
    if not env_path.is_file():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, val = stripped.split("=", 1)
        os.environ.setdefault(key.strip(), val.strip())


def parse_allowed_chat_ids(raw: str) -> set[int]:
    """Parse comma-separated Telegram chat IDs; empty set allows all chats."""
    result: set[int] = set()
    for part in (raw or "").split(","):
        cleaned = part.strip()
        if not cleaned:
            continue
        try:
            result.add(int(cleaned))
        except ValueError:
            continue
    return result


def check_rate_limit(
    last_seen: dict[int, float],
    chat_id: int,
    cooldown_seconds: float,
    now: float | None = None,
) -> float:
    """Return remaining cooldown seconds (>0 means rate-limited), otherwise update timestamp."""
    if cooldown_seconds <= 0:
        return 0.0
    ts = time.monotonic() if now is None else now
    prev = last_seen.get(chat_id)
    if prev is not None:
        remaining = cooldown_seconds - (ts - prev)
        if remaining > 0:
            return remaining
    last_seen[chat_id] = ts
    return 0.0


def format_telegram_reply(res: BypassResult) -> tuple[str, dict[str, Any] | None]:
    """Format a BypassResult into Telegram HTML text and inline URL buttons."""
    status_icon = {
        "resolved": "✅",
        "captcha_required": "🧩",
        "partial": "⚠️",
        "unsupported": "❓",
        "error": "❌",
    }.get(res.status, "ℹ️")

    lines = [f"{status_icon} <b>{html.escape(res.status.upper())}</b> ({res.elapsed_ms} ms)"]

    if res.hoster:
        meta = res.hoster
        info = html.escape(meta.hoster)
        if meta.filename:
            info += f" · {html.escape(meta.filename)}"
        if meta.size:
            info += f" ({html.escape(meta.size)})"
        lines.append(f"📦 {info}")

    if res.final_url:
        lines.append(f"🔗 <b>Real URL:</b>\n<code>{html.escape(res.final_url)}</code>")

    if res.direct_download_url:
        lines.append(f"⬇️ <b>Direct Download:</b>\n<code>{html.escape(res.direct_download_url)}</code>")

    if res.hoster and res.hoster.items and len(res.hoster.items) > 1:
        lines.append(f"📁 <b>Files ({len(res.hoster.items)}):</b>")
        for item in res.hoster.items[:5]:
            name = html.escape(item.get("filename") or "file")
            item_url = item.get("url") or ""
            if is_http_url(item_url):
                lines.append(f"• <a href=\"{html.escape(item_url)}\">{name}</a>")
        if len(res.hoster.items) > 5:
            lines.append(f"…and {len(res.hoster.items) - 5} more.")

    if res.blockers:
        lines.append(f"🛑 <b>Gate:</b> {html.escape(', '.join(res.blockers))}")
    if res.message:
        lines.append(f"💬 {html.escape(res.message)}")

    buttons: list[dict[str, str]] = []
    if res.direct_download_url and is_http_url(res.direct_download_url):
        buttons.append({"text": "⬇️ Direct Download", "url": res.direct_download_url})
    if res.final_url and is_http_url(res.final_url) and res.final_url != res.direct_download_url:
        label = "🔗 Source Page" if res.direct_download_url else "🔗 Open Real Link"
        buttons.append({"text": label, "url": res.final_url})

    markup = {"inline_keyboard": [buttons]} if buttons else None
    return "\n".join(lines), markup


def supported_summary_text() -> str:
    """Return a concise HTML summary of supported shorteners and file hosters."""
    shorteners = ", ".join(sorted(set(KNOWN_SHORTENER_DOMAINS))[:18])
    hosters = ", ".join(sorted(HOSTER_HANDLERS.keys()))
    return (
        "<b>Supported Targets</b>\n"
        f"• <b>File Hosters:</b> <code>{html.escape(hosters)}</code>\n"
        f"• <b>Shortlinks:</b> <code>{html.escape(shorteners)}</code> + generic AdLinkFly/redirect unwrap\n\n"
        "<b>Commands</b>\n"
        "• Paste any URL — resolves shortlinks + extracts direct download link\n"
        "• <code>/raw &lt;url&gt;</code> — resolves landing page only (skips hoster extraction)\n"
        "• <code>/supported</code> — lists supported domains"
    )


def _send_message(tg: Any, api_base: str, chat_id: int, text: str, markup: dict[str, Any] | None = None, reply_to: int | None = None) -> None:
    payload: dict[str, Any] = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }
    if markup:
        payload["reply_markup"] = markup
    if reply_to:
        payload["reply_to_message_id"] = reply_to
    tg.post(f"{api_base}/sendMessage", json=payload)


def _handle_message(
    tg: Any,
    api_base: str,
    msg: dict[str, Any],
    allowed_ids: set[int],
    last_seen: dict[int, float],
    cooldown_seconds: float,
    executor: ThreadPoolExecutor,
) -> None:
    chat_id = (msg.get("chat") or {}).get("id")
    msg_id = msg.get("message_id")
    text = (msg.get("text") or msg.get("caption") or "").strip()
    if not chat_id or not text:
        return
    if allowed_ids and chat_id not in allowed_ids:
        return

    lower = text.lower()
    if lower.startswith(("/start", "/help")):
        _send_message(
            tg,
            api_base,
            chat_id,
            "<b>Telegram Shortlink Bypass</b>\n"
            "Send or forward any shortlink, Sfile, or MediaFire URL to unwrap ads and extract the direct link.\n\n"
            "Use <code>/raw &lt;url&gt;</code> to stop at the landing page, or <code>/supported</code> to see supported hosts.",
            reply_to=msg_id,
        )
        return

    if lower.startswith("/supported"):
        _send_message(tg, api_base, chat_id, supported_summary_text(), reply_to=msg_id)
        return

    resolve_hoster = not lower.startswith("/raw")
    urls = URL_RE.findall(text)
    if not urls:
        if lower.startswith("/raw"):
            _send_message(tg, api_base, chat_id, "Send a valid URL after <code>/raw</code>.", reply_to=msg_id)
        return

    wait_rem = check_rate_limit(last_seen, chat_id, cooldown_seconds)
    if wait_rem > 0:
        _send_message(tg, api_base, chat_id, f"Please wait {wait_rem:.1f}s before the next request.", reply_to=msg_id)
        return

    def _process() -> None:
        with cffi_requests.Session(timeout=35) as worker_tg:
            worker_tg.post(f"{api_base}/sendChatAction", json={"chat_id": chat_id, "action": "typing"})
            for target in urls[:3]:
                res = resolve_url(target, resolve_hoster=resolve_hoster, use_browser=False)
                body, markup = format_telegram_reply(res)
                _send_message(worker_tg, api_base, chat_id, body, markup=markup, reply_to=msg_id)

    executor.submit(_process)


def run_bot(stop_event: threading.Event | None = None) -> None:
    """Run Telegram bot long-polling loop until interrupted or `stop_event` is set."""
    load_dotenv_if_present()
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        raise SystemExit("TELEGRAM_BOT_TOKEN is not set in .env or environment variables.")

    allowed_ids = parse_allowed_chat_ids(os.getenv("TELEGRAM_ALLOWED_CHAT_IDS", ""))
    cooldown = float(os.getenv("TELEGRAM_RATE_LIMIT_SECONDS", "3"))
    api_base = f"https://api.telegram.org/bot{token}"
    offset = 0
    last_seen: dict[int, float] = {}

    mode_label = f"restricted ({len(allowed_ids)} chat IDs)" if allowed_ids else f"open (cooldown {cooldown:.0f}s)"
    print(f"Telegram Shortlink Bypass bot active [{mode_label}]...")

    with ThreadPoolExecutor(max_workers=2) as executor, cffi_requests.Session(timeout=35) as tg:
        while stop_event is None or not stop_event.is_set():
            try:
                resp = tg.get(f"{api_base}/getUpdates", params={"offset": offset, "timeout": 25})
                updates = resp.json()
            except Exception as exc:
                print(f"[telegram poll error] {exc}")
                time.sleep(3)
                continue

            if not updates.get("ok"):
                print(f"[telegram api error] {updates.get('description', 'unknown error')}")
                time.sleep(5)
                continue

            for item in updates.get("result", []):
                offset = item["update_id"] + 1
                msg = item.get("message") or {}
                if msg:
                    _handle_message(tg, api_base, msg, allowed_ids, last_seen, cooldown, executor)


if __name__ == "__main__":
    run_bot()
