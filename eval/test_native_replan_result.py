"""Offline JSON result checks for a Full or Standard headless run."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
BIN=Path(os.environ.get("HRNS_TEST_NATIVE_EXECUTABLE",ROOT/"target/debug/hrns"))


class ReplanResultTests(unittest.TestCase):
    def run_fixture(self,replies):
        with tempfile.TemporaryDirectory(prefix="hrns-m1-result-") as tmp:
            base=Path(tmp)
            home=base/"home"
            home.mkdir()
            root=base/"workspace"
            root.mkdir()
            fixture=base/"fixture.json"
            fixture.write_text(json.dumps(replies))
            process=subprocess.run([str(BIN),"--root",str(root),"--fixture",str(fixture),
                                    "--json","--effort","high","-m","fixture-model","-p","go"],
                                   env=dict(os.environ,HOME=str(home)),capture_output=True,
                                   text=True,timeout=15)
            rows=[json.loads(line) for line in process.stdout.splitlines() if line.strip()]
            return process,rows

    def test_result_is_last_after_a_normal_answer(self):
        process,rows=self.run_fixture([{"role":"assistant","content":"ok"}])
        self.assertEqual(process.returncode,0,process.stderr)
        result=rows[-1]
        self.assertEqual((result["type"],result["status"]),("result","completed"))
        self.assertEqual((result["preset"],result["access"],result["model"],result["effort"]),
                         ("standard","hermetic","fixture-model","high"))
        self.assertEqual(result["connection_kind"],"fixture")
        self.assertIsNone(result["usage"]["telemetry"]["input_tokens"])

    def test_result_is_last_after_a_failed_request(self):
        process,rows=self.run_fixture([])
        self.assertNotEqual(process.returncode,0)
        self.assertEqual((rows[-1]["type"],rows[-1]["status"]),("result","failed"))
        self.assertTrue(any(row.get("type")=="agent_outcome" for row in rows[:-1]))

    def test_result_is_last_when_argument_validation_fails(self):
        process=subprocess.run([str(BIN),"--json","--invalid-option"],capture_output=True,text=True,timeout=5)
        self.assertNotEqual(process.returncode,0)
        rows=[json.loads(line) for line in process.stdout.splitlines() if line.strip()]
        self.assertIn("error",rows[0])
        self.assertEqual((rows[-1]["type"],rows[-1]["status"]),("result","failed"))
        self.assertIsNone(rows[-1]["usage"])


if __name__=="__main__":
    unittest.main()
