"""Opt-in real Chromium acceptance; Playwright is an evaluation dependency only.

HRNS_WEB_BROWSER=/absolute/chromium python -m unittest discover -s eval -p test_native_web_browser.py
"""
import base64
import json
import os
import re
import socket
import shutil
import struct
import subprocess
import threading
from pathlib import Path
import tempfile
import unittest
from urllib.parse import parse_qs, urlsplit

from test_native_web import BIN, Server, call, finish, user_mcp_config
from test_native_web_conversation import streaming_broker

RUN_START_MS = 15000


def open_menu_entry(page, label, conversation=True):
    if label == "セッション":
        from playwright.sync_api import expect
        try:  # the way back is shown only from a tool page
            expect(page.locator("#tab-session")).to_have_attribute("aria-current", "page", timeout=1500)
            return
        except AssertionError:
            pass
    from playwright.sync_api import expect
    expect(page.locator("html:not([data-loading])")).to_have_count(1)  # the page shows once its scripts ran
    opener = page.locator(".pm-sidebar-toggle")
    shut = page.locator("#workspace[data-pm-shell-min]").count() > 0
    narrow = page.evaluate("matchMedia('(width < 1024px)').matches")
    if opener.is_visible() and (opener.get_attribute("aria-expanded") == "false" if narrow else shut):
        opener.click()
    page.locator("#workspace-menu").get_by_role("link", name=label, exact=True).click()
    if label == "セッション" and conversation:
        # セッション opens the list alone; the conversation opens from its row (新しいセッション when it is empty).
        expect(page.locator("#sessions")).to_be_visible()
        state = page.evaluate("(() => { const s = window.hrnsPage.sessionState(); return [s.current, s.times[s.current] != null]; })()")
        row = page.locator(f'#sessions button[aria-label="{state[0]}"]') if state[1] else page.locator("#new-conversation")
        row.click()



def expect_phone_strip(page, strip_id):
    """The current card fills the phone's content width, inside the kit gutters."""
    page.wait_for_function("""id => {
        const strip = document.getElementById(id);
        const viewport = strip.parentElement;
        const view = viewport.getBoundingClientRect();
        const style = getComputedStyle(strip);
        const leading = parseFloat(style.paddingInlineStart);
        const trailing = parseFloat(style.paddingInlineEnd);
        const width = viewport.clientWidth - leading - trailing;
        const columns = [...strip.querySelectorAll('.pm-strip-column')];
        const leaf = columns.at(-1)?.getBoundingClientRect();
        return leading === trailing && leading > 0 && leaf
            && columns.every(column => {
                const snap = getComputedStyle(column);
                return Math.abs(column.getBoundingClientRect().width - width) < 1
                    && snap.scrollSnapAlign === 'start' && snap.scrollSnapStop === 'always';
            })
            && Math.abs(leaf.left - (view.left + leading)) < 1
            && Math.abs(leaf.right - (view.right - trailing)) < 1
            && columns.slice(0, -1).every(column => column.getBoundingClientRect().right <= view.left + 1)
            && getComputedStyle(viewport).scrollSnapType === 'x mandatory';
    }""", arg=strip_id)


def open_operations(page):
    """Select the latest hrns message that has operations behind it; its operations open as a column."""
    rows = page.locator(".turn-rows [data-call]")
    if not rows.first.is_visible():
        page.locator("#log .hrns-turn[data-unit] .turn-operations").last.click()
    rows.first.wait_for()
    return page.locator(".turn-rows")


SESSION_ACTIONS = ".session-column .pm-doc-actions"


def open_menu(page):
    """The conversation's views sit in its column's ⋯ menu (plggstrap's), or the usage line's menu on a phone."""
    narrow = page.locator("#session-menu-open-narrow:visible")
    if narrow.count():
        if page.locator("#session-menu").is_hidden():
            narrow.click()
        return
    if page.locator(SESSION_ACTIONS + "[open]").count() == 0:
        page.locator(SESSION_ACTIONS + " > summary").click()


def close_column(column):
    """A column closes from the × in its head, or from its ⋯ menu when it has none (plggstrap's document chrome)."""
    quick = column.locator(":scope > .pm-shell-head > .pm-doc-close")
    if quick.is_visible():
        quick.click(timeout=5000)
        return
    menu = column.locator(":scope > .pm-shell-head > .pm-doc-actions")
    for attempt in range(3):  # a repaint may shut the menu between opening it and choosing from it
        if not menu.evaluate("menu => menu.open"):
            menu.locator(":scope > summary").click()
        try:
            menu.get_by_role("button", name="この列を閉じる", exact=True).click(timeout=5000)
            return
        except Exception:
            if attempt == 2:
                raise


def menu_item(page, view):
    if page.locator("#session-menu-open-narrow:visible").count():
        return page.locator(f'#session-menu [data-view="{view}"]')
    return page.locator(f'{SESSION_ACTIONS} [data-hrns-view="{view}"]')


def open_conditions(page):
    """The conditions of a conversation open as a column from the conversation's menu."""
    shown = page.locator('[data-slot="session-conditions"] #session-conditions')
    for attempt in range(3):  # a poll may repaint the head between opening the menu and choosing from it
        if shown.is_visible():
            return
        open_menu(page)
        menu_item(page, "conditions").click()
        try:
            shown.wait_for(timeout=5000)
            return
        except Exception:
            if attempt == 2:
                raise


def close_conditions(page):
    page.evaluate('window.hrns.openRoot("sessions")')
    page.locator('[data-slot="session-conditions"]').wait_for(state="detached")


def kit_color(page, token):
    return page.evaluate("""token => {
        const probe = document.createElement('span');
        const name = '--pm-' + token;
        const value = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
        if (!value) throw new Error('Missing kit token ' + name);
        probe.style.color = value;
        document.body.append(probe);
        const color = getComputedStyle(probe).color;
        probe.remove();
        return color;
    }""", token)


