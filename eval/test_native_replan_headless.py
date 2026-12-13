"""Offline M0 reproductions for the direct headless startup path."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
BIN = Path(os.environ.get("HRNS_TEST_NATIVE_EXECUTABLE", ROOT / "target/debug/hrns"))


class ReplanHeadlessTests(unittest.TestCase):
    def test_corpd_home_management_and_key_are_hidden_from_file_tools(self):
        with tempfile.TemporaryDirectory(prefix="hrns-m2a-corpd-") as tmp:
            workspace=Path(tmp)/"workspace";workspace.mkdir()
            home=workspace/"home";home.mkdir()
            managed=home/".local/share/hrns-control/auth";managed.mkdir(parents=True)
            (managed/"secret.txt").write_text("MANAGED_SECRET_CANARY")
            key=workspace/"key.txt";key.write_text("KEY_SECRET_CANARY")
            fixture=Path(tmp)/"fixture.json"
            calls=[{"id":str(i),"type":"function","function":{"name":"read",
                "arguments":json.dumps({"path":path})}} for i,path in enumerate(
                ["home/.local/share/hrns-control/auth/secret.txt","key.txt"])]
            fixture.write_text(json.dumps([{"role":"assistant","tool_calls":calls},
                {"role":"assistant","content":"done"}]))
            result=subprocess.run([str(BIN),"--preset","full","--access","hermetic","-p","--json",
                "--root",str(workspace),"--fixture",str(fixture),"go"],
                env=dict(os.environ,HOME=str(home),TMPDIR=tmp,HRNS_API_KEY_FILE=str(key)),
                capture_output=True,timeout=20)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertNotIn(b"MANAGED_SECRET_CANARY",result.stdout)
            self.assertNotIn(b"KEY_SECRET_CANARY",result.stdout)
            self.assertEqual(result.stdout.count(b"path is managed parent state"),2)

    def test_corpd_workspace_home_and_tmpdir_can_start_without_exposing_key(self):
        with tempfile.TemporaryDirectory(prefix="hrns-m0-corpd-") as tmp:
            workspace = Path(tmp) / "workspace"
            workspace.mkdir()
            home = workspace / "home"
            home.mkdir()
            scratch = workspace / "tmp"
            scratch.mkdir()
            key = workspace / "key.txt"
            key.write_text("synthetic-key")
            fixture = workspace / "fixture.json"
            fixture.write_text(json.dumps([{"role": "assistant", "content": "ok"}]))
            env = dict(os.environ, HOME=str(home), TMPDIR=str(scratch), HRNS_API_KEY_FILE=str(key))
            result = subprocess.run([str(BIN), "--root", str(workspace), "--preset", "standard", "--access", "hermetic",
                                     "--fixture", str(fixture), "-p", "go"], env=env,
                                    capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("ok", result.stdout)
            self.assertEqual(key.read_text(), "synthetic-key")


if __name__ == "__main__":
    unittest.main()
