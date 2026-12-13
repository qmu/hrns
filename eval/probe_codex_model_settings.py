"""Capture pinned Codex's explicit common-model settings; synthetic Responses only."""
import argparse
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading
import time

from container_worker import Docker, Workspace
from frontend_memory import NativeFrontend

ROOT = Path(__file__).resolve().parents[1]
MARKER = "SYNTHETIC_MODEL_SETTINGS_OK"


def write(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        if not 0 < length <= 1024 * 1024:
            self.send_error(400)
            return
        body = json.loads(self.rfile.read(length))
        with self.server.lock:
            self.server.requests.append(dict(path=self.path, body=body))
            valid = len(self.server.requests) == 1 and self.path == "/v1/responses" and body.get("model") == self.server.model
        if not valid:
            self.send_error(400)
            return
        item = dict(type="message", id="msg_settings", role="assistant", status="completed",
                    content=[dict(type="output_text", text=MARKER, annotations=[])])
        response = dict(id="resp_settings", object="response", model=self.server.model, status="completed",
                        output=[item], usage=dict(input_tokens=1, output_tokens=1, total_tokens=2))
        events = [dict(type="response.created", response=dict(response, status="in_progress", output=[])),
                  dict(type="response.output_item.added", output_index=0, item=item),
                  dict(type="response.output_item.done", output_index=0, item=item),
                  dict(type="response.completed", response=response)]
        raw = b"".join(b"data: " + json.dumps(e).encode() + b"\n\n" for e in events)
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


def run(output, model="claude-sonnet-4-6"):
    output.mkdir(mode=0o700)
    (output / "driver.py").write_bytes(Path(__file__).read_bytes())
    prior = json.loads((ROOT / "eval/evidence/codex-first-real-task-20261114/plan.json").read_text())
    plan = {k: prior[k] for k in ("docker", "helper_image", "codex", "codex_rg", "codex_catalog")}
    catalog = json.loads(Path(plan["codex_catalog"]).read_text())
    before = json.loads(json.dumps(catalog))
    if len(catalog["models"]) != 1:
        raise ValueError("single model required")
    # This is a declared synthetic catalog, not evidence of native vendor support.
    catalog["models"][0].update(slug=model, display_name="Synthetic settings route")
    write(output / "catalog.json", catalog)
    write(output / "catalog-changes.json", {k: dict(before=before["models"][0][k], after=v)
          for k, v in catalog["models"][0].items() if before["models"][0].get(k) != v})
    plan.update(codex_catalog=str(output / "catalog.json"), model=model,
                reasoning_effort="high", codex_reasoning_summary="none")
    write(output / "plan.json", dict(model=plan["model"], effort="high", summary="none", wall_seconds=45,
          max_synthetic_requests=1, external_model_requests=0,
          runtime_sha256={k: hashlib.sha256(Path(plan[k]).read_bytes()).hexdigest()
                          for k in ("codex", "codex_rg", "codex_catalog")},
          track="synthetic settings capture; no provider model compatibility claim"))
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.model, server.requests, server.lock = plan["model"], [], threading.Lock()
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    native = workspace = None
    report = dict(status="inconclusive", external_model_requests=0)
    try:
        private = output / "private"
        private.mkdir(mode=0o700)
        workspace = Workspace(Docker(plan["docker"]), plan["helper_image"], private, mib=16, inodes=512)
        write(output / "workspace-identity.json", dict(volume=workspace.name, lease=workspace.anchor))
        native = NativeFrontend(plan, dict(frontend="codex", candidate_memory_mib=1024, candidate_pids=128),
                                workspace, output, time.monotonic() + 45, prompt="Return the synthetic settings marker.")
        native.start_route(server.server_port)
        candidate = native.run("synthetic-local-only")
        report.update(candidate=candidate, resources=list(native.created))
        report["completed"] = (candidate["candidate_exit_code"] == 0 and candidate["events"]["turn_completed"]
            and candidate["events"]["final_text"] == MARKER and not any(candidate[k] for k in
            ("candidate_timed_out", "candidate_output_truncated", "candidate_oom_killed")))
    except Exception as error:
        report.update(error_type=type(error).__name__, reason=str(error)[:300])
    finally:
        if native:
            report["candidate_cleanup_confirmed"] = native.close()
        if workspace:
            try:
                workspace.close()
                report["workspace_cleanup_confirmed"] = True
            except Exception as error:
                report["workspace_cleanup_error"] = type(error).__name__
        server.shutdown()
        server.server_close()
        thread.join(3)
        report.update(requests=len(server.requests), fixture_stopped=not thread.is_alive())
        write(output / "requests.json", server.requests)
        if len(server.requests) == 1:
            body = server.requests[0]["body"]
            report["observed"] = {k: body[k] for k in ("model", "reasoning", "include", "store", "stream", "max_output_tokens") if k in body}
            report["top_level_keys"] = sorted(body)
        if report.get("completed") and report["requests"] == 1 and all(report.get(k) for k in
                ("candidate_cleanup_confirmed", "workspace_cleanup_confirmed", "fixture_stopped")):
            report["status"] = "qualified"
        write(output / "result.json", report)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--model", default="claude-sonnet-4-6", help="Synthetic route label; not provider compatibility")
    args = parser.parse_args()
    result = run(args.output.resolve(), args.model)
    print(json.dumps({k: v for k, v in result.items() if k != "candidate"}, indent=2))
    raise SystemExit(result["status"] != "qualified")
