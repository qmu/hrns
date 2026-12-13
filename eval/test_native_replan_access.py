"""Offline M2a authority and direct-command acceptance checks."""
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import time
import unittest
import urllib.request


ROOT=Path(__file__).resolve().parents[1]
BIN=Path(os.environ.get("HRNS_TEST_NATIVE_EXECUTABLE",ROOT/"target/debug/hrns")).resolve()


def call(number, name, arguments):
    return {"id":str(number),"type":"function","function":{"name":name,
        "arguments":json.dumps(arguments)}}


class AccessTests(unittest.TestCase):
    def invoke(self, root, home, messages, extra=(), *, access="hermetic", timeout=25, extra_env=None):
        fixture=root.parent/"fixture.json"
        fixture.write_text(json.dumps(messages))
        return subprocess.run([str(BIN),"--preset","full","--access",access,"-p","--json",
            "--root",str(root),"--fixture",str(fixture),*extra,"go"],
            env={**os.environ,"HOME":str(home),"TMPDIR":str(root.parent),**(extra_env or {})},
            capture_output=True,timeout=timeout)

    def test_authority_reports_the_effective_level_and_cannot_widen_a_task(self):
        with tempfile.TemporaryDirectory(prefix="hrns-m2a-authority-",dir="/tmp") as tmp:
            base=Path(tmp);home=base/"home";home.mkdir();root=base/"work";root.mkdir()
            plugin=base/"policy.lua"
            for access in ("hermetic","full"):
                plugin.write_text("-- hrns-plugin: policy\nlocal a=host.authority(); "
                    f"assert(a.access=='{access}' and a.write and a.exec and not a.interactive)\n")
                result=self.invoke(root,home,[{"role":"assistant","content":"done"}],
                    ("--plugin",str(plugin)),access=access)
                self.assertEqual(result.returncode,0,result.stderr)
            task=base/"task.json"
            task.write_text(json.dumps({"version":1,"id":"child","invocation_id":"one",
                "objective":"go","capabilities":{"write":True,"exec":True}}))
            result=self.invoke(root,home,[{"role":"assistant","content":"done"}],
                ("--task",str(task)),access="full")
            self.assertNotEqual(result.returncode,0)
            self.assertIn(b"requires --access hermetic",result.stderr)

    def test_read_only_keeps_absolute_paths_inside_the_workspace(self):
        with tempfile.TemporaryDirectory(prefix="hrns-m2a-readonly-",dir="/tmp") as tmp:
            base=Path(tmp);home=base/"home";home.mkdir();root=base/"work";root.mkdir()
            inside=root/"inside.txt";inside.write_text("INSIDE_CANARY")
            outside=base/"outside.txt";outside.write_text("OUTSIDE_CANARY")
            messages=[{"role":"assistant","tool_calls":[
                call(1,"read",{"path":str(inside)}),
                call(2,"read",{"path":str(outside)})]},
                {"role":"assistant","content":"done"}]
            result=self.invoke(root,home,messages,("--read-only",),access="hermetic")
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertNotIn(b"OUTSIDE_CANARY",result.stdout)
            self.assertIn(b"path must stay in workspace",result.stdout)

    def test_full_command_uses_global_git_identity_and_pushes_to_external_bare_repo(self):
        with tempfile.TemporaryDirectory(prefix="hrns-m2a-git-",dir="/tmp") as tmp:
            base=Path(tmp);home=base/"home";home.mkdir();root=base/"work";root.mkdir()
            bare=base/"remote.git"
            subprocess.run(["git","init","-q",str(root)],check=True)
            subprocess.run(["git","init","-q","--bare",str(bare)],check=True)
            subprocess.run(["git","-C",str(root),"remote","add","origin",str(bare)],check=True)
            (home/".gitconfig").write_text("[user]\n\tname = Test Operator\n\temail = test@example.invalid\n")
            messages=[{"role":"assistant","tool_calls":[
                call(1,"write",{"path":"proof.txt","content":"from full access\n"}),
                call(2,"exec",{"argv":["git","add","proof.txt"]}),
                call(3,"exec",{"argv":["git","commit","-m","test full access"]}),
                call(4,"exec",{"argv":["git","push","origin","HEAD:refs/heads/main"]})]},
                {"role":"assistant","content":"done"}]
            result=self.invoke(root,home,messages,access="full")
            self.assertEqual(result.returncode,0,result.stderr)
            commit=subprocess.run(["git","--git-dir",str(bare),"rev-parse","refs/heads/main"],
                capture_output=True,check=True).stdout.strip()
            self.assertEqual(len(commit),40)
            self.assertEqual((root/"proof.txt").read_text(),"from full access\n")

    def test_full_background_server_survives_next_command_and_stops_at_exit(self):
        with socket.socket() as port_probe:
            port_probe.bind(("127.0.0.1",0));port=port_probe.getsockname()[1]
        with tempfile.TemporaryDirectory(prefix="hrns-m2a-background-",dir="/tmp") as tmp:
            base=Path(tmp);home=base/"home";home.mkdir();root=base/"work";root.mkdir()
            second=("python3 -c 'import urllib.request,time\n"
                "for i in range(20):\n"
                f" try: urllib.request.urlopen(\"http://127.0.0.1:{port}/\",timeout=1); print(\"SERVER_REACHED\"); break\n"
                " except Exception: time.sleep(.1)\n"
                "else: raise SystemExit(1)'")
            messages=[{"role":"assistant","tool_calls":[
                call(1,"exec",{"argv":["/bin/sh","-c",f"python3 -m http.server {port} --bind 127.0.0.1 &"]}),
                call(2,"exec",{"argv":["/bin/sh","-c",second]})]},
                {"role":"assistant","content":"done"}]
            result=self.invoke(root,home,messages,access="full",timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertIn(b"SERVER_REACHED",result.stdout)
            self.assertIn("背景のプロセスはこの指示の終わりに止まります。".encode(),result.stdout)
            with self.assertRaises(OSError):
                urllib.request.urlopen(f"http://127.0.0.1:{port}/",timeout=1)

    def test_full_command_filters_hrns_environment_and_has_no_tty(self):
        with tempfile.TemporaryDirectory(prefix="hrns-m2a-command-env-",dir="/tmp") as tmp:
            base=Path(tmp);home=base/"home";home.mkdir();root=base/"work";root.mkdir()
            messages=[{"role":"assistant","tool_calls":[
                call(1,"exec",{"argv":["/bin/sh","-c","env | grep '^HRNS_' || true"]}),
                call(2,"exec",{"argv":["/bin/sh","-c","cat /dev/tty"]})]},
                {"role":"assistant","content":"done"}]
            started=time.monotonic()
            result=self.invoke(root,home,messages,access="full",extra_env={
                "HRNS_TEST_SECRET":"SYNTHETIC_ENV_CANARY","OTEL_EXPORTER_OTLP_HEADERS":"SYNTHETIC_HEADER_CANARY"})
            self.assertLess(time.monotonic()-started,2)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertIn(b"HRNS_IN_COMMAND=1",result.stdout)
            self.assertNotIn(b"SYNTHETIC_ENV_CANARY",result.stdout)
            self.assertNotIn(b"SYNTHETIC_HEADER_CANARY",result.stdout)
            self.assertIn(b"exit_code=1",result.stdout)

    def test_fourth_identical_tool_call_is_a_result_error_and_the_turn_finishes(self):
        with tempfile.TemporaryDirectory(prefix="hrns-m2a-repeat-",dir="/tmp") as tmp:
            base=Path(tmp);home=base/"home";home.mkdir();root=base/"work";root.mkdir()
            messages=[{"role":"assistant","tool_calls":[call(i,"read",{"path":"missing.txt"}) for i in range(4)]},
                {"role":"assistant","content":"done"}]
            result=self.invoke(root,home,messages)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertIn(b"identical tool call and result repeated three times",result.stdout)
            self.assertNotIn(b"stack traceback",result.stdout)
            self.assertNotIn(b"[string",result.stdout)

    def test_full_command_budget_allows_two_hundred_and_obeys_configured_five(self):
        with tempfile.TemporaryDirectory(prefix="hrns-m2a-command-budget-",dir="/tmp") as tmp:
            base=Path(tmp);home=base/"home";home.mkdir();root=base/"work";root.mkdir()
            calls=[call(i,"exec",{"argv":["/bin/echo",f"COMMAND_{i}"]}) for i in range(200)]
            messages=[{"role":"assistant","tool_calls":calls[i:i+16]} for i in range(0,200,16)]
            messages.append({"role":"assistant","content":"done"})
            result=self.invoke(root,home,messages,access="full",timeout=90)
            self.assertEqual(result.returncode,0,result.stderr)
            witness=root/".hrns/witness.jsonl"
            entries=[json.loads(line) for line in witness.read_text().splitlines()]
            self.assertEqual(sum(entry.get("op")=="exec" for entry in entries),200)
            limited=base/"limited";limited.mkdir();config=base/"config.json"
            config.write_text(json.dumps({"max_commands":5}))
            limited_calls=[call(i,"exec",{"argv":["/bin/echo",f"LIMIT_{i}"]}) for i in range(6)]
            result=self.invoke(limited,home,[{"role":"assistant","tool_calls":limited_calls},
                {"role":"assistant","content":"done"}],("--config",str(config)),access="full")
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertIn(b"shared command budget exhausted",result.stdout)
            entries=[json.loads(line) for line in (limited/".hrns/witness.jsonl").read_text().splitlines()]
            self.assertEqual(sum(entry.get("op")=="exec" for entry in entries),6)


if __name__=="__main__":
    unittest.main()
