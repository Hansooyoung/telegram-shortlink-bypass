"""Offline deterministic tests for decoders, shorteners, hosters, pipeline, and web API."""

from __future__ import annotations

import base64
import json
import unittest
from dataclasses import dataclass
from typing import Any

from starlette.testclient import TestClient

from bypasslink.decoders import (
    clean_url,
    decode_adfly_ysmm,
    decode_base64_url,
    detect_blocker,
    extract_html_redirect,
    extract_token_tail_url,
    extract_url_from_params,
    is_safe_public_url,
)
from bypasslink.hosters import detect_hoster, extract_hoster_direct, parse_mediafire_html, parse_sfile_initial_html, parse_sfile_process_html
from bypasslink.models import BypassResult, FileMetadata
from bypasslink.pipeline import resolve_url
from bypasslink.server import app
from bypasslink.shorteners import resolve_shortener_step
from bypasslink.telegram_bot import check_rate_limit, format_telegram_reply, parse_allowed_chat_ids, supported_summary_text
from bypasslink.web_ui import INDEX_HTML


@dataclass
class FakeResponse:
    url: str
    status_code: int = 200
    text: str = ""
    headers: dict[str, str] | None = None
    json_data: Any = None

    def __post_init__(self) -> None:
        if self.headers is None:
            self.headers = {}

    def json(self) -> Any:
        if self.json_data is not None:
            return self.json_data
        return json.loads(self.text)


class FakeSession:
    """Scripted HTTP session stub keyed by (method, url_substring)."""

    def __init__(self, routes: list[tuple[str, str, FakeResponse]]) -> None:
        self.routes = routes
        self.calls: list[tuple[str, str, dict[str, Any]]] = []

    def _match(self, method: str, url: str, **kwargs: Any) -> FakeResponse:
        self.calls.append((method, url, kwargs))
        for m, substr, resp in self.routes:
            if m == method and substr in url:
                return resp
        return FakeResponse(url=url, status_code=404, text="")

    def get(self, url: str, **kwargs: Any) -> FakeResponse:
        return self._match("GET", url, **kwargs)

    def post(self, url: str, **kwargs: Any) -> FakeResponse:
        return self._match("POST", url, **kwargs)

    def __enter__(self) -> FakeSession:
        return self

    def __exit__(self, *args: Any) -> None:
        return None


def _encode_adfly_ysmm(target: str) -> str:
    payload = "0123456789abcdef" + target
    b64 = base64.b64encode(payload.encode()).decode()
    # Reverse the adjacent XOR step from right to left (cannot invert arbitrary XOR simply without inverse;
    # test decode_adfly_ysmm directly with known-good encoded vector instead).
    return b64


