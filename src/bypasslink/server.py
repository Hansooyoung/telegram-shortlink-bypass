"""Starlette HTTP API and mobile-first PWA web interface."""

from __future__ import annotations

import os
import socket
import threading
from contextlib import asynccontextmanager
from typing import Any

import anyio
import uvicorn
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from starlette.routing import Route

from .hosters import HOSTER_HANDLERS
from .pipeline import resolve_url
from .shorteners import KNOWN_SHORTENER_DOMAINS
from .telegram_bot import load_dotenv_if_present, run_bot
from .web_ui import INDEX_HTML, MANIFEST_JSON, PWA_ICON_SVG, SERVICE_WORKER_JS


async def homepage(request: Request) -> HTMLResponse:
    return HTMLResponse(INDEX_HTML)


async def share_target(request: Request) -> RedirectResponse:
    url_param = request.query_params.get("url") or request.query_params.get("text") or ""
    from urllib.parse import quote

    return RedirectResponse(url=f"/?url={quote(url_param, safe='')}", status_code=302)


async def manifest(request: Request) -> JSONResponse:
    return JSONResponse(MANIFEST_JSON, media_type="application/manifest+json")


async def service_worker(request: Request) -> Response:
    return Response(SERVICE_WORKER_JS, media_type="application/javascript")


async def icon_svg(request: Request) -> Response:
    return Response(PWA_ICON_SVG, media_type="image/svg+xml")


async def api_health(request: Request) -> JSONResponse:
    return JSONResponse({"ok": True, "service": "telegram-shortlink-bypass", "version": "0.2.0"})


async def api_supported(request: Request) -> JSONResponse:
    return JSONResponse({
        "shorteners": sorted(set(KNOWN_SHORTENER_DOMAINS)),
        "hosters": sorted(HOSTER_HANDLERS.keys()),
    })


async def api_bypass(request: Request) -> JSONResponse:
    if request.method == "GET":
        url = (request.query_params.get("url") or "").strip()
        resolve_hoster = request.query_params.get("hoster", "1") not in ("0", "false", "no")
        use_browser = request.query_params.get("browser", "0") in ("1", "true", "yes")
    else:
        try:
            body: dict[str, Any] = await request.json()
        except Exception:
            return JSONResponse({"status": "error", "message": "Invalid JSON payload"}, status_code=400)
        url = str(body.get("url") or "").strip()
        resolve_hoster = bool(body.get("resolve_hoster", True))
        use_browser = bool(body.get("use_browser", False))

    if not url:
        return JSONResponse({"status": "error", "message": "Parameter 'url' wajib diisi."}, status_code=400)

    result = await anyio.to_thread.run_sync(
        lambda: resolve_url(url, resolve_hoster=resolve_hoster, use_browser=use_browser)
    )
    return JSONResponse(result.to_dict())


@asynccontextmanager
async def _lifespan(app: Starlette):
    load_dotenv_if_present()
    stop_event = threading.Event()
    bot_thread: threading.Thread | None = None
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    enabled = os.getenv("ENABLE_TELEGRAM_BOT", "1").lower() not in ("0", "false", "no")
    if token and enabled:
        bot_thread = threading.Thread(target=run_bot, args=(stop_event,), daemon=True)
        bot_thread.start()
    try:
        yield
    finally:
        stop_event.set()
        if bot_thread and bot_thread.is_alive():
            bot_thread.join(timeout=2)


def create_app() -> Starlette:
    routes = [
        Route("/", homepage, methods=["GET"]),
        Route("/share-target", share_target, methods=["GET"]),
        Route("/manifest.webmanifest", manifest, methods=["GET"]),
        Route("/sw.js", service_worker, methods=["GET"]),
        Route("/icon.svg", icon_svg, methods=["GET"]),
        Route("/api/health", api_health, methods=["GET"]),
        Route("/api/supported", api_supported, methods=["GET"]),
        Route("/api/bypass", api_bypass, methods=["GET", "POST"]),
    ]
    return Starlette(routes=routes, lifespan=_lifespan)


app = create_app()


def _detect_lan_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"


def main() -> None:
    host = os.getenv("BYPASS_HOST", "0.0.0.0")
    port = int(os.getenv("PORT") or os.getenv("BYPASS_PORT", "8787"))
    lan_ip = _detect_lan_ip()
    print(f"Shortlink Resolver Web UI : http://127.0.0.1:{port}")
    print(f"LAN Mobile Access         : http://{lan_ip}:{port}")
    uvicorn.run(app, host=host, port=port, log_level="info")


if __name__ == "__main__":
    main()
