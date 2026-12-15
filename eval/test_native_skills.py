"""Offline acceptance for Agent Skills in the native TUI and embedded Web UI."""
import base64
import gzip
import json
import os
from pathlib import Path
import re
import sys
import subprocess
import tempfile
import time
import unittest

from native_tui.driver import BIN, Terminal
from test_native_replan_request_shape import PLUGIN
from test_native_web import ROOT, Server, user_mcp_config


REPLY = "Skill fixture completed."
FIXTURE = [{"role": "assistant", "content": REPLY}]
CHANGELOG_DESCRIPTION = "Draft a changelog."
MANUAL_DESCRIPTION = "Check a release."


def write_skill(base, name, description, manual=False):
    directory = base / ".agents" / "skills" / name
    directory.mkdir(parents=True)
    invocation = "disable-model-invocation: true\n" if manual else ""
    (directory / "SKILL.md").write_text(
        f'---\nname: {name}\ndescription: "{description}"\n{invocation}---\n{description}\n'
    )


class NativeSkillsTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory(
            prefix="hrns-skills-", dir="/tmp"
        ))).resolve()
        self.root = self.home / "workspace"
        write_skill(self.root, "changelog", CHANGELOG_DESCRIPTION)
        write_skill(self.root, "broken", "")
        write_skill(self.home, "manual-check", MANUAL_DESCRIPTION, manual=True)
        self.fixture = self.home / "fixture.json"
        self.fixture.write_text(json.dumps(FIXTURE))
        self.plugin = self.home / "capture.lua"
        self.plugin.write_text(PLUGIN)

    def terminal(self, capture=False):
        extra = ("--plugin", str(self.plugin)) if capture else ()
        terminal = Terminal(self.root, self.fixture, extra_args=extra, home=self.home)
        self.addCleanup(terminal.close)
        terminal.wait("| C:")
        return terminal

    def server(self, capture=False):
        extra = ("--plugin", str(self.plugin)) if capture else ()
        server = Server(self.home, FIXTURE, extra, binary=BIN)
        self.addCleanup(server.close)
        return server

    def submitted_user_message(self):
        request = json.loads((self.root / "request-shape.json").read_text())
        return next(message["content"] for message in reversed(request["messages"])
                    if message["role"] == "user")

    def test_tui_tab_completes_shorthand_and_skill_argument(self):
        terminal = self.terminal()
        for prefix, completion in [("/cha", "/changelog "), ("/skill m", "/skill manual-check ")]:
            with self.subTest(prefix=prefix):
                terminal.send("\x15" + prefix + "\t" + "probe")
                terminal.wait_wrapped("> " + completion + "probe")
                self.assertIn("> " + completion + "probe", terminal.screen())

    def test_tui_skills_lists_manual_skill_and_broken_skill_diagnostic(self):
        terminal = self.terminal()
        terminal.send("/skills\r")
        for label in ("changelog", "manual-check [手動のみ]",
                      "missing_description · .agents/skills/broken/SKILL.md"):
            terminal.wait_wrapped(label)

    def test_tui_manual_shorthand_activates_and_preserves_typed_request(self):
        terminal = self.terminal(capture=True)
        prompt = "/manual-check check release"
        terminal.send(prompt + "\r")
        terminal.wait_wrapped(REPLY, seconds=20)
        terminal.wait("終了 0")
        terminal.wait_wrapped("› " + prompt)
        with self.subTest(observation="journal"):
            events = [json.loads(line) for line in
                      (self.root / ".hrns" / "main.jsonl").read_text().splitlines()]
            self.assertEqual([row["text"] for row in events if row["type"] == "user"], [prompt])
        with self.subTest(observation="fixture request"):
            message = self.submitted_user_message()
            self.assertIn('<skill_content name="manual-check">', message)
            self.assertIn("User request: check release", message)
        with self.subTest(observation="active skill"):
            terminal.send("/skills\r")
            terminal.wait_wrapped("manual-check [手動のみ] [有効]")
        with self.subTest(observation="scrollback"):
            terminal.send("\x1b")
            terminal.send("/quit\r")
            terminal.wait("あなた: " + prompt)
            self.assertEqual(terminal.finish(), 0)

    def test_tui_mcp_shorthand_displays_approval_then_activates(self):
        fixture = ROOT / "eval/fixtures/mcp_skills_server.py"
        user_mcp_config(self.home).write_text(json.dumps({"mcpServers": {"fixture": {
            "command": sys.executable,
            "args": [str(fixture), "--scratch", str(self.home), "--scale-skills", "1"],
        }}}))
        terminal = Terminal(self.root, self.fixture, home=self.home, access="full",
                            extensions="+skills,+mcp_servers")
        self.addCleanup(terminal.close)
        terminal.wait("| C:")
        terminal.send("/fixture:skill-0 apply the instructions\r")
        terminal.wait_wrapped("MCP スキルの承認", seconds=15)
        terminal.wait_wrapped("SKILL.md")
        self.assertRegex(terminal.screen(), r"SHA-256 [a-f0-9]{64}")
        log = self.home / "requests.jsonl"
        self.assertNotIn('"resources/read"', log.read_text())
        time.sleep(.55)
        terminal.send("1")
        terminal.wait_wrapped(REPLY, seconds=15)
        self.assertIn('"resources/read"', log.read_text())
        terminal.send("/skills\r")
        terminal.wait_wrapped("fixture:skill-0 [有効]")

    def test_tui_mcp_skill_answer_is_stale_after_switching_sessions(self):
        fixture = ROOT / "eval/fixtures/mcp_skills_server.py"
        user_mcp_config(self.home).write_text(json.dumps({"mcpServers": {"fixture": {
            "command": sys.executable,
            "args": [str(fixture), "--scratch", str(self.home), "--scale-skills", "1"],
        }}}))
        terminal = Terminal(self.root, self.fixture, home=self.home, access="full",
                            extensions="+skills,+mcp_servers")
        self.addCleanup(terminal.close)
        terminal.wait("| C:")
        terminal.send("/skill fixture:skill-0 apply the instructions\r")
        terminal.wait_wrapped("MCP スキルの承認", seconds=15)
        time.sleep(.55)
        terminal.send("\x1b")
        terminal.wait_wrapped("approval declined or expired")
        terminal.wait("待機")
        terminal.send("/session other\r")
        terminal.wait_wrapped("セッション: other")
        terminal.send("/session main\r")
        terminal.wait_wrapped("セッション: main")
        terminal.send("2")
        terminal.wait_wrapped("> 2")
        self.assertNotIn('"resources/read"', (self.home / "requests.jsonl").read_text())
        snapshot = json.loads((self.root / ".hrns" / "main.json").read_text())
        self.assertEqual(snapshot["skills"]["pins"], [])
        self.assertNotIn("Fixture body.", json.dumps(snapshot["messages"]))
        listed = subprocess.check_output(
            [str(BIN), "approvals", "list", "--root", str(self.root), "--json"],
            env={"HOME": str(self.home)}, text=True)
        self.assertEqual(json.loads(listed), [])

    def test_tui_unknown_skill_keeps_the_draft(self):
        terminal = self.terminal()
        terminal.send("/skill nope\r")
        terminal.wait_wrapped("スキル「nope」が見つかりません。")
        terminal.wait_wrapped("> /skill nope")

    def test_web_skill_commands_and_view(self):
        server = self.server()
        commands = {row["name"]: row for row in server.api("/api/commands?session=main")}
        self.assertTrue(
            {"/skills", "/skill", "/changelog", "/manual-check", "/skill manual-check"} <= commands.keys(),
            sorted(commands),
        )
        self.assertIs(commands["/skill manual-check"]["skill_argument"], True)
        self.assertIs(commands["/skill manual-check"]["takes_argument"], True)

        view = server.api("/api/conversation-view?type=skills&session=main")
        self.assertEqual({key: view[key] for key in ("enabled", "reason", "session", "page", "pages")},
                         {"enabled": True, "reason": None, "session": "main", "page": 1, "pages": 1})
        for scope, path, present in [("user", "~/.local/share/hrns/skills", False),
                                     ("user", "~/.agents/skills", True),
                                     ("project", ".agents/skills", True)]:
            self.assertIn({"scope": scope, "path": path, "present": present}, view["roots"])
        self.assertCountEqual(view["skills"], [
            {"name": name, "description": description, "scope": scope, "model_invocable": model,
             "in_session": True, "active": False, "display_path": f"{base}.agents/skills/{name}/SKILL.md",
             "license": None, "compatibility": None, "allowed_tools": [], "metadata": {}}
            for name, description, scope, model, base in [
                ("changelog", CHANGELOG_DESCRIPTION, "project", True, ""),
                ("manual-check", MANUAL_DESCRIPTION, "user", False, "~/"),
            ]
        ])
        diagnostic, = view["diagnostics"]
        self.assertEqual({key: value for key, value in diagnostic.items() if key != "message"}, {
            "level": "error", "code": "missing_description", "path": ".agents/skills/broken/SKILL.md",
            "skill": "broken",
        })
        self.assertIsInstance(diagnostic["message"], str)
        self.assertTrue(diagnostic["message"])
        result = server.api("/api/input", {"session": "main", "text": "/skills"})
        self.assertEqual(result["effects"], [{"kind": "view", "view": {"type": "skills", "data": view}}])

    def test_web_shorthand_delivers_skill_and_marks_it_active(self):
        server = self.server(capture=True)
        server.api("/api/input", {"session": "main", "text": "/changelog v0.2"})
        self.assertEqual(server.done()["exit_code"], 0)
        with self.subTest(observation="fixture request"):
            message = self.submitted_user_message()
            self.assertIn('<skill_content name="changelog" source="repository">', message)
            self.assertIn("User request: v0.2", message)
        with self.subTest(observation="active skill"):
            view = server.api("/api/conversation-view?type=skills&session=main")
            skills = {row["name"]: row for row in view["skills"]}
            self.assertIs(skills["changelog"]["active"], True)

    def test_web_palette_offers_skill_arguments(self):
        browser_path = os.environ.get("HRNS_WEB_BROWSER")
        if browser_path:
            from playwright.sync_api import expect, sync_playwright

            server = self.server()
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(executable_path=browser_path, headless=True)
                try:
                    page = browser.new_page()
                    server.open_ui(page)
                    expect(page).to_have_url(server.url.geturl() + "?x=sessions.main")
                    prompt = page.locator("#prompt")
                    prompt.fill("/skill m")
                    option = page.locator("#command-palette").get_by_role("option")
                    expect(option).to_have_count(1)
                    expect(option).to_contain_text("/skill manual-check")
                    option.click()
                    expect(prompt).to_have_value("/skill manual-check ")
                finally:
                    browser.close()
            return

        with self.subTest(observation="built page"):
            page = (ROOT / "ui" / "index.html").read_bytes()
            self.assertIn(b'id="command-palette"', page)
            payload = re.search(rb'atob\("([A-Za-z0-9+/=]+)"\)', page)
            self.assertIsNotNone(payload, "missing embedded Web scripts")
            page_script, _, _ = json.loads(gzip.decompress(base64.b64decode(payload.group(1))))
            self.assertIn(r'const argument = /^\/skill\s+/.test(query);', page_script)
            self.assertIn("!!command.skill_argument === argument && command.name.startsWith(prefix)", page_script)
            self.assertIn("renderPalette(query, commands)", page_script)
        with self.subTest(observation="HTTP catalogue"):
            commands = self.server().api("/api/commands?session=main")
            self.assertEqual([row["name"] for row in commands
                              if row.get("skill_argument") and row["name"].startswith("/skill m")],
                             ["/skill manual-check"])


if __name__ == "__main__":
    unittest.main()
