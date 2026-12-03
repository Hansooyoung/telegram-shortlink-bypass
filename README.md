# Shortlink Resolver

Web app, HTTP API, and CLI prototype for unwrapping ad-gated shortlinks and extracting direct download URLs from file hosters. Built with Python, `curl_cffi`, `lxml`, and Starlette so anyone can open a single web URL from any phone or desktop browser without installing client software.

> **Current Status & Limitations (`v0.1.0` Prototype):**
> All 14 automated unit tests run against offline HTML and JSON fixtures; live shortlink providers and file hosters frequently change page markup, API tokens, or Cloudflare rules without notice. When a site presents an interactive CAPTCHA (`Turnstile`, `reCAPTCHA`, `hCaptcha`, or `IconCaptcha`), the HTTP lane stops and reports `captcha_required` instead of attempting automated bot-check circumvention.

## Recommended Access Channel

The **Mobile-First Web App (PWA) + HTTP API** is the primary access surface because end users need no CLI tools, custom mobile builds, or browser extensions:

- **Public or Shared Team Access:** Deploy the included `Dockerfile` or `render.yaml` to a container host (Render, Railway, Fly.io, or a VPS) and share the HTTPS URL. Any mobile or desktop browser can paste a link, copy the resolved URL, or install it to the home screen with Android Web Share Target support.
- **Local Network Access:** Run the server on a workstation and open `http://<LAN-IP>:8787` from a phone on the same Wi-Fi network (or via Tailscale).
- **Alternative Surfaces:** Use the CLI (`bypasslink`) for terminal workflows, [integrations/telegram_bot.py](integrations/telegram_bot.py) to forward links from Telegram on mobile, or [integrations/bookmarklet.txt](integrations/bookmarklet.txt) for one-click desktop browser redirection.

## Key Features

- **Zero-Request Parameter Unwrapping:** Extracts destination URLs from query keys (`?url=`, `?r=`, `?dest=`), Google redirect wrappers, URL fragments, Base64 (`aHR0c...`), ROT13, and AdF.ly `ysmm` tokens, while stripping common tracking parameters.
- **TLS-Impersonating Shortlink Pipeline:** Uses `curl_cffi` (`chrome136` fingerprint impersonation) to follow multi-hop chains across `ouo.io`/`ouo.press`, `sfl.gl` (SafelinkU), `linkvertise.com` (GraphQL), `aylink.co`/`cpmlink.pro`, `boost.ink`, `shareus.in`, and AdLinkFly `form#go-link` clones.
- **Direct File Hoster Extraction:** Resolves direct download URLs and file metadata for `sfile.mobi`/`sfile.co`, `mediafire.com` (single file, password-protected links, and folders), `pixeldrain.com`, `gofile.io`, `buzzheavier.com`, `krakenfiles.com`, and `1fichier.com`.
- **Optional Local Browser Fallback:** Attaches on demand to an existing Brave instance running remote debugging at `:9222` (`use_browser=True`) without launching a separate headless browser.
- **Built-in SSRF & XSS Protections:** Blocks loopback, link-local, cloud metadata, and private RFC1918 IP targets before making outbound HTTP requests.

## Quick Start

### Local Python Setup

```bash
git clone https://github.com/Hansooyoung/shortlink-resolver.git
cd shortlink-resolver
python -m venv .venv

# Windows PowerShell
.venv\Scripts\Activate.ps1
# Linux / macOS
# source .venv/bin/activate

pip install -e ".[dev]"
pytest -v
```

Start the Web UI and API server:

```bash
bypasslink-server
```

On Windows, you can also run `.\run-server.ps1` to print both the local URL and your LAN IP for phone access.

CLI usage:

```bash
bypasslink "https://sfile.mobi/EXAMPLE"
bypasslink --json --no-hoster "https://anonym.to/?url=aHR0cHM6Ly9zZmlsZS5tb2JpL3Rlc3QxMjM"
```

### Docker / Public Hosting

Build and run the container locally or deploy directly with [render.yaml](render.yaml):

```bash
docker build -t shortlink-resolver .
docker run -p 8787:8787 shortlink-resolver
```

Optional environment variables are documented in [.env.example](.env.example).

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
├── integrations/              # Telegram bot bridge, bookmarklet, uBlock rules
├── src/bypasslink/            # Core decoders, shorteners, hosters, pipeline, CLI, server
├── tests/test_bypasslink.py   # Offline unit and Starlette TestClient suite (14 tests)
├── Dockerfile                 # Container build for public web hosting
├── render.yaml                # Render deployment blueprint
├── pyproject.toml             # Package configuration and entrypoints
└── run-server.ps1             # Windows local + LAN server launcher
```

</details>

<details>
<summary><strong>Ringkasan Bahasa Indonesia (Opsional)</strong></summary>

`shortlink-resolver` adalah prototipe aplikasi web (PWA), REST API, dan CLI berbasis Python untuk melewati halaman shortlink penuh iklan serta mengekstrak link unduhan langsung dari file hoster seperti Sfile, MediaFire, Pixeldrain, Gofile, Buzzheavier, Krakenfiles, dan 1Fichier. Jalur akses yang direkomendasikan adalah antarmuka Web/PWA (`/`) yang bisa dibuka langsung dari browser HP atau PC (baik di jaringan Wi-Fi lokal maupun dideploy ke cloud lewat Docker/Render) tanpa perlu menginstal aplikasi tambahan. Seluruh 14 unit test saat ini berjalan pada fixture offline; target dengan CAPTCHA interaktif akan berhenti dan meminta verifikasi manual pengguna.

</details>