class DecoderTests(unittest.TestCase):
    def test_base64_and_param_unwrap(self) -> None:
        target = "https://www.mediafire.com/file/abc123/test.zip/file"
        b64 = base64.b64encode(target.encode()).decode().rstrip("=")
        self.assertEqual(decode_base64_url(b64), target)
        self.assertEqual(extract_url_from_params(f"https://anonym.to/?url={b64}"), target)
        self.assertEqual(
            extract_url_from_params("https://www.google.com/url?q=https%3A%2F%2Fsfile.mobi%2Fxyz123"),
            "https://sfile.mobi/xyz123",
        )
        self.assertEqual(
            extract_url_from_params(f"https://example.org/go#{b64}"),
            target,
        )

    def test_clean_url_strips_tracking(self) -> None:
        dirty = "https://sfile.mobi/abc123?utm_source=tg&fbclid=xyz&keep=1"
        self.assertEqual(clean_url(dirty, strip_tracking=True), "https://sfile.mobi/abc123?keep=1")

    def test_adfly_ysmm_known_vector(self) -> None:
        # Build ysmm vector where key chars reverse cleanly for a deterministic known target:
        # Using key = "ABCEDFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
        key = "ABCEDFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
        plain_b64 = base64.b64encode(b"0123456789abcdefhttps://sfile.mobi/ok99").decode()
        chars = list(plain_b64)
        # Apply backward pass so forward pass chars[i] = key[a ^ b] reconstructs plain_b64[:-1]
        for i in range(len(chars) - 2, -1, -1):
            target_idx = key.find(chars[i])
            next_idx = key.find(chars[i + 1])
            chars[i] = key[target_idx ^ next_idx]
        # Re-interleave into ysmm (even indices from first half, odd reversed from second half)
        mid = (len(chars) + 1) // 2
        first = chars[:mid]
        second_rev = list(reversed(chars[mid:]))
        ysmm = "".join(
            ch for pair in zip(first, second_rev) for ch in pair
        ) + (first[-1] if len(first) > len(second_rev) else "")
        self.assertEqual(decode_adfly_ysmm(ysmm), "https://sfile.mobi/ok99")

    def test_html_redirect_and_token_tail(self) -> None:
        html = '<meta http-equiv="refresh" content="0;url=https://sfile.mobi/direct1">'
        self.assertEqual(extract_html_redirect(html, "https://short.test/x"), "https://sfile.mobi/direct1")

        b64 = base64.b64encode(b"https://www.mediafire.com/file/tok123/rom.zip").decode()
        html2 = f'<form><input type="hidden" name="token" value="{b64}"></form>'
        self.assertEqual(extract_token_tail_url(html2), "https://www.mediafire.com/file/tok123/rom.zip")

    def test_detect_blocker(self) -> None:
        kind, blockers = detect_blocker(403, "<title>Just a moment...</title><div class='cf-turnstile'></div>")
        self.assertEqual(kind, "captcha_required")
        self.assertTrue(any("Turnstile" in b for b in blockers))

    def test_ssrf_guard_blocks_private_and_loopback(self) -> None:
        self.assertFalse(is_safe_public_url("http://127.0.0.1:8787/api/health"))
        self.assertFalse(is_safe_public_url("http://localhost:8080/"))
        self.assertFalse(is_safe_public_url("http://169.254.169.254/latest/meta-data/"))
        self.assertFalse(is_safe_public_url("http://192.168.1.1/admin"))
        self.assertFalse(is_safe_public_url("javascript:alert(1)"))
        self.assertTrue(is_safe_public_url("https://sfile.mobi/AbC123"))

        res = resolve_url("http://127.0.0.1:8787/api/health")
        self.assertEqual(res.status, "error")


