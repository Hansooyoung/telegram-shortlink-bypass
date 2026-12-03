# Audit Riset Open-Source: Bypass Shortlink & Download Link Extractor

**Tanggal Audit:** 3 Desember 2026  
**Metode Verifikasi:** Inspeksi langsung metadata repositori (`gh repo view`), riwayat commit terbaru, struktur file, dan source code aktual melalui GitHub API & Codeberg API (bukan sekadar membaca klaim README).

---

## 1. Repositori Valid & Layak Jadi Referensi Utama

### A. Python / Backend / Direct-Link Extractors

| Repositori | Stars | Lisensi | Commit Terakhir | Fokus & Kekuatan Terverifikasi | Catatan / Batasan |
|---|---|---|---|---|---|
| [`anasty17/mirror-leech-telegram-bot`](https://github.com/anasty17/mirror-leech-telegram-bot) | 4,379 | GPL (via LICENSE) | 2026-11-24 | **Referensi terbaik untuk Python resolver.** File `url_shortener_bypass.py` & `direct_link_generator.py` mengimplementasikan `curl_cffi` (`impersonate="chrome136"`) untuk melewati TLS ClientHello/HTTP2 fingerprint Cloudflare pada `ouo.io`/`ouo.press` (3-step CSRF: `GET` → `POST /go/` → `POST /xreallcygo/`). Punya ekstraktor aktif untuk **Buzzheavier, FuckingFast, MediaFire (file & folder), Gofile, Pixeldrain, Krakenfiles, 1fichier, Streamtape, Racaty, TeraBox, Yandex Disk, WeTransfer, SwissTransfer, Mega**. | Bagian `direct_link_generator.py` berukuran besar karena menyatu dengan bot; perlu diekstrak menjadi modul independen. |
| [`SilentDemonSD/FZBypassBot`](https://github.com/SilentDemonSD/FZBypassBot) | 110 | MIT | 2026-09-17 | Arsitektur modular di `FZBypass/bypass/` (`ddl.py`, `dlinks.py`, `scrape.py`). Mengimplementasikan `curl_cffi` (`ouo`), `aiohttp` + multi-referer spoofing (`try2link`), `cloudscraper` (`mediafire`, `yandex_disk`, `shrdsk`), `terabox` (`jsToken` + `/share/list`), serta `gdtot`/`sharerpw`. | **Catatan penting:** fungsi `linkvertise()` di `ddl.py` memanggil API eksternal `bypass.pm/bypass2` (bukan solver mandiri). |
| [`IndraYuda13/shortlink-bypass-bot`](https://github.com/IndraYuda13/shortlink-bypass-bot) | 9 | MIT | 2026-05-01 | **Arsitektur pipeline paling realistis untuk shortlink modern.** Memisahkan **HTTP Fast Lane** (`curl_cffi` + referer spoofing + token-tail `aHR0c...` base64 extraction) dan **Live Browser Lane** (Playwright/CDP) lengkap dengan `benchmark_matrix.py` dan `final_url_validator.py`. Mengcover target relevan Indonesia/SEA seperti `sfl.gl` (SafelinkU), `shrinkme.click`, `lnbz.la`, `oii.la`, `tpi.li`, `aii.sh`, `ez4short.com`. | Beberapa handler (`cuty.io`, `gplinks.co`, `exe.io`, `xut.io`) di repo ini mengandalkan penyelesaian Turnstile/IconCaptcha. Untuk proyek kita, lane browser cukup berhenti di gerbang CAPTCHA untuk diselesaikan manual oleh user. |
| [`KaramelliS/shortlink-bypass`](https://github.com/KaramelliS/shortlink-bypass) | 5 | MIT | 2026-07-03 (pushed 2026-08-19) | Punya implementasi bersih dalam 1 file (`shortlink_bypass/bypass.py`) untuk: **Linkvertise 3-step GraphQL** (`publisher.linkvertise.com/graphql`), **AdF.ly `ysmm` XOR/Base64 decoder**, **Boost.ink `kekw` Base64 decoder**, dan **AdLinkFly `TYPE_SERVICES`** (referer spoofing + hidden form extraction untuk `rocklinks`, `gplinks`, `try2link`). | **Klaim "1337 services" berlebihan:** ~1.240 domain di dalamnya hanya menjalankan `curl -L` (`bypass_redirect`) yang hanya efektif untuk shortener biasa (Bitly/TinyURL), bukan shortlink iklan. Handler `bypass_ouo()` juga usang (cuma cek `window.location`/`<meta>`). |
| [`saahiyo/terabox-gateway`](https://github.com/saahiyo/terabox-gateway) | 46 | MIT | 2026-06-29 | Implementasi Python (Flask 3 async + `aiohttp`) khusus ekstraksi metadata, direct link, dan HLS stream TeraBox dengan retry logic dan dukungan cookie. | Khusus TeraBox; membutuhkan cookie upstream valid untuk menghindari limitasi API. |

### B. Browser Userscripts, Extensions, & uBlock Scriptlets

| Repositori | Stars | Lisensi | Commit Terakhir | Fokus & Kekuatan Terverifikasi | Catatan / Batasan |
|---|---|---|---|---|---|
| [`adsbypasser/adsbypasser`](https://github.com/adsbypasser/adsbypasser) | 1,795 | BSD-3-Clause | 2026-11-29 | **Gold standard userscript open-source bersih.** Struktur handler terpisah rapi di `src/sites/{link,file,image}` (43 link, 9 file, 42 image), punya unit test (`vitest.config.js`), nol telemetri, nol obfuskasi. Efektif untuk DOM extraction (`boost.ink`), pemblokiran popup, dan auto-click/wait (`cuty.io`, `exe.io`). | Jujur menyatakan tidak mem-bypass reCAPTCHA/bot-check interaktif. |
| [`sblask-webextensions/webextension-skip-redirect`](https://github.com/sblask-webextensions/webextension-skip-redirect) | 598 | MIT | 2026-11-30 | **Referensi terbaik untuk URL & Base64 Redirect Extraction** (`url.js`, `base64.js`, `background.js`), lengkap dengan E2E test Selenium. Menangkap URL tujuan yang tersimpan di query parameter (termasuk `%3A`/`%253A` dan Base64 bertingkat) sebelum halaman perantara dimuat. | Hanya untuk redirect berbasis parameter URL; tidak memproses halaman yang butuh POST form/JS state. |
| [`Suurp/uBlock-CustomFilters`](https://github.com/Suurp/uBlock-CustomFilters) & [`Suurp/ShorLink-Master`](https://github.com/Suurp/ShorLink-Master) | 29 / 2 | MIT | 2026-11-27 / 2026-03-22 | Memperlihatkan **metode uBlock Origin Scriptlets** yang sangat ringan: `nano-sib`/`nano-stb` (percepat `setInterval`/`setTimeout`), `set` (paksa variabel seperti `blurred=false`), `aopr` (matikan deteksi anti-adblock), `nowoif` (blokir popunder), `rpnt` (patch inline script + ekstrak `atob`/ROT13 hash). `SLM.user.js` juga punya arsitektur JS modular dengan DOM `Cache` ber-TTL (`isConnected`). | Scriptlet uBO bersifat *domain-specific* dan membutuhkan browser dengan dukungan penuh uBlock Origin (MV2 / Firefox / Brave custom). |
| [`gongchandang49/bypass-all-shortlinks-debloated`](https://codeberg.org/gongchandang49/bypass-all-shortlinks-debloated) (mirror GitHub: [`SiblingSiphon2846/gongchandang49-bypass-all-shortlinks-debloated`](https://github.com/SiblingSiphon2846/gongchandang49-bypass-all-shortlinks-debloated)) & [`nOneCode4u/bypass-shortlinks`](https://github.com/nOneCode4u/bypass-shortlinks) | 180 (Codeberg) / 39 / 61 | Unlicense | 2026-06-24 / 2026-12-03 | Cakupan domain terbesar (400+ situs termasuk shortlink Asia/India & keluarga **SoraCtrl / Safelinku / Fly Inc**). Folder `extra_bypasses/` berisi trik nyata seperti override `jQuery.fn.on` dengan fake event `{isTrusted: true}` (`soractrl.user.js`) dan penghapusan overlay (`fly_inc.user.js`). | **Hati-hati:** build final `Bypass_Shortlinks.user.js` di `nOneCode4u` memakai 7-pass obfuscation dan `apis.user.js` melempar kasus berat ke `adbypass.org`. Untuk riset kode, hanya baca skrip sumber `3_patch.py` dan file mentah di `extra_bypasses/`. |
| [`alalghzy/unlink`](https://github.com/alalghzy/unlink) | 1 | - | 2026-08-29 | Referensi proyek lokal (Node/Express + React + Playwright) dengan arsitektur pipeline 4-tahap yang rapi: `param-decode` → `form-token-decode` → `organic-follow` → `browser-headless`. | Skala masih awal (1 commit, belum ada lisensi eksplisit); bagus sebagai inspirasi struktur pipeline Node.js. |

---

## 2. Blacklist & Klarifikasi (Jangan Dijadikan Referensi Kode Inti)

| Repositori | Alasan Ditolak / Diklarifikasi | Bukti Hasil Audit |
|---|---|---|
| [`Luiss156/link-gate-jumper`](https://github.com/Luiss156/link-gate-jumper) (69 stars) | **BERBAHAYA / INDIKASI MALWARE-PHISHING** | `index.html` menyembunyikan payload Base64+XOR di `<div id="7lhrpmke0..8" style="display:none">` lalu menimpa seluruh DOM dengan `document.open(); document.write(...)`. |
| [`bypass-vip/bypass.vip`](https://github.com/bypass-vip/bypass.vip) (168 stars) & [`bypass-vip/userscript`](https://github.com/bypass-vip/userscript) (75 stars) | **BUKAN OPEN-SOURCE BYPASSER** | Hanya berisi snippet client (`axios.js`, `requests.py`, `curl.php`) yang memanggil server tertutup/berbayar `bypass.vip`. Tidak ada logika bypass sama sekali. |
| [`FastForwardTeam/FastForward`](https://github.com/FastForwardTeam/FastForward) (3,774 stars) | **TIDAK LAGI DIMAINTENANCE** | Commit kode terakhir pada `main` terhenti akhir 2024; README resmi menyatakan proyek tidak lagi dikembangkan secara aktif. |
| [`sanjit-sinha/PyBypass`](https://github.com/sanjit-sinha/PyBypass) (173 stars) | **USANG & TIDAK DIMAINTENANCE** | README resmi menyebut tidak lagi dimaintenance (commit terakhir Maret 2024) dan mempromosikan link afiliasi layanan berbayar Capsolver. |
| [`bipinkrish/Link-Bypasser-Bot`](https://github.com/bipinkrish/Link-Bypasser-Bot) (361 stars) | **BANYAK POLA MATI** | Bergantung pada `cfscrape` (sudah usang) dan banyak host mati (`zippyshare`, `uptobox`, `anonfiles`), tanpa lisensi eksplisit. Hanya berguna untuk studi sejarah pola AdLinkFly/Filecrypt. |
| [`DandelionSprout/adfilt` (`LegitimateURLShortener.txt`)](https://github.com/DandelionSprout/adfilt) (2,328 stars) | **SALAH KAPRAH FUNGSI** | Sering disalahartikan sebagai bypasser shortlink karena namanya. Isinya murni aturan `$removeparam=` untuk menghapus parameter pelacak (`fbclid`, `gclid`, `utm_*`), bukan melewati halaman iklan shortlink. |
| [`abhinai2244/TeraBox-Dl`](https://github.com/abhinai2244/TeraBox-Dl) (26 stars) | **HYGIENE BURUK** | File `.env` ter-commit langsung ke root repositori. |

---

## 3. Taksonomi Metode Bypass yang Terbukti Real & Efektif

Dari audit kode sumber di atas, metode yang benar-benar bekerja di lapangan terbagi menjadi 5 teknik deterministik:

1. **URL / Token-Tail / Encoding Extraction (0ms, tanpa request tambahan)**
   - Mengekstrak URL tujuan langsung dari query parameter (`?url=`, `?r=`, `?dest=`), URL fragment `#hash`, atau `input[name="token"]` yang di-encode Base64 (`aHR0c...`), URL-encoding berlapis (`%253A`), ROT13, atau XOR (`AdF.ly ysmm`, `Boost.ink kekw`).
2. **TLS Fingerprint Impersonation + Multi-Step CSRF/Form Replay (HTTP Fast Lane)**
   - Memakai `curl_cffi` (`impersonate="chrome136"`) agar tidak terkena `403` Cloudflare dari fingerprint TLS/HTTP2 library standar (`requests`/`httpx`), lalu mengambil hidden `_token`/CSRF dan melakukan POST bertahap (contoh nyata: `ouo.io` `/go/` → `/xreallcygo/`, `AdLinkFly` `go-link`).
3. **Referer Spoofing & Session Shortcut**
   - Banyak jaringan AdLinkFly/ThemeZon/MrProBlogger/Safelink memeriksa header `Referer` dari blog perantara (`blog.adlink.click`, `game5s.com`, dll.) sebelum membuka endpoint final `/links/go` tanpa harus merender iklan blog.
4. **Native API / GraphQL & Direct File Hoster Extraction**
   - Menembak endpoint API resmi/internal yang dipakai frontend SPA (mis. Linkvertise `publisher.linkvertise.com/graphql`, Gofile content API, TeraBox `/share/list` + `jsToken`, MediaFire & Buzzheavier direct link parser) serta mengabaikan halaman iklan HTML.
5. **Browser Scriptlets & Isolated CDP Lane (+ Human Fallback)**
   - Untuk target dengan proteksi JS DOM ketat (timer client-side, anti-adblock, event `isTrusted`), kombinasi uBlock scriptlets (`nano-sib`, `set-constant`, `nowoif`) atau Chromium/CDP ringan jauh lebih stabil daripada mencoba memalsukan challenge di HTTP murni. Jika terdapat CAPTCHA interaktif (Turnstile/hCaptcha/reCAPTCHA), sistem harus **berhenti dan menyerahkan ke pengguna** untuk menjaga keandalan dan kepatuhan.
