# Telegram Shortlink Bypass

Telegram bot, web UI, and CLI prototype for unwrapping ad-gated shortlinks and extracting direct download URLs from file hosters. Built with Python, `curl_cffi`, `lxml`, and Starlette so anyone can send links inside Telegram or open the local/hosted PWA without installing client apps or renting a paid server.

> **Current Status & Limitations (`v0.2.0` Prototype):**
> All automated unit tests run against offline HTML and JSON fixtures; live shortlink providers and file hosters frequently change page markup, API tokens, or Cloudflare rules without notice. When a site presents an interactive CAPTCHA (`Turnstile`, `reCAPTCHA`, `hCaptcha`, or `IconCaptcha`), the HTTP lane stops and reports `captcha_required` instead of attempting automated bot-check circumvention.

## Access Channels

- **Telegram Bot (Primary Mobile & Remote Access):** Send or forward any URL to your bot via `@BotFather` token—supports open rate-limited access or private `TELEGRAM_ALLOWED_CHAT_IDS` allowlists, `/raw <url>` (landing page only), and `/supported`. Runs directly on your PC (`.\run-bot.ps1`) or on free Docker/Render tiers without opening router ports.
- **Mobile-First Web App (PWA) & REST API:** Serves `/` and `/api/bypass` for browser access on LAN Wi-Fi, Tailscale, Cloudflare Quick Tunnel, or Docker hosting. When `TELEGRAM_BOT_TOKEN` is set, running `bypasslink-server` starts both the Web UI and the Telegram bot together in one process.
- **CLI & Browser Companions:** Run `bypasslink` in a terminal, or load [integrations/bookmarklet.txt](integrations/bookmarklet.txt) and [integrations/ublock-filters.txt](integrations/ublock-filters.txt) in Brave/Firefox.

## Key Features

- **Zero-Request Parameter Unwrapping:** Extracts destination URLs from query keys (`?url=`, `?r=`, `?dest=`), Google redirect wrappers, URL fragments, Base64 (`aHR0c...`), ROT13, and AdF.ly `ysmm` tokens, while stripping common tracking parameters.
- **TLS-Impersonating Shortlink Pipeline:** Uses `curl_cffi` (`chrome136` fingerprint impersonation) to follow multi-hop chains across `ouo.io`/`ouo.press`, `sfl.gl` (SafelinkU), `linkvertise.com` (GraphQL), `aylink.co`/`cpmlink.pro`, `boost.ink`, `shareus.in`, and AdLinkFly `form#go-link` clones.
- **Direct File Hoster Extraction:** Resolves direct download URLs and file metadata for `sfile.mobi`/`sfile.co`, `mediafire.com` (single file, password-protected links, and folders), `pixeldrain.com`, `gofile.io`, `buzzheavier.com`, `krakenfiles.com`, and `1fichier.com`.
- **Optional Local Browser Fallback:** Attaches on demand to an existing Brave instance running remote debugging at `:9222` (`use_browser=True`) without launching a separate headless browser.
- **Built-in SSRF & XSS Protections:** Blocks loopback, link-local, cloud metadata, and private RFC1918 IP targets before making outbound HTTP requests.

## Quick Start

### 1. Local Python Setup

```bash
git clone https://github.com/Hansooyoung/telegram-shortlink-bypass.git
cd telegram-shortlink-bypass
python -m venv .venv

# Windows PowerShell
.venv\Scripts\Activate.ps1
# Linux / macOS
# source .venv/bin/activate

pip install -e ".[dev]"
pytest -v
```

### 2. Run as Telegram Bot

Copy [.env.example](.env.example) to `.env`, set `TELEGRAM_BOT_TOKEN` from `@BotFather`, and start the bot:

```bash
telegram-shortlink-bypass
```

On Windows PowerShell:

```powershell
.\run-bot.ps1
```

### 3. Run Combined Bot + Web UI (Local or Free Docker/Render)

Running `bypasslink-server` (or `.\run-server.ps1` on Windows) starts the Web UI on port `8787` and automatically launches the Telegram bot thread if `TELEGRAM_BOT_TOKEN` is set:

```bash
docker build -t telegram-shortlink-bypass .
docker run -p 8787:8787 -e TELEGRAM_BOT_TOKEN=your_token telegram-shortlink-bypass
```

Deploy on Render's free tier using [render.yaml](render.yaml), or run `bypasslink` directly from CLI:

```bash
bypasslink "https://sfile.mobi/EXAMPLE"
bypasslink --json --no-hoster "https://anonym.to/?url=aHR0cHM6Ly9zZmlsZS5tb2JpL3Rlc3QxMjM"
```

<details>
<summary><strong>Technical Details, Architecture & Repository Structure</strong></summary>

### 4-Layer Resolution Pipeline

1. **Layer 1 (`decoders.py`):** Offline URL/query/Base64/ROT13/`ysmm` decoding and SSRF validation (`is_safe_public_url`).
2. **Layer 2 (`shorteners.py`):** Domain-specific HTTP fast handlers and generic redirect/meta/JS/token-tail extraction with early CAPTCHA detection.
3. **Layer 3 (`hosters.py`):** File hoster parsers extracting direct download URLs, filenames, sizes, and multi-file folder listings.
4. **Layer 4 (`cdp_lane.py` + `integrations/ublock-filters.txt`):** Optional Brave CDP `:9222` tab observer and uBlock Origin filter rules (`nowoif`, `nano-sib`, `set`).

### HTTP Endpoints

- `GET /` — Mobile-first PWA interface with clipboard paste, hop trace inspector, and local history.
- `GET /share-target` — Android Web Share Target handler accepting `?url=` or `?text=`.
- `POST /api/bypass` — JSON payload `{"url": "...", "resolve_hoster": true, "use_browser": false}`.
- `GET /api/bypass?url=...` — Query-parameter convenience endpoint for curl, bookmarklets, and mobile HTTP shortcuts.
- `GET /api/supported` & `GET /api/health` — Supported domains and server health check.

### Directory Layout

```text
├── .github/workflows/ci.yml   # GitHub Actions pytest check
├── docs/RESEARCH.md           # Open-source reference audit (Dec 2026)
├── integrations/              # Telegram shim, bookmarklet, uBlock Origin rules
├── src/bypasslink/            # Core decoders, shorteners, hosters, pipeline, Telegram bot, CLI, server
├── tests/test_bypasslink.py   # Offline unit, Telegram formatter, and TestClient suite
├── Dockerfile                 # Container build for free web/bot hosting
├── render.yaml                # Render free-tier deployment blueprint
├── pyproject.toml             # Package configuration and entrypoints
├── run-bot.ps1                # Windows Telegram bot launcher
└── run-server.ps1             # Windows combined Web UI + bot launcher
```

</details>

<details>
<summary><strong>Ringkasan Bahasa Indonesia (Opsional)</strong></summary>

`telegram-shortlink-bypass` adalah prototipe bot Telegram, web UI (PWA), dan CLI berbasis Python untuk melewati halaman shortlink penuh iklan serta mengekstrak link unduhan langsung dari file hoster seperti Sfile, MediaFire, Pixeldrain, Gofile, Buzzheavier, Krakenfiles, dan 1Fichier tanpa memerlukan server berbayar. Cukup isi `TELEGRAM_BOT_TOKEN` di `.env` lalu jalankan dari laptop, Termux, atau container Docker/Render gratis; fitur Web UI (`/`), `/raw`, `/supported`, dan pembatasan cooldown per chat sudah tersedia. Seluruh unit test berjalan pada fixture offline; target dengan CAPTCHA interaktif akan berhenti dan meminta penyelesaian manual oleh pengguna.

</details>