class HosterTests(unittest.TestCase):
    def test_sfile_modern_parser_and_extractor(self) -> None:
        self.assertEqual(detect_hoster("https://sfile.mobi/AbC123"), "sfile")
        self.assertEqual(detect_hoster("https://sfile.co/AbC123"), "sfile")

        init_html = """
        <html><body>
          <div class="overflow-hidden"><img alt="config_v2.zip" /></div>
          <div class="divide-y"><span>application/zip</span><span class="font-semibold">12.4 MB</span></div>
          <a id="download" data-dw-url="https://sfile.co/download/999/hash">Download</a>
        </body></html>
        """
        meta, step2 = parse_sfile_initial_html(init_html, "https://sfile.co/AbC123")
        self.assertEqual(meta.filename, "config_v2.zip")
        self.assertEqual(meta.size, "12.4 MB")
        self.assertEqual(step2, "https://sfile.co/download/999/hash")

        proc_html = r"""
        <script>
          var dl = "https:\/\/download12.sfile.co\/downloadfile\/999\/1\/deadbeef\/config_v2.zip?k=secret";
        </script>
        """
        final = parse_sfile_process_html(proc_html, "https://sfile.co/download/999/hash")
        self.assertEqual(final, "https://download12.sfile.co/downloadfile/999/1/deadbeef/config_v2.zip?k=secret")

        sess = FakeSession([
            ("GET", "https://sfile.mobi/AbC123", FakeResponse("https://sfile.mobi/AbC123", text=init_html)),
            ("GET", "https://sfile.co/download/999/hash", FakeResponse("https://sfile.co/download/999/hash", text=proc_html)),
        ])
        ext = extract_hoster_direct("https://sfile.mobi/AbC123", sess)
        assert ext is not None
        self.assertEqual(ext.status, "resolved")
        self.assertEqual(ext.direct_url, "https://download12.sfile.co/downloadfile/999/1/deadbeef/config_v2.zip?k=secret")

    def test_mediafire_parser(self) -> None:
        html = """
        <div class="dl-btn-label" title="firmware.bin"></div>
        <a aria-label="Download file" href="//download1500.mediafire.com/xyz/abc/firmware.bin">Download (45.2 MB)</a>
        """
        meta, direct, err = parse_mediafire_html(html, "https://www.mediafire.com/file/abc/firmware.bin/file")
        self.assertIsNone(err)
        self.assertEqual(meta.filename, "firmware.bin")
        self.assertEqual(meta.size, "45.2 MB")
        self.assertEqual(direct, "https://download1500.mediafire.com/xyz/abc/firmware.bin")

    def test_pixeldrain_gofile_buzzheavier_krakenfiles(self) -> None:
        sess = FakeSession([
            ("GET", "pixeldrain.com/api/file/xyz99/info", FakeResponse("https://pixeldrain.com/api/file/xyz99/info", json_data={"name": "mod.apk", "size": 1024, "mime_type": "application/vnd.android.package-archive"})),
            ("POST", "api.gofile.io/accounts", FakeResponse("https://api.gofile.io/accounts", json_data={"status": "ok", "data": {"token": "tok123"}})),
            ("GET", "api.gofile.io/contents/gf12", FakeResponse("https://api.gofile.io/contents/gf12", json_data={"status": "ok", "data": {"children": {"1": {"name": "pack.7z", "size": 2048, "link": "https://store1.gofile.io/download/pack.7z"}}}})),
            ("GET", "https://buzzheavier.com/bh12/download", FakeResponse("https://buzzheavier.com/bh12/download", status_code=200, headers={"Hx-Redirect": "https://cdn.buzzheavier.com/file/iso.zip"})),
            ("GET", "https://buzzheavier.com/bh12", FakeResponse("https://buzzheavier.com/bh12", text='<a class="link-button gay-button" hx-get="/bh12/download">DL</a><span class="text-2xl">iso.zip</span>')),
            ("GET", "https://krakenfiles.com/view/kf1/file.html", FakeResponse("https://krakenfiles.com/view/kf1/file.html", text='<div class="coin-name"><h5>song.mp3</h5></div><form id="dl-form" action="/download/kf1"><input id="dl-token" value="ktok"/></form>')),
            ("POST", "https://krakenfiles.com/download/kf1", FakeResponse("https://krakenfiles.com/download/kf1", json_data={"status": "ok", "url": "https://s1.krakenfiles.com/get/song.mp3"})),
        ])
        pd = extract_hoster_direct("https://pixeldrain.com/u/xyz99", sess)
        gf = extract_hoster_direct("https://gofile.io/d/gf12", sess)
        bh = extract_hoster_direct("https://buzzheavier.com/bh12", sess)
        kf = extract_hoster_direct("https://krakenfiles.com/view/kf1/file.html", sess)
        assert pd and gf and bh and kf
        self.assertEqual(pd.direct_url, "https://pixeldrain.com/api/file/xyz99?download")
        self.assertEqual(gf.direct_url, "https://store1.gofile.io/download/pack.7z")
        self.assertEqual(bh.direct_url, "https://cdn.buzzheavier.com/file/iso.zip")
        self.assertEqual(kf.direct_url, "https://s1.krakenfiles.com/get/song.mp3")


