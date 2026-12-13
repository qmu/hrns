"""Offline M2b checks for Full file paths beyond the workspace."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT=Path(__file__).resolve().parents[1]
BIN=Path(os.environ.get("HRNS_TEST_NATIVE_EXECUTABLE",ROOT/"target/debug/hrns"))


def call(index,name,args):
    return {"id":str(index),"type":"function","function":{"name":name,
        "arguments":json.dumps(args)}}


class FullFileTests(unittest.TestCase):
    def test_external_files_work_and_managed_aliases_fail(self):
        with tempfile.TemporaryDirectory(prefix="hrns-m2b-files-",dir="/tmp") as tmp:
            base=Path(tmp);work=base/"work";work.mkdir();home=base/"home";home.mkdir()
            outside=base/"outside.txt";inside=work/"inside.txt";inside.write_text("INSIDE_MARKER")
            auth=home/".local/share/hrns-control/auth";auth.mkdir(parents=True)
            key=auth/"key";key.write_text("KEY_CANARY")
            alias=base/"auth-link";alias.symlink_to(auth, target_is_directory=True)
            hard=base/"hard";os.link(key,hard)
            calls=[call(1,"write",{"path":str(outside),"content":"OUTSIDE_MARKER"}),
                call(2,"read",{"path":str(outside)}),
                call(3,"read",{"path":str(inside)}),
                call(4,"read",{"path":str(alias/"key")}),
                call(5,"read",{"path":str(hard)}),
                call(6,"read",{"path":str(key)}),
                call(7,"list",{"path":str(home)})]
            fixture=base/"fixture.json";fixture.write_text(json.dumps([
                {"role":"assistant","tool_calls":calls},{"role":"assistant","content":"done"}]))
            run=subprocess.run([str(BIN),"--preset","full","--access","full","--root",str(work),
                "--fixture",str(fixture),"-p","--json","go"],env={**os.environ,"HOME":str(home),
                "HRNS_API_KEY_FILE":str(key)},capture_output=True,text=True,timeout=20)
            self.assertEqual(run.returncode,0,run.stderr)
            self.assertEqual(outside.read_text(),"OUTSIDE_MARKER")
            events=[json.loads(line)["event"] for line in run.stdout.splitlines()
                if '"type":"tool_end"' in line]
            self.assertEqual(len(events),7)
            self.assertIn("OUTSIDE_MARKER",events[1]["result"])
            self.assertIn("INSIDE_MARKER",events[2]["result"])
            for event in events[3:]:
                if event["name"]=="read": self.assertIn("error",event["result"])
            self.assertNotIn("auth",events[6]["result"])
            self.assertNotIn("KEY_CANARY",run.stdout)


if __name__=="__main__":
    unittest.main()
