"""Lightweight private Telegram bot bridge for BypassLinkShort (uses curl_cffi, zero extra deps)."""

from __future__ import annotations

import html
import os
import re
import time
from pathlib import Path

from curl_cffi import requests as cffi_requests

from bypasslink.pipeline import resolve_url

URL_RE = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)


def _load_dotenv_if_present() -> None:
    env_path = Path(__file__).resolve().parent.parent / ".env"
    if not env_path.is_file():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())


def _format_reply(res) -> tuple[str, dict | None]:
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
        info = meta.hoster
        if meta.filename:
            info += f" · {html.escape(meta.filename)}"
        if meta.size:
            info += f" ({html.escape(meta.size)})"
        lines.append(f"📦 {info}")

    if res.final_url:
        lines.append(f"🔗 <b>Real:</b> <code>{html.escape(res.final_url)}</code>")
    if res.direct_download_url:
        lines.append(f"⬇️ <b>Direct:</b> <code>{html.escape(res.direct_download_url)}</code>")
    if res.blockers:
        lines.append(f"🛑 <b>Gate:</b> {html.escape(', '.join(res.blockers))}")
    if res.message:
        lines.append(f"💬 {html.escape(res.message)}")

    markup = None
    if best := res.best_url:
        markup = {"inline_keyboard": [[{"text": "Buka / Download Link", "url": best}]]}
    return "\n".join(lines), markup


def run_bot() -> None:
    _load_dotenv_if_present()
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        raise SystemExit("TELEGRAM_BOT_TOKEN belum diset di .env atau environment.")

    allowed_raw = os.getenv("TELEGRAM_ALLOWED_CHAT_IDS", "").strip()
    allowed_ids = {int(x.strip()) for x in allowed_raw.split(",") if x.strip()} if allowed_raw else set()

    api_base = f"https://api.telegram.org/bot{token}"
    offset = 0
    print("Telegram BypassLinkShort bot running (long polling)...")

    with cffi_requests.Session(timeout=35) as tg:
        while True:
            try:
                updates = tg.get(
                    f"{api_base}/getUpdates",
                    params={"offset": offset, "timeout": 25},
                ).json()
            except Exception as exc:
                print(f"[poll error] {exc}")
                time.sleep(3)
                continue

            for item in updates.get("result", []):
                offset = item["update_id"] + 1
                msg = item.get("message") or {}
                chat_id = (msg.get("chat") or {}).get("id")
                text = (msg.get("text") or "").strip()
                if not chat_id or not text:
                    continue
                if allowed_ids and chat_id not in allowed_ids:
                    continue

                if text.startswith("/start"):
                    tg.post(
                        f"{api_base}/sendMessage",
                        json={
                            "chat_id": chat_id,
                            "text": "Kirim URL shortlink, Sfile, atau MediaFire ke sini untuk langsung dapat link real-nya.",
                        },
                    )
                    continue

                urls = URL_RE.findall(text)
                if not urls:
                    continue

                for target in urls[:3]:
                    res = resolve_url(target, resolve_hoster=True, use_browser=False)
                    body, markup = _format_reply(res)
                    payload = {
                        "chat_id": chat_id,
                        "text": body,
                        "parse_mode": "HTML",
                        "disable_web_page_preview": True,
                    }
                    if markup:
                        payload["reply_markup"] = markup
                    tg.post(f"{api_base}/sendMessage", json=payload)


if __name__ == "__main__":
    run_bot()
