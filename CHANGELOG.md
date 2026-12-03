# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0] - 2026-12-03

### Added
- Multi-hop URL resolution pipeline (`bypasslink.pipeline.resolve_url`) with cycle detection and private-network SSRF filtering.
- Zero-request decoders for redirect query parameters, nested URL encoding, Base64 (`aHR0c...`), ROT13, and AdF.ly `ysmm` tokens.
- TLS-impersonating shortlink handlers using `curl_cffi` for `ouo.io`, `sfl.gl` (SafelinkU), `linkvertise.com` (GraphQL), `aylink.co`/`cpmlink.pro`, `boost.ink`, `shareus.in`, and AdLinkFly `form#go-link` clones.
- Direct download extractors and metadata parsers for `sfile.mobi`/`sfile.co`, `mediafire.com`, `pixeldrain.com`, `gofile.io`, `buzzheavier.com`, `krakenfiles.com`, and `1fichier.com`.
- Starlette HTTP API and mobile-friendly PWA web interface (`/` and `/api/bypass`) with Android Web Share Target support.
- CLI tool (`bypasslink`), Windows server launcher (`run-server.ps1`), Telegram polling bot bridge, browser bookmarklet, uBlock Origin filter rules, `Dockerfile`, and `render.yaml`.
- Offline deterministic test suite (`14` unit tests in `tests/test_bypasslink.py`).
