"""Unscored macOS live view check. Set HRNS_WEB_BROWSER to a Chromium executable
on a disposable, unlocked GUI host with existing TCC grants and Playwright.
Use HRNS_LADDER_APP and HRNS_CANARY_APP for prebuilt guest fixtures.
No paid model, recording, or change to desktop benchmark scoring.
"""
import ctypes
import http.client
import http.server
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from contextlib import closing
from urllib.parse import urlsplit

if __package__:
    from . import desktop_bench as bench
    from .test_native_web import BIN, Server
else:
    import desktop_bench as bench
    from test_native_web import BIN, Server

STATUS = "/api/desktop/live"
STREAM = "/api/desktop/stream?id="


def pointer():
    class Point(ctypes.Structure):
        _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double)]

    cg = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
    cg.CGEventCreate.restype = ctypes.c_void_p
    cg.CGEventGetLocation.restype = Point
    event = ctypes.c_void_p(cg.CGEventCreate(None))
    if not event.value:
        raise unittest.SkipTest("pointer position unavailable")
    try:
        pt = cg.CGEventGetLocation(event)
        return pt.x, pt.y
    finally:
        cg.CFRelease(event)


class HoldDecision(http.server.BaseHTTPRequestHandler):
    # Keep the ordinary --desktop-text run alive while the viewers connect.
    # The provider sees only the normal fixture observation and gives no action.
    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        self.server.release.wait(45)
        self.send_error(400)

    def log_message(self, *args):
        pass


