# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.2.0] - 2026-12-03

### Changed
- Rebranded repository and package entrypoint to `telegram-shortlink-bypass`, promoting the Telegram bot into `src/bypasslink/telegram_bot.py`.
- Updated `bypasslink.server` lifespan to run the Telegram bot automatically in a background thread when `TELEGRAM_BOT_TOKEN` is set.
- Updated `Web UI` manifest/title, `Dockerfile`, `render.yaml`, `.env.example`, and `README.md` for Telegram-first zero-cost hosting.

### Added
- Telegram bot commands `/start`, `/help`, `/supported`, and `/raw <url>` plus per-chat rate limiting, multi-file folder links, and dual inline buttons (`Direct Download` + `Source Page`).
- `run-bot.ps1` Windows launcher and unit tests for Telegram bot formatting, allowlist parsing, and rate limiting.

## [0.1.0] - 2026-12-03

### Added
- Multi-hop URL resolution pipeline (`bypasslink.pipeline.resolve_url`) with cycle detection and private-network SSRF filtering.
- Zero-request decoders for redirect query parameters, nested URL encoding, Base64 (`aHR0c...`), ROT13, and AdF.ly `ysmm` tokens.
- TLS-impersonating shortlink handlers using `curl_cffi` for `ouo.io`, `sfl.gl` (SafelinkU), `linkvertise.com` (GraphQL), `aylink.co`/`cpmlink.pro`, `boost.ink`, `shareus.in`, and AdLinkFly `form#go-link` clones.
- Direct download extractors and metadata parsers for `sfile.mobi`/`sfile.co`, `mediafire.com`, `pixeldrain.com`, `gofile.io`, `buzzheavier.com`, `krakenfiles.com`, and `1fichier.com`.
- Starlette HTTP API, mobile-friendly PWA web interface, CLI (`bypasslink`), browser bookmarklet, and uBlock Origin filter rules.