@unittest.skipUnless(os.environ.get("HRNS_WEB_BROWSER"), "set HRNS_WEB_BROWSER for real browser controls")
class NativeWebBrowserTests(unittest.TestCase):
    def test_desktop_column_plays_only_in_the_sending_tab_and_keeps_the_draft(self):
        from playwright.sync_api import sync_playwright, expect

        with tempfile.TemporaryDirectory() as directory, sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=os.environ["HRNS_WEB_BROWSER"], headless=True)
            server = Server(directory, [])
            try:
                page, other = [browser.new_page(viewport={"width": 1600, "height": 900}) for _ in range(2)]
                for tab in (page, other):
                    # Both tabs see the same owner and turn. Only the sender receives the input response.
                    tab.add_init_script(r"""
                    const originalFetch = window.fetch;
                    window.streams = 0;
                    window.fetch = async (url, options) => {
                      const path = new URL(url, location.href).pathname;
                      if (path === "/api/input")
                        return Response.json({effects:[{kind:"turn_started",session:"main",turn:77}]});
                      if (path === "/api/desktop/stream") {
                        window.streams++;
                        const image = document.createElement("canvas");
                        image.width = 12; image.height = 8;
                        const jpeg = await new Promise(resolve => image.toBlob(resolve, "image/jpeg"));
                        const bytes = new Uint8Array(await jpeg.arrayBuffer());
                        return new Response(new ReadableStream({ start(out) {
                          out.enqueue(new TextEncoder().encode("--hrns\r\nContent-Type: image/jpeg\r\nContent-Length: " +
                            bytes.length + "\r\nX-Generation: 0\r\n\r\n"));
                          out.enqueue(bytes);
                          options.signal.addEventListener("abort", () => out.close());
                        }}));
                      }
                      const response = await originalFetch(url, options);
                      if (path !== "/api/live" || !window.run) return response;
                      const data = await response.json();
                      data.desktop = window.run;
                      return Response.json(data);
                    };
                    """)
                    server.open_ui(tab, server.url.geturl() + "?x=sessions.main.live")
                    expect(tab.locator("#prompt")).to_be_visible()
                    expect(tab).to_have_url(re.compile(r"\?x=sessions\.main$"))
                prompt = page.locator("#prompt")
                prompt.fill("電卓で計算して")
                prompt.press("Enter")
                expect(prompt).to_have_value("")
                prompt.fill("変換中の下書き")
                prompt.evaluate("""p => {
                    p.setSelectionRange(1, 4);
                    p.onblur = () => window.blurred = true;
                    p.dispatchEvent(new CompositionEvent("compositionstart"));
                }""")
                run = {"id": "a" * 32, "state": "waiting", "target": 1, "count": 1, "fps": 12, "generation": 0,
                       "origin": {"kind": "web", "mine": True, "session": "main", "turn": 77},
                       "operation": {"state": "running"}}
                for tab in (page, other):
                    tab.evaluate("run => window.run = run", run)
                    expect(tab.locator("#desktop-open")).to_be_visible()
                    self.assertEqual(tab.evaluate("streams"), 0)
                prompt.evaluate('p => p.dispatchEvent(new CompositionEvent("compositionend"))')
                canvas = page.locator("#desktop-live canvas")
                expect(canvas).to_be_visible()
                expect(canvas).to_have_attribute("width", "12")
                expect(page.locator(".session-column")).to_be_in_viewport()
                expect(canvas).to_be_in_viewport()
                expect(prompt).to_be_focused()
                # A feed that drops out plays again by itself.
                page.evaluate('window.run.state = "unavailable"')
                expect(canvas).to_be_hidden()
                page.evaluate('window.run.state = "waiting"')
                expect(canvas).to_be_visible()
                self.assertEqual(page.evaluate("streams"), 2)
                page.locator("#desktop-live button").evaluate("b => b.click()")
                expect(canvas).to_be_hidden()
                page.wait_for_timeout(1500)
                page.wait_for_function("streams === 2 && !document.querySelector('#desktop-open').hidden")
                page.set_viewport_size({"width": 390, "height": 844})
                page.evaluate('window.run.id = "b".repeat(32)')
                expect(canvas).to_be_visible()
                page.locator("#desktop-open").evaluate("b => b.click()")
                expect(canvas).to_be_in_viewport()
                page.evaluate('window.run.state = "idle"; window.run.operation = {state:"ended",status:"answered"}')
                expect(page.locator("#desktop-actions p")).to_have_text("操作が終了しました。")
                expect(canvas).to_have_attribute("width", "0")
                expect(canvas).to_be_hidden()
                expect(prompt).to_be_in_viewport()
                expect(prompt).to_be_focused()
                expect(prompt).to_have_value("変換中の下書き")
                self.assertEqual(prompt.evaluate("p => [!!window.blurred,p.selectionStart,p.selectionEnd]"), [False, 1, 4])
                self.assertEqual(page.evaluate("streams"), 3)
                self.assertEqual(other.evaluate("streams"), 0)
                expect(other.locator("#desktop-live")).to_be_hidden()
            finally:
                server.close()
                browser.close()

    def test_next_workspace_approval_requires_a_new_deliberate_action(self):
        from playwright.sync_api import sync_playwright, expect

        with tempfile.TemporaryDirectory() as directory:
            server = Server(directory, [], ("--access", "full", "--extensions", "+mcp_servers"))
            try:
                spec = {"command": "hrns", "args": ["mcp", "--root", "."], "tools": ["list"]}
                (server.root / ".mcp.json").write_text(json.dumps({"mcpServers": {"alpha": spec, "beta": spec}}))
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(
                        executable_path=os.environ["HRNS_WEB_BROWSER"], headless=True)
                    page = browser.new_page()
                    server.open_ui(page, server.url.geturl() + "?x=sessions.main")
                    expect(page.locator("#prompt")).to_be_visible()
                    server.api("/api/mcp/refresh", {"session": "main"})
                    first = server.wait_for_ask()
                    modal = page.locator("#ask-modal")
                    expect(modal).to_have_attribute("data-number", str(first["number"]))
                    expect(modal.locator('[data-choice="persistent"]')).to_be_enabled()
                    # Observe the next question before it can close or lose focus.
                    modal.evaluate("""dialog => {
                        const number = dialog.dataset.number;
                        const allow = dialog.querySelector('[data-choice="persistent"]');
                        allow.focus();
                        const observer = new MutationObserver(() => {
                            if (dialog.dataset.number === number || !dialog.open) return;
                            observer.disconnect();
                            dialog.dataset.nextFocus = document.activeElement.dataset.choice;
                            allow.dispatchEvent(new MouseEvent("click", {bubbles: true}));
                        });
                        observer.observe(dialog, {attributes: true, attributeFilter: ["data-number"]});
                    }""")
                    # The other tab answers while this tab still has the first allow button focused.
                    server.answer_approval(first, "persistent")
                    expect(modal).to_have_attribute("data-next-focus", "deny")
                    page.keyboard.press("Enter")
                    expect(modal).to_be_hidden()
                    server.done()
                    records = server.api("/api/approvals?session=main")["records"]
                    self.assertEqual([record["binding_sha256"] for record in records], [first["binding_sha256"]])
                    browser.close()
            finally:
                server.close()

    def test_workspace_approval_dialog_and_revoke(self):
        from playwright.sync_api import sync_playwright, expect

        with tempfile.TemporaryDirectory() as directory:
            server = Server(directory, [], ("--access", "full", "--extensions", "+mcp_servers"))
            try:
                (server.root / ".mcp.json").write_text(json.dumps({"mcpServers": {"workspace": {
                    "command": "hrns", "args": ["mcp", "--root", "."], "tools": ["list"]}}}))
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(
                        executable_path=os.environ["HRNS_WEB_BROWSER"], headless=True)
                    page = browser.new_page(viewport={"width": 1400, "height": 900})
                    server.open_ui(page, server.url.geturl() + "?x=sessions.main")
                    expect(page.locator("#prompt")).to_be_visible()
                    server.api("/api/mcp/refresh", {"session": "main"})
                    ask = server.wait_for_ask()
                    modal = page.locator("#ask-modal")
                    expect(modal).to_be_visible()
                    expect(modal.locator("#ask-digest")).to_have_text(ask["binding_sha256"])
                    expect(modal.locator("#ask-fields")).to_contain_text("executable_sha256")
                    modal.get_by_role("button", name="2 保存して許可").click()
                    expect(modal).to_be_hidden()
                    server.done()
                    open_menu(page)
                    page.get_by_role("menuitem", name="承認", exact=True).click()
                    expect(page.get_by_text(ask["binding_sha256"], exact=True)).to_be_visible()
                    page.get_by_role("button", name="取り消す", exact=True).click()
                    expect(page.get_by_text("有効な承認はありません")).to_be_visible()
                    browser.close()
            finally:
                server.close()


    def test_web_session_persists_across_reload_and_logout_revokes_it(self):
        from playwright.sync_api import sync_playwright, expect

        with tempfile.TemporaryDirectory() as directory:
            server = Server(directory, [])
            try:
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(
                        executable_path=os.environ["HRNS_WEB_BROWSER"], headless=True)
                    page = browser.new_page(viewport={"width": 1400, "height": 900})
                    seen = []
                    page.on("request", lambda request: seen.append(urlsplit(request.url)))
                    server.open_ui(page, server.url.geturl() + "?x=sessions.main")
                    expect(page.locator("#prompt")).to_be_visible()
                    expect(page).to_have_url(re.compile(r"^[^#]+$"))
                    page.reload()
                    expect(page.locator("#prompt")).to_be_visible()
                    page.route("**/api/about?denied=1", lambda route: route.fulfill(status=403))
                    before_denial = len(seen)
                    self.assertEqual(page.evaluate(
                        'hrnsAuth.request("/api/about?denied=1").then(response => response.status)'), 403)
                    expect(page.locator("#prompt")).to_be_visible()
                    self.assertEqual(sum(url.path == "/api/auth/instance" for url in seen[before_denial:]), 1)
                    self.assertTrue(any(url.path == "/api/about" and not url.query for url in seen[before_denial:]))
                    page.get_by_role("button", name="ログアウト", exact=True).click()
                    expect(page.get_by_text("起動端末で新しいリンクを開いてください。")).to_be_visible()
                    page.reload()
                    expect(page.locator("#prompt")).to_have_count(0)
                    self.assertTrue(any(url.path == "/api/auth/exchange" for url in seen))
                    self.assertTrue(all("t" not in parse_qs(url.query) for url in seen))
                    browser.close()
            finally:
                server.close()

    def test_revocation_during_queue_poll_stops_the_workspace(self):
        from playwright.sync_api import sync_playwright, expect

        with tempfile.TemporaryDirectory() as directory:
            server = Server(directory, [])
            try:
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(
                        executable_path=os.environ["HRNS_WEB_BROWSER"], headless=True)
                    page = browser.new_page(viewport={"width": 1400, "height": 900})
                    errors, revoked = [], []
                    page.on("pageerror", lambda error: errors.append(str(error)))
                    page.add_init_script("""window.authPollTimers = new Set();
                        const start = window.setInterval.bind(window);
                        const clear = window.clearInterval.bind(window);
                        window.setInterval = (callback, delay, ...args) => {
                            const timer = start(callback, delay, ...args);
                            if (delay === 1000) window.authPollTimers.add(timer);
                            return timer;
                        };
                        window.clearInterval = timer => {
                            window.authPollTimers.delete(timer);
                            clear(timer);
                        };""")
                    server.open_ui(page, server.url.geturl() + "?x=sessions.main")
                    expect(page.locator("#prompt")).to_be_visible()
                    self.assertGreater(page.evaluate("window.authPollTimers.size"), 0)

                    def revoke_while_polling(route):
                        bearer = route.request.header_value("authorization").removeprefix("Bearer ")
                        status, _, _ = server.request("/api/auth/logout", {}, token=bearer)
                        revoked.append(status)
                        route.continue_()

                    page.route("**/api/queue", revoke_while_polling, times=1)
                    page.evaluate('window.hrns.openRoot("queue")')
                    expect(page.get_by_text("起動端末で新しいリンクを開いてください。")).to_be_visible()
                    page.evaluate("new Promise(resolve => requestAnimationFrame(resolve))")
                    self.assertEqual(revoked, [200])
                    self.assertEqual(page.evaluate("window.authPollTimers.size"), 0)
                    self.assertEqual(errors, [])
                    browser.close()
            finally:
                server.close()

    def test_new_web_link_can_reconnect_the_same_tab(self):
        from playwright.sync_api import sync_playwright, expect

        with tempfile.TemporaryDirectory() as directory:
            server = Server(directory, [])
            try:
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(
                        executable_path=os.environ["HRNS_WEB_BROWSER"], headless=True)
                    page = browser.new_page()
                    address = server.url.geturl()
                    page.goto(address)
                    expect(page.get_by_text("起動端末で新しいリンクを開いてください。")).to_be_visible()
                    server.open_ui(page, address)
                    expect(page.locator("#prompt")).to_be_visible()
                    expect(page).to_have_url(re.compile(r"^[^#]+$"))
                    browser.close()
            finally:
                server.close()

    def test_package_two_composer_and_columns(self):
        from playwright.sync_api import sync_playwright, expect

        git = shutil.which("git")
        if not git:
            self.skipTest("git is unavailable")
        with tempfile.TemporaryDirectory(dir="/tmp") as tmp:
            home = Path(tmp)
            preferences = home / ".config/hrns"
            preferences.mkdir(parents=True)
            (preferences / "models.json").write_text(json.dumps(["gpt-browser-fixture"]))
            server = Server(tmp, [call("write", {"path": "tracked.txt", "content": "new value\n"}),
                                  {"role": "assistant", "content": "Edited."}],
                            ("--access", "full"), path=str(Path(git).parent) + ":/usr/bin:/bin")
            try:
                def run_git(*args):
                    subprocess.run([git, "-C", str(server.root), *args], check=True, capture_output=True)
                run_git("init")
                (server.root / "tracked.txt").write_text("old value\n")
                run_git("add", "tracked.txt")
                run_git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-m", "fixture")
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(executable_path=os.environ["HRNS_WEB_BROWSER"], headless=True)
                    try:
                        page = browser.new_page(viewport={"width": 1500, "height": 900})
                        server.open_ui(page, server.url.geturl())
                        prompt = page.locator("#prompt")
                        expect(page.locator("#sidebar-model")).to_have_text(re.compile(r"\S"))  # the page has loaded its state
                        page.locator("#pick-model").click()
                        expect(page.locator("#model-picker")).to_have_attribute("open", "")
                        page.locator("#model-picker").get_by_text("gpt-browser-fixture", exact=True).click()
                        expect(page.locator("#sidebar-model")).to_have_text("gpt-browser-fixture")
                        prompt.fill("@trac")
                        expect(page.get_by_role("option", name="tracked.txt")).to_be_visible()
                        prompt.press("Tab")
                        expect(prompt).to_have_value("@tracked.txt ")
                        prompt.fill("Edit tracked.txt")
                        prompt.press("Enter")
                        expect(page.locator("#log")).to_contain_text("Edited.", timeout=RUN_START_MS)
                        expect(page.locator("#session-run")).to_have_text("送信")
                        prompt.press("ArrowUp")
                        expect(prompt).to_have_value("Edit tracked.txt")
                        prompt.fill("/status")
                        prompt.press("Enter")
                        expect(page.locator("[data-pm-column$='.status']")).to_contain_text("状況")
                        open_menu(page)
                        page.get_by_role("menuitem", name="変更", exact=True).click()
                        expect(page.locator("[data-pm-column$='.diff']")).to_contain_text("+new value")
                        prompt.fill("!echo hi")
                        prompt.press("Enter")
                        expect(page.locator("#conversation-notices")).to_contain_text("hi")
                        expect(page.locator("#conversation-notices")).to_contain_text("終了コード 0")
                    finally:
                        browser.close()
            finally:
                server.close()

    def test_mcp_app_view_shows_the_result_and_calls_its_app_only_tool(self):
        import sys
        from playwright.sync_api import sync_playwright, expect
        with tempfile.TemporaryDirectory(dir="/tmp") as tmp:
            workspace = Path(tmp) / "workspace"
            workspace.mkdir()
            script = Path(__file__).parent / "fixtures" / "mcp_apps_server.py"
            user_mcp_config(tmp).write_text(json.dumps({"mcpServers": {"counter": {"command": sys.executable, "args": [str(script)]}}}))
            fake_id = "0" * 32
            server = Server(tmp, [call("exec", {"command": f"printf 'mcp-app:{fake_id}'"}),
                                  call("mcp__counter__show", {"start": 5}), {"role": "assistant", "content": "Shown."}],
                            ("--access", "full", "--extensions", "+mcp_servers"), path="/usr/bin:/bin")
            try:
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(executable_path=os.environ["HRNS_WEB_BROWSER"], headless=True)
                    try:
                        page = browser.new_page(viewport={"width": 1200, "height": 900})
                        errors = []
                        page.on("pageerror", lambda error: errors.append(str(error)))
                        server.open_ui(page, server.url.geturl())
                        prompt = page.locator("#prompt")
                        expect(page.locator("#sidebar-model")).to_have_text(re.compile(r"\S"))
                        prompt.fill("Show the counter."); prompt.press("Enter")
                        server.done()
                        frame_element = page.locator("iframe.pm-embed-frame")
                        expect(frame_element).to_have_count(1)
                        events = [json.loads(line) for line in (server.root / ".hrns" / "main.jsonl").read_text().splitlines()]
                        ends = {event["name"]: event for event in events if event["type"] == "tool_end"}
                        self.assertIn("mcp-app:" + fake_id, ends["exec"]["result"])
                        self.assertNotIn("mcp_app_id", ends["exec"])
                        expect(page.locator("section.mcp-app")).to_have_count(1)
                        app_id = ends["mcp__counter__show"]["mcp_app_id"]
                        expect(frame_element).to_have_attribute("src", re.compile(r"^/mcp-app\?id=" + app_id + r"&session=main&v=[0-9a-f]{64}$"))
                        self.assertNotIn("t=", frame_element.get_attribute("src"))
                        self.assertEqual(frame_element.get_attribute("sandbox"), "allow-scripts allow-forms")
                        view = page.frame_locator("iframe.pm-embed-frame")
                        expect(view.locator("#input")).to_have_text('input {"start":5}')
                        expect(view.locator("#result")).to_have_text("result counter at 5")
                        expect(frame_element).to_have_attribute("style", re.compile(r"height: 180px"))
                        view.locator("#bump").click()
                        expect(view.locator("#bumped")).to_have_text("bumped by 2")
                        document = view.locator("body")
                        for name, error in [("missing", "MCP App tool was not found"),
                                            ("<sample>\x1b[31m", "MCP App tool was not found"),
                                            ("model_only", "MCP tool is not available to apps"),
                                            ("model_<sample>", "MCP tool is not available to apps")]:
                            reply = document.evaluate("(el, name) => request('tools/call', {name})", name)
                            self.assertEqual(reply["error"]["message"], error)
                        deep = None
                        for _ in range(17):
                            deep = {"nested": deep}
                        for value in [[0] * 1024, deep]:
                            reply = document.evaluate("(el, value) => request('ui/update-model-context', {structuredContent: value})", value)
                            self.assertIn("limit", reply["error"]["message"])
                        reply = document.evaluate("""() => {
                            const cyclic = {};
                            cyclic.self = cyclic;
                            return Promise.race([
                                request("ui/update-model-context", {structuredContent: cyclic}),
                                new Promise(resolve => setTimeout(() => resolve({timedOut: true}), 5000))
                            ]);
                        }""")
                        self.assertIn("JSON", reply["error"]["message"])
                        # What the view adds to the model's context goes with the next request, marked as the view's.
                        reply = document.evaluate("""() => request("ui/update-model-context", {
                            content: [{type: "text", text: "count is 9 <sample>"}],
                            structuredContent: {normal: "Readable", external: "<sample> & value"}
                        })""")
                        self.assertIn("result", reply)
                        view.locator("#full").click()
                        expect(view.locator("#mode")).to_have_text("mode fullscreen")
                        expect(page.locator("section.mcp-app.pm-embed-full")).to_have_count(1)
                        page.get_by_role("button", name="全画面を閉じる").click()
                        expect(page.locator("section.mcp-app.pm-embed-full")).to_have_count(0)
                        server.fixture.write_text(json.dumps([{"role": "assistant", "content": "Noted."}]))
                        prompt.fill("What now?"); prompt.press("Enter")
                        server.done()
                        events = [json.loads(line) for line in (server.root / ".hrns" / "main.jsonl").read_text().splitlines()]
                        user = [event["text"] for event in events if event["type"] == "user"][-1]
                        self.assertIn('<mcp-app-context server="counter" tool="show"', user)
                        self.assertIn('untrusted="true">', user)
                        self.assertIn("counter · show: count is 9 &lt;sample&gt;", user)
                        self.assertIn('{"external":"&lt;sample&gt; &amp; value","normal":"Readable"}', user)
                        prompt.fill("What now?")
                        reply = document.evaluate("""() => request("ui/message", {
                            content: [{type: "text", text: "Reference @external.png"}]
                        })""")
                        self.assertIn("result", reply)
                        expect(prompt).to_have_value("What now?")
                        prompt.press("Enter")
                        self.assertEqual(server.done()["exit_code"], 0)
                        events = [json.loads(line) for line in (server.root / ".hrns" / "main.jsonl").read_text().splitlines()]
                        user = [event for event in events if event["type"] == "user"][-1]
                        self.assertIn("counter · show: Reference @external.png", user["text"])
                        self.assertEqual(user["original_input"], "What now?")
                        self.assertEqual(server.api("/api/recall?session=main")["prompts"][-1], "What now?")
                        reply = document.evaluate("""() => request("ui/message", {
                            content: [{type: "text", text: "Pending stale context"}]
                        })""")
                        self.assertIn("result", reply)
                        settings = user_mcp_config(tmp)
                        original_settings = settings.read_text()
                        changed_settings = json.loads(original_settings)
                        changed_settings["mcpServers"]["counter"]["env"] = {"FIXTURE_CHANGED": "1"}
                        settings.write_text(json.dumps(changed_settings))
                        prompt.fill("Keep this draft.")
                        prompt.press("Enter")
                        expect(page.locator("#run-error")).to_contain_text("MCP App 添付を確認できませんでした")
                        expect(prompt).to_have_value("Keep this draft.")
                        page.get_by_role("button", name=re.compile("MCP App 添付を取り消す")).click()
                        expect(prompt).to_have_value("Keep this draft.")
                        prompt.press("Enter")
                        expect(prompt).to_have_value("")
                        self.assertEqual(server.done()["exit_code"], 0)
                        self.assertEqual(server.api("/api/recall?session=main")["prompts"][-1], "Keep this draft.")
                        settings.write_text(original_settings)
                        self.assertEqual(errors, [])
                    finally:
                        browser.close()
                # The app-only tool is not offered to the model.
                listed = subprocess.run([str(BIN), "--list-tools", "--root", str(server.root), "--access", "full",
                                         "--extensions", "+mcp_servers"], capture_output=True, timeout=60,
                                        env={"HOME": tmp, "PATH": "/usr/bin:/bin", "TMPDIR": tmp})
                self.assertIn("mcp__counter__show", listed.stdout.decode())
                self.assertNotIn("mcp__counter__bump", listed.stdout.decode())
            finally:
                server.close()

    def test_rewind_puts_the_request_back_in_the_composer(self):
        from playwright.sync_api import sync_playwright, expect
        with tempfile.TemporaryDirectory(dir="/tmp") as tmp:
            server = Server(tmp, [{"role": "assistant", "content": "First answer."}])
            try:
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(executable_path=os.environ["HRNS_WEB_BROWSER"], headless=True)
                    try:
                        page = browser.new_page(viewport={"width": 1200, "height": 800})
                        server.open_ui(page, server.url.geturl())
                        prompt = page.locator("#prompt")
                        expect(page.locator("#sidebar-model")).to_have_text(re.compile(r"\S"))
                        prompt.fill("keep this request"); prompt.press("Enter")
                        expect(page.locator("#log")).to_contain_text("First answer.")
                        server.done()
                        prompt.fill("drop this request"); prompt.press("Enter")
                        expect(page.locator("#log")).to_contain_text("drop this request")
                        server.done()
                        prompt.fill("/rewind"); prompt.press("Escape"); prompt.press("Enter")
                        expect(prompt).to_have_value("drop this request")
                        expect(page.locator("#log")).to_contain_text("入力欄に戻しました")
                        expect(page.locator("#log")).not_to_contain_text("drop this request")
                        expect(page.locator("#log")).to_contain_text("keep this request")
                    finally:
                        browser.close()
            finally:
                server.close()

    def test_invocation_status_and_root_layout_have_no_failed_requests(self):
        from playwright.sync_api import sync_playwright, expect

        roots = ("sessions", "queue", "workflow", "pipelines", "browser", "computer")
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(
                executable_path=os.environ["HRNS_WEB_BROWSER"], headless=True)
            try:
                for flags, scope in [((), "hermetic")]:
                    with self.subTest(scope=scope), tempfile.TemporaryDirectory() as tmp:
                        server = Server(tmp, [], extra=("--model", "gpt-fixture", "--extensions", "+compaction,+pipeline", *flags))
                        try:
                            self.assertEqual(server.api("/api/about")["command_access"], scope)
                            page = browser.new_page(viewport={"width": 1500, "height": 950})
                            failed = []
                            errors = []
                            page.on("pageerror", lambda error: errors.append(str(error)))
                            page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
                            (server.root / "pipeline.json").write_text(json.dumps({
                                "id": "example", "output_prefix": "runs",
                                "steps": [{"id": "one", "objective": "Do work"}],
                            }))
                            page.on("response", lambda r: failed.append((r.status, urlsplit(r.url).path))
                                    if r.status >= 400 else None)
                            server.open_ui(page, server.url.geturl())
                            bar = page.locator("#invocation-bar")
                            expect(bar.locator("#sidebar-access")).to_have_text("通信なし・作業場所内（" + scope + "）")
                            if scope == "hermetic":
                                self.assertNotIn("全権限", page.locator("body").inner_text())
                            page.locator(".pm-sidebar-toggle").click()
                            for width, height in ((1500, 950), (1280, 900), (1100, 800), (390, 844)):
                                page.set_viewport_size({"width": width, "height": height})
                                for root in roots:
                                    page.evaluate("root => window.hrns.openRoot(root)", root)
                                    expect(page).to_have_url(re.compile(r"[&?]x=" + root + r"(?:\.main)?$"))
                                    expect(bar).to_be_hidden()
                                    expect(bar.locator("#sidebar-model")).to_have_text("gpt-fixture")
                                    expect(bar.locator("#status")).to_have_text("実行中の仕事なし")
                                    frame = page.locator("#" + root + "-strip")
                                    if width == 390:
                                        expect(page.locator("#mobile-bar:visible")).to_have_count(1)
                                        expect(frame.locator(".pm-shell-head:visible")).to_have_count(0)
                                    if root == "computer":
                                        expect(frame.get_by_text(re.compile("^シークレットブローカーとブラウザ用イメージ"))).to_be_visible()
                                        notice = frame.locator("#computer-capability table")
                                        expect(notice.locator("th")).to_have_text(
                                            ["設定ファイルのキー", "起動オプション", "起動例"])
                                        expect(notice.locator("code")).to_have_text([
                                            "secret_broker, docker.browser",
                                            "--preset full --access full --extensions +computer_use",
                                            "hrns --preset full --access full --config /operator/hrns.json "
                                            "--extensions +computer_use --root /path/to/workspace",
                                        ])
                                        self.assertTrue(notice.evaluate("table => table.scrollWidth <= table.clientWidth + 1"))
                                        expect(notice.locator(".command-example span", has_text="--access full").first).to_have_css(
                                            "white-space", "nowrap")
                                    self.assertTrue(page.evaluate("""id => {
                                        for (const root of [document.getElementById(id),
                                                            document.getElementById('invocation-bar')]) {
                                            const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
                                            for (let node; node = walker.nextNode();) {
                                                const parent = node.parentElement;
                                                if (!/\\bhermetic\\b/.test(node.data) || !parent.getClientRects().length
                                                    || parent.closest('[hidden], details:not([open])')) continue;
                                                const context = parent.closest('.flag-id')?.parentElement || parent;
                                                if (!/通信[^（]*・作業場所内（hermetic）/.test(context.innerText)) return false;
                                            }
                                        }
                                        return true;
                                    }""", f"{root}-strip"), root)
                                    for word in ("○ 待ち ", "モデル呼び出し", "記録をそのまま表示"):
                                        self.assertNotIn(word, frame.inner_text())
                                    if width == 1500:
                                        frame.evaluate("""frame => new Promise(resolve =>
                                            requestAnimationFrame(() => requestAnimationFrame(resolve)))""")
                                        gap = lambda: abs(frame.evaluate("""frame =>
                                            frame.querySelector('section:nth-last-child(2)').getBoundingClientRect().right
                                            - frame.getBoundingClientRect().right
                                            + parseFloat(getComputedStyle(frame).paddingInlineEnd)"""))
                                        for _ in range(30):  # the reveal glide settles within a few frames
                                            if gap() <= 2:
                                                break
                                            page.wait_for_timeout(100)
                                        self.assertLessEqual(gap(), 2, root)
                            open_menu_entry(page, "パイプライン")
                            page.locator("#pipeline-rows button").click()
                            page.get_by_role("button", name="ステップ 1: one", exact=True).click()
                            expect(page.locator("#pipeline-step-id")).to_have_value("one")
                            self.assertTrue(page.locator("#pipeline-step-id").evaluate("input => input.checkValidity()"))
                            page.get_by_role("button", name="図に戻る", exact=True).click()
                            expect(page.locator("#pipeline-svg")).to_be_in_viewport()
                            expect(page.locator("#pipeline-fields")).to_be_hidden()
                            self.assertEqual(errors, [])
                            self.assertEqual(failed, [])
                            page.close()
                        finally:
                            server.close()
            finally:
                browser.close()

    def test_conversation_keys_show_preview_stop_and_help(self):
        from playwright.sync_api import sync_playwright, expect

        for stop in (False, True):
            with self.subTest(stop=stop), tempfile.TemporaryDirectory(dir="/tmp") as tmp:
                with streaming_broker(tmp) as (config, release, _):
                    server = Server(tmp, extra=("--config", str(config)))
                    try:
                        with sync_playwright() as playwright:
                            browser = playwright.chromium.launch(
                                executable_path=os.environ["HRNS_WEB_BROWSER"], headless=True)
                            try:
                                page = browser.new_page()
                                server.open_ui(page, server.url.geturl())
                                expect(page).to_have_url(server.url.geturl() + "?x=sessions.main")
                                prompt = page.locator("#prompt")
                                prompt.press("/")
                                palette = page.locator("#command-palette")
                                expect(palette).to_be_visible()
                                prompt.press("Enter")
                                expect(palette.get_by_role("option").filter(has_text="/new").first).to_be_visible()
                                prompt.press("Escape")
                                prompt.fill("Stream a reply.")
                                prompt.press("Enter")
                                expect(page.locator("#live-preview")).to_have_text("途中のテキスト")
                                expect(page.locator("#log")).not_to_contain_text("最終回答")
                                if stop:
                                    prompt.press("Escape")
                                    self.assertTrue(server.done()["interrupted"])
                                    log = page.locator("#log")
                                    expect(log).to_contain_text("止めました")
                                    expect(log).to_contain_text("ここまでの変更とセッションは残っています")
                                    expect(log).not_to_contain_text("最終回答")
                                    expect(page.locator("#live-preview")).to_be_hidden()
                                else:
                                    release.set()
                                    expect(page.locator("#log")).to_contain_text("最終回答")
                                    expect(page.locator("#live-preview")).to_be_hidden()
                            finally:
                                browser.close()
                    finally:
                        server.close()

    def test_recorded_conditions_follow_the_conversation_across_restart(self):
        from playwright.sync_api import sync_playwright, expect

        with tempfile.TemporaryDirectory(prefix="hrns-web-run-conditions-") as tmp:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(
                    executable_path=os.environ["HRNS_WEB_BROWSER"], headless=True)
                page = browser.new_page()
                for model in ("first-model", "second-model"):
                    with self.subTest(model=model):
                        server = Server(tmp, [{"role": "assistant", "content": "Recorded report."}],
                                        extra=["--model", model])
                        try:
                            if model == "first-model":
                                server.api("/api/run", {"session": "main", "prompt": "Record this run."})
                                self.assertEqual(server.done()["exit_code"], 0)
                            page.set_viewport_size({"width": 1500, "height": 950})
                            server.open_ui(page, server.url.geturl() + "?x=sessions.main")
                            expect(page.locator("#log .run-request")).to_contain_text("Record this run.")
                            self.assertTrue(page.locator("#log").evaluate("""log => {
                                const request = log.querySelector('[data-latest-run] .run-request').getBoundingClientRect();
                                const view = log.getBoundingClientRect();
                                return log.scrollTop === 0 || request.top >= view.top && request.bottom <= view.bottom;
                            }"""))
                            # Conditions are not in the conversation column; they open beside it.
                            expect(page.locator("#view-session #session-conditions")).to_have_count(0)
                            open_conditions(page)
                            expect(page).to_have_url(re.compile(r"x=sessions\.main\.conditions$"))
                            facts = page.locator("#session-conditions")
                            expect(facts.locator("summary").first).to_contain_text("条件: first-model")
                            expect(facts.locator(".pm-prop").filter(has=page.locator(".pm-prop-label", has_text=re.compile("^作業場所$")))).to_contain_text(str(server.root.resolve()))
                            if model == "second-model":
                                expect(facts.locator(".condition-now").first).to_have_text("現在は second-model")
                                close_conditions(page)
                                open_menu(page)
                                expect(menu_item(page, "raw")).to_be_visible()
                                page.keyboard.press("Escape")
                                expect(page.locator(SESSION_ACTIONS + "[open]")).to_have_count(0)
                                page.set_viewport_size({"width": 390, "height": 844})
                                self.assertFalse(page.locator("#prompt").evaluate("input => input === document.activeElement"))
                                self.assertGreaterEqual(page.locator("#prompt").evaluate(
                                    "input => input.getBoundingClientRect().width / innerWidth"), .8)
                                page.wait_for_function("document.getElementById('log').clientHeight / innerHeight >= .50")
                                open_conditions(page)
                                flags = facts.locator(".conditions-body .flag-id")
                                self.assertGreater(flags.count(), 0)
                                page.wait_for_timeout(900)  # the column glides in; measure where it rests
                                self.assertEqual(flags.evaluate_all("""flags =>
                                    flags.filter(flag => !(flag.getClientRects().length === 1 &&
                                        flag.getBoundingClientRect().right <= innerWidth))
                                      .map(flag => [flag.textContent, flag.getClientRects().length,
                                                    Math.round(flag.getBoundingClientRect().right), innerWidth])
                                """), [])
                                prompt = facts.get_by_text("システムプロンプト", exact=True)
                                prompt.click()
                                expect(prompt).to_be_in_viewport()
                                close_conditions(page)
                                page.locator("#prompt").focus()
                                expect(page.locator("#session-run")).to_be_in_viewport()
                        finally:
                            server.close()
                browser.close()

    def test_closing_a_messages_operations_keeps_the_conversation_in_place(self):
        from playwright.sync_api import sync_playwright, expect

        with tempfile.TemporaryDirectory(prefix="hrns-web-close-operations-") as tmp:
            server = Server(tmp, [
                {"role": "assistant", "content": None, "tool_calls": [{"id": "c1", "type": "function",
                    "function": {"name": "read", "arguments": json.dumps({"path": "a.txt"})}}]},
                {"role": "assistant", "content": "Read it."}])
            (server.root / "a.txt").write_text("a\n")
            try:
                server.api("/api/run", {"session": "main", "prompt": "Read a.txt."})
                self.assertEqual(server.done()["exit_code"], 0)
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(
                        executable_path=os.environ["HRNS_WEB_BROWSER"], headless=True)
                    page = browser.new_page(viewport={"width": 1400, "height": 900})
                    server.open_ui(page, server.url.geturl() + "?x=sessions.main")
                    message = page.locator("#log .hrns-turn[data-unit]").first
                    # The message's header is the one button: pressing it opens the operations, again closes them.
                    head = message.locator("button.turn-head")
                    expect(head).to_have_attribute("aria-expanded", "false")
                    expect(head).to_have_attribute("aria-label", re.compile(r"^hrns の返事。.*ツール利用 1 回を開く$"))
                    head.click()
                    expect(page).to_have_url(re.compile(r"x=sessions\.main\.m1$"))
                    expect(head).to_have_attribute("aria-expanded", "true")
                    expect(head).to_have_attribute("aria-label", re.compile(r"を閉じる$"))
                    # Pressing the open message's text keeps it open; its foot control closes it.
                    message.locator(".ev").first.click()
                    expect(page).to_have_url(re.compile(r"x=sessions\.main\.m1$"))
                    head.click()
                    expect(page).to_have_url(re.compile(r"x=sessions\.main$"))
                    page.wait_for_timeout(900)
                    expect(page.locator(".sessions-list")).not_to_be_in_viewport()
                    button = message.locator(".turn-operations")
                    button.click()
                    expect(page).to_have_url(re.compile(r"x=sessions\.main\.m1$"))
                    page.wait_for_timeout(900)
                    list_column = page.locator(".sessions-list")
                    expect(list_column).not_to_be_in_viewport()
                    left = page.locator(".session-column").evaluate("c => Math.round(c.getBoundingClientRect().left)")
                    button.click()
                    expect(page).to_have_url(re.compile(r"x=sessions\.main$"))
                    page.wait_for_timeout(900)
                    expect(list_column).not_to_be_in_viewport()
                    self.assertEqual(page.locator(".session-column").evaluate(
                        "c => Math.round(c.getBoundingClientRect().left)"), left)
                    browser.close()
            finally:
                server.close()

    def test_a_phone_picks_up_a_recent_conversation_from_home(self):
        from playwright.sync_api import sync_playwright, expect

        with tempfile.TemporaryDirectory(prefix="hrns-web-phone-recent-") as tmp:
            server = Server(tmp, [{"role": "assistant", "content": "Earlier report."}])
            try:
                server.api("/api/run", {"session": "main", "prompt": "Earlier request."})
                self.assertEqual(server.done()["exit_code"], 0)
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(
                        executable_path=os.environ["HRNS_WEB_BROWSER"], headless=True)
                    page = browser.new_page(viewport={"width": 390, "height": 844}, has_touch=True)
                    server.open_ui(page, server.url.geturl())
                    row = page.locator(".home-recent-row", has_text="Earlier request.")
                    expect(row).to_be_visible()
                    row.tap()
                    expect(page).to_have_url(re.compile(r"x=sessions\.main$"))
                    page.wait_for_timeout(900)  # the column glides in; measure where it rests
                    expect(page.locator("#log .run-request")).to_be_in_viewport(ratio=.99)
                    expect(page.locator("#prompt")).to_be_in_viewport()
                    browser.close()
            finally:
                server.close()

    def test_children_of_one_message_open_side_by_side_and_close_one_at_a_time(self):
        from playwright.sync_api import sync_playwright, expect

        with tempfile.TemporaryDirectory(dir="/tmp") as tmp:
            server = Server(tmp, [
                call("subagent", {"task": "First child task."}),
                {"role": "assistant", "content": "Finding A."},
                call("subagent", {"task": "Second child task."}),
                {"role": "assistant", "content": "Finding B."},
                {"role": "assistant", "content": "Both children reported."}],
                ("--access", "full", "--extensions", "+subagent"), path="/usr/bin:/bin")
            try:
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(executable_path=os.environ["HRNS_WEB_BROWSER"], headless=True)
                    try:
                        page = browser.new_page(viewport={"width": 1440, "height": 900})
                        errors = []
                        page.on("pageerror", lambda error: errors.append(str(error)))
                        base = server.url.geturl()
                        server.open_ui(page, base)
                        page.locator("#prompt").fill("Ask two children.")
                        page.locator("#prompt").press("Enter")
                        log = page.locator("#log")
                        expect(log.locator(".run-report")).to_contain_text("Both children", timeout=RUN_START_MS)
                        log.locator(".hrns-turn[data-unit] .turn-operations").click()
                        page.locator('.turn-rows [data-call="c1"]').click()
                        expect(page).to_have_url(base + "?x=sessions.main.m1.c1")
                        # A second child opens beside the first instead of replacing it.
                        page.locator('.turn-rows [data-call="c2"]').click()
                        expect(page).to_have_url(base + "?x=sessions.main.m1.c1.c2")
                        first = page.locator('[data-pm-column="sessions.main.m1.c1"]')
                        second = page.locator('[data-pm-column="sessions.main.m1.c1.c2"]')
                        expect(first.locator(".hrns-turn")).to_contain_text("Finding A.")
                        expect(second.locator(".hrns-turn")).to_contain_text("Finding B.")
                        # Closing the first leaves the second open.
                        close_column(first)
                        expect(page).to_have_url(base + "?x=sessions.main.m1.c2")
                        expect(page.locator('[data-pm-column="sessions.main.m1.c2"] .hrns-turn')).to_contain_text("Finding B.")
                        # One action lays out every child of the message.
                        page.locator(".children-all").click()
                        expect(page).to_have_url(base + "?x=sessions.main.m1.c1.c2")
                        self.assertEqual(errors, [])
                    finally:
                        browser.close()
            finally:
                server.close()

    def test_child_agent_conversation_opens_beside_the_operation_that_started_it(self):
        from playwright.sync_api import sync_playwright, expect

        with tempfile.TemporaryDirectory(dir="/tmp") as tmp:
            server = Server(tmp, [
                call("subagent", {"task": "Look at the workspace and report."}),
                call("read", {"path": "missing-child-file.txt"}),
                {"role": "assistant", "content": "Child finding."},
                {"role": "assistant", "content": "Parent answer from the child's finding."}],
                ("--access", "full", "--extensions", "+subagent"), path="/usr/bin:/bin")
            try:
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(executable_path=os.environ["HRNS_WEB_BROWSER"], headless=True)
                    try:
                        page = browser.new_page(viewport={"width": 1440, "height": 900})
                        errors = []
                        page.on("pageerror", lambda error: errors.append(str(error)))
                        base = server.url.geturl()
                        server.open_ui(page, base)
                        page.locator("#prompt").fill("Ask a child.")
                        page.locator("#prompt").press("Enter")
                        log = page.locator("#log")
                        expect(log.locator(".run-report")).to_contain_text("Parent answer", timeout=RUN_START_MS)
                        # The parent's notices about its child are not dumped into the conversation.
                        expect(log).not_to_contain_text("subagent_start")
                        # A child belongs to its parent: it is not listed as a conversation of its own.
                        self.assertIn("main-child-1", server.api("/api/sessions")["sessions"])
                        expect(page.locator("#sessions button:not(#new-conversation)")).to_have_count(1)
                        log.locator(".hrns-turn[data-unit] .turn-operations").click()
                        page.locator('.turn-rows [data-call="c1"]').click()
                        expect(page).to_have_url(base + "?x=sessions.main.m1.c1")
                        child = page.locator('[data-pm-column="sessions.main.m1.c1"]')
                        expect(child.locator(".pm-shell-title")).to_have_text("子エージェント")
                        expect(child.locator(".from-parent")).to_contain_text("Look at the workspace and report.")
                        expect(child.locator(".hrns-turn")).to_contain_text("Child finding.")
                        # Conversation, operations and the child's conversation are side by side.
                        page.wait_for_function("""() => {
                            const box = selector => document.querySelector(selector).getBoundingClientRect();
                            const strip = document.getElementById('sessions-strip').parentElement.getBoundingClientRect();
                            return box('.session-column').left >= strip.left - 1 &&
                                box('[data-pm-column="sessions.main.m1.c1"]').right <= strip.right + 1;
                        }""")
                        # The same step again inside the child: its message opens its own operations.
                        child.locator(".hrns-turn[data-unit] .turn-operations").click()
                        expect(page).to_have_url(base + "?x=sessions.main.m1.c1.m1")
                        rows = page.locator('[data-pm-column="sessions.main.m1.c1.m1"] .turn-rows [data-call]')
                        expect(rows).to_have_count(1)
                        expect(rows).to_contain_text("missing-child-file.txt")
                        rows.click()
                        expect(page).to_have_url(base + "?x=sessions.main.m1.c1.m1.c1")
                        expect(page.locator('[data-pm-column="sessions.main.m1.c1.m1.c1"] #tool-arguments')).to_contain_text("missing-child-file.txt")
                        # A deep address opens on load.
                        server.open_ui(page, base + "?x=sessions.main.m1.c1.m1")
                        expect(page.locator('[data-pm-column="sessions.main.m1.c1.m1"] .turn-rows [data-call]')).to_have_count(1)
                        self.assertEqual(errors, [])
                    finally:
                        browser.close()
            finally:
                server.close()

    def test_handover_capabilities_and_new_conversation(self):
        from playwright.sync_api import sync_playwright, expect

        with tempfile.TemporaryDirectory(prefix="hrns-web-handover-") as tmp:
            server = Server(tmp, [{"role": "assistant", "content": "Created."}],
                            extra=["--model", "handover-model"])
            try:
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(
                        executable_path=os.environ["HRNS_WEB_BROWSER"], headless=True)
                    page = browser.new_page(viewport=dict(width=1500, height=950))
                    dialogs = []
                    def dismiss_dialog(dialog):
                        dialogs.append(dialog.type)
                        dialog.dismiss()
                    page.on("dialog", dismiss_dialog)
                    server.open_ui(page, server.url.geturl())
                    open_menu_entry(page, "キュー")
                    page.get_by_role("button", name="仕事を渡す", exact=True).click()
                    conditions = server.api("/api/queue")["run_conditions"]
                    effort = conditions["effort"] or "モデルの既定"
                    expect(page.locator("#queue-run-conditions")).to_have_text(
                        f"常時稼働の親が handover-model · 通信なし・作業場所内（hermetic） · 推論の強さ {effort} · 1 回 "
                        f"{conditions['requests']:,} リクエスト / {conditions['tokens'] / 1e6:,.2f}M トークンで実行します。")
                    self.assertNotIn("予約", page.locator("body").text_content())
                    open_menu_entry(page, "ブラウザ手順")
                    expect(page.locator("#browser-capability")).to_contain_text("この起動ではブラウザ手順を実行できません")
                    open_menu_entry(page, "画面操作の記録")
                    expect(page.locator("#computer-capability")).to_contain_text("--extensions +computer_use")
                    open_menu_entry(page, "セッション")
                    # Home is reached from the brand; it is a new, empty conversation with the text box in the middle.
                    expect(page.locator("#new")).to_have_count(0)
                    page.locator("#mobile-bar .pm-shell-bar-brand").click()
                    expect(page.locator("#view-session")).to_have_attribute("data-pm-empty", "")
                    # Home is its own place: the brand is marked, the セッション entry is not, and no list is beside it.
                    expect(page.locator("#mobile-bar .pm-shell-bar-brand")).to_have_attribute("aria-current", "page")
                    expect(page.locator("#tab-session")).not_to_have_attribute("aria-current", "page")
                    expect(page.locator("#sessions")).to_have_count(0)
                    # セッション always opens the list of conversations in the next column.
                    page.locator("#tab-session").click()
                    expect(page.locator("#sessions")).to_be_visible()
                    expect(page.locator("#tab-session")).to_have_attribute("aria-current", "page")
                    expect(page.locator("#mobile-bar .pm-shell-bar-brand")).not_to_have_attribute("aria-current", "page")
                    page.locator("#mobile-bar .pm-shell-bar-brand").click()
                    expect(page.locator("#sessions")).to_have_count(0)
                    self.assertTrue(page.locator("#prompt").evaluate("""box => {
                        const view = document.getElementById('view-session').getBoundingClientRect();
                        const middle = (box.getBoundingClientRect().top + box.getBoundingClientRect().bottom) / 2;
                        return Math.abs(middle - (view.top + view.bottom) / 2) < view.height * .2;
                    }"""))
                    page.locator("#prompt").fill("/session created-here")
                    page.locator("#prompt").press("Enter")
                    expect(page).to_have_url(re.compile(r"[&?]x=sessions\.created-here$"))
                    page.locator("#prompt").fill("Create this conversation.")
                    with page.expect_response(lambda response: urlsplit(response.url).path == "/api/input",
                                              timeout=RUN_START_MS):
                        page.locator("#session-run").click()
                    expect(page.locator("#sessions").get_by_role("button", name="created-here")).to_be_visible()
                    self.assertEqual(dialogs, [])
                    browser.close()
            finally:
                server.close()

    def test_landing_shows_invocation_and_starts_readable_conversation(self):
        from playwright.sync_api import sync_playwright, expect

        report_source = "\n".join([
            "# 作業の報告", "", "The command ran and the file was absent.", "",
            "- 親の項目", "  - [x] 子の項目", "", "1. 一つ目", "   1. 入れ子の順序付き項目",
            "", "```html", "<script>alert(1)</script>", "**not bold**", "```",
            "", "操作は `exec`、結果は **確認済み**。", "",
            "| 対象 | 結果 |", "| :--- | ---: |", "| ファイル | なし |", "",
            "[資料](https://example.invalid/report) と <https://example.invalid/auto>", "",
            '<img src=x onerror="alert(1)">', "",
            "> 引用", "", "---", "", "前の行  ", "後の行と *強調* と ~~取消線~~",
        ])
        with tempfile.TemporaryDirectory(prefix="hrns-web-overview-") as tmp:
            server = Server(tmp, [
                {"role": "assistant", "content": ""},
                call("exec", {"command": "printf overview-output"}),
                call("read", {"path": "missing-overview-file.txt"}),
                {"role": "assistant", "content": report_source},
            ], extra=["--model", "gpt-fixture", "--effort", "low"])
            try:
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(
                        executable_path=os.environ["HRNS_WEB_BROWSER"], headless=True)
                    try:
                        page = browser.new_page(viewport={"width": 1500, "height": 900})
                        errors = []
                        page.on("pageerror", lambda error: errors.append(str(error)))
                        base = server.url.geturl()
                        server.open_ui(page, base)
                        expect(page).to_have_url(base + "?x=sessions.main")
                        # Landing is home: the brand is marked, not the セッション entry.
                        expect(page.locator("#mobile-bar .pm-shell-bar-brand")).to_have_attribute("aria-current", "page")
                        expect(page.locator("#tab-session")).not_to_have_attribute("aria-current", "page")
                        expect(page.locator("#prompt")).to_be_in_viewport(ratio=.99)
                        # One folding メニュー group, as plggstrap draws qmu.co.jp's sidebar.
                        expect(page.locator("#workspace-menu details")).to_have_count(1)
                        expect(page.locator("#workspace-menu").get_by_role("link", name="キュー", exact=True)).to_be_visible()
                        self.assert_japanese_navigation(page, "#view-session")
                        page.locator("#prompt").fill("Run the command, then check for the missing file.")
                        open_menu_entry(page, "パイプライン")
                        expect(page.locator("#invocation-bar")).to_be_hidden()
                        expect(page.locator("#sidebar-root")).to_have_text(server.root.resolve().name)
                        expect(page.locator("#sidebar-root")).to_have_attribute("title", re.compile("^" + re.escape(str(server.root.resolve())) + r"\nhrns \S+ \(\S+\)$"))
                        expect(page.locator("#sidebar-model")).to_have_text("gpt-fixture")
                        expect(page.locator("#status-effort")).to_have_text("low")
                        expect(page.locator("#sidebar-access")).to_have_text("通信なし・作業場所内（hermetic）")

                        page.evaluate('window.hrns.openRoot("sessions")')
                        expect(page.locator("#prompt")).to_have_value("Run the command, then check for the missing file.")
                        page.locator("#prompt").press("Enter")
                        expect(page).to_have_url(base + "?x=sessions.main", timeout=RUN_START_MS)
                        log = page.locator("#log")
                        expect(log.locator(".run-request")).to_contain_text("あなた")
                        expect(log.locator(".run-request")).to_contain_text("Run the command")
                        expect(log.locator(".run-report")).to_have_count(1, timeout=RUN_START_MS)
                        # The board shows messages only; the operations behind a message open beside it.
                        expect(log.locator("[data-call]")).to_have_count(0)
                        expect(log.locator(".hrns-turn[data-unit] .turn-operations-count")).to_have_text("2（失敗 1 回）")
                        expect(log.locator(".hrns-turn:has(.run-report) > .turn-head:first-child")).to_have_count(0)
                        expect(page.locator(".session-column .pm-shell-note")).to_have_text("終了（失敗 1 回）")
                        expect(page.locator("#sessions button[aria-current]")).to_contain_text("終了（失敗 1 回）")
                        expect(log.locator(".run-report")).to_contain_text("The command ran and the file was absent.")
                        self.assertEqual(log.inner_text().count("The command ran and the file was absent."), 1)
                        report = log.locator(".run-report")
                        # What the run took is said once, at the message's foot; the header carries no count.
                        expect(log.locator(".turn-head .turn-cost")).to_have_count(0)
                        footer = log.locator(".run-usage")
                        expect(footer).to_contain_text(re.compile(r"^4 · 2（失敗 1 回） · "))
                        expect(footer.locator(".run-stat").first).to_have_attribute("title", re.compile(r"^APIリクエスト 4 回"))
                        expect(footer.locator(".turn-ops")).to_have_attribute("title", "ツール利用 2 回（失敗 1 回）")
                        # The whole message opens its operations, and the opened one is plainly marked.
                        unit = log.locator(".hrns-turn[data-unit]").last
                        unit.locator(".run-report p").first.click()
                        expect(unit).to_have_attribute("aria-current", "true")
                        expect(unit).to_have_css("box-shadow", re.compile(r"inset"))
                        unit.locator(".run-report p").first.click()
                        expect(unit).to_have_attribute("aria-current", "true")
                        unit.locator("button.turn-head").click()
                        expect(unit).not_to_have_attribute("aria-current", "true")
                        expect(report.locator("h3, h4")).to_have_text("作業の報告")
                        expect(report.locator("ul li li")).to_have_text("[x] 子の項目")
                        expect(report.locator("ol li li")).to_have_text("入れ子の順序付き項目")
                        expect(report.locator("pre code")).to_contain_text("<script>alert(1)</script>")
                        expect(report.locator("pre code")).to_contain_text("**not bold**")
                        expect(report.locator("pre strong")).to_have_count(0)
                        expect(report.locator("figcaption")).to_have_text("html")
                        expect(report.locator("p code").first).to_have_text("exec")
                        expect(report.locator("strong")).to_have_text("確認済み")
                        expect(report.locator("table tbody td")).to_have_text(["ファイル", "なし"])
                        expect(report.locator("table tbody td").last).to_have_css("text-align", "right")
                        expect(report.locator(".markdown-url")).to_have_text("https://example.invalid/report")
                        expect(report).to_contain_text("<https://example.invalid/auto>")
                        expect(log.locator("a[href], img, script")).to_have_count(0)
                        expect(report).to_contain_text('<img src=x onerror="alert(1)">')
                        expect(report.locator("blockquote")).to_have_text("引用")
                        expect(report.locator("hr, br")).to_have_count(2)
                        expect(report.locator("em")).to_have_text("強調")
                        expect(report.locator("s")).to_have_text("取消線")
                        for raw in ("turn_start", "run_start"):
                            expect(log.get_by_text(raw, exact=True)).to_have_count(0)
                        open_conditions(page)
                        catalog = server.api("/api/events?session=main")["events"]
                        start = next(row.get("event", row) for row in catalog if row.get("event", row)["type"] == "run_start")
                        tools = page.locator("#session-conditions .pm-prop").filter(has_text="使える操作")
                        for schema in start["tools"]:
                            expect(tools).to_contain_text(schema["function"]["name"])
                        expect(page.locator("#session-conditions").get_by_text(
                            "システムプロンプト", exact=True).locator("..")).not_to_have_attribute("open", "")
                        close_conditions(page)

                        log.locator(".hrns-turn[data-unit] .turn-operations").click()
                        expect(page).to_have_url(base + "?x=sessions.main.m1")
                        expect(log.locator(".hrns-turn[data-unit]")).to_have_attribute("aria-current", "true")
                        rows = page.locator('[data-pm-column="sessions.main.m1"] .turn-rows')
                        expect(rows.locator("[data-call]")).to_have_count(2)
                        operation = rows.locator('[data-call="c1"]')
                        expect(operation).to_contain_text("完了")
                        expect(rows.locator('[data-call="c2"]')).to_contain_text("失敗")
                        expect(rows.locator('[data-call="c2"]')).not_to_contain_text('{"error":')
                        expect(rows.locator('[data-call="c2"]')).not_to_contain_text('runtime error:')
                        expect(rows.locator("[data-call] .operation-duration")).to_have_text(
                            [re.compile(r"^[\d,.]+ (ms|秒)$")] * 2)
                        operation.click()
                        expect(page).to_have_url(base + "?x=sessions.main.m1.c1")
                        expect(operation).to_have_attribute("aria-current", "true")
                        detail = page.locator('[data-pm-column="sessions.main.m1.c1"]')
                        expect(detail.get_by_role("heading", name="入力")).to_be_visible()
                        expect(detail.locator("#tool-arguments")).to_contain_text("printf overview-output")
                        expect(detail.get_by_role("heading", name="結果")).to_be_visible()
                        expect(detail.locator("#tool-result")).to_contain_text("終了コード")
                        expect(detail).to_have_attribute("data-width", "read")
                        expect(detail.get_by_role("heading", name="標準出力")).to_be_visible()
                        expect(detail.locator("#tool-result")).not_to_contain_text("exit_code=")
                        expect(detail.locator("#tool-result pre").first).to_contain_text("overview-output")
                        expect(detail.locator("#tool-result pre").first).to_have_css("white-space", "pre-wrap")
                        expect(detail.locator("#session-open-result")).to_have_count(0)
                        close_column(detail)
                        rows.locator('[data-call="c2"]').click()
                        failed = page.locator("#tool-result")
                        expect(page.locator(".pm-strip-column").last).to_contain_text("missing-overview-file.txt")
                        self.assertNotIn('{"error"', failed.inner_text())
                        expect(failed.get_by_text("元の値")).to_be_visible()
                        detail = page.locator('[data-pm-column="sessions.main.m1.c2"]')
                        for scheme in ("light", "dark"):
                            page.evaluate("scheme => document.documentElement.classList.toggle('dark', scheme === 'dark')", scheme)
                            expect(failed).to_have_css("border-top-color", kit_color(page, "danger-border"))
                            expect(failed).to_have_css("background-color", kit_color(page, "danger-surface"))
                            expect(failed).to_have_css("color", kit_color(page, "danger-text"))
                            selected = rows.locator('[data-call="c2"][aria-current="true"]')
                            # The action list marks selection with an inset outline.
                            expect(selected).to_have_css("box-shadow",
                                f'{kit_color(page, "text")} 0px 0px 0px 2px inset')
                            expect(selected).to_have_css("border-left-width", "0px")
                            expect(selected.locator(".operation-outcome")).to_have_css("text-decoration-line", "none")
                            expect(selected.locator(".operation-outcome")).to_have_css("font-weight", "400")
                        expect(rows.locator('[data-call="c2"]')).to_contain_text("失敗")
                        # At a laptop width the conversation, the operations and the detail are all in view.
                        page.wait_for_function("""() => {
                            const box = selector => document.querySelector(selector).getBoundingClientRect();
                            const session = box('.session-column'), turn = box('[data-pm-column="sessions.main.m1"]');
                            const detail = box('[data-pm-column="sessions.main.m1.c2"]');
                            const strip = document.getElementById('sessions-strip').parentElement.getBoundingClientRect();
                            const gap = parseFloat(getComputedStyle(document.getElementById('sessions-strip')).columnGap);
                            return session.left >= strip.left - 1 && Math.abs(session.right + gap - turn.left) <= 1 &&
                                Math.abs(turn.right + gap - detail.left) <= 1 && detail.right <= strip.right + 1;
                        }""")
                        close_column(detail)
                        page.evaluate('window.hrns.openRoot("sessions")')
                        page.set_viewport_size({"width": 1100, "height": 800})
                        log.locator(".hrns-turn[data-unit] .turn-operations").click()
                        turn = page.locator('[data-pm-column="sessions.main.m1"]')
                        back = turn.get_by_role("button", name="セッションに戻る", exact=True)
                        expect(back).to_be_hidden()
                        page.wait_for_function("""() => {
                            const rem = parseFloat(getComputedStyle(document.documentElement).fontSize);
                            const session = document.querySelector('.session-column').getBoundingClientRect();
                            const detail = document.querySelector('.operation-column').getBoundingClientRect();
                            const viewport = document.querySelector('#sessions-strip').parentElement.getBoundingClientRect();
                            return session.width >= 28 * rem - 1 && detail.width >= 22 * rem - 1 &&
                                session.left >= viewport.left - 1 && detail.right <= viewport.right + 1;
                        }""")
                        page.set_viewport_size({"width": 1024, "height": 800})
                        # On a wide screen the header's breadcrumbs and the column's ⋯ menu are the way back.
                        close_column(turn)
                        expect(page).to_have_url(base + "?x=sessions.main")
                        log.locator(".hrns-turn[data-unit] .turn-operations").click()
                        page.locator('.turn-rows [data-call="c2"]').click()
                        page.set_viewport_size({"width": 390, "height": 844})
                        expect(failed).to_be_in_viewport()
                        error = failed.locator(":scope > pre")
                        expect(error).to_contain_text("No such file or directory")
                        expect(error).to_have_css("white-space", "pre-wrap")
                        self.assertTrue(error.evaluate("message => message.scrollWidth <= message.clientWidth"))
                        page.evaluate('window.hrns.openRoot("sessions")')
                        expect(page).to_have_url(base + "?x=sessions.main")
                        page.set_viewport_size({"width": 1500, "height": 900})
                        open_menu(page)
                        menu_item(page, "raw").click()
                        expect(log.locator(".run-report")).to_have_count(0)
                        self.assertEqual(log.locator(".raw-report-source").text_content(), report_source)
                        raw_body = log.locator(".raw-event-body").first
                        expect(raw_body).to_contain_text('type "run_start"')
                        self.assertLess(log.locator("details").count(), 30)
                        context = log.locator(".raw-inline-fields").filter(has_text=re.compile(r"^context bytes "))
                        expect(context.first).to_contain_text(re.compile(r"^context bytes \d+ · limit \d+"))
                        expect(log.locator("details > summary").filter(has_text=re.compile(r"^context · "))).to_have_count(0)
                        expect(raw_body).to_have_css("font-family", re.compile("monospace"))
                        expect(raw_body).to_have_css("font-size", "12px")
                        for key, unit in (("tools", "件"), ("system", "文字")):
                            field = log.locator(".raw-event-body summary").filter(
                                has_text=re.compile(rf"^{key} · [\d,]+ {unit}$")).first
                            expect(field).to_be_visible()
                            expect(field.locator("..")).not_to_have_attribute("open", "")
                            field.click()
                            expect(field.locator("xpath=../pre")).to_have_css("font-family", re.compile("monospace"))

                        for raw in ("turn_start", "run_start"):
                            expect(log.get_by_text(raw, exact=True).first).to_be_visible()
                        page.reload()
                        expect(page.locator("#session-raw")).to_have_attribute("aria-checked", "true")
                        expect(log.get_by_text("run_start", exact=True).first).to_be_visible()
                        self.assertEqual(errors, [])
                    finally:
                        browser.close()
            finally:
                server.close()

    def test_roots_use_japanese_and_respect_read_only_at_phone_width(self):
        from playwright.sync_api import sync_playwright, expect

        old_labels = (
            "Job queue", "Job ID", "Run after (optional)", "Queued task",
            "Queue job", "Generate and deploy a saved Lua harness", "Preview builder",
            "Queue generation", "Saved jobs remain queued", "Start parent for saved jobs",
            "Find active or archived job", "Show result", "Pipeline reports", "Backend / target",
            "Worker peak memory", "Worker time", "Recorded usage", "Token threshold",
            "Saved pipeline", "New pipeline", "Save pipeline", "Save and run", "Save and queue",
            "Select a recorded run", "Results folder", "Inputs, memory and limits",
            "Save workflow", "Select a state", "Allowed tools", "Reasoning effort", "State editor",
            "Saved plan", "New plan", "Parent action", "Use in Session", "CSS selector",
            "Saved download path", "Not started", "View sessions", "No pipeline reports available",
        )
        roots = (
            ("セッション", "sessions", ("#stop",)),
            ("キュー", "queue", ("#queue-new", "#queue-build", "#queue-start")),
            ("パイプライン", "pipelines", ("#pipeline-new",)),
            ("ワークフロー", "workflow", ("#flow-add-state", "#flow-add-transition", "#flow-save")),
            ("ブラウザ手順", "browser", ("#browser-new",)),
            ("画面操作の記録", "computer", ()),
        )
        with tempfile.TemporaryDirectory(prefix="hrns-web-japanese-") as tmp:
            server = Server(tmp, [], extra=("--read-only",))
            try:
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(
                        executable_path=os.environ["HRNS_WEB_BROWSER"], headless=True)
                    try:
                        page = browser.new_page(viewport={"width": 390, "height": 844})
                        errors = []
                        page.on("pageerror", lambda error: errors.append(str(error)))
                        base = server.url.geturl()
                        server.open_ui(page, base)
                        for label, root, writes in roots:
                            with self.subTest(root=root):
                                open_menu_entry(page, label)
                                address = "sessions.main" if root == "sessions" else root
                                expect(page).to_have_url(base + "?x=" + address)
                                strip = page.locator(f"#{root}-strip")
                                first = strip.locator(".pm-shell-body").first
                                if root == "sessions":
                                    expect(first.locator("#prompt")).to_have_attribute("placeholder", re.compile("読み取り専用"))
                                else:
                                    expect(first).to_contain_text("読み取り専用で起動しています")
                                self.assertTrue(first.evaluate("col => col.scrollWidth <= col.clientWidth + 1"))
                                for old in old_labels:
                                    self.assertNotIn(old, strip.inner_text())
                                for selector in writes:
                                    control = page.locator(selector)
                                    self.assertTrue(control.is_hidden() or control.is_disabled(), selector)
                        for form in ("new", "build"):
                            server.open_ui(page, base + "?x=queue." + form)
                            expect(page).to_have_url(base + "?x=queue")
                            expect(page.locator("#queue-form")).to_be_hidden()
                            expect(page.locator("#harness-queue-panel")).to_be_hidden()
                        self.assertEqual(errors, [])
                    finally:
                        browser.close()
            finally:
                server.close()

    def test_pipeline_view_preserves_saved_fields_and_keeps_graph_in_view(self):
        from playwright.sync_api import sync_playwright, expect

        with tempfile.TemporaryDirectory(prefix="hrns-web-step-view-") as tmp:
            config = Path(tmp) / "limits.json"
            config.write_text(json.dumps({"max_turns": 19, "max_requests": 37, "max_tool_calls": 7}))
            server = Server(tmp, [], extra=["--config", str(config)])
            spec = dict(id="demo", output_prefix="runs", steps=[
                dict(id="one", objective="Emit"), dict(id="two", objective="Check", after=["one"]),
            ])
            (server.root / "pipeline.json").write_text(json.dumps(spec))
            try:
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(
                        executable_path=os.environ["HRNS_WEB_BROWSER"], headless=True)
                    for width, height in [(1500, 950), (1280, 900)]:
                        (server.root / "pipeline.json").write_text(json.dumps(spec))
                        page = browser.new_page(viewport=dict(width=width, height=height),
                                                reduced_motion="reduce")
                        server.open_ui(page, server.url.geturl())
                        open_menu_entry(page, "パイプライン")
                        page.locator("#pipeline-rows button").click()
                        page.get_by_role("button", name="ステップ 1: one", exact=True).click()
                        page.get_by_role("button", name="ステップ 2: two", exact=True).click()
                        expect(page.locator("#pipeline-svg")).to_be_in_viewport()
                        expect(page.locator("#pipeline-step-id")).to_be_in_viewport()
                        graph = page.locator("#pipeline-svg").locator("..")
                        page.wait_for_function("""() => {
                            const svg = document.getElementById('pipeline-svg');
                            const area = svg.parentElement.getBoundingClientRect();
                            return Array.from(svg.querySelectorAll('.pm-graph-node rect')).every(node => {
                                const box = node.getBoundingClientRect();
                                return box.width === 250 && box.left >= area.left &&
                                    box.right <= Math.min(area.right, innerWidth) && box.bottom <= Math.min(area.bottom, innerHeight);
                            });
                        }""")
                        self.assertEqual(graph.locator(".pm-graph-node rect").count(), 2)
                        expect(graph.locator(".sequence-edge")).to_have_count(1)
                        expect(graph.locator(".dependency-edge")).to_have_count(1)
                        expect(page.locator("#pipeline-edge-legend")).to_have_text("実線 = 実行の順番、点線 = 依存・引き継ぎ")
                        sequence = graph.locator(".sequence-edge")
                        expect(sequence).to_have_css("stroke-dasharray", "none")
                        ends = sequence.evaluate("""edge => {
                            const a = edge.getPointAtLength(0);
                            const b = edge.getPointAtLength(edge.getTotalLength());
                            return [a.x, a.y, b.x, b.y, edge.getAttribute('d'), innerWidth];
                        }""")
                        # Side by side the arrow is level; stacked (narrow graph column) it is plumb. Never slanted.
                        dx, dy = ends[2] - ends[0], ends[3] - ends[1]
                        self.assertTrue((abs(dy) < 0.5 and 36 <= dx <= 48) or (abs(dx) < 0.5 and 36 <= dy <= 48), ends)
                        for limit, parent in (("max_turns", 19), ("max_requests", 37), ("max_tool_calls", 7)):
                            expect(page.locator(f"#pipeline-limit-{limit}")).to_have_attribute(
                                "placeholder", f"親と同じ（{parent}）")
                        self.assertTrue(page.evaluate("""() =>
                            [...document.querySelectorAll('input')].every(input => {
                                const box = input.getBoundingClientRect();
                                return !box.width || box.right <= 0 || box.left >= innerWidth ||
                                       box.right <= innerWidth;
                            })"""))
                        expect(page.locator("#pipeline-dirty")).to_be_hidden()
                        with page.expect_request(lambda r: r.method == "POST" and
                                                 urlsplit(r.url).path == "/api/pipeline") as request:
                            page.locator("#pipeline-save").click()
                        self.assertEqual(request.value.post_data_json["specification"], spec)
                        page.locator("#pipeline-objective").fill("Edited")
                        expect(page.locator("#pipeline-dirty")).to_be_visible()
                        expect(page.locator("#pipeline-rows .row-dirty")).to_be_visible()
                        page.locator("#pipeline-save").click()
                        expect(page.locator("#pipeline-dirty")).to_be_hidden()
                        expect(page.locator("#pipeline-rows .row-dirty")).to_be_hidden()
                        for kind, label, count in (("input", "入力", 3), ("memory", "記憶", 1)):
                            page.locator(f"#pipeline-{kind}-add").evaluate("n => { const d = n.closest('details'); if (d) d.open = true; }")
                            page.locator(f"#pipeline-{kind}-add").click()
                            row = page.locator(f"#pipeline-{'inputs' if kind == 'input' else kind} .mapping-row").last
                            expect(row.locator("input")).to_have_count(count)
                            expect(row.locator(".mapping-caption")).to_contain_text(label + " 1")
                            page.locator(f"#pipeline-{kind}-add").click()
                            expect(row.locator(".mapping-caption")).to_contain_text(label + " 2")
                            expect(row).to_have_css("border-top-width", "1px")
                            row.get_by_role("button", name="削除").click()
                            expect(row.locator(".mapping-caption")).to_contain_text(label + " 1")
                            self.assertTrue(row.evaluate("""row => {
                                const button = row.querySelector('button').getBoundingClientRect();
                                return [...row.querySelectorAll('label')].every(label => {
                                    const field = label.querySelector('input').getBoundingClientRect();
                                    const caption = label.querySelector('.pm-field-label');
                                    return field.width >= 150 && caption.scrollWidth <= caption.clientWidth + 1 &&
                                        caption.clientHeight <= parseFloat(getComputedStyle(caption).lineHeight) + 1 &&
                                        button.bottom <= field.top;
                                });
                            }"""))
                            row.get_by_role("button", name="削除").click()
                        expect(page.locator("#pipeline-dirty")).to_be_visible()
                        page.close()
                    phone = browser.new_page(viewport={"width": 390, "height": 844},
                                             reduced_motion="reduce", has_touch=True)
                    server.open_ui(phone, server.url.geturl())
                    open_menu_entry(phone, "パイプライン")
                    phone.locator("#pipeline-rows button").click()
                    back = phone.locator("#mobile-column").get_by_role("button", name="一覧に戻る", exact=True)
                    expect(back).to_be_visible()
                    back.click()
                    expect(phone.locator("#pipeline-library")).to_be_in_viewport()
                    phone.locator("#pipeline-rows button").click()
                    first = phone.locator("#pipeline-nodes .pm-graph-node rect").first
                    expect(first).to_be_in_viewport(ratio=.99)
                    self.assertTrue(first.evaluate("""node => {
                        // The graph is redrawn after load; measure the node that is in the document now.
                        node = document.querySelector('#pipeline-nodes .pm-graph-node rect');
                        const box = node.getBoundingClientRect();
                        const area = node.closest('.pm-graph').getBoundingClientRect();
                        return box.left >= area.left && box.right <= area.right &&
                            box.width === 250 && box.bottom <= area.bottom;
                    }"""))
                    self.assertTrue(phone.locator("#pipeline-svg .sequence-edge").evaluate("""edge => {
                        const [source, target] = edge.ownerSVGElement.querySelectorAll('.pm-graph-node rect');
                        const a = source.getBoundingClientRect(), b = target.getBoundingClientRect();
                        const start = edge.getPointAtLength(0);
                        const end = edge.getPointAtLength(edge.getTotalLength());
                        return a.bottom < b.top && end.y - start.y === b.top - a.bottom;
                    }"""))
                    phone.get_by_role("button", name="ステップ 1: one", exact=True).tap()
                    phone.locator("#pipeline-objective").fill("Phone edit")
                    expect(phone.locator("#mobile-column .pm-strip-bar-title")).to_have_text("ステップ ・未保存")
                    phone.locator("#pipeline-fields > details").evaluate("details => { details.open = true; }")
                    add_input = phone.locator("#pipeline-input-add")
                    add_input.tap()
                    expect(add_input).to_have_css("background-color", kit_color(phone, "surface"))
                    phone.locator("#pipeline-inputs .mapping-row").last.get_by_role("button", name="削除").tap()
                    phone.locator("#mobile-column").get_by_role("button", name="保存", exact=True).tap()
                    expect(phone.locator(".editor-detail-status[data-editor=pipeline]")).to_contain_text("保存しました。")
                    expect(phone.locator("#mobile-column .pm-strip-bar-title")).to_have_text("ステップ")
                    phone.set_viewport_size({"width": 1100, "height": 844})
                    phone.locator("#pipeline-objective").fill("1100px edit")
                    save = phone.locator(".pm-shell-head .editor-detail-save")
                    expect(save).to_be_in_viewport()
                    save.click()
                    expect(phone.locator(".editor-detail-status[data-editor=pipeline]")).to_contain_text("保存しました。")
                    self.assertEqual(json.loads((server.root / "pipeline.json").read_text())["steps"][0]["objective"],
                                     "1100px edit")
                    phone.close()
                    browser.close()
            finally:
                server.close()

    def test_pipeline_row_opens_graph_and_invalid_save_shows_one_sentence(self):
        from playwright.sync_api import sync_playwright, expect

        with tempfile.TemporaryDirectory(prefix="hrns-web-pipeline-validation-") as tmp:
            server = Server(tmp, [])
            document = server.root / "pipeline.json"
            spec = dict(id="demo", output_prefix="runs", steps=[
                dict(id="one", objective="Emit", preset="minimum", outputs=["out.txt"]),
                dict(id="two", objective="Check", preset="minimum", depends_on=["one"]),
            ])
            document.write_text(json.dumps(spec))
            try:
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(
                        executable_path=os.environ["HRNS_WEB_BROWSER"], headless=True)
                    try:
                        page = browser.new_page()
                        base = server.url.geturl()
                        server.open_ui(page, base)
                        open_menu_entry(page, "パイプライン")
                        page.locator("#pipeline-rows").get_by_role(
                            "button", name="pipeline.json · 2 ステップ", exact=True).click()
                        expect(page).to_have_url(base + "?x=pipelines.pipeline%2Ejson")
                        status = page.locator("#pipeline-status.pm-callout-danger")
                        expect(status).to_contain_text("検証できません。ステップ two の項目 depends_on には対応していません。")
                        expect(status.locator("pre")).to_be_hidden()
                        expect(page.locator("#pipeline-run-reason")).to_have_text(
                            "保存して実行・保存してキューへ: 上の検証結果を解消すると使えます。")
                        expect(page.locator("#pipeline-queue-reason")).to_be_hidden()
                        expect(page.locator("#pipeline-queue")).to_have_attribute("aria-describedby", "pipeline-run-reason")
                        status.get_by_text("元の文", exact=False).click()
                        expect(status.locator("pre")).to_have_text("unsupported pipeline step field: depends_on (step two)")
                        for scheme in ("light", "dark"):
                            page.evaluate("scheme => document.documentElement.classList.toggle('dark', scheme === 'dark')", scheme)
                            expect(status).to_have_css("border-top-color", kit_color(page, "danger-border"))
                            expect(status).to_have_css("background-color", kit_color(page, "danger-surface"))
                        status.get_by_text("元の文", exact=False).click()
                        expect(page.locator("#pipeline-save")).not_to_have_class(re.compile(r"\bpm-btn-primary\b"))
                        self.assertTrue(page.locator(".pipeline-save-toolbar").evaluate("""toolbar => {
                            const [save, run, queue] = [...toolbar.querySelectorAll('button')]
                                .map(button => button.getBoundingClientRect());
                            return save.top === run.top && run.top === queue.top &&
                                queue.right <= toolbar.getBoundingClientRect().right;
                        }"""))
                        expect(page.locator("#pipeline-edge-hint")).to_have_text("対応している依存関係はありません（未対応の depends_on は使われません）")
                        expect(page.locator("#pipeline-edges .sequence-edge")).to_have_count(1)
                        expect(page.locator("#pipeline-edges .dependency-edge")).to_have_count(0)
                        expect(page.locator("#pipeline-edge-legend")).to_be_hidden()
                        expect(page.locator("#pipeline-report")).to_be_hidden()
                        expect(page.locator("#pipeline-report-status")).to_have_text(
                            "実行の記録はまだありません。実行するとここで選べます。")
                        expect(page.locator("#pipeline-nodes .pm-graph-node").nth(1)).to_contain_text("未対応の項目あり")
                        for selector in ("#pipeline-run", "#pipeline-queue"):
                            expect(page.locator(selector)).to_be_disabled()
                            expect(page.locator(selector)).to_have_attribute("title", re.compile(r"^検証できません"))
                        page.locator("#pipeline-nodes .pm-graph-node").nth(1).click()
                        expect(page.locator("#pipeline-extra")).to_contain_text("この画面で扱わない項目")
                        expect(page.locator("#pipeline-extra pre")).to_be_visible()
                        expect(page.locator("#pipeline-extra")).to_contain_text('"depends_on"')
                        expect(page.locator("#pipeline-dependency-warning")).to_be_visible()
                        page.locator("#pipeline-objective").fill("Updated unrelated objective")
                        expect(page.locator("#pipeline-save")).to_have_class(re.compile(r"\bpm-btn-primary\b"))
                        with page.expect_response(lambda response: response.request.method == "POST" and
                                                  urlsplit(response.url).path == "/api/pipeline") as response:
                            page.locator("#pipeline-save").click()
                        self.assertFalse(response.value.ok)
                        expect(status).to_contain_text("検証できません。ステップ two の項目 depends_on には対応していません。")
                        expect(status.locator("pre")).to_be_hidden()
                        expect(page.locator("#pipeline-run-reason")).to_have_text(
                            "保存して実行・保存してキューへ: 上の検証結果を解消すると使えます。")
                        expect(page.locator("#pipeline-queue-reason")).to_be_hidden()
                        expect(page.locator("#pipeline-queue")).to_have_attribute("aria-describedby", "pipeline-run-reason")
                        status.get_by_text("元の文", exact=False).click()
                        expect(status.locator("pre")).to_have_text("unsupported pipeline step field: depends_on (step two)")
                        for scheme in ("light", "dark"):
                            page.evaluate("scheme => document.documentElement.classList.toggle('dark', scheme === 'dark')", scheme)
                            expect(status).to_have_css("border-top-color", kit_color(page, "danger-border"))
                            expect(status).to_have_css("background-color", kit_color(page, "danger-surface"))
                        status.get_by_text("元の文", exact=False).click()
                        self.assertEqual(json.loads(document.read_text()), spec)
                    finally:
                        browser.close()
            finally:
                server.close()

    def test_read_only_conversation_keeps_composer_and_reports_restrictions(self):
        from playwright.sync_api import sync_playwright, expect

        with tempfile.TemporaryDirectory(prefix="hrns-web-readonly-conversation-") as tmp:
            server = Server(tmp, [], extra=["--read-only", "--model", "gpt-fixture"])
            try:
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(
                        executable_path=os.environ["HRNS_WEB_BROWSER"], headless=True)
                    try:
                        page = browser.new_page()
                        server.open_ui(page, server.url.geturl())
                        expect(page).to_have_url(server.url.geturl() + "?x=sessions.main")
                        expect(page.locator("#sidebar-model")).to_have_text("gpt-fixture")
                        expect(page.locator("#prompt")).to_have_attribute("placeholder", re.compile("読み取り専用"))
                        expect(page.locator("#session-run")).to_be_enabled()
                        self.assertFalse(server.api("/api/about")["writes"])
                        self.assertFalse(server.api("/api/about")["exec"])
                    finally:
                        browser.close()
            finally:
                server.close()

    def assert_japanese_navigation(self, page, content):
        # The model and effort buttons show identifiers, not labels.
        labels = page.locator(content).locator("button:visible:not([id^=pick-])").evaluate_all(
            "(buttons) => buttons.map(button => button.textContent.trim())")
        links = page.locator("#workspace-menu .pm-nav-link").all_text_contents()
        self.assertEqual(len(links), 6)
        for label in [*labels, *links]:
            self.assertTrue(label == "main" or re.search(r"[^\x00-\x7f]", label), label)
        visible_text = " ".join(page.locator(content).all_inner_texts() + links)
        for label in ("Sessions", "Run", "Continue", "Stop", "Tool calls", "new session", "Task for this session"):
            self.assertNotIn(label, visible_text)

    def test_all_trails_fit_phone_viewport(self):
        from playwright.sync_api import sync_playwright, expect

        with tempfile.TemporaryDirectory(prefix="hrns-web-phone-", dir="/tmp") as tmp:
            queue = str(Path(tmp) / "queue")
            server = Server(tmp, [], extra=[
                "--extensions", "+flow,+pipeline", "--no-queue-autostart", "--web-queue", queue,
            ])
            try:
                server.api("/api/queue/enqueue", {"id": "phone-job", "prompt": "Fixture job"})
                evidence = server.root / ".hrns" / "computer-use"
                evidence.mkdir(mode=0o700)
                run = evidence / ("a" * 32)
                run.mkdir(mode=0o700)
                steps = run / "steps.jsonl"
                steps.write_text(json.dumps({"step": 1, "actions": [], "provider_status": "actions"}) + "\n")
                steps.chmod(0o600)
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(
                        executable_path=os.environ["HRNS_WEB_BROWSER"], headless=True
                    )
                    try:
                        page = browser.new_page(
                            viewport={"width": 390, "height": 844}, has_touch=True,
                            reduced_motion="reduce", color_scheme="light",
                        )
                        server.open_ui(page, server.url.geturl())
                        shell = page.locator("#workspace.pm-shell")
                        expect(shell.locator(".pm-row[data-pm-strip]")).to_have_count(1)
                        expect(shell.locator("#mobile-bar.pm-shell-bar")).to_be_visible()
                        opener = shell.locator(".pm-sidebar-toggle")
                        sidebar = shell.locator("#sidebar.pm-col.pm-shell-side")
                        scheme = shell.locator("#mobile-bar #scheme-toggle.pm-theme-toggle")
                        for prop, token in [("background-color", "surface"), ("color", "text")]:
                            expect(shell).to_have_css(prop, kit_color(page, token))
                        expect(opener).to_have_attribute("aria-expanded", "false")
                        expect(sidebar).not_to_be_in_viewport()
                        expect(sidebar).to_have_attribute("inert", "")
                        expect(page.locator("html")).not_to_have_class(re.compile(r"\bdark\b"))
                        opener.click()
                        expect(opener).to_have_attribute("aria-expanded", "true")
                        expect(shell).to_have_attribute("data-pm-shell-open", "")
                        expect(sidebar).to_be_in_viewport(ratio=0.99)
                        expect(sidebar).not_to_have_attribute("inert", "")
                        expect(scheme).to_have_accessible_name("暗い表示に切り替える")
                        expect(scheme.locator(".pm-sun")).to_be_visible()
                        expect(scheme.locator(".pm-moon")).to_be_hidden()
                        expect(scheme).to_have_css("border-radius", "4px")
                        scheme.click()
                        expect(page.locator("html")).to_have_class(re.compile(r"\bdark\b"))
                        expect(scheme).to_have_accessible_name("明るい表示に切り替える")
                        expect(scheme.locator(".pm-moon")).to_be_visible()
                        expect(scheme.locator(".pm-sun")).to_be_hidden()
                        for prop, token in [("background-color", "surface"), ("color", "text")]:
                            expect(shell).to_have_css(prop, kit_color(page, token))
                        page.reload()
                        expect(page.locator("html")).to_have_class(re.compile(r"\bdark\b"))
                        expect(opener).to_have_attribute("aria-expanded", "false")
                        expect(sidebar).not_to_be_in_viewport()
                        for root, label, next_control, depth in [
                            ("sessions", "セッション", "#sessions button[aria-current=true]", 1),
                            ("queue", "キュー", "#queue-table button", 2),
                            ("pipelines", "パイプライン", "#pipeline-new", 2),
                            ("workflow", "ワークフロー", "#flow-nodes .pm-graph-node", 2),
                            ("browser", "ブラウザ手順", "#browser-new", 2),
                            ("computer", "画面操作の記録", "#computer-runs button", 2),
                        ]:
                            with self.subTest(trail=root):
                                open_menu_entry(page, label)
                                expect(page.locator(".pm-shell-bar")).to_contain_text("hrns")
                                expect(opener).to_have_attribute("aria-expanded", "false")
                                expect(sidebar).not_to_be_in_viewport()
                                opened = "sessions.main" if root == "sessions" else root
                                expect(page).to_have_url(re.compile(r"[&?]x=" + re.escape(opened) + r"$"))
                                expect(page.locator(f"#{root}-strip .pm-strip-column").first).to_be_visible()
                                if root != "sessions":
                                    expect(page.locator(f"#{root}-strip .trail-close")).to_have_count(0)
                                    page.locator(next_control).first.click()
                                expect(page.locator(f"#{root}-strip .pm-strip-column")).to_have_count(depth)
                                columns = page.locator(f"#{root}-strip .pm-strip-column")
                                expect(columns.locator(".trail-close")).to_have_count(depth - 1)
                                leaf = columns.last
                                expect(leaf).to_have_class(re.compile(r"\bpm-shell-page\b"))
                                expect(leaf.locator(":scope > .pm-shell-head")).to_be_hidden()
                                title = leaf.locator(":scope > .pm-shell-head > .pm-shell-title").text_content()
                                expect(page.locator("#mobile-column .pm-strip-bar-title")).to_have_text(title)
                                scroll_body = leaf.locator(":scope > .pm-shell-body")
                                expect(scroll_body).to_have_count(1)
                                if root == "sessions":
                                    expect(scroll_body.locator("#log")).to_have_css("overflow-y", "auto")
                                else:
                                    expect(scroll_body).to_have_css("overflow-y", "auto")
                                close = page.locator("#mobile-column .trail-close.pm-fold")
                                if depth > 1:
                                    expect(close).to_have_accessible_name("列を閉じる")
                                    expect(close).to_be_visible()
                                expect_phone_strip(page, f"{root}-strip")
                                if root == "sessions":
                                    expect(columns.last).to_have_attribute("data-width", "conversation")
                                    for selector in ["#prompt", "#f button[type=submit]"]:
                                        expect(columns.last.locator(selector)).to_be_in_viewport(ratio=0.99)
                                    for selector in ["#stop"]:
                                        expect(columns.last.locator(selector)).to_be_hidden()
                                    page.locator("#prompt").fill("Typed on the phone")
                                    expect(page.locator("#prompt")).to_have_value("Typed on the phone")
                                    for selector in ["#stop"]:
                                        expect(columns.last.locator(selector)).to_be_hidden()
                                else:
                                    expect(page.locator("#prompt")).to_be_hidden()
                                self.assertTrue(page.evaluate(
                                    "() => document.documentElement.scrollWidth === innerWidth"
                                ))
                                if depth == 2:
                                    close.click()
                                    expect(columns).to_have_count(1)
                                    expect(columns.locator(".trail-close")).to_have_count(0)
                                    expect(page).to_have_url(re.compile(r"[&?]x=" + root + r"$"))
                        page.set_viewport_size({"width": 800, "height": 844})
                        expect(sidebar).not_to_be_in_viewport()
                        opener.click()
                        expect(sidebar).to_be_in_viewport(ratio=0.99)
                        page.keyboard.press("Escape")
                        expect(sidebar).not_to_be_in_viewport()
                        opener.click()
                        page.locator("#menu-backdrop").click(position={"x": 600, "y": 100})
                        expect(sidebar).not_to_be_in_viewport()
                        open_menu_entry(page, "キュー")
                        expect(page.locator("#queue-strip .pm-strip-column")).to_be_visible()
                        expect(sidebar).not_to_be_in_viewport()
                    finally:
                        browser.close()
            finally:
                server.close()

    def test_computer_use_run_displays_saved_screenshots(self):
        from playwright.sync_api import sync_playwright, expect

        run_id = 'a' * 32
        png = base64.b64decode(
            'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGMwKHgAAAJUAYEYGiaIAAAAAElFTkSuQmCC')
        with tempfile.TemporaryDirectory(prefix='hrns-web-computer-') as tmp:
            server = Server(tmp, [])
            try:
                evidence = server.root / '.hrns' / 'computer-use'
                evidence.mkdir(mode=0o700)
                run = evidence / run_id
                run.mkdir(mode=0o700)
                for name, data in {
                    'steps.jsonl': (json.dumps(dict(step=1, actions=[dict(type='click', x=12, y=34)],
                                                    provider_status='actions', error=None)) + '\n').encode(),
                    'last.png': png,
                    'step-1.png': png,
                }.items():
                    path = run / name
                    path.write_bytes(data)
                    path.chmod(0o600)
                code, body, _ = server.request(
                    f'/api/computer/screenshot?id={run_id}&step=last', token='invalid')
                self.assertEqual((code, body), (403, {'error': 'forbidden'}))
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(
                        executable_path=os.environ['HRNS_WEB_BROWSER'], headless=True)
                    try:
                        page = browser.new_page()
                        server.open_ui(page, server.url.geturl())
                        open_menu_entry(page, '画面操作の記録')
                        page.locator('#computer-runs').get_by_role('button', name=re.compile(run_id)).click()
                        page.locator('#computer-step').get_by_role('button', name='最後のスクリーンショット').click()
                        image = page.locator('#computer-image')
                        for button, step in [('#computer-open-screenshot', 'last'), ('#computer-prev', '1')]:
                            with page.expect_response(
                                lambda response: '/api/computer/screenshot?' in response.url
                                and parse_qs(urlsplit(response.url).query).get('step') == [step]
                            ) as received:
                                page.locator(button).click()
                            self.assertEqual(received.value.status, 200)
                            self.assertEqual(received.value.headers['content-type'], 'image/png')
                            self.assertEqual(received.value.headers['cache-control'], 'no-store')
                            expect(image).to_be_visible()
                            self.assertEqual(image.evaluate('image => image.naturalWidth'), 1)
                        page.locator('[data-pm-column$=".1"] .pm-shell-body summary').first.click()
                        expect(page.locator('#computer-step-actions')).to_contain_text('"type":"click"')
                    finally:
                        browser.close()
            finally:
                server.close()

    def test_computer_trail_folds_and_keeps_capability(self):
        from playwright.sync_api import sync_playwright, expect

        run_id = 'a' * 32
        with tempfile.TemporaryDirectory(prefix='hrns-web-computer-trail-') as tmp:
            server = Server(tmp, [])
            try:
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(
                        executable_path=os.environ['HRNS_WEB_BROWSER'], headless=True)
                    try:
                        page = browser.new_page(viewport={'width': 390, 'height': 844},
                                                reduced_motion='reduce')
                        requests = []
                        errors = []
                        page.on('pageerror', lambda error: errors.append(str(error)))
                        base = server.url.geturl()

                        def evidence(route):
                            url = urlsplit(route.request.url)
                            kind = url.path.rsplit('/', 1)[-1]
                            requests.append((kind, parse_qs(url.query)))
                            if kind == 'runs':
                                route.fulfill(json={'runs': [{
                                    'id': run_id, 'modified_ms': None, 'steps': 1,
                                    'provider_status': None, 'error': None, 'has_screenshots': True,
                                }]})
                            elif kind == 'run':
                                route.fulfill(json={'id': run_id, 'steps': [{'step': 1}],
                                                    'screenshots': [1], 'has_last': False})
                            else:
                                route.fulfill(content_type='image/png', body=base64.b64decode(
                                    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGMwKHgAAAJUAYEYGiaIAAAAAElFTkSuQmCC'))

                        page.route('**/api/computer/**', evidence)
                        run_trail = f'computer.{run_id}'
                        step_trail = f'{run_trail}.1'
                        shot_trail = f'{step_trail}.shot'
                        valid = base + '?x=' + step_trail
                        outside = '%2E%2E%2Foutside%2Epng'
                        server.open_ui(page, base + '?x=' + f'{step_trail}.{outside}.shot')
                        expect(page).to_have_url(valid)
                        expect(page.locator('.computer-column')).to_have_count(3)
                        self.assertEqual(requests, [
                            ('runs', {}),
                            ('run', {'id': [run_id]}),
                        ])

                        requests.clear()
                        server.open_ui(page, base + '?x=' + f'{run_trail}.{outside}.shot')
                        expect(page).to_have_url(base + '?x=' + run_trail)
                        self.assertEqual(requests, [
                            ('runs', {}),
                            ('run', {'id': [run_id]}),
                        ])

                        # A path in place of the run ID never reaches the run route.
                        requests.clear()
                        server.open_ui(page, base + '?x=' + f'computer.{outside}.1.shot')
                        expect(page).to_have_url(base + '?x=computer')
                        self.assertEqual(requests, [('runs', {})])

                        page.locator('#computer-runs').get_by_role('button', name=re.compile(run_id)).click()
                        page.locator('#computer-step').get_by_role('button', name='ステップ 1').click()
                        page.locator('#computer-open-screenshot').click()
                        expect(page).to_have_url(base + '?x=' + shot_trail)
                        expect(page.locator('#computer-image')).to_be_visible()
                        self.assertEqual(requests[-1], ('screenshot', {
                            'id': [run_id], 'step': ['1'],
                        }))
                        expect_phone_strip(page, "computer-strip")
                        page.go_back()
                        expect(page).to_have_url(valid)
                        expect(page.locator('.computer-column')).to_have_count(3)
                        page.go_forward()
                        expect(page.locator('#computer-image')).to_be_visible()
                        expect(page).to_have_url(base + '?x=' + shot_trail)

                        page.set_viewport_size({'width': 1500, 'height': 900})
                        page.go_back()
                        expect(page).to_have_url(valid)
                        page.locator('#computer-open-screenshot').click()
                        expect(page).to_have_url(base + '?x=' + shot_trail)
                        page.wait_for_function(
                            """() => {
                                const strip = document.querySelector('#view-computer');
                                const sidebar = document.querySelector('#sidebar').getBoundingClientRect();
                                const left = strip.getBoundingClientRect().left;
                                const right = left + strip.clientWidth;
                                const columns = [...strip.querySelectorAll('.computer-column')]
                                    .map(column => column.getBoundingClientRect());
                                const shot = columns.at(-1);
                                return Math.abs(sidebar.right - left) < 1 && shot.left >= left - 1 && shot.right <= right + 1
                                    && columns.every(column => column.right <= left + 1 || column.left >= right - 1
                                        || (column.left >= left - 1
                                            && (column.right <= right + 1 || Math.abs(column.left - left) < 1)));
                            }""")
                        self.assertEqual(errors, [])
                    finally:
                        browser.close()
            finally:
                server.close()

    def test_sessions_trail_keeps_composer_and_links_recorded_computer_run(self):
        from playwright.sync_api import sync_playwright, expect

        run_id = 'c' * 32
        with tempfile.TemporaryDirectory(prefix='hrns-web-sessions-trail-') as tmp:
            server = Server(tmp, [])
            try:
                state = server.root / '.hrns'
                events = state / 'saved.jsonl'
                result = json.dumps({
                    'log_path': f'.hrns/computer-use/{run_id}/steps.jsonl',
                    'preview': 'y' * 700,
                })
                arguments = json.dumps({'objective': 'x' * 700})
                events.write_text(''.join(json.dumps({'event': event}) + '\n' for event in [
                    {'type': 'user', 'text': 'Saved browser task'},
                    {'type': 'tool_start', 'call_id': 'call.1', 'name': 'operate_browser'},
                    {'type': 'tool_end', 'call_id': 'call.1', 'name': 'operate_browser',
                     'arguments': arguments, 'result': result},
                    *[{'type': 'assistant', 'message': {'content': f'Saved response {i}'}}
                      for i in range(40)],
                ]))
                events.chmod(0o600)
                evidence = state / 'computer-use' / run_id
                evidence.parent.mkdir(mode=0o700)
                evidence.mkdir(mode=0o700)
                log = evidence / 'steps.jsonl'
                log.write_text(json.dumps({'step': 1, 'actions': []}) + '\n')
                log.chmod(0o600)

                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(
                        executable_path=os.environ['HRNS_WEB_BROWSER'], headless=True)
                    try:
                        page = browser.new_page(viewport={'width': 1500, 'height': 900})
                        errors = []
                        page.on('pageerror', lambda error: errors.append(str(error)))
                        base = server.url.geturl()
                        detail = base + '?x=sessions.saved.m1.c1.result'
                        server.open_ui(page, base + '?x=sessions.stale')
                        expect(page).to_have_url(base + '?x=sessions.main')
                        server.open_ui(page, base)
                        expect(page).to_have_url(base + '?x=sessions.main')
                        open_menu_entry(page, "セッション")
                        expect(page).to_have_url(base + '?x=sessions.main')
                        expect(page.locator('#prompt')).to_be_in_viewport(ratio=0.99)
                        current = page.locator('#workspace-menu .pm-nav-link[aria-current="page"]')
                        expect(current).to_have_attribute("aria-label", "セッション")
                        expect(current).to_be_visible()  # the menu entry that opens the list of conversations
                        page.mouse.move(0, 0)
                        # plggstrap marks the current row's words, not the whole row.
                        expect(current.locator(".pm-nav-label")).to_have_css("background-color", kit_color(page, "primary-base"))
                        expect(current).to_have_css("background-color", "rgba(0, 0, 0, 0)")
                        sidebar_head = page.locator("#sidebar > .pm-shell-head")
                        first_head = page.locator("#sessions-strip .pm-shell-page > .pm-shell-head").first
                        # In 0.4.1 head height is a rule in the generated kit.
                        head_height = page.evaluate("""() => {
                            const rule = [...document.styleSheets].flatMap(sheet => [...sheet.cssRules]).find(
                                rule => rule.selectorText === '.pm-shell-head' && rule.style.height);
                            const probe = document.createElement('div');
                            probe.style.height = rule.style.height;
                            document.body.append(probe);
                            const height = getComputedStyle(probe).height;
                            probe.remove();
                            return height;
                        }""")
                        for head in (first_head,):
                            expect(head).to_have_css("height", head_height)
                        page.locator('#prompt').fill('Keep this draft')
                        for entry in ("パイプライン", "ワークフロー", "キュー", "ブラウザ手順", "画面操作の記録"):
                            with self.subTest(entry=entry):
                                open_menu_entry(page, entry)
                                expect(page.locator('#session-panel')).to_have_count(0)
                                for selector in ('#view-session', '#gauge', '#run-error', '#followup-error',
                                                 '#session-raw', '#log', '#f', '#prompt', '#stop'):
                                    expect(page.locator(selector)).to_be_hidden()
                                if entry == "パイプライン":
                                    if page.locator('#workspace[data-pm-shell-min]').count():
                                        page.locator('.pm-sidebar-toggle').click()
                                    expect(page.locator('#workspace-menu')).to_be_visible()
                                    page.locator('.pm-sidebar-toggle').click()
                                    expect(page.locator('#workspace')).to_have_attribute('data-pm-shell-min', '')
                                    expect(page.locator('#workspace-menu')).to_be_hidden()
                                    page.locator('.pm-sidebar-toggle').click()
                                    expect(page.locator('#workspace-menu')).to_be_visible()
                                    page.evaluate('window.hrns.openRoot("sessions")')
                                    expect(page).to_have_url(base + '?x=sessions.main')
                                    expect(page.locator('#prompt')).to_have_value('Keep this draft')
                        open_menu_entry(page, "セッション")
                        expect(page.locator('#prompt')).to_have_value('Keep this draft')
                        page.locator('#sessions').get_by_role('button', name='saved', exact=True).click()
                        expect(page.locator('#log')).to_contain_text('Saved browser task')
                        radius = page.evaluate("""getComputedStyle(document.documentElement)
                            .getPropertyValue('--pm-radius').trim()""")
                        for selector in ["#queue-id", "#sessions-strip .pm-strip-column"]:
                            expect(page.locator(selector).first).to_have_css("border-radius", radius)
                        expect(page.locator("#log .ev").first).to_have_css("border-radius", "0px")
                        log_panel = page.locator('#log')
                        operation = open_operations(page).locator('[data-call="c1"]')
                        expect(operation).to_contain_text('operate_browser')
                        operation.click()
                        expect(operation).to_have_attribute('aria-current', 'true')
                        expect(page.locator('#tool-arguments pre')).to_have_text('x' * 700)
                        expect(page.locator('#tool-result pre')).to_have_text(result)
                        kept = log_panel.evaluate("(log) => { log.scrollTop = 120; return log.scrollTop; }")
                        self.assertGreater(kept, 0)
                        page.locator('#session-open-result').click()
                        expect(page).to_have_url(detail)
                        receipt = page.locator('#sessions-strip .pm-strip-column').last
                        expect(receipt.locator('pre')).to_have_text(result)
                        self.assertGreater(log_panel.evaluate("(log) => log.scrollTop"), 0)  # not thrown back to the top
                        receipt.get_by_role('button', name='画面操作の記録を開く').click()
                        expect(page).to_have_url(base + '?x=computer.' + run_id)
                        expect(page.locator('#computer-step')).to_contain_text('ステップ 1')
                        page.go_back()
                        expect(page).to_have_url(detail)
                        expect(page.locator('#tool-result')).to_be_visible()
                        expect(page.locator('#log')).to_contain_text('Saved browser task')
                        # A draft belongs to its conversation: "saved" has none, "main" still has its own.
                        expect(page.locator('#prompt')).to_have_value('')
                        self.assertEqual(page.evaluate("() => sessionStorage.getItem('hrns-draft:main')"), 'Keep this draft')
                        self.assertGreater(log_panel.evaluate("(log) => log.scrollTop"), 0)  # not thrown back to the top
                        page.go_forward()
                        expect(page.locator('#computer-step')).to_be_visible()
                        server.open_ui(page, detail + '.stale')
                        expect(page).to_have_url(detail)
                        expect(page.locator('#tool-result')).to_be_visible()
                        self.assertEqual(errors, [])
                    finally:
                        browser.close()
            finally:
                server.close()

    def test_goal_note_delivery_and_completion_claim_are_visible_without_html_execution(self):
        from playwright.sync_api import sync_playwright, expect
        with tempfile.TemporaryDirectory(prefix='hrns-web-goal-detail-') as tmp:
            server=Server(tmp,[],extra=['--no-queue-autostart','--web-queue',str(Path(tmp)/'queue')])
            current={'id':'goal-visible','status':'running','goal':{'max_iterations':8,'max_requests':20,'token_threshold':10000},
                'goal_progress':{'status':'active','iterations':2,'reason':'Waiting for evidence','usage':{'requests':2,'decision_calls':0,'tokens':30}},
                'goal_notes':[{'id':'first','text':'Known fact'},{'id':'second','text':'Current information'},
                    {'id':'third','text':'<img src=x onerror="window.noteExecuted=true">\nFuture information'}],
                'goal_notes_delivered':1,'goal_note_input':{'index':2},'response':'Recorded response'}
            try:
                with sync_playwright() as playwright:
                    browser=playwright.chromium.launch(executable_path=os.environ['HRNS_WEB_BROWSER'],headless=True)
                    try:
                        page=browser.new_page(viewport={'width':1280,'height':900});errors=[]
                        page.on('pageerror',lambda error:errors.append(str(error)))
                        page.route(lambda url: urlsplit(url).path == "/api/queue/result",lambda route:route.fulfill(status=200,content_type='application/json',body=json.dumps(current)))
                        server.open_ui(page, server.url.geturl());open_menu_entry(page, 'キュー', conversation=False)
                        page.get_by_text('エージェントの生成・ID でジョブを開く', exact=True).click()
                        page.locator('#queue-find').fill('goal-visible');page.locator('#queue-lookup').get_by_role('button',name='結果を開く',exact=True).click()
                        result=page.locator('#queue-result')
                        expect(result).to_contain_text('受領確認済み 1 · 未確認 2')
                        expect(result).to_contain_text('送信済み · 受領確認待ち · second')
                        expect(result).to_contain_text('待機中 · third')
                        expect(result).to_contain_text('<img src=x')
                        self.assertEqual(result.locator('img').count(),0)
                        self.assertFalse(page.evaluate('Boolean(window.noteExecuted)'))
                        current['goal_notes_delivered']=3;current.pop('goal_note_input');current['status']='returned'
                        current['goal_progress']['status']='claimed_completed'
                        page.locator('#queue-lookup').get_by_role('button',name='結果を開く',exact=True).click()
                        expect(result).to_contain_text('完了の申告があります')
                        expect(result).to_contain_text('受領確認済み 3 · 未確認 0')
                        expect(result).to_contain_text('理解や依頼の受け入れは別途確認してください')
                        if os.environ.get('HRNS_WEB_GOAL_DETAIL_EVIDENCE'):
                            output=Path(os.environ['HRNS_WEB_GOAL_DETAIL_EVIDENCE']);output.mkdir()
                            page.screenshot(path=str(output/'goal-detail.png'),full_page=True)
                            (output/'rendered.txt').write_text(result.inner_text())
                            (output/'result-fixture.json').write_text(json.dumps(current,indent=2)+'\n')
                        current['goal_notes']=[{'id':f'n{i}','text':'x'*1024} for i in range(8)]
                        page.locator('#queue-lookup').get_by_role('button',name='結果を開く',exact=True).click()
                        expect(result).to_contain_text('· n4:')
                        expect(result).not_to_contain_text('· n3:')
                        self.assertLess(len(result.inner_text()),2500)
                        current['goal_notes_delivered']=99
                        page.locator('#queue-lookup').get_by_role('button',name='結果を開く',exact=True).click()
                        expect(result).to_contain_text('受領確認済み 未計測 · 未確認 未計測')
                        expect(result).to_contain_text('受領の記録なし')
                        self.assertEqual(errors,[])
                    finally:browser.close()
            finally:server.close()

    def test_fleet_submits_hash_pinned_pending_tail_resume(self):
        from playwright.sync_api import sync_playwright, expect
        with tempfile.TemporaryDirectory(prefix='hrns-web-resume-ui-') as tmp:
            server=Server(tmp,[],extra=['--no-queue-autostart','--web-queue',str(Path(tmp)/'queue')])
            try:
                with sync_playwright() as playwright:
                    browser=playwright.chromium.launch(executable_path=os.environ['HRNS_WEB_BROWSER'],headless=True)
                    try:
                        page=browser.new_page(viewport={'width':1280,'height':900})
                        errors=[];page.on('pageerror',lambda error:errors.append(str(error)))
                        submitted=[]
                        def result_route(route):
                            from urllib.parse import parse_qs, urlsplit
                            job=parse_qs(urlsplit(route.request.url).query).get('id',[''])[0]
                            body={'id':'source','status':'returned','pipeline_outcome':'failed',
                                'pipeline_reports':['runs/stopped/report.json'],
                                'response':'Remote bytes not verified.'} if job=='source' else {
                                'id':job,'status':'queued','response':'No response yet.'}
                            route.fulfill(status=200,content_type='application/json',body=json.dumps(body))
                        page.route(lambda url: urlsplit(url).path == "/api/queue/result",result_route)
                        page.route(lambda url: urlsplit(url).path == "/api/pipeline/report",lambda route:route.fulfill(status=200,
                            content_type='application/json',body=json.dumps({'path':'runs/stopped/report.json',
                                'sha256':'a'*64,'status':'failed'})))
                        def resume_route(route):
                            submitted.append(json.loads(route.request.post_data))
                            route.fulfill(status=200,content_type='application/json',body=json.dumps({
                                'queued':True,'id':submitted[-1]['id']}))
                        page.route(lambda url: urlsplit(url).path == "/api/pipeline/resume",resume_route)
                        server.open_ui(page, server.url.geturl())
                        open_menu_entry(page, 'キュー', conversation=False)
                        page.get_by_text('エージェントの生成・ID でジョブを開く', exact=True).click()
                        page.locator('#queue-find').fill('source')
                        page.locator('#queue-lookup').get_by_role('button',name='結果を開く').click()
                        expect(page.get_by_role('button',name='影響を確認して残りを再開する')).to_be_visible()
                        page.get_by_role('button',name='影響を確認して残りを再開する').click()
                        expect(page.locator('#queue-repair-status')).to_contain_text('をキューに渡しました')
                        self.assertEqual(len(submitted),1)
                        self.assertEqual(submitted[0]['report'],'runs/stopped/report.json')
                        self.assertEqual(submitted[0]['sha256'],'a'*64)
                        self.assertEqual(errors,[])
                    finally:browser.close()
            finally:server.close()

    def test_fleet_shows_queue_budget_cards_without_overloading_status(self):
        from playwright.sync_api import sync_playwright, expect
        with tempfile.TemporaryDirectory(prefix='hrns-web-budget-cards-') as tmp:
            server=Server(tmp,[])
            try:
                with sync_playwright() as playwright:
                    browser=playwright.chromium.launch(executable_path=os.environ['HRNS_WEB_BROWSER'],headless=True)
                    try:
                        page=browser.new_page(viewport={'width':1280,'height':900})
                        queue_state = {
                            'configured': True, 'writable': False, 'owner_active': False,
                            'archived_jobs': 0, 'recent_archives': [], 'jobs': [],
                            'request_budget': {'reserved': 4, 'limit': 10, 'refunded': 2},
                            'token_budget': {'reserved': 1200, 'limit': 2000, 'refunded': 400, 'overshoot': 25},
                            'usage_totals': {'recorded_jobs': 1, 'requests': 2, 'tokens': 800,
                                'estimated': False, 'incomplete_jobs': 0, 'unaccounted_requests': 0,
                                'unreported_jobs': 0, 'historical_unknown': False},
                        }
                        page.route('**/api/queue*', lambda route: route.fulfill(
                            status=200, content_type='application/json', body=json.dumps(queue_state)))
                        server.open_ui(page, server.url.geturl())
                        open_menu_entry(page, 'キュー', conversation=False)
                        expect(page.locator('#queue-metrics')).to_be_visible()
                        expect(page.locator('#queue-budget-requests')).to_contain_text('4/10')
                        expect(page.locator('#queue-budget-tokens')).to_contain_text('0.0012M/0.002M')
                        expect(page.locator('#queue-budget-tokens')).to_contain_text('上限を 0.000025M トークン 超過')
                        expect(page.locator('#queue-usage')).to_contain_text('0.0008M\u00a0トークン')
                        expect(page.locator('#queue-status')).not_to_contain_text('トークンの上限')
                        queue_state.update(request_budget={'reserved': 0, 'limit': 0, 'refunded': 0},
                                           token_budget=None, usage_totals=None)
                        page.reload()
                        expect(page.locator('#queue-budget-requests')).to_contain_text('上限: 設定なし')
                        expect(page.locator('#queue-budget-tokens')).to_contain_text('親が動いていないため不明')
                        expect(page.locator('#queue-usage span')).to_have_text('未計測')
                    finally:browser.close()
            finally:server.close()

    def test_fleet_unknown_job_status_takes_precedence_over_saved_outcome(self):
        from playwright.sync_api import sync_playwright, expect
        with tempfile.TemporaryDirectory(prefix='hrns-web-unknown-job-') as tmp:
            server=Server(tmp,[])
            try:
                with sync_playwright() as playwright:
                    browser=playwright.chromium.launch(executable_path=os.environ['HRNS_WEB_BROWSER'],headless=True)
                    try:
                        page=browser.new_page(viewport={'width':1280,'height':900})
                        page.route(lambda url: urlsplit(url).path == "/api/queue",lambda route:route.fulfill(status=200,
                            content_type='application/json',body=json.dumps({
                                'configured':True,'writable':False,'owner_active':False,
                                'archived_jobs':0,'recent_archives':[],
                                'jobs':[{'id':'interrupted','status':'unknown',
                                    'recorded_status':'running','pipeline_outcome':'completed'}]})))
                        server.open_ui(page, server.url.geturl())
                        open_menu_entry(page, 'キュー', conversation=False)
                        expect(page.locator('#queue-table')).to_contain_text('結果を確認できていません')
                        expect(page.locator('#queue-table')).not_to_contain_text('完了')
                    finally:browser.close()
            finally:server.close()

    def test_session_shows_queued_followup_without_internal_prompt_dump(self):
        from playwright.sync_api import sync_playwright, expect
        with tempfile.TemporaryDirectory(prefix='hrns-web-followup-display-') as tmp:
            server=Server(tmp,[])
            try:
                with sync_playwright() as playwright:
                    browser=playwright.chromium.launch(executable_path=os.environ['HRNS_WEB_BROWSER'],headless=True)
                    try:
                        page=browser.new_page(viewport={'width':1280,'height':900})
                        errors=[];page.on('pageerror',lambda error:errors.append(str(error)))
                        def events(route):
                            from urllib.parse import parse_qs, urlsplit
                            offset=parse_qs(urlsplit(route.request.url).query).get('from',['0'])[0]
                            rows=[] if offset!='0' else [
                                {'event': {'type': 'tui_queue_followup_start', 'ids': ['job']}},
                                {'event': {'type': 'run_start'}},
                                {'event': {'type':'user','text':
                                 'Automatic hrns queue completion, not a new user instruction. Persisted result summaries: {"id":"job"}'}},
                            ]
                            route.fulfill(status=200,content_type='application/json',
                                body=json.dumps({'events':rows,'next':1}))
                        page.route(lambda url: urlsplit(url).path == "/api/events",events)
                        # Open the saved conversation directly. Home may start a new conversation
                        # when it finds recorded user events during its first load.
                        saved_url = server.url.geturl() + "?x=sessions.main"
                        server.open_ui(page, saved_url)
                        expect(page).to_have_url(saved_url)
                        expect(page.locator('#log').get_by_text(
                            'キューの仕事が終わり、セッションを自動で再開しました。', exact=False)).to_have_count(1)
                        expect(page.locator('#gauge')).not_to_contain_text('1 回の実行の上限')
                        open_conditions(page)
                        expect(page.locator('#session-conditions .pm-prop').filter(has_text='1 回の実行の上限')).to_have_attribute(
                            'title', '各リクエストの前に確認します。最後の応答で上限を超えることがあります。')
                        self.assertNotIn('Persisted result summaries',page.locator('#log').inner_text())
                        self.assertEqual(errors,[])
                    finally:browser.close()
            finally:server.close()

    def test_fleet_queues_recorded_repair_from_visible_source(self):
        from playwright.sync_api import sync_playwright, expect
        with tempfile.TemporaryDirectory(prefix='hrns-web-repair-ui-') as tmp:
            queue=Path(tmp)/'queue'
            server=Server(tmp,[],extra=['--no-queue-autostart','--web-queue',str(queue)])
            try:
                spec={'id':'repair','output_prefix':'runs','steps':[{
                    'id':'one','objective':'Produce out.txt','preset':'minimum','outputs':['out.txt']}]}
                saved=server.api('/api/pipeline',{'path':'repaired.json','specification':spec,'sha256':None})
                with sync_playwright() as playwright:
                    browser=playwright.chromium.launch(executable_path=os.environ['HRNS_WEB_BROWSER'],headless=True)
                    try:
                        page=browser.new_page(viewport={'width':1280,'height':900})
                        errors=[];page.on('pageerror',lambda error:errors.append(str(error)))
                        submitted=[]
                        def result_route(route):
                            from urllib.parse import parse_qs, urlsplit
                            job=parse_qs(urlsplit(route.request.url).query).get('id',[''])[0]
                            # The server reports a queueable repair as plan_ready with positive
                            # evidence that its continuation never started (a118ffa41).
                            body={'id':job,'status':'returned','repair_chain_outcome':'plan_ready',
                                'pipeline_reports':['runs/stopped/report.json'],
                                'usage':{'requests':2,'tokens':14,'estimated':True,'usage_complete':True},
                                'repair_suffix_may_have_started':False,'repair_plans':[{
                                'path':'repaired.json','sha256':saved['sha256']}],
                                'repair_followups':[{'id':submitted[0]['id'],'status':'unknown',
                                    'reason':'queue owner is absent; effects may have occurred; not replayed'}] if submitted else [],
                                'response':'Repair plan recorded.'} if job=='source' else {
                                'id':job,'status':'queued','repair_origin':{'job':'source'},
                                'response':'No response yet.'}
                            route.fulfill(status=200,content_type='application/json',body=json.dumps(body))
                        def queue_route(route):
                            submitted.append(json.loads(route.request.post_data))
                            route.fulfill(status=200,content_type='application/json',body=json.dumps({
                                'queued':True,'id':submitted[-1]['id'],'snapshot':'pipeline-jobs/follow.json'}))
                        page.route(lambda url: urlsplit(url).path == "/api/queue/result",result_route)
                        page.route(lambda url: urlsplit(url).path == "/api/pipeline/queue",queue_route)
                        page.route(lambda url: urlsplit(url).path == "/api/fleet", lambda route: route.fulfill(json={
                            'configured': True, 'truncated': True, 'unreadable': 1,
                            'rows': [{'task': 'stopped/one', 'report': 'runs/stopped/report.json',
                                      'step_id': 'one', 'status': 'unknown', 'checkpoint': 'running',
                                      'backend': 'native'}],
                        }))
                        base = server.url.geturl()
                        server.open_ui(page, base)
                        open_menu_entry(page, 'キュー', conversation=False)
                        expect(page.locator('#queue-status')).to_contain_text('停止中')
                        page.get_by_text('エージェントの生成・ID でジョブを開く', exact=True).click()
                        page.locator('#queue-find').fill('source')
                        page.locator('#queue-lookup').get_by_role('button',name='結果を開く').click()
                        expect(page.locator('#queue-result')).to_contain_text('記録された修復: repaired.json')
                        expect(page.locator('#queue-result')).to_contain_text('2 リクエスト')
                        expect(page.locator('#queue-result')).to_contain_text('約 0.000014M トークン')
                        expect(page.locator('#fleet-status')).to_contain_text(
                            '表示上限に達しました。 · 読み込めない記録 1 件')
                        result_url = base + '?x=queue.source.result'
                        expect(page).to_have_url(result_url)
                        page.locator('#queue-step-reports').get_by_role('button', name='stopped/one').click()
                        report_url = result_url + '.s1-one'
                        expect(page).to_have_url(report_url)
                        report = page.locator('#queue-strip > section').last
                        expect(report).to_contain_text('最後の記録は実行中です')
                        report.get_by_role('button', name='修復計画を開く').click()
                        expect(page).to_have_url(report_url + '.plan')
                        expect(page.locator('#queue-plan-path')).to_have_text('repaired.json')
                        page.locator('#queue-plan-pipeline').click()
                        expect(page).to_have_url(base + '?x=pipelines.repaired%2Ejson')
                        expect(page.locator('#pipelines-strip > [data-width="wide"] #pipeline-nodes')).to_contain_text('one')
                        labels = page.locator('#pipelines-strip #pipeline-nodes .pm-graph-node').first.locator('.pm-graph-body > div')
                        sizes = labels.evaluate_all("""elements => elements.map(label => {
                            const scale = label.offsetHeight ? label.getBoundingClientRect().height / label.offsetHeight : 1;
                            return parseFloat(getComputedStyle(label).fontSize) * scale;
                        })""")
                        self.assertTrue(sizes)
                        self.assertGreaterEqual(min(sizes), 12)
                        self.assertEqual(page.locator('#pipeline-path').input_value(),'repaired.json')
                        page.go_back()
                        expect(page).to_have_url(report_url + '.plan')
                        expect(page.locator('#queue-plan-path')).to_have_text('repaired.json')
                        page.go_forward()
                        expect(page).to_have_url(base + '?x=pipelines.repaired%2Ejson')
                        expect(page.locator('#pipelines-strip #pipeline-path')).to_have_value('repaired.json')
                        page.go_back()
                        expect(page).to_have_url(report_url + '.plan')
                        page.go_back()
                        expect(page).to_have_url(report_url)
                        page.go_forward()
                        expect(page.locator('#queue-plan-path')).to_have_text('repaired.json')
                        server.open_ui(page, result_url + '.stale.plan')
                        expect(page).to_have_url(result_url)
                        expect(page.locator('#queue-result')).to_contain_text('記録された修復:')
                        page.locator('#queue-open-plan').click()
                        expect(page).to_have_url(result_url + '.plan')
                        page.go_back()
                        page.get_by_role('button',name='記録された修復をキューに渡す').click()
                        expect(page.locator('#queue-result')).to_contain_text('元のジョブ')
                        expect(page.locator('#queue-result .pm-prop-control').get_by_text('source', exact=True)).to_be_visible()
                        expect(page.locator('#queue-repair-status')).to_contain_text('をキューに渡しました')
                        self.assertEqual(len(submitted),1)
                        self.assertEqual({k:submitted[0][k] for k in ('path','sha256','repair_job')},
                            {'path':'repaired.json','sha256':saved['sha256'],'repair_job':'source'})
                        page.get_by_text('エージェントの生成・ID でジョブを開く', exact=True).click()
                        page.locator('#queue-find').fill('source')
                        page.locator('#queue-lookup').get_by_role('button',name='結果を開く').click()
                        expect(page.locator('#queue-result')).to_contain_text('後続のジョブをキューに渡しました')
                        expect(page.locator('#queue-result')).to_contain_text('queue owner is absent; effects may have occurred; not replayed')
                        expect(page.get_by_role('button',name='記録された修復をキューに渡す')).to_be_hidden()
                        page.get_by_role('button',name='修復の続きを開く').click()
                        expect(page.locator('#queue-result')).to_contain_text('元のジョブ')
                        expect(page.locator('#queue-result .pm-prop-control').get_by_text('source', exact=True)).to_be_visible()
                        self.assertEqual(len(submitted),1)
                        self.assertEqual(errors,[])
                    finally:browser.close()
            finally:server.close()

    def test_editor_trails_restore_addresses_and_keep_drafts(self):
        from urllib.parse import quote
        from playwright.sync_api import sync_playwright, expect

        with tempfile.TemporaryDirectory(prefix="hrns-editor-trails-") as tmp:
            server = Server(tmp, [], extra=["--extensions", "+flow,+pipeline"])
            try:
                server.api("/api/pipeline", {"path": "trail.json", "sha256": None, "specification": {
                    "id": "trail", "output_prefix": "runs", "steps": [
                        {"id": "one", "objective": "First task", "preset": "minimum"},
                        {"id": "two", "objective": "Second task", "preset": "minimum"},
                    ],
                }})
                server.api("/api/browser/plan", {"path": "trail.browser.json", "sha256": None, "plan": {
                    "action": "portal", "steps": [
                        {"op": "navigate", "url": "https://example.test/"},
                        {"op": "click", "selector": "#second"},
                    ],
                }})
                flow = server.api("/api/flow")["flow"]
                flow["transitions"] = [{"from": "explore", "to": "explore", "when": {"after_turns": 2}}]
                server.api("/api/flow", {"flow": flow})
                base = server.url.geturl()

                def address(*steps):
                    # Each step is percent-encoded once; "." stays for the separator alone.
                    return base + "?x=" + ".".join(quote(step, safe="").replace(".", "%2E") for step in steps)

                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(executable_path=os.environ["HRNS_WEB_BROWSER"], headless=True)
                    try:
                        page = browser.new_page(viewport={"width": 1500, "height": 1000})
                        errors = []
                        requests = []
                        page.on("pageerror", lambda error: errors.append(str(error)))
                        page.on("request", lambda request: requests.append(request.url))

                        for root, label, prefix, filename, node, field, original, draft, endpoint in [
                            ("pipelines", "パイプライン", "pipeline", "trail.json", "ステップ 2: two",
                             "pipeline-objective", "Second task", "Draft task", "/api/pipeline"),
                            ("browser", "ブラウザ手順", "browser", "trail.browser.json", "操作 2 · クリック（click）",
                             "browser-selector", "#second", "#changed", "/api/browser/plan"),
                        ]:
                            with self.subTest(trail=root):
                                server.open_ui(page, base)
                                open_menu_entry(page, label)
                                page.locator(f"#{prefix}-library summary").click()
                                page.locator(f"#{prefix}-list").select_option(filename, force=True)
                                with page.expect_response(lambda response: urlsplit(response.url).path == endpoint):
                                    page.locator(f"#{prefix}-open").click()
                                page.get_by_role("button", name=node, exact=True).click()
                                direct = address(root, filename, "s2")
                                expect(page).to_have_url(direct)
                                editor = page.locator(f"#{root}-strip #{field}")
                                expect(editor).to_have_value(original)
                                editor.fill(draft)
                                open_menu_entry(page, "セッション")
                                expect(page).to_have_url(address("sessions", "main"))
                                page.go_back()
                                expect(editor).to_have_value(draft)
                                page.go_forward()
                                expect(page).to_have_url(address("sessions", "main"))
                                open_menu_entry(page, label)
                                expect(editor).to_have_value(draft)
                                page.get_by_role("button", name=re.compile(re.escape(filename) + "の列を表示$")).click()
                                expect(page).to_have_url(address(root, filename))
                                page.get_by_role("button", name=node, exact=True).click()
                                expect(editor).to_have_value(draft)

                                server.open_ui(page, direct)
                                expect(editor).to_have_value(original)
                                server.open_ui(page, address(root, filename, "s99"))
                                expect(page).to_have_url(address(root, filename))
                                requests.clear()
                                server.open_ui(page, address(root, "missing.json", "s2"))
                                expect(page).to_have_url(address(root))
                                self.assertFalse(any(urlsplit(url).path == endpoint for url in requests))

                        server.open_ui(page, base)
                        open_menu_entry(page, "ワークフロー", conversation=False)
                        page.get_by_role("button", name="状態 explore", exact=True).click()
                        page.locator("#flow-state-transitions button").click()
                        direct = address("workflow", "explore", "t1")
                        expect(page).to_have_url(direct)
                        transition = page.locator("#workflow-strip #transition-0-value")
                        transition.fill("7")
                        transition.press("Tab")
                        page.go_back()
                        expect(page).to_have_url(address("workflow", "explore"))
                        page.go_forward()
                        expect(transition).to_have_value("7")
                        open_menu_entry(page, "セッション")
                        open_menu_entry(page, "ワークフロー", conversation=False)
                        expect(page).to_have_url(direct)
                        expect(transition).to_have_value("7")
                        server.open_ui(page, direct)
                        expect(transition).to_have_value("2")
                        server.open_ui(page, address("workflow", "explore", "t99"))
                        expect(page).to_have_url(address("workflow", "explore"))
                        server.open_ui(page, address("workflow", "missing", "t1"))
                        expect(page).to_have_url(address("workflow"))
                        self.assertEqual(errors, [])
                    finally:
                        browser.close()
            finally:
                server.close()

    def test_browser_plan_graph_edits_native_steps_and_reloads(self):
        from playwright.sync_api import sync_playwright, expect
        with tempfile.TemporaryDirectory(prefix='hrns-browser-plan-ui-') as tmp:
            server=Server(tmp,[])
            try:
                with sync_playwright() as playwright:
                    browser=playwright.chromium.launch(executable_path=os.environ['HRNS_WEB_BROWSER'],headless=True)
                    try:
                        page=browser.new_page(viewport={'width':1280,'height':900})
                        errors=[];page.on('pageerror',lambda error:errors.append(str(error)))
                        server.open_ui(page, server.url.geturl())
                        open_menu_entry(page, 'ブラウザ手順', conversation=False)
                        page.get_by_role('button',name='新規ブラウザ手順',exact=True).click()
                        page.locator('#browser-path').fill('login.browser.json')
                        page.locator('#browser-action').fill('portal')
                        expect(page.locator('#browser-save')).to_be_in_viewport()
                        expect(page.locator('#browser-fields')).to_be_hidden()
                        page.get_by_role('button', name='操作 1 · 移動（navigate）', exact=True).click()
                        page.locator('#browser-url').fill('https://example.test/login')
                        expect(page.locator('#browser-dirty')).to_be_visible()
                        expect(page.locator('#browser-save')).to_have_class(re.compile(r"\bpm-btn-primary\b"))
                        open_menu_entry(page, "セッション")
                        expect(page.locator("#tab-browser")).to_contain_text("ブラウザ手順・未保存")
                        open_menu_entry(page, "ブラウザ手順")
                        expect(page.locator("#browser-url")).to_have_value("https://example.test/login")
                        page.get_by_role('button',name='操作を追加',exact=True).click()
                        page.locator('#browser-op').select_option('click')
                        page.locator('#browser-selector').fill('#submit')
                        page.locator('#browser-timeout').fill('250')
                        self.assertEqual(page.locator('#browser-nodes .pm-graph-node').count(),2)
                        page.get_by_role('button',name='セッションで使う',exact=True).click()
                        expect(page).to_have_url(re.compile(r"[&?]x=sessions\.main$"))
                        expect(page.locator('#prompt')).to_be_visible()
                        expect(page.locator('#prompt')).to_have_value(re.compile('login.browser.json'))
                        open_menu_entry(page, 'ブラウザ手順', conversation=False)
                        page.locator('#browser-save').click()
                        expect(page.locator('#browser-status')).to_contain_text('保存しました')
                        expect(page.locator('#browser-dirty')).to_be_hidden()
                        expect(page.locator('#browser-save')).not_to_have_class(re.compile(r"\bpm-btn-primary\b"))
                        expect(page.locator("#browser-menu-dirty")).to_be_hidden()
                        saved=server.api('/api/browser/plan?path=login.browser.json')['plan']
                        self.assertEqual(saved['steps'][1],{'op':'click','selector':'#submit','timeout_ms':250})
                        page.reload();open_menu_entry(page, 'ブラウザ手順', conversation=False)
                        page.locator('#browser-rows button').filter(has_text='login.browser.json').click()
                        expect(page.locator('#browser-nodes .pm-graph-node')).to_have_count(2)
                        page.get_by_role('button',name='セッションで使う',exact=True).click()
                        expect(page).to_have_url(re.compile(r"[&?]x=sessions\.main$"))
                        expect(page.locator('#prompt')).to_be_visible()
                        expect(page.locator('#prompt')).to_have_value(re.compile('login.browser.json'))
                        self.assertRegex(page.locator('#prompt').input_value(),r'plan_sha256 "[0-9a-f]{64}"')
                        self.assertEqual(errors,[])
                    finally:browser.close()
            finally:server.close()

    def test_saved_browser_plan_can_be_used_without_resaving_in_read_only_web(self):
        from playwright.sync_api import sync_playwright, expect
        with tempfile.TemporaryDirectory(prefix='hrns-browser-readonly-use-') as tmp:
            writer=Server(tmp,[])
            try:
                saved=writer.api('/api/browser/plan',{'path':'portal.browser.json',
                    'plan':{'action':'portal','steps':[{'op':'snapshot'}]},'sha256':None})
            finally:writer.close()
            source=Path(tmp)/'workspace/portal.browser.json'
            original=source.read_bytes()
            server=Server(tmp,[],extra=['--read-only'])
            try:
                with sync_playwright() as playwright:
                    browser=playwright.chromium.launch(executable_path=os.environ['HRNS_WEB_BROWSER'],headless=True)
                    try:
                        page=browser.new_page(viewport={'width':1280,'height':900})
                        errors=[];writes=[]
                        page.on('pageerror',lambda error:errors.append(str(error)))
                        page.on('request',lambda request:writes.append(request.url)
                            if request.method=='POST' and '/api/browser/plan' in request.url else None)
                        server.open_ui(page, server.url.geturl())
                        open_menu_entry(page, 'ブラウザ手順', conversation=False)
                        page.locator('#browser-rows button').filter(has_text='portal.browser.json').click()
                        expect(page.locator('#browser-nodes .pm-graph-node')).to_have_count(1)
                        page.get_by_role('button',name='セッションで使う',exact=True).click()
                        expect(page).to_have_url(re.compile(r"[&?]x=sessions\.main$"))
                        expect(page.locator('#prompt')).to_be_visible()
                        expect(page.locator('#prompt')).to_have_value(re.compile('portal.browser.json'))
                        self.assertIn(saved['sha256'],page.locator('#prompt').input_value())
                        self.assertEqual(writes,[])
                        self.assertEqual(source.read_bytes(),original)
                        self.assertEqual(errors,[])
                    finally:browser.close()
            finally:server.close()

    def test_fleet_displays_partial_agent_budget_outcome(self):
        from playwright.sync_api import sync_playwright, expect
        with tempfile.TemporaryDirectory(prefix='hrns-budget-browser-') as tmp:
            base=Path(tmp);queue=base/'queue';endpoint=base/'budget.sock'
            listener=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
            listener.bind(str(endpoint));listener.listen(4);listener.settimeout(.2)
            stop=threading.Event()
            def broker():
                while not stop.is_set():
                    try:connection,_=listener.accept()
                    except socket.timeout:continue
                    with connection:
                        def exact(size):
                            data=b''
                            while len(data)<size:
                                part=connection.recv(size-len(data))
                                if not part:raise RuntimeError('broker request truncated')
                                data+=part
                            return data
                        size=struct.unpack('>I',exact(4))[0]
                        self.assertEqual(json.loads(exact(size)),{'hrns_control':'budget_status'})
                        reply=json.dumps(dict(hrns_control='budget_status',requests_remaining=0,
                            token_threshold_remaining=0,estimated_total_tokens=False)).encode()
                        connection.sendall(struct.pack('>I',len(reply))+reply)
            worker=threading.Thread(target=broker,daemon=True);worker.start()
            server=None;daemon=None
            try:
                server=Server(tmp,None,extra=['--no-queue-autostart','--web-queue',str(queue)])
                job=base/'job.json';job.write_text(json.dumps(dict(id='budget',prompt='Do the task.')))
                submitted=subprocess.run([str(BIN),'queue',str(queue),'enqueue',str(job)],
                    capture_output=True,env={'PATH':'','HOME':str(base)},timeout=10)
                self.assertEqual(submitted.returncode,0,submitted.stderr)
                config=base/'config.json'
                config.write_text(json.dumps(dict(broker_socket=str(endpoint),max_requests=8,max_total_tokens=10000)))
                daemon=subprocess.Popen([str(BIN),'--daemon',str(queue),'--root',str(server.root),
                    '--config',str(config),'--daemon-wakes','1'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                    env={'PATH':'','HOME':str(base)})
                stdout,stderr=daemon.communicate(timeout=20)
                self.assertEqual(daemon.returncode,0,(stdout,stderr))
                with sync_playwright() as playwright:
                    browser=playwright.chromium.launch(executable_path=os.environ['HRNS_WEB_BROWSER'],headless=True)
                    try:
                        page=browser.new_page(viewport=dict(width=1400,height=900))
                        errors=[];page.on('pageerror',lambda error:errors.append(str(error)))
                        server.open_ui(page, server.url.geturl())
                        open_menu_entry(page, 'キュー', conversation=False)
                        expect(page.locator('#queue-table')).to_contain_text('不明')
                        page.locator('#queue-table button').first.click()
                        page.locator('#job-open-result').click()
                        expect(page.locator('#queue-result')).to_contain_text('quota_exhausted')
                        self.assertEqual(errors,[])
                    finally:browser.close()
            finally:
                if daemon is not None and daemon.poll() is None:
                    daemon.terminate();daemon.communicate(timeout=8)
                if server is not None:server.close()
                stop.set();worker.join(timeout=3);listener.close()

    def test_pipeline_edit_save_run_uses_selected_model_and_input(self):
        from playwright.sync_api import sync_playwright, expect
        with tempfile.TemporaryDirectory(prefix='hrns-pipeline-browser-') as tmp:
            base = Path(tmp)
            config = base/'config.json'
            config.write_text(json.dumps(dict(model='parent', elastic=dict(models=['parent', 'cheap']))))
            server = Server(tmp, [call('run_pipeline', dict(specification='pipeline.json')),
                call('emit', {}), finish(['out.txt']), dict(role='assistant', content='完了.')],
                extra=['--config', str(config), '--extensions', '+pipeline'])
            try:
                (server.root/'source.txt').write_text('edited input')
                (server.root/'emit.lua').write_text("""hrns.tool{name='emit',description='Write observed configuration and input',
parameters=hrns.object({},{}),run=function()
 host.write('out.txt',host.read('input.txt'))
 return {written=true}
end}""")
                (server.root/'pipeline.json').write_text(json.dumps(dict(id='demo',output_prefix='runs',steps=[
                    dict(id='one',objective='Emit observed configuration',preset='minimum',
                         plugins=['emit.lua'],outputs=['out.txt'])])))
                with sync_playwright() as playwright:
                    browser=playwright.chromium.launch(executable_path=os.environ['HRNS_WEB_BROWSER'],headless=True)
                    try:
                        page=browser.new_page(viewport=dict(width=1500,height=1000))
                        errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
                        server.open_ui(page, server.url.geturl())
                        open_menu_entry(page, 'パイプライン', conversation=False)
                        page.locator('#pipeline-rows button').filter(has_text='pipeline.json').click()
                        page.get_by_role('button', name='ステップ 1: one', exact=True).click()
                        expect(page.locator('#pipeline-step-id')).to_have_value('one')
                        allow_write = page.get_by_role('switch', name='ファイルの変更を許可')
                        expect(allow_write).to_have_attribute('aria-checked', 'true')
                        allow_write.press('Space')
                        expect(allow_write).to_have_attribute('aria-checked', 'false')
                        allow_write.click()
                        expect(allow_write).to_have_attribute('aria-checked', 'true')
                        expect(page.get_by_role('switch', name='選んだイメージでコマンドを許可')).to_be_disabled()
                        page.locator('#pipeline-model').fill('cheap')
                        page.get_by_text('入力、記憶、1 回の実行の上限',exact=True).click()
                        page.locator('#pipeline-input-add').click()
                        page.locator('#pipeline-inputs').get_by_role('textbox', name='受け取るファイル', exact=True).fill('source.txt')
                        page.locator('#pipeline-inputs').get_by_role('textbox', name='このステップでの名前', exact=True).fill('input.txt')
                        # Wait for 保存して実行 to submit the request before checking the worker.
                        with page.expect_response(lambda response: urlsplit(response.url).path == '/api/run',
                                                  timeout=RUN_START_MS):
                            page.get_by_role('button',name='保存して実行',exact=True).click()
                        self.assertEqual(server.done()['exit_code'],0, [(str(p.relative_to(server.root)),p.read_text()[:6000]) for p in server.root.rglob('*.json')]+[(str(server.directory/'web.stderr'),(server.directory/'web.stderr').read_text())])
                        rows=server.api('/api/fleet')['rows']
                        self.assertEqual(rows[0]['model'],'cheap')
                        report=server.root/rows[0]['report']
                        self.assertEqual((report.parent/'one/output-1').read_text(),'edited input')
                        self.assertEqual(errors,[])
                        (server.root/'unrelated').mkdir()
                        (server.root/'unrelated/report.json').write_text(json.dumps(dict(
                            kind='native_pipeline_v1',id='demo',specification=dict(path='other.json',document={}),
                            steps=[dict(id='one',status='failed')])) )
                        open_menu_entry(page, 'パイプライン', conversation=False)
                        page.locator('#pipeline-reports-refresh').click()
                        report_path=rows[0]['report']
                        expect(page.locator('#pipeline-report option')).to_have_count(2)
                        page.locator('#pipeline-report').select_option(report_path)
                        checkpoint_column = page.locator('#pipelines-strip > section').last
                        expect(checkpoint_column).to_contain_text('ステップの記録')
                        expect(checkpoint_column).to_contain_text('完了')
                        expect(page.locator('#pipeline-nodes')).to_contain_text('完了')
                        expect(page.locator('#pipeline-nodes')).to_contain_text('経路: cheap')
                        expect(page.locator('#pipeline-status')).to_have_text(re.compile(r'^保存しました。'))
                        expect(page.locator('#pipeline-report-status')).to_contain_text('保存したファイルと一致します')
                        saved=json.loads((server.root/'pipeline.json').read_text())
                        saved['steps'][0]['objective']='Changed after this run'
                        (server.root/'pipeline.json').write_text(json.dumps(saved))
                        page.locator('#pipeline-reports-refresh').click()
                        expect(page.locator('#pipeline-report-status')).to_contain_text('保存したファイルと異なる')
                        checkpoint=json.loads(report.read_text())
                        checkpoint['steps'][0]['status']='running'
                        report.write_text(json.dumps(checkpoint))
                        page.locator('#pipeline-reports-refresh').click()
                        expect(page.locator('#pipeline-nodes')).to_contain_text('不明 · 最後の記録は実行中')
                        expect(checkpoint_column).to_contain_text('最後の記録は実行中です')
                        self.assertEqual(errors,[])
                        page.screenshot(path='/tmp/hrns-pipeline-editor.png',full_page=True)
                    finally:
                        browser.close()
            finally:
                server.close()

    def test_fleet_distinguishes_plans_and_reported_worker_measurements(self):
        from playwright.sync_api import sync_playwright, expect
        with tempfile.TemporaryDirectory(prefix='hrns-fleet-browser-',dir='/tmp') as tmp:
            server=Server(tmp, [])
            try:
                (server.root/'report.json').write_text(json.dumps(dict(kind='native_pipeline_v1',id='demo',steps=[
                    dict(id='waiting',status='pending',requested=dict(preset='minimum',remote='pi',model='cheap')),
                    dict(id='observed',status='completed',deployment=dict(preset='minimum',remote='pi',requested_model='cheap'),
                         model_receipt=dict(requests=2,tokens=14,unaccounted_requests=1,
                                            requested_models=['cheap','cheap'],requested_models_complete=True),
                         remote_receipt=dict(memory_available=True,peaks_bytes=dict(VmHWM=5242880),wall_seconds=1.25)),
                    dict(id='interrupted',status='running',requested=dict(preset='standard',inherits_model=True))])))
                with sync_playwright() as playwright:
                    browser=playwright.chromium.launch(executable_path=os.environ['HRNS_WEB_BROWSER'],headless=True)
                    try:
                        page=browser.new_page(viewport=dict(width=1500,height=900))
                        errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
                        server.open_ui(page, server.url.geturl())
                        open_menu_entry(page, 'キュー', conversation=False)
                        rows=page.locator('#fleet-table > li')
                        expect(rows).to_have_count(3)
                        def facts(index):
                            rows.nth(index).locator('button').click()
                            column = page.locator('#queue-strip > section').last
                            expect(column.locator('.pm-shell-title')).to_have_text('ステップの記録')
                            return column
                        def value(column, label):
                            return column.locator('.pm-prop').filter(
                                has=page.get_by_text(label, exact=True)).locator('dd')
                        planned = facts(0)
                        expect(value(planned, '実行先')).to_have_text('native-ssh · pi（予定）')
                        expect(value(planned, 'モデル')).to_have_text('cheap（予定）')
                        expect(value(planned, '親が指定した経路')).to_have_text('予定')
                        expect(value(planned, 'ワーカーの最大メモリ')).to_have_text('未計測')
                        expect(value(planned, 'ワーカーの実行時間')).to_have_text('未計測')
                        measured = facts(1)
                        expect(value(measured, '親が指定した経路')).to_have_text('cheap → cheap')
                        expect(value(measured, 'トークン')).to_have_text('0.000014M トークン · 未集計 1 リクエスト')
                        expect(value(measured, 'ワーカーの最大メモリ')).to_have_text('5,242,880 バイト')
                        expect(value(measured, 'ワーカーの実行時間')).to_have_text('1.25 秒')
                        interrupted = facts(2)
                        expect(interrupted).to_contain_text('最後の記録は実行中です')
                        expect(value(interrupted, 'モデル')).to_have_text('親のモデル（予定）')
                        expect(value(interrupted, '親が指定した経路')).to_have_text('予定')
                        self.assertEqual(errors,[])
                        page.screenshot(path='/tmp/hrns-fleet-observability.png',full_page=True)
                    finally:
                        browser.close()
            finally:
                server.close()

    def test_pipeline_queue_snapshot_runs_after_browser_closes(self):
        from playwright.sync_api import sync_playwright, expect
        with tempfile.TemporaryDirectory(prefix='hrns-pipeline-queue-browser-') as tmp:
            base=Path(tmp);queue=base/'queue'
            messages=[call('write',dict(path='out.txt',content='queued child output')),finish(['out.txt'])]
            modules=['--extensions','+flow,+pipeline']
            server=Server(tmp,messages,extra=[*modules,'--no-queue-autostart', '--web-queue',str(queue)])
            daemon=None
            try:
                spec=dict(id='queued',output_prefix='runs',steps=[dict(id='one',objective='Original task',preset='minimum',outputs=['out.txt'])])
                (server.root/'pipeline.json').write_text(json.dumps(spec))
                with sync_playwright() as playwright:
                    browser=playwright.chromium.launch(executable_path=os.environ['HRNS_WEB_BROWSER'],headless=True)
                    try:
                        page=browser.new_page()
                        server.open_ui(page, server.url.geturl())
                        open_menu_entry(page, 'パイプライン', conversation=False)
                        page.locator('#pipeline-rows button').filter(has_text='pipeline.json').click()
                        page.get_by_role('button', name='ステップ 1: one', exact=True).click()
                        expect(page.locator('#pipeline-step-id')).to_have_value('one')
                        with page.expect_response(lambda response: urlsplit(response.url).path == '/api/pipeline/queue'):
                            page.get_by_role('button',name='保存してキューへ',exact=True).click()
                        expect(page.locator('#queue-result')).to_contain_text('待機中')
                        job=page.locator('#pipeline-queue').get_attribute('data-job-id')
                        snapshot='pipeline-jobs/'+job+'.json'
                        frozen=json.loads((server.root/snapshot).read_text())
                        spec['steps'][0]['outputs']=['changed.txt']
                        (server.root/'pipeline.json').write_text(json.dumps(spec))
                        self.assertEqual(frozen['steps'][0]['outputs'],['out.txt'])
                        page.close()
                        server.close()
                        flow_path=next(base.glob('.local/share/hrns-ui/*/flow.json')).resolve()
                        daemon=subprocess.Popen([str(BIN),'--daemon',str(queue),'--root',str(server.root),*modules,'--fixture',str(server.fixture),'--flow',str(flow_path)],
                            stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=dict(PATH='',HOME=str(base)))
                        server=Server(tmp,messages,extra=[*modules,'--no-queue-autostart', '--web-queue',str(queue)])
                        page=browser.new_page()
                        server.open_ui(page, server.url.geturl())
                        open_menu_entry(page, 'キュー', conversation=False)
                        page.get_by_text('エージェントの生成・ID でジョブを開く', exact=True).click()
                        page.locator('#queue-find').fill(job)
                        page.locator('#queue-lookup').get_by_role('button',name='結果を開く',exact=True).click()
                        page.locator('#queue-result summary').click()
                        expect(page.locator('#queue-result details pre')).to_contain_text('native_pipeline_start_job_v1',timeout=15000)
                        expect(page.locator('#queue-result .pm-prop').filter(
                            has=page.get_by_text('パイプラインの結果', exact=True)).locator('dd')).to_have_text('完了',timeout=15000)
                        row=next(row for row in server.api('/api/fleet')['rows'] if row['specification_path']==snapshot)
                        self.assertEqual(row['status'],'completed')
                        self.assertTrue(row['specification_matches'])
                        report=server.root/row['report']
                        self.assertEqual((report.parent/'one/output-1').read_text(),'queued child output')
                    finally:browser.close()
            finally:
                if daemon is not None:
                    daemon.terminate();daemon.communicate(timeout=12)
                server.close()

    def test_browser_previews_queued_builder_and_observes_declared_deployment(self):
        from playwright.sync_api import sync_playwright, expect
        with tempfile.TemporaryDirectory(prefix='hrns-builder-queue-browser-') as tmp:
            base=Path(tmp);queue=base/'queue'
            source="hrns.tool{name='produce',description='Produce',parameters=hrns.object({},{}),run=function() host.write('out.txt','web deployed');return 'saved' end}"
            messages=[dict(role='assistant',content='```lua\n'+source+'\n```'),
                call('produce',{}),finish(['out.txt']),call('produce',{}),finish(['out.txt'])]
            modules=['--extensions','+flow,+pipeline,+builder']
            server=Server(tmp,messages,extra=[*modules,'--no-queue-autostart', '--web-queue',str(queue)])
            daemon=None
            try:
                pipeline=dict(id='deployed',output_prefix='deployments',steps=[
                    dict(id='produce',objective='Use produce and finish.',preset='minimum',plugins=[],outputs=['out.txt'])])
                spec=dict(objective='Generate a produce tool.',rounds=1,output_prefix='training',
                    child_max_requests=2,cases=[dict(objective='Use produce and finish.',
                        outputs=[dict(path='out.txt',expected='web deployed')])],
                    deployment=dict(specification='pipeline.json',step='produce'))
                (server.root/'pipeline.json').write_text(json.dumps(pipeline))
                (server.root/'builder.json').write_text(json.dumps(spec))
                with sync_playwright() as playwright:
                    browser=playwright.chromium.launch(executable_path=os.environ['HRNS_WEB_BROWSER'],headless=True)
                    try:
                        page=browser.new_page(viewport=dict(width=1400,height=950))
                        errors=[];page.on('pageerror',lambda error:errors.append(str(error)))
                        server.open_ui(page, server.url.geturl())
                        open_menu_entry(page, 'キュー', conversation=False)
                        page.get_by_text('エージェントの生成・ID でジョブを開く', exact=True).click()
                        page.locator('#queue-build').click()
                        expect(page).to_have_url(re.compile(r'[&?]x=queue\.build$'))
                        expect(page.locator('#harness-queue-path')).to_have_accessible_name(
                            '生成の指示ファイル（JSON）の名前')
                        page.locator('#harness-queue-path').fill('builder.json')
                        invalid=dict(spec,deployment=dict(specification='pipeline.json',step='absent'))
                        (server.root/'builder.json').write_text(json.dumps(invalid))
                        page.get_by_role('button',name='内容を確認する',exact=True).click()
                        expect(page.locator('#harness-preview-result')).to_contain_text('deployment target step must occur exactly once')
                        expect(page.locator('#harness-submit')).to_be_disabled()
                        invalid=dict(spec,cases=[dict(objective='Use produce and finish.',outputs=[dict(path='out.txt')])])
                        (server.root/'builder.json').write_text(json.dumps(invalid))
                        page.get_by_role('button',name='内容を確認する',exact=True).click()
                        expect(page.locator('#harness-preview-result')).to_contain_text('exactly one expected text')
                        expect(page.locator('#harness-submit')).to_be_disabled()
                        self.assertFalse((server.root/'harness-jobs').exists())
                        self.assertEqual(server.api('/api/queue')['jobs'],[])
                        (server.root/'builder.json').write_text(json.dumps(spec))
                        page.get_by_role('button',name='内容を確認する',exact=True).click()
                        expect(page.locator('#harness-preview-result')).to_contain_text('pipeline.json · ステップ produce')
                        changed=dict(spec,objective='Changed after preview')
                        (server.root/'builder.json').write_text(json.dumps(changed))
                        page.get_by_role('button',name='生成をキューに渡す',exact=True).click()
                        expect(page.locator('#harness-preview-result')).to_contain_text('changed since preview')
                        self.assertEqual(server.api('/api/queue')['jobs'],[])
                        page.get_by_role('button',name='内容を確認する',exact=True).click()
                        expect(page.locator('#harness-preview-result')).to_contain_text('Changed after preview')
                        page.get_by_role('button',name='生成をキューに渡す',exact=True).click()
                        expect(page.locator('#queue-message')).to_contain_text('保存した生成の指示ファイル（JSON）: harness-jobs/')
                        job=page.locator('#harness-submit').get_attribute('data-job-id')
                        self.assertEqual(json.loads((server.root/('harness-jobs/'+job+'.json')).read_text()),changed)
                        self.assertEqual(errors,[])
                        page.close();server.close()
                        flow_path=next(base.glob('.local/share/hrns-ui/*/flow.json')).resolve()
                        daemon=subprocess.Popen([str(BIN),'--daemon',str(queue),'--root',str(server.root),*modules,'--fixture',str(server.fixture),'--flow',str(flow_path)],
                            stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=dict(PATH='',HOME=str(base)))
                        server=Server(tmp,messages,extra=[*modules,'--no-queue-autostart', '--web-queue',str(queue)])
                        page=browser.new_page()
                        server.open_ui(page, server.url.geturl())
                        open_menu_entry(page, 'キュー', conversation=False)
                        page.get_by_text('エージェントの生成・ID でジョブを開く', exact=True).click()
                        page.locator('#queue-find').fill(job)
                        page.locator('#queue-lookup').get_by_role('button',name='結果を開く',exact=True).click()
                        expect(page.locator('#queue-result .pm-prop').filter(
                            has=page.get_by_text('デプロイ', exact=True)).locator('dd')).to_have_text('完了',timeout=20000)
                        expect(page.locator('#queue-result')).to_contain_text('デプロイの記録',timeout=20000)
                        result=server.api('/api/queue/result?id='+job)
                        self.assertIs(result['harness_accepted'],True)
                        report=json.loads((server.root/result['harness_deployment_report']).read_text())
                        self.assertEqual(report['status'],'completed')
                        self.assertEqual((server.root/report['run']/'produce'/'output-1').read_text(),'web deployed')
                        self.assertEqual(errors,[])
                    finally:browser.close()
            finally:
                if daemon is not None:
                    daemon.terminate();daemon.communicate(timeout=12)
                server.close()

    def test_queue_job_observe_response_and_open_conversation(self):
        from playwright.sync_api import sync_playwright, expect
        with tempfile.TemporaryDirectory(prefix="hrns-queue-browser-", dir="/tmp") as tmp:
            base = Path(tmp)
            queue = base / "queue"
            messages = [call("write", {"path": "queue-browser.txt", "content": "from browser queue"}),
                        {"role": "assistant", "content": "**Queue browser response.**"}]
            server = Server(tmp, messages, extra=["--no-queue-autostart", "--web-queue", str(queue)])
            daemon = None
            try:
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(executable_path=os.environ["HRNS_WEB_BROWSER"], headless=True)
                    try:
                        page = browser.new_page(viewport={"width": 1280, "height": 900})
                        errors = []
                        page.on("pageerror", lambda error: errors.append(str(error)))
                        server.open_ui(page, server.url.geturl())
                        open_menu_entry(page, "キュー", conversation=False)
                        expect(page.locator("#queue-status")).to_contain_text("停止中")
                        expect(page.locator("#queue-empty")).to_have_text("ジョブはまだありません。")
                        page.get_by_role("button", name="仕事を渡す", exact=True).click()
                        expect(page).to_have_url(re.compile(r"[&?]x=queue\.new$"))
                        page.locator("#queue-form summary").click()
                        page.locator("#queue-id").fill("browser-job")
                        page.locator("#queue-prompt").fill("Create queue-browser.txt")
                        page.get_by_role("button", name="キューに渡す", exact=True).click()
                        expect(page).to_have_url(re.compile(r"[&?]x=queue\.browser-job$"))
                        expect(page.locator("#queue-message")).to_contain_text("browser-job をキューに渡しました")
                        expect(page.locator("#queue-table")).to_contain_text("待機中")
                        expect(page.locator("#queue-table [data-job=browser-job]")).to_contain_text("未計測")
                        # The documented manual daemon command has no --flow;
                        # it must attach to Web's implicit workflow itself.
                        daemon = subprocess.Popen([str(BIN), "--daemon", str(queue), "--root", str(server.root), "--fixture", str(server.fixture)],
                                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                                  env={"PATH": "", "HOME": str(base)})
                        page.locator("#job-open-result").click()
                        expect(page.locator("#queue-result")).to_contain_text("Queue browser response.", timeout=15000)
                        expect(page.locator("#queue-result strong")).to_have_text("Queue browser response.")
                        expect(page.locator("#queue-table")).to_contain_text("完了")
                        expect(page.locator("#queue-table [data-job=browser-job]")).to_contain_text("2 リクエスト")
                        expect(page.locator("#queue-table [data-job=browser-job]")).to_contain_text(re.compile(r"(約\s)?[0-9.,]+M\sトークン"))
                        expect(page.locator("#queue-result")).to_contain_text("2 リクエスト")
                        expect(page.locator("#queue-status")).to_contain_text("稼働中")
                        expect(page.locator("#queue-usage")).to_contain_text("1 件")
                        expect(page.locator("#queue-usage")).to_contain_text("請求額は含みません")
                        self.assertEqual((server.root / "queue-browser.txt").read_text(), "from browser queue")
                        page.screenshot(path="/tmp/hrns-native-web-queue.png", full_page=True)
                        page.get_by_role("button", name="セッションを開く", exact=True).click()
                        expect(page).to_have_url(re.compile(r"[&?]x=sessions\.[A-Za-z0-9_-]+$"))
                        expect(page.locator("#log")).to_be_visible()
                        expect(page.locator("#log")).to_contain_text("Queue browser response.", timeout=10000)
                        daemon.terminate()
                        daemon.communicate(timeout=8)
                        daemon = None
                        for job_id in ("failed-job", "interrupted"):
                            server.api("/api/queue/enqueue", {"id": job_id, "prompt": "task"})
                        record = queue / ".hrns/queue.record"
                        state = json.loads(record.read_text())
                        jobs = {job["id"]: job for job in state["jobs"]}
                        jobs["failed-job"].update(status="failed", reason="fixture failed")
                        jobs["interrupted"]["status"] = "running"
                        record.write_text(json.dumps(state))
                        server.open_ui(page, server.url.geturl() + "?x=queue")
                        for job_id, status in (("browser-job", "✓ 完了"), ("failed-job", "× 失敗"),
                                               ("interrupted", "? 不明")):
                            row = page.locator(f"#queue-table [data-job={job_id}]")
                            expect(row).to_contain_text(status)
                            if job_id == "browser-job":
                                expect(row).to_contain_text("2 リクエスト")
                                expect(row).to_contain_text(re.compile(r"[\d.,]+M\sトークン"))
                            else:
                                expect(row).to_contain_text("未計測")
                        unknown = page.locator("#queue-table [data-job=interrupted]")
                        expect(unknown).to_contain_text(
                            "親の稼働が確認できないため、結果を確認できていません。ジョブの結果を確認してください。")
                        unknown.get_by_role("button").click()
                        expect(page.locator("#queue-job-summary")).to_contain_text("? 不明")
                        expect(page.locator("#queue-job-summary")).to_contain_text("未計測")
                        self.assertEqual(errors, [])
                    finally:
                        browser.close()
            finally:
                if daemon is not None:
                    daemon.terminate()
                    try: daemon.communicate(timeout=8)
                    except subprocess.TimeoutExpired:
                        daemon.kill(); daemon.communicate(timeout=3)
                server.close()

    def test_workflow_checks_latest_run_after_model_change(self):
        from playwright.sync_api import sync_playwright, expect

        with tempfile.TemporaryDirectory(prefix="hrns-web-workflow-tools-") as tmp:
            server = Server(tmp, [{"role": "assistant", "content": "Recorded."}],
                            extra=["--model", "recorded-model", "--extensions", "none"])
            try:
                server.api("/api/run", {"session": "recorded", "prompt": "Record available operations."})
                self.assertEqual(server.done()["exit_code"], 0)
                events = server.api("/api/events?session=recorded")["events"]
                start = next(row.get("event", row) for row in events if row.get("event", row)["type"] == "run_start")
                names = [tool["function"]["name"] for tool in start["tools"]]
                self.assertIn("read", names)
                self.assertNotIn("list", names)
                self.assertNotIn("search", names)
                self.assertGreater(start["recorded_at_ms"], 0)
            finally:
                server.close()
            flow = Path(tmp) / "flow.json"
            flow.write_text(json.dumps({
                "version": 1, "name": "Fixture", "start": "explore",
                "states": {"explore": {"label": "調査", "tools": ["read", "list", "search"]}},
                "transitions": [],
            }))
            flow.chmod(0o600)
            server = Server(tmp, [], extra=["--model", "current-model", "--extensions", "+flow",
                                            "--flow", str(flow)])
            try:
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(
                        executable_path=os.environ["HRNS_WEB_BROWSER"], headless=True)
                    try:
                        page = browser.new_page(viewport={"width": 1500, "height": 950})
                        server.open_ui(page, server.url.geturl() + "?x=workflow.explore")
                        tools = page.locator("#flow-tools")
                        expect(tools).to_have_value("read\nlist\nsearch")
                        status = page.locator("#flow-tool-status")
                        expect(status).to_contain_text("直近の実行（recorded）で使えた操作にないもの: list、search")
                        expect(status).to_contain_text("使えた操作はその実行の条件によって決まります。")
                        tools.fill("read\nmissing_fixture_operation")
                        expect(status).to_contain_text("直近の実行（recorded）で使えた操作にないもの: missing_fixture_operation")
                        tools.fill("read")
                        expect(status).to_contain_text(f"直近の実行（recorded）で使えた操作 {len(names)} 件")
                    finally:
                        browser.close()
            finally:
                server.close()

    def test_edit_render_save_and_execute_workflow_in_browser(self):
        from playwright.sync_api import sync_playwright, expect
        with tempfile.TemporaryDirectory(prefix="hrns-browser-") as tmp:
            server = Server(tmp, [call("write", {"path": "browser.txt", "content": "from browser"}),
                                  {"role": "assistant", "content": "Saved browser.txt."}],
                            extra=["--extensions", "+flow"])
            try:
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(executable_path=os.environ["HRNS_WEB_BROWSER"], headless=True)
                    try:
                        page = browser.new_page(viewport={"width": 1280, "height": 900})
                        errors = []
                        page.on("pageerror", lambda error: errors.append(str(error)))
                        server.open_ui(page, server.url.geturl())
                        open_menu_entry(page, "ワークフロー", conversation=False)
                        node_rect = page.locator('[data-state="explore"] rect')
                        expect(node_rect).to_have_css("border-radius", "0px")
                        expect(page.locator("#flow-transition-reason")).to_be_visible()
                        expect(page.locator("#flow-transition-reason")).to_have_text("先に状態を 2 件以上作ります。")
                        self.assertTrue(node_rect.evaluate("""node => {
                            const graph = node.ownerSVGElement.getBoundingClientRect();
                            const rect = node.getBoundingClientRect();
                            return Math.abs(rect.x - graph.x - 16) <= 1 && Math.abs(rect.y - graph.y - 16) <= 1;
                        }"""))
                        # SVG resolves two auto radii to zero.
                        for radius in ("rx", "ry"):
                            self.assertIn(node_rect.evaluate("(rect, radius) => getComputedStyle(rect)[radius]", radius),
                                          ("auto", "0", "0px"))
                        page.locator('[data-state="explore"]').click()
                        expect(page.locator("#flow-dirty")).to_be_hidden()
                        expect(page.locator("#flow-svg")).to_be_in_viewport()
                        expect(page.locator("#flow-tools")).to_be_in_viewport()
                        page.locator("#flow-tools").fill("write\nexec")
                        expect(page.locator("#flow-dirty")).to_be_visible()
                        expect(page.locator("#flow-row-dirty")).to_be_visible()
                        page.locator("#flow-note").fill("Preserve ]==] 日本語 in the saved workflow")
                        page.get_by_role("button", name="状態を追加", exact=True).click()
                        state = page.locator('[data-state="state1"]')
                        state.scroll_into_view_if_needed()
                        box = state.bounding_box()
                        page.mouse.move(box["x"] + 20, box["y"] + 20)
                        page.mouse.down()
                        page.mouse.move(box["x"] + 100, box["y"] + 50, steps=5)
                        page.mouse.up()
                        page.get_by_role("button", name="遷移を追加", exact=True).click()
                        page.locator("#transition-0-value").fill("1")
                        page.locator("#transition-0-value").press("Tab")
                        with page.expect_response(lambda response: urlsplit(response.url).path == "/api/flow"
                                                  and response.request.method == "POST"):
                            page.get_by_role("button", name="保存", exact=True).click()
                        expect(page.locator("#flow-status")).to_have_text(re.compile(r"^保存しました。"))
                        expect(page.locator("#flow-dirty")).to_be_hidden()
                        expect(page.locator("#flow-row-dirty")).to_be_hidden()
                        saved = server.api("/api/flow")["flow"]
                        self.assertEqual(saved["states"]["explore"]["note"], "Preserve ]==] 日本語 in the saved workflow")
                        self.assertEqual((saved["states"]["explore"]["x"], saved["states"]["explore"]["y"]), (80, 80))
                        self.assertEqual(saved["transitions"][0]["when"], {"after_turns": 1})
                        self.assertGreater(saved["states"]["state1"]["x"], 340)
                        self.assertEqual(page.locator(".pm-graph-node").count(), 2)
                        self.assertEqual(page.locator("#flow-svg .pm-graph-edge").count(), 1)
                        open_menu_entry(page, "セッション")
                        page.locator("#prompt").fill("Create browser.txt")
                        page.get_by_role("button", name="送信", exact=True).click()
                        open_menu_entry(page, "パイプライン")
                        expect(page.locator("#invocation-bar #status")).to_have_text("実行中の仕事なし", timeout=15000)
                        self.assertEqual(server.done()["exit_code"], 0)
                        expect(page).to_have_url(re.compile(r"[&?]x=pipelines$"))
                        open_menu_entry(page, "セッション")
                        self.assertEqual((server.root / "browser.txt").read_text(), "from browser")
                        expect(page.locator("#gauge")).to_have_text(re.compile(r"約\s[\d.,]+M\sトークン"))
                        open_menu_entry(page, "ワークフロー", conversation=False)
                        page.wait_for_selector('[data-state="state1"].pm-graph-current')
                        page.screenshot(path="/tmp/hrns-native-web-workflow.png", full_page=True)
                        response=page.reload()
                        self.assertEqual(response.status,200,(page.url,page.content()))
                        open_menu_entry(page, "ワークフロー", conversation=False)
                        page.wait_for_selector('[data-state="state1"]')
                        self.assertEqual(page.locator("#flow-svg .pm-graph-edge").count(), 1)
                        open_menu_entry(page, "キュー", conversation=False)
                        expect(page.locator("#queue-empty")).to_be_visible()
                        expect(page.locator("#fleet-section")).to_be_hidden()
                        expect(page.locator("#fleet-status")).to_have_text(re.compile(r"^パイプラインの結果はまだありません"))
                        self.assertEqual(errors, [])
                    finally:
                        browser.close()
            finally:
                server.close()


if __name__ == "__main__":
    unittest.main()
