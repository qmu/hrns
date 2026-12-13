"""Actual PTY check: a team run shows a live row per member above the status line, then one line each."""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from native_tui.driver import Terminal

CODEX = """#!/bin/sh
mode="$3"; out=""
while [ $# -gt 0 ]; do [ "$1" = "-o" ] && out="$2"; shift; done
prompt="$(cat)"
for i in 1 2 3; do echo "step $i: reading files" >&2; sleep 1; done
if [ "$mode" = "workspace-write" ]; then
  case "$prompt" in *"task A"*) echo new > a.txt ;; *"task B"*) echo new > b.txt ;; esac
  printf 'changed the file\\n' > "$out"
else printf 'plan: task A owns a.txt\\n' > "$out"; fi
"""


class NativeTuiTeamTests(unittest.TestCase):
    def test_team_members_run_side_by_side_on_a_live_board(self):
        with tempfile.TemporaryDirectory(prefix="hrns-tui-team-", dir="/tmp") as tmp:
            tmp = Path(tmp)
            root, bin_dir = tmp / "workspace", tmp / "bin"
            root.mkdir()
            bin_dir.mkdir()
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            subprocess.run(["git", "-c", "user.name=f", "-c", "user.email=f@localhost", "commit", "-q", "--allow-empty", "-m", "base"],
                           cwd=root, check=True)
            (bin_dir / "codex").write_text(CODEX)
            (bin_dir / "codex").chmod(0o700)
            config = tmp / "config.json"
            config.write_text(json.dumps({"team": [
                {"name": "planner", "role": "plan", "harness": "codex", "model": "gpt-6.2-sol"},
                {"name": "builder", "role": "implement", "harness": "codex", "model": "gpt-6.2-sol",
                 "effort": "low", "service_tier": "fast"}]}))
            call = lambda i, args: {"role": "assistant", "tool_calls": [{"id": i, "type": "function",
                "function": {"name": "team", "arguments": json.dumps(args)}}]}
            fixture = tmp / "fixture.json"
            fixture.write_text(json.dumps([
                call("i", {"tasks": [{"member": "planner", "title": "plan", "prompt": "plan"},
                                     {"member": "builder", "title": "A", "prompt": "task A", "paths": ["a.txt"]}]}),
                {"role": "assistant", "content": "Team finished."}]))
            terminal = Terminal(root, fixture, ["--config", str(config), "--preset", "full"], access="full",
                                extensions="+orchestrate", path=f"{bin_dir}:/usr/bin:/bin")
            try:
                terminal.wait("| C:")
                terminal.send("run the team\r")
                terminal.wait("チーム · 実行中 2 / 2", seconds=15)
                screen = terminal.screen()
                self.assertIn("planner · codex gpt-6.2-sol · plan", screen)
                self.assertIn("builder · codex gpt-6.2-sol low fast · A", screen)
                terminal.wait("Team finished.", seconds=20)
                screen = terminal.screen()
                self.assertIn("✓ planner · codex gpt-6.2-sol · plan", screen)
                self.assertIn("✓ builder · codex gpt-6.2-sol low fast · A", screen)
                self.assertNotIn("チーム · 実行中", screen)
                self.assertEqual((root / "a.txt").read_text(), "new\n")
            finally:
                terminal.close()


if __name__ == "__main__":
    unittest.main()
