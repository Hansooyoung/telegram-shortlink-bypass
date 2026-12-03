"""Mobile-first PWA HTML, manifest, service worker, and SVG icon payloads."""

from __future__ import annotations

PWA_ICON_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128">
  <rect width="128" height="128" rx="28" fill="#0f172a"/>
  <path d="M40 76L62 54M66 74L88 52" stroke="#38bdf8" stroke-width="10" stroke-linecap="round"/>
  <path d="M48 44l-14 14a16 16 0 0022 22l8-8M80 84l14-14a16 16 0 00-22-22l-8 8" fill="none" stroke="#f8fafc" stroke-width="9" stroke-linecap="round"/>
</svg>"""

MANIFEST_JSON = {
    "name": "Telegram Shortlink Bypass",
    "short_name": "ShortlinkBypass",
    "description": "Bypass ad-gated shortlinks and extract direct file hoster URLs",
    "start_url": "/",
    "display": "standalone",
    "background_color": "#0b1120",
    "theme_color": "#0f172a",
    "icons": [
        {
            "src": "/icon.svg",
            "sizes": "any",
            "type": "image/svg+xml",
            "purpose": "any maskable",
        }
    ],
    "share_target": {
        "action": "/share-target",
        "method": "GET",
        "enctype": "application/x-www-form-urlencoded",
        "params": {
            "title": "title",
            "text": "text",
            "url": "url",
        },
    },
}

SERVICE_WORKER_JS = """self.addEventListener('install', (event) => {
  self.skipWaiting();
});
self.addEventListener('activate', (event) => {
  event.waitUntil(self.clients.claim());
});
self.addEventListener('fetch', (event) => {
  // Network-first pass-through so bypass API always runs fresh
  event.respondWith(fetch(event.request));
});
"""

INDEX_HTML = """<!DOCTYPE html>
<html lang="id">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover" />
  <meta name="theme-color" content="#0f172a" />
  <link rel="manifest" href="/manifest.webmanifest" />
  <link rel="icon" href="/icon.svg" type="image/svg+xml" />
  <title>Telegram Shortlink Bypass</title>
  <style>
    :root {
      --bg: #0b1120;
      --card: #111827;
      --border: #1e293b;
      --text: #f1f5f9;
      --muted: #94a3b8;
      --accent: #38bdf8;
      --accent-dark: #0284c7;
      --ok: #22c55e;
      --warn: #f59e0b;
      --err: #ef4444;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: var(--bg);
      color: var(--text);
      padding: 16px;
      line-height: 1.5;
    }
    .wrap { max-width: 680px; margin: 0 auto; }
    header { display: flex; align-items: center; justify-content: space-between; margin-bottom: 16px; }
    h1 { font-size: 1.25rem; margin: 0; letter-spacing: -0.01em; }
    .sub { color: var(--muted); font-size: 0.82rem; }
    .card {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 16px;
      margin-bottom: 14px;
    }
    textarea, input[type="url"] {
      width: 100%;
      background: #020617;
      color: var(--text);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 12px;
      font-size: 0.95rem;
      outline: none;
    }
    textarea:focus, input[type="url"]:focus { border-color: var(--accent); }
    .toggles { display: flex; flex-wrap: wrap; gap: 14px; margin: 12px 0; font-size: 0.88rem; color: var(--muted); }
    .toggles label { display: flex; align-items: center; gap: 6px; cursor: pointer; }
    .actions { display: flex; gap: 8px; flex-wrap: wrap; }
    button, .btn {
      border: 0;
      border-radius: 10px;
      padding: 11px 16px;
      font-size: 0.92rem;
      font-weight: 600;
      cursor: pointer;
      text-decoration: none;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 6px;
    }
    .btn-primary { background: var(--accent); color: #082f49; flex: 1; min-width: 140px; }
    .btn-primary:disabled { opacity: 0.55; cursor: wait; }
    .btn-ghost { background: #1e293b; color: var(--text); }
    .btn-ok { background: var(--ok); color: #052e16; }
    .badge {
      display: inline-block;
      font-size: 0.72rem;
      font-weight: 700;
      padding: 3px 8px;
      border-radius: 999px;
      text-transform: uppercase;
    }
    .b-resolved { background: rgba(34,197,94,0.16); color: #4ade80; }
    .b-captcha_required { background: rgba(245,158,11,0.18); color: #fbbf24; }
    .b-partial, .b-unsupported { background: rgba(56,189,248,0.16); color: #7dd3fc; }
    .b-error { background: rgba(239,68,68,0.18); color: #fca5a5; }
    .url-box {
      background: #020617;
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 10px;
      word-break: break-all;
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 0.84rem;
      margin: 8px 0;
    }
    .meta { font-size: 0.84rem; color: var(--muted); margin: 6px 0; }
    details { margin-top: 10px; font-size: 0.82rem; color: var(--muted); }
    summary { cursor: pointer; color: var(--text); font-weight: 500; }
    .hop { border-left: 2px solid var(--border); padding-left: 10px; margin: 8px 0; }
    .hist-item {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
      padding: 8px 0;
      border-bottom: 1px solid var(--border);
      font-size: 0.84rem;
    }
    .hist-item:last-child { border-bottom: 0; }
    .hist-url { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; max-width: 72%; }
    .hidden { display: none; }
  </style>
</head>
<body>
  <div class="wrap">
    <header>
      <div>
        <h1>Telegram Shortlink Bypass</h1>
        <div class="sub">Shortlink Unwrapper & Direct File Hoster Extractor</div>
      </div>
      <span class="sub" id="status-dot">Ready</span>
    </header>

    <section class="card">
      <textarea id="url-input" rows="2" placeholder="Tempel link shortlink / Sfile / MediaFire di sini..."></textarea>
      <div class="toggles">
        <label><input type="checkbox" id="opt-hoster" checked /> Ekstrak Direct Download (Sfile, MediaFire, dll)</label>
        <label><input type="checkbox" id="opt-browser" /> Fallback Brave CDP (:9222)</label>
      </div>
      <div class="actions">
        <button class="btn-primary" id="btn-run">Bypass Sekarang</button>
        <button class="btn-ghost" id="btn-paste" type="button">Paste</button>
        <button class="btn-ghost" id="btn-clear" type="button">Reset</button>
      </div>
    </section>

    <section class="card hidden" id="result-card"></section>

    <section class="card hidden" id="history-card">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
        <strong style="font-size:0.9rem;">Riwayat Terakhir</strong>
        <button class="btn-ghost" id="btn-clear-hist" style="padding:4px 10px;font-size:0.76rem;">Hapus</button>
      </div>
      <div id="history-list"></div>
    </section>
  </div>

  <script>
    if ('serviceWorker' in navigator) {
      navigator.serviceWorker.register('/sw.js').catch(() => {});
    }

    const inputEl = document.getElementById('url-input');
    const hosterEl = document.getElementById('opt-hoster');
    const browserEl = document.getElementById('opt-browser');
    const runBtn = document.getElementById('btn-run');
    const resultCard = document.getElementById('result-card');
    const historyCard = document.getElementById('history-card');
    const historyList = document.getElementById('history-list');
    const statusDot = document.getElementById('status-dot');

    const HIST_KEY = 'bypasslink_history_v1';

    function extractFirstUrl(raw) {
      const m = (raw || '').match(/https?:\\/\\/[^\\s"'<>]+/i);
      return m ? m[0] : (raw || '').trim();
    }

    function escapeHtml(s) {
      return String(s || '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
    }

    function safeHref(u) {
      return /^https?:\\/\\//i.test(u || '') ? u : '#';
    }

    function loadHistory() {
      try { return JSON.parse(localStorage.getItem(HIST_KEY) || '[]'); } catch { return []; }
    }

    function saveHistory(item) {
      const list = loadHistory().filter(x => x.best !== item.best);
      list.unshift(item);
      localStorage.setItem(HIST_KEY, JSON.stringify(list.slice(0, 12)));
      renderHistory();
    }

    function renderHistory() {
      const list = loadHistory();
      if (!list.length) { historyCard.classList.add('hidden'); return; }
      historyCard.classList.remove('hidden');
      historyList.innerHTML = list.map((it, idx) => `
        <div class="hist-item">
          <div class="hist-url" title="${escapeHtml(it.best)}">${escapeHtml(it.label || it.best)}</div>
          <div style="display:flex;gap:6px;">
            <button class="btn-ghost" style="padding:5px 9px;font-size:0.78rem;" onclick="copyText(${idx})">Copy</button>
            <a class="btn btn-ghost" style="padding:5px 9px;font-size:0.78rem;" href="${escapeHtml(safeHref(it.best))}" target="_blank" rel="noopener noreferrer">Buka</a>
          </div>
        </div>
      `).join('');
    }

    window.copyText = async (idx) => {
      const item = loadHistory()[idx];
      if (item) await navigator.clipboard.writeText(item.best);
    };

    async function copyString(val, btn) {
      try {
        await navigator.clipboard.writeText(val);
        const old = btn.textContent;
        btn.textContent = 'Tersalin';
        setTimeout(() => btn.textContent = old, 1400);
      } catch {
        prompt('Salin manual:', val);
      }
    }

    function renderResult(data) {
      resultCard.classList.remove('hidden');
      const best = data.direct_download_url || data.final_url || '';
      const meta = data.hoster;
      const metaLine = meta
        ? `<div class="meta">File: <strong>${escapeHtml(meta.filename || '-')}</strong>${meta.size ? ` (${escapeHtml(meta.size)})` : ''} · Hoster: ${escapeHtml(meta.hoster)}</div>`
        : '';
      const itemsHtml = (meta && meta.items && meta.items.length > 1)
        ? `<details open><summary>Daftar File (${meta.items.length})</summary>${meta.items.map(f => `<div class="hop"><a href="${escapeHtml(safeHref(f.url))}" target="_blank" rel="noopener noreferrer" style="color:var(--accent);">${escapeHtml(f.filename || f.url)}</a></div>`).join('')}</details>`
        : '';
      const directHtml = data.direct_download_url
        ? `<div class="meta">Direct Download URL:</div><div class="url-box">${escapeHtml(data.direct_download_url)}</div>`
        : '';
      const finalHtml = data.final_url
        ? `<div class="meta">Resolved Page URL:</div><div class="url-box">${escapeHtml(data.final_url)}</div>`
        : '';
      const blockersHtml = (data.blockers && data.blockers.length)
        ? `<div class="meta" style="color:#fbbf24;">Gate: ${escapeHtml(data.blockers.join(', '))}</div>`
        : '';
      const hopsHtml = (data.hops && data.hops.length)
        ? `<details><summary>Jejak Hop (${data.hops.length} langkah · ${data.elapsed_ms} ms)</summary>${data.hops.map(h => `<div class="hop"><strong>#${h.step} [${escapeHtml(h.handler)}]</strong> ${escapeHtml(h.status)}${h.detail ? ` — ${escapeHtml(h.detail)}` : ''}${h.next_url ? `<div style="color:var(--accent);word-break:break-all;">→ ${escapeHtml(h.next_url)}</div>` : ''}</div>`).join('')}</details>`
        : '';

      resultCard.innerHTML = `
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
          <span class="badge b-${escapeHtml(data.status)}">${escapeHtml(data.status)}</span>
          <span class="sub">${data.elapsed_ms} ms</span>
        </div>
        <div style="font-size:0.9rem;margin-bottom:6px;">${escapeHtml(data.message)}</div>
        ${metaLine}
        ${blockersHtml}
        ${directHtml}
        ${finalHtml}
        ${best ? `<div class="actions" style="margin-top:10px;">
          <button class="btn-ok" id="btn-copy-best">Copy Link</button>
          <a class="btn btn-primary" href="${escapeHtml(safeHref(best))}" target="_blank" rel="noopener noreferrer">Buka / Download</a>
        </div>` : ''}
        ${itemsHtml}
        ${hopsHtml}
      `;

      const copyBtn = document.getElementById('btn-copy-best');
      if (copyBtn) copyBtn.onclick = () => copyString(best, copyBtn);

      if (best && (data.status === 'resolved' || data.status === 'partial')) {
        saveHistory({ best, label: (meta && meta.filename) || best });
      }
    }

    async function runBypass() {
      const target = extractFirstUrl(inputEl.value);
      if (!target) return;
      inputEl.value = target;
      runBtn.disabled = true;
      statusDot.textContent = 'Memproses...';
      try {
        const res = await fetch('/api/bypass', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            url: target,
            resolve_hoster: hosterEl.checked,
            use_browser: browserEl.checked,
          }),
        });
        const data = await res.json();
        renderResult(data);
      } catch (err) {
        renderResult({ status: 'error', message: 'Koneksi ke server lokal gagal: ' + err.message, elapsed_ms: 0, hops: [] });
      } finally {
        runBtn.disabled = false;
        statusDot.textContent = 'Ready';
      }
    }

    runBtn.onclick = runBypass;
    document.getElementById('btn-clear').onclick = () => { inputEl.value = ''; resultCard.classList.add('hidden'); };
    document.getElementById('btn-clear-hist').onclick = () => { localStorage.removeItem(HIST_KEY); renderHistory(); };
    document.getElementById('btn-paste').onclick = async () => {
      try {
        const txt = await navigator.clipboard.readText();
        inputEl.value = extractFirstUrl(txt);
      } catch {
        inputEl.focus();
      }
    };

    renderHistory();

    // Auto-run if launched via ?url= or Android Share Target
    const params = new URLSearchParams(location.search);
    const shared = params.get('url') || params.get('text');
    if (shared) {
      const extracted = extractFirstUrl(shared);
      if (extracted) {
        inputEl.value = extracted;
        runBypass();
      }
    }
  </script>
</body>
</html>
"""
