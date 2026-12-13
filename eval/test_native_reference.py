import os
import json
from pathlib import Path
import shutil
import subprocess
import sys
import secrets
import threading
import tempfile
import unittest
from unittest.mock import patch

from native_reference import NativeSandbox, setup


class NativeBudgetTests(unittest.TestCase):
    def test_step_allowance_matches_each_childs_assigned_request_ceiling(self):
        for requests in (4,12,16,20):
            with self.subTest(requests=requests), tempfile.TemporaryDirectory() as temporary:
                directory=Path(temporary);client=directory/"client";client.mkdir()
                search=directory/"rg";search.write_text("synthetic search binary")
                with patch("native_reference.toolchain_paths",return_value=(directory,directory/"node")), \
                     patch("native_reference.shutil.which",return_value=str(search)):
                    _,environment,config,_,_=setup(Path("/usr/bin/true"),directory,client,
                        "test-model","http://127.0.0.1:12345/v1","synthetic",requests=requests)
                self.assertEqual(config["agents"]["build"]["steps"],requests)
                self.assertEqual(json.loads(environment["OPENCODE_CONFIG_CONTENT"])["agents"]["build"]["steps"],requests)

    def test_invalid_step_allowance_stops_before_environment_preparation(self):
        for requests in (True,0,-1,21,"4",None):
            with self.subTest(requests=requests), patch("native_reference.environment_for") as prepare:
                with self.assertRaises(ValueError):
                    setup(None,None,None,None,None,None,requests=requests)
                prepare.assert_not_called()


@unittest.skipUnless(sys.platform == "darwin" and shutil.which("rg")
                     and shutil.which("rustc") and shutil.which("node"),
                     "requires the native macOS reference toolchain")
class NativeSearchTests(unittest.TestCase):
    def test_search_runs_offline_without_granting_parent_directory(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory=Path(temporary).resolve()
            root=directory/"workspace";root.mkdir()
            (root/"source.rs").write_text("pub fn answer() {}\n")
            protected=directory/"private-canary"
            protected.write_text("synthetic protected value\n")
            client=directory/"client";client.mkdir(mode=0o700)
            _,env,_,compiler,node=setup(Path("/usr/bin/true"),root,client,
                                       "test-model","http://127.0.0.1:12345/v1","synthetic")
            search=client/"tool-bin/rg"
            self.assertEqual(env["PATH"].split(os.pathsep)[0],str(search.parent))
            boundary=NativeSandbox(Path("/usr/bin/true"),root,client,directory,
                                   12345,compiler,node)
            boundary.server_command(["/usr/bin/true"],12346)
            result=subprocess.run(boundary.wrap([str(search),"--files"]),cwd=root,
                                  env=env,capture_output=True,text=True,timeout=5)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(result.stdout.strip(),"source.rs")
            denied=subprocess.run(boundary.wrap([str(search),"synthetic",str(protected)]),
                                  cwd=root,env=env,capture_output=True,text=True,timeout=5)
            self.assertEqual(denied.returncode,2)
            self.assertNotIn("synthetic protected value",denied.stdout)


@unittest.skipUnless(sys.platform == "darwin" and os.environ.get("HRNS_OPENCODE_BINARY"),
                     "explicit native OpenCode binary required; zero upstream inference")
class NativeToolRoundtripTests(unittest.TestCase):
    def test_native_glob_returns_files_to_synthetic_provider(self):
        from baseline_probe import capture
        from codex_gateway_loop import response_events
        from http_gateway import GatewayServer
        from native_requests import validate_native_opencode
        from opencode_server import private_server
        requests=[]
        def processor(body):
            validate_native_opencode(body,"gpt-6-luna","low")
            requests.append(body)
            if len(requests)==1:
                output=[dict(type="function_call",id="fc_search",call_id="call_search",
                             name="glob",arguments=json.dumps({"pattern":"**/*.rs"}),status="completed")]
            else:
                output=[dict(type="message",id="msg_done",role="assistant",status="completed",
                             content=[dict(type="output_text",text="Synthetic search complete.",annotations=[])])]
            if len(requests)>2:raise ValueError("synthetic request limit exceeded")
            return 200,response_events("gpt-6-luna",output,len(requests)),"text/event-stream"
        capability=secrets.token_hex(32)
        gateway=GatewayServer(processor,capability)
        thread=threading.Thread(target=gateway.serve_forever,kwargs={"poll_interval":.01},daemon=True)
        thread.start()
        try:
            with tempfile.TemporaryDirectory(prefix="hrns-native-search-",dir="/tmp") as temporary:
                directory=Path(temporary).resolve()
                root=directory/"workspace";root.mkdir()
                (root/"source.rs").write_text("pub fn answer() {}\n")
                client=directory/"client";client.mkdir(mode=0o700)
                binary=Path(os.environ["HRNS_OPENCODE_BINARY"]).resolve(strict=True)
                argv,env,_,compiler,node=setup(binary,root,client,"gpt-6-luna",
                    f"http://127.0.0.1:{gateway.server_port}/v1",capability)
                boundary=NativeSandbox(binary,root,client,directory,gateway.server_port,compiler,node)
                with private_server(binary,root,env,directory,command_wrapper=boundary.server_command,
                                    mcp_name=None) as (server,environment):
                    argv[2:2]=["--server",server]
                    result=capture(boundary.wrap(argv),root,environment,30)
                self.assertEqual(result.returncode,0,result.stderr.decode(errors="replace"))
                self.assertEqual(len(requests),2)
                returned=[item for item in requests[1]["input"]
                          if item.get("type")=="function_call_output" and item.get("call_id")=="call_search"]
                self.assertEqual(len(returned),1)
                self.assertIn("source.rs",json.dumps(returned[0]))
                log=client/"data/opencode/log/opencode.log"
                self.assertNotIn("downloading ripgrep",log.read_text())
        finally:
            gateway.shutdown();gateway.server_close();thread.join(timeout=2)


if __name__ == "__main__":unittest.main()