@unittest.skipUnless(sys.platform == "darwin", "macOS only")
class DesktopLive(unittest.TestCase):
    def test_viewer_origins(self):
        # Exercise the real Web routes without publishing a workspace or touching TCC.
        for tailnet, opt_in in ((True, False), (True, True), (False, True)):
            with self.subTest(tailnet=tailnet, opt_in=opt_in), tempfile.TemporaryDirectory(dir="/private/tmp") as tmp:
                base = Path(tmp)
                config = base / "live.json"
                settings = {"desktop_live_view": True}
                if opt_in:
                    settings["desktop_live_view_tailnet"] = True
                config.write_text(json.dumps(settings))
                host = "mac.example.ts.net"
                origin = "https://" + host
                cli = base / "tailscale"
                cli.write_text("""#!/bin/sh
case "$*" in
  "status --json") echo '{"BackendState":"Running","Self":{"DNSName":"mac.example.ts.net."}}' ;;
  "serve status --json")
    if test -f "$TMPDIR/served"; then echo '{"TCP":{"443":{}}}'; else echo '{}'; fi ;;
  "serve --https=443 http://127.0.0.1:"*) : > "$TMPDIR/served"; exec /bin/sleep 60 ;;
  *) exit 1 ;;
esac
""")
                cli.chmod(0o700)
                flags = ["--tailnet"] if tailnet else ["--web-origin", origin]
                with closing(Server(base, [], extra=["--config", str(config), *flags], path=tmp)) as web:
                    token = web.exchange(web.entry_key(web.external_link), urlsplit(web.external_link))
                    headers = {"Host": host, "Origin": origin}
                    allowed = tailnet and opt_in
                    self.assertIn("desktop", web.api("/api/live"))
                    code, value, _ = web.request("/api/live", token=token, headers=headers)
                    self.assertEqual(code, 200)
                    self.assertEqual("desktop" in value, allowed)
                    for path, expected in ((STATUS, 200), (STREAM + "missing", 404)):
                        self.assertEqual(web.request(path)[0], expected)
                        status, _, response_headers = web.request(path, token=token, headers=headers)
                        self.assertEqual(status, expected if allowed else 403)
                        self.assertEqual(response_headers["Cache-Control"], "no-store")
                        self.assertIn("frame-ancestors 'none'", response_headers["Content-Security-Policy"])
                        for invalid in ("", web.token):
                            self.assertEqual(web.request(path, token=invalid, headers=headers)[0], 403)
                        self.assertEqual(web.request(path, token=token)[0], 403)
                        for key in ("Host", "Origin"):
                            self.assertEqual(web.request(path, token=token, headers={**headers, key: "bad"})[0], 403)
                        self.assertEqual(web.request(path, {}, token=token, headers=headers)[0], 403)
                    self.assertEqual(web.request("/api/auth/logout", {}, token=token, headers=headers)[0], 200)
                    self.assertEqual(web.request(STATUS, token=token, headers=headers)[0], 403)

    def test_local_stream(self):
        browser = os.environ.get("HRNS_WEB_BROWSER")
        if not browser or not Path(browser).is_file() or not BIN.is_file():
            self.skipTest("requires HRNS_WEB_BROWSER and a Full build")
        if tuple(map(int, platform.mac_ver()[0].split(".")[:2])) < (14, 2):
            self.skipTest("requires macOS 14.2")
        reason = bench.screen_status() or bench.unavailable()
        if reason:
            self.skipTest(reason)
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("requires Playwright")
        with tempfile.TemporaryDirectory(dir="/private/tmp") as tmp, sync_playwright() as pw:
            base = Path(tmp)
            app, bundle, canary = bench.build_ladder(base, ladder=self.path("HRNS_LADDER_APP"),
                                                      canary=self.path("HRNS_CANARY_APP"))
            chrome = pw.chromium.launch(executable_path=browser, headless=True)
            try:
                with http.server.ThreadingHTTPServer(("127.0.0.1", 0), HoldDecision) as provider:
                    provider.release = threading.Event()
                    thread = threading.Thread(target=provider.serve_forever, daemon=True)
                    thread.start()
                    try:
                        self.exercise(base, chrome.new_page(), provider, app, bundle, canary)
                    finally:
                        provider.release.set()
                        provider.shutdown()
                        thread.join(5)
            finally:
                chrome.close()

    @staticmethod
    def path(name):
        return Path(os.environ[name]) if name in os.environ else None

    def exercise(self, base, page, provider, app, bundle, canary):
        config = base / "live.json"
        config.write_text(json.dumps(dict(desktop_live_view=True, desktop_decider="chat",
            model="fixture", base_url=f"http://127.0.0.1:{provider.server_port}/v1",
            desktop_call_timeout_ms=55000, http_timeout_secs=60, max_retries=0)))
        flags = ["--config", str(config)]
        with closing(Server(base, [], extra=flags)) as web:
            for path in (STATUS, STREAM + "missing"):
                self.assertEqual(web.request(path, token="")[0], 403)
                self.assertEqual(web.request(path, headers={"Origin": "https://foreign.invalid"})[0], 403)
            self.assertEqual(web.api(STATUS)["state"], "idle")
            self.assertEqual(web.request(STREAM + "missing")[0], 404)
            web.open_ui(page)
            page.wait_for_selector("html:not([data-loading])")
            children = []
            try:
                ladder = subprocess.Popen([app, "--bench", base, "L1-1", "en-US", "1"])
                children.append(ladder)
                bench.await_file(base / "ready", ladder)
                monitor = subprocess.Popen([canary, base, "--check-access"])
                children.append(monitor)
                try:
                    bench.await_file(base / "armed", monitor)
                except TimeoutError:
                    if monitor.poll() in (21, 22, 23):
                        self.skipTest("Canary needs existing Accessibility and Input Monitoring grants")
                    raise
                initial_pointer = pointer()
                run = subprocess.Popen([BIN, "--root", web.root, "--preset", "full", "--access", "full",
                    "--extensions", "+desktop_use", *flags, "--desktop-text", bundle, "-p",
                    "Describe this window without changing it."], env={"HOME": str(base),
                    "TMPDIR": str(base), "PATH": "", "HRNS_NO_UPDATE_CHECK": "1"},
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                children.append(run)
                deadline = time.monotonic() + 10
                while not (run_id := web.api(STATUS).get("id")):
                    self.assertIsNone(run.poll(), "publisher exited before live view")
                    self.assertLess(time.monotonic(), deadline)
                    time.sleep(.05)
                stream = STREAM + run_id
                token = web.exchange(web.entry_key(web.api("/api/auth/link", {})["url"]))
                with closing(http.client.HTTPConnection("127.0.0.1", web.url.port, timeout=6)) as conn:
                    started = time.monotonic()
                    conn.request("GET", stream, headers={"Authorization": "Bearer " + token})
                    with conn.getresponse() as response:
                        self.assertEqual(response.status, 200)
                        self.assertEqual(response.getheader("Cache-Control"), "no-store")
                        self.assertIn("multipart/x-mixed-replace", response.getheader("Content-Type"))
                        for index in range(3):
                            self.assertEqual(response.readline(64), b"--hrns\r\n")
                            headers = http.client.parse_headers(response)
                            n = int(headers["Content-Length"])
                            self.assertTrue(4 <= n <= 256 * 1024)
                            jpeg = response.read(n)
                            self.assertTrue(jpeg.startswith(b"\xff\xd8") and jpeg.endswith(b"\xff\xd9"))
                            self.assertTrue(response.read(2) == b"\r\n")
                            self.assertEqual(pointer(), initial_pointer)
                            if index == 0:
                                print(f"First live JPEG in {(time.monotonic()-started)*1000:.0f} ms")
                        for proc in (web.process, run):
                            usage = subprocess.check_output(["/bin/ps", "-o", "%cpu=,rss=", "-p", str(proc.pid)],
                                                            text=True).strip()
                            print("CPU % and RSS KiB", usage)
                        start = time.monotonic()
                        web.api("/api/about")
                        self.assertLess(time.monotonic() - start, 2)
                        page.locator("#tab-computer").evaluate("link => link.click()")
                        page.locator("#desktop-live button").click(timeout=5000)
                        page.wait_for_function("""() => {
                          const c = document.querySelector('#desktop-live canvas');
                          return !c.hidden && c.width > 0 && c.width <= 1024 && c.height <= 576
                              && Math.abs(c.width/c.height - 1) < .15;
                        }""", timeout=6000)
                        picture = page.locator("#desktop-live canvas")
                        small = picture.bounding_box()
                        picture.click()
                        self.assertEqual(picture.bounding_box()["width"], page.viewport_size["width"])
                        page.keyboard.press("Escape")
                        self.assertEqual(picture.bounding_box()["width"], small["width"])
                        self.assertEqual(web.request(stream)[0], 429)
                        self.assertEqual(web.request("/api/auth/logout", {}, token=token)[0], 200)
                        self.assertLess(len(response.read(4 * 1024 * 1024)), 4 * 1024 * 1024)
                provider.release.set()
                run.wait(timeout=12)
                page.wait_for_function("""() => {
                    const c = document.querySelector('#desktop-live canvas');
                    return c.hidden && c.width === 0;
                }""", timeout=4000)
                self.assertEqual(web.api(STATUS)["state"], "idle")
                self.assertEqual(web.request(stream)[0], 404)
                self.assertEqual(pointer(), initial_pointer)
                (base / "check").touch()
                bench.await_file(base / "state.json", ladder)
                self.assertFalse(json.loads((base / "state.json").read_text())["became_active"])
                (base / "finish").touch()
                bench.await_file(base / "canary.json", monitor)
                proof = json.loads((base / "canary.json").read_text())
                self.assertEqual(proof["synthetic_events"], 0)
                self.assertEqual(proof["front_at_start"], proof["front_at_end"])
                self.assertEqual(len(proof["front_apps"]), 1)
                self.assertFalse(proof["pasteboard_changed"])
            finally:
                provider.release.set()
                for child in reversed(children):
                    if child.poll() is None:
                        child.terminate()
                    child.wait(timeout=10)
