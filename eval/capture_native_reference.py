"""Capture ordinary native OpenCode request shapes without upstream inference."""
import argparse
import json
from pathlib import Path
import secrets
import tempfile
import threading

from baseline_probe import capture
from hard_tasks import TASKS,materialize
from http_gateway import GatewayServer
from native_reference import setup,NativeSandbox,fingerprint
from opencode_server import private_server


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary",type=Path,required=True);parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    if args.output.exists():parser.error("new capture report path required")
    binary=args.binary.resolve(strict=True)
    directory=Path(tempfile.mkdtemp(prefix="hrns-native-capture-",dir="/tmp")).resolve()
    root=directory/"workspace";materialize(next(t for t in TASKS if t["id"]=="repair-compat"),root)
    client=directory/"client";client.mkdir(mode=0o700)
    token=secrets.token_hex(32);requests=[]
    def processor(body):
        if len(requests)>=2:raise ValueError("capture request limit exceeded")
        path=directory/f"request-{len(requests)+1}.json"
        with path.open("x") as stream:json.dump(body,stream)
        requests.append(dict(keys=sorted(body),tool_definitions=body.get("tools"),model=body.get("model")))
        return 400,{"error":{"type":"invalid_request_error","message":"capture only; no inference"}},"application/json"
    server=GatewayServer(processor,token);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    report=dict(kind="native_opencode_reference_capture",binary_sha256=fingerprint(binary),upstream_requests=0,
                protected_directory=str(directory),captured_requests=requests,passed=False)
    try:
        url=f"http://127.0.0.1:{server.server_port}/v1"
        argv,env,config,compiler,node=setup(binary,root,client,"gpt-6-luna",url,token)
        boundary=NativeSandbox(binary,root,client,directory,server.server_port,compiler,node)
        with private_server(binary,root,env,directory,command_wrapper=boundary.server_command,mcp_name=None) as (native,child_env):
            argv[2:2]=["--server",native]
            output=capture(boundary.wrap(argv),root,child_env,30)
            (directory/"stdout.jsonl").write_bytes(output.stdout);(directory/"stderr.txt").write_bytes(output.stderr)
            report["exit_code"]=output.returncode
        report["passed"]=bool(requests)
    except Exception as error:report["error_type"]=type(error).__name__
    finally:
        server.shutdown();server.server_close();thread.join(timeout=2)
        args.output.write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(dict(passed=report["passed"],requests=len(requests),directory=str(directory),error_type=report.get("error_type"))))
    return 0 if report["passed"] else 1


if __name__=="__main__":raise SystemExit(main())