class ShortenerAndPipelineTests(unittest.TestCase):
    def test_ouo_three_step_csrf(self) -> None:
        sess = FakeSession([
            ("GET", "https://ouo.io/abc", FakeResponse("https://ouo.io/abc", text='<input type="hidden" name="_token" value="t1">')),
            ("POST", "https://ouo.io/go/abc", FakeResponse("https://ouo.io/go/abc", text='<input type="hidden" name="_token" value="t2">')),
            ("POST", "https://ouo.io/xreallcygo/abc", FakeResponse("https://ouo.io/xreallcygo/abc", status_code=302, headers={"Location": "https://sfile.mobi/finalfile"})),
        ])
        out = resolve_shortener_step("https://ouo.press/abc", sess)
        self.assertEqual(out.status, "resolved")
        self.assertEqual(out.target_url, "https://sfile.mobi/finalfile")

    def test_adlinkfly_captcha_stops_without_sleeping(self) -> None:
        sess = FakeSession([
            ("GET", "https://ez4short.com/abc", FakeResponse("https://ez4short.com/abc", text='<form id="go-link" action="/links/go"><input type="hidden" name="ad_form_data" value="123"/></form><div class="cf-turnstile"></div>')),
        ])
        out = resolve_shortener_step("https://ez4short.com/abc", sess)
        self.assertEqual(out.status, "captcha_required")
        self.assertTrue(any("Turnstile" in b for b in out.blockers))

    def test_linkvertise_graphql(self) -> None:
        sess = FakeSession([
            ("POST", "publisher.linkvertise.com/graphql", FakeResponse("https://publisher.linkvertise.com/graphql", json_data={
                "data": {
                    "getDetailPageContent": {"access_token": "at1"},
                    "completeDetailPageContent": {"TARGET": "tg1"},
                    "getDetailPageTarget": {"url": "https://www.mediafire.com/file/lv123/pack.zip/file"},
                }
            })),
        ])
        out = resolve_shortener_step("https://linkvertise.com/12345/my-mod", sess)
        self.assertEqual(out.status, "resolved")
        self.assertEqual(out.target_url, "https://www.mediafire.com/file/lv123/pack.zip/file")

    def test_multi_hop_param_to_sfile_pipeline(self) -> None:
        b64_sfile = base64.b64encode(b"https://sfile.mobi/AbC123").decode()
        init_html = '<div class="overflow-hidden"><img alt="app.apk"/></div><a id="download" data-dw-url="https://sfile.mobi/download/1/k">DL</a>'
        proc_html = r'<script>var x="https:\/\/download5.sfile.mobi\/downloadfile\/1\/2\/dead\/app.apk";</script>'

        # Monkeypatch create_session in pipeline cleanly for offline verification
        import bypasslink.pipeline as pipeline_mod

        orig_create = pipeline_mod.create_session
        pipeline_mod.create_session = lambda **_: FakeSession([
            ("GET", "https://sfile.mobi/AbC123", FakeResponse("https://sfile.mobi/AbC123", text=init_html)),
            ("GET", "https://sfile.mobi/download/1/k", FakeResponse("https://sfile.mobi/download/1/k", text=proc_html)),
        ])
        try:
            res = resolve_url(f"https://anonym.to/?url={b64_sfile}")
        finally:
            pipeline_mod.create_session = orig_create

        self.assertEqual(res.status, "resolved")
        self.assertEqual(res.final_url, "https://sfile.mobi/AbC123")
        self.assertEqual(res.direct_download_url, "https://download5.sfile.mobi/downloadfile/1/2/dead/app.apk")
        self.assertEqual(res.hops[0].handler, "param_decode")
        self.assertEqual(res.hops[1].handler, "hoster:sfile")


class ServerApiTests(unittest.TestCase):
    def test_web_routes_and_api_bypass(self) -> None:
        client = TestClient(app)
        self.assertEqual(client.get("/api/health").json()["ok"], True)
        self.assertIn("sfile", client.get("/api/supported").json()["hosters"])
        self.assertEqual(client.get("/manifest.webmanifest").status_code, 200)
        self.assertIn("Telegram Shortlink Bypass", client.get("/").text)
        self.assertIn("extractFirstUrl", INDEX_HTML)

        b64 = base64.b64encode(b"https://example.com/clean.zip").decode()
        resp = client.post("/api/bypass", json={"url": f"https://anonym.to/?url={b64}", "resolve_hoster": False})
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["status"], "resolved")
        self.assertEqual(data["final_url"], "https://example.com/clean.zip")


class TelegramBotTests(unittest.TestCase):
    def test_allowlist_and_rate_limit(self) -> None:
        self.assertEqual(parse_allowed_chat_ids(""), set())
        self.assertEqual(parse_allowed_chat_ids("12345, -100999 , bad"), {12345, -100999})

        seen: dict[int, float] = {}
        self.assertEqual(check_rate_limit(seen, 42, 3.0, now=10.0), 0.0)
        self.assertAlmostEqual(check_rate_limit(seen, 42, 3.0, now=11.5), 1.5)
        self.assertEqual(check_rate_limit(seen, 42, 3.0, now=13.5), 0.0)

    def test_format_telegram_reply_buttons_and_metadata(self) -> None:
        res = BypassResult(
            status="resolved",
            input_url="https://ouo.io/abc",
            final_url="https://sfile.mobi/AbC123",
            direct_download_url="https://download1.sfile.co/downloadfile/1/2/k/mod.zip",
            hoster=FileMetadata(hoster="sfile", filename="mod.zip", size="12 MB"),
            message="Sfile direct link extracted",
            elapsed_ms=250,
        )
        body, markup = format_telegram_reply(res)
        self.assertIn("mod.zip (12 MB)", body)
        self.assertIn("https://download1.sfile.co/downloadfile/1/2/k/mod.zip", body)
        assert markup is not None
        buttons = markup["inline_keyboard"][0]
        self.assertEqual(len(buttons), 2)
        self.assertEqual(buttons[0]["url"], res.direct_download_url)
        self.assertEqual(buttons[1]["url"], res.final_url)
        self.assertIn("sfile", supported_summary_text())


if __name__ == "__main__":
    unittest.main()
