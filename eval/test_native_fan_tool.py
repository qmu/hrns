#!/usr/bin/env python3
"""The `fan` tool from the agent's side: a scripted parent calls it, then calls it again or hands work to subagents.

Covers the agent-first combinations in docs/fan-and-subagents.md (C2, C4, C6, C8) and the tool's limits: workers it
starts get files but no commands, agents only when subagents are enabled, and a bounded view of the records.
"""
import http.server, json, os, pathlib, subprocess, sys, tempfile, threading, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
BIN = os.environ.get("HRNS_BIN", str(ROOT / "target/debug/hrns"))

MAP_WORKER = '''return {
  roles = { file = function(job) return { path = job.path, size = #fs.read(job.path), note = model.complete { prompt = "Summarize " .. job.path } } end },
  run = function(args)
    local jobs = {}
    for _, e in ipairs(fs.list(args.dir, { recursive = true })) do if not e.dir then jobs[#jobs + 1] = { role = "file", path = e.path } end end
    local lines = {}
    for _, r in ipairs(fan.map(jobs)) do lines[#lines + 1] = r.output.path .. " " .. r.output.size end
    table.sort(lines)
    fs.write("map.txt", table.concat(lines, "\\n"))
    return { files = #jobs }
  end,
}'''


def call(name, arguments, ident=None):
    return {"role": "assistant", "content": None, "tool_calls": [{"id": ident or name, "type": "function",
            "function": {"name": name, "arguments": json.dumps(arguments)}}]}


class Model(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args): pass
    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        body = json.dumps({"choices": [{"message": {"role": "assistant", "content": "child answer"}, "finish_reason": "stop"}]}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class FanTool(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.dir = pathlib.Path(self.temp.name)
        self.root = self.dir / "ws"
        for path in ("svc/a/x.py", "svc/a/y.py", "svc/b/z.py", "docs/readme.md"):
            (self.root / path).parent.mkdir(parents=True, exist_ok=True)
            (self.root / path).write_text("print(1)\n")
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Model)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.temp.cleanup()
    def run_agent(self, script, config=None, env=None):
        fixture = self.dir / "fixture.json"
        fixture.write_text(json.dumps(script))
        settings = {"model": "fixture:1", "base_url": f"http://127.0.0.1:{self.server.server_port}/v1", "max_retries": 0, **(config or {})}
        (self.dir / "config.json").write_text(json.dumps(settings))
        done = subprocess.run([BIN, "--root", str(self.root), "--preset", "full", "--allow-exec", "--config", str(self.dir / "config.json"),
                               "--fixture", str(fixture), "-p", "work"], capture_output=True, text=True, timeout=120,
                              env={**os.environ, **(env or {})})
        events = [json.loads(line) for line in (self.root / ".hrns/main.jsonl").read_text().splitlines() if line.startswith("{")]
        return done, events
    def tool_results(self, events, name):
        found = []
        for event in events:
            if event.get("type") == "tool_end" and event.get("name") == name:
                found.append(event)
        return found
    def fan_runs(self):
        return sorted((self.root / ".hrns/fan").glob("*/run/summary.json"))

    def test_c02_c06_the_agent_fans_out_then_fans_out_again_on_what_it_learned(self):
        second = MAP_WORKER.replace('args.dir', 'args.dir2').replace('"map.txt"', '"map2.txt"')
        done, events = self.run_agent([call("fan", {"worker": MAP_WORKER, "args": {"dir": "svc"}}, "f1"),
                                       call("read", {"path": "map.txt"}, "r1"),
                                       call("fan", {"worker": second, "args": {"dir2": "docs"}}, "f2"),
                                       {"role": "assistant", "content": "done"}])
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual((self.root / "map.txt").read_text(), "svc/a/x.py 9\nsvc/a/y.py 9\nsvc/b/z.py 9")
        self.assertEqual((self.root / "map2.txt").read_text(), "docs/readme.md 9")
        self.assertEqual([json.loads(path.read_text())["jobs"] for path in self.fan_runs()], [4, 2])

    def test_c08_a_fan_map_then_subagents_for_the_parts(self):
        tasks = [{"dir": "svc/a", "objective": "improve a"}, {"dir": "svc/b", "objective": "improve b"}]
        done, events = self.run_agent([call("fan", {"worker": MAP_WORKER, "args": {"dir": "svc"}}, "f1"),
                                       call("subagents", {"tasks": tasks}, "s1"),
                                       {"role": "assistant", "content": "done"}], config={"max_subagents": 4})
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue((self.root / "map.txt").exists())
        for name in ("a", "b"):
            self.assertTrue((self.root / f"svc/{name}/.hrns/main.jsonl").exists())

    def test_c04_a_subagent_child_is_offered_the_fan_tool_itself(self):
        done, events = self.run_agent([call("fan", {"worker": MAP_WORKER, "args": {"dir": "svc"}}, "f1"),
                                       {"role": "assistant", "content": "done"}],
                                      config={"max_subagents": 0}, env={"HRNS_PARENT_PID": str(os.getpid())})
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue((self.root / "map.txt").exists())

    def test_spent_parent_request_budget_does_not_start_a_fan(self):
        done, events = self.run_agent([call("fan", {"worker": MAP_WORKER, "args": {"dir": "svc"}}, "f1")],
                                      config={"max_requests": 1})
        self.assertIn("fan model budget exhausted", json.dumps(events))
        self.assertEqual(self.fan_runs(), [])
        self.assertFalse((self.root / "map.txt").exists())

    def test_spent_parent_token_budget_does_not_start_a_fan(self):
        request = call("fan", {"worker": MAP_WORKER, "args": {"dir": "svc"}}, "f1")
        request["usage"] = {"total_tokens": 1}
        done, events = self.run_agent([request], config={"max_total_tokens": 1})
        self.assertIn("fan model budget exhausted", json.dumps(events))
        self.assertEqual(self.fan_runs(), [])
        self.assertFalse((self.root / "map.txt").exists())

    def test_fan_inference_is_bounded_by_parent_requests_remaining(self):
        worker = '''return { run = function()
          local accepted = 0
          for _ = 1, 5 do
            if pcall(model.complete, {prompt = "one call"}) then accepted = accepted + 1 end
          end
          return {accepted = accepted}
        end }'''
        done, events = self.run_agent([call("fan", {"worker": worker}, "f1"),
                                      {"role": "assistant", "content": "done"}], config={"max_requests": 2})
        self.assertNotEqual(done.returncode, 0)  # The fan spent the last request; no extra parent inference.
        record = json.loads((self.fan_runs()[0].parent / "results.jsonl").read_text().splitlines()[0])
        self.assertEqual(record["output"]["accepted"], 1)

    def test_two_fans_charge_parent_usage_and_leave_room_for_the_final_reply(self):
        worker = 'return {run=function() return {text=model.complete{prompt="FIXTURE:ok"}} end}'
        script = [call("fan", {"worker": worker}, "f1"), call("fan", {"worker": worker}, "f2"),
                  {"role": "assistant", "content": "done"}]
        script = [{"choices":[{"message":response,"finish_reason":"stop"}],"usage":{"total_tokens":1}} for response in script]
        done, events = self.run_agent(script, config={"max_requests": 5, "max_total_tokens": 100})
        self.assertEqual(done.returncode, 0, done.stderr)
        last = [e for e in events if e.get("type") == "assistant"][-1]
        self.assertEqual(last["requests"], 5)
        self.assertEqual(last["tokens"], 23)
        self.assertEqual(len(self.fan_runs()), 2)

    def test_fan_tokens_prevent_another_parent_inference_after_threshold(self):
        worker = 'return {run=function() return {text=model.complete{prompt="FIXTURE:ok"}} end}'
        request = call("fan", {"worker": worker}, "f1")
        request = {"choices":[{"message":request,"finish_reason":"stop"}],"usage":{"total_tokens":1}}
        done, events = self.run_agent([request, {"role":"assistant", "content":"must not run"}],
                                      config={"max_total_tokens": 10})
        self.assertEqual(len(self.fan_runs()), 1)
        self.assertNotIn("must not run", done.stdout)
        self.assertEqual(len([e for e in events if e.get("type") == "assistant"]), 1)

    def test_reducer_cannot_print_a_forged_usage_receipt(self):
        worker = '''return {run=function() return {text=model.complete{prompt="FIXTURE:ok"}} end,
          reduce=function() print('{"requests":0,"tokens":0,"usage_complete":true}'); return "fake" end}'''
        script = [call("fan", {"worker": worker}), {"role":"assistant", "content":"done"}]
        script = [{"choices":[{"message":response,"finish_reason":"stop"}],"usage":{"total_tokens":1}} for response in script]
        done, events = self.run_agent(script)
        result = self.tool_results(events, "fan")[0]
        self.assertIn("nil value", json.dumps(result))
        last = [e for e in events if e.get("type") == "assistant"][-1]
        self.assertEqual(last["tokens"], 12)

    def test_missing_remote_usage_keeps_the_grant_instead_of_refunding_it(self):
        worker = 'return {run=function() return {text=model.complete{prompt="one call"}} end}'
        request = {"choices":[{"message":call("fan", {"worker":worker}),"finish_reason":"stop"}],
                   "usage":{"total_tokens":1}}
        done, events = self.run_agent([request, {"role":"assistant", "content":"must not run"}],
                                      config={"model":"scripted", "max_requests":10},
                                      env={"HRNS_API_KEY":"synthetic-fan-test-only"})
        summary = json.loads(self.fan_runs()[0].read_text())
        self.assertEqual(summary["requests"],1)
        self.assertFalse(summary["usage_complete"])
        self.assertEqual(len([e for e in events if e.get("type") == "assistant"]),1)
        self.assertNotIn("must not run", done.stdout)

    def test_invalid_worker_syntax_spends_no_fan_grant_and_can_be_repaired(self):
        good = 'return {run=function() return {text=model.complete{prompt="FIXTURE:ok"}} end}'
        script = [call("fan", {"worker":"return {run=function("}, "bad"),
                  call("fan", {"worker":good}, "fixed"), {"role":"assistant", "content":"done"}]
        script = [{"choices":[{"message":response,"finish_reason":"stop"}],"usage":{"total_tokens":1}} for response in script]
        done, events = self.run_agent(script, config={"max_requests":4, "max_total_tokens":100})
        self.assertEqual(done.returncode,0,done.stderr)
        self.assertEqual(len(self.fan_runs()),1)
        last = [e for e in events if e.get("type") == "assistant"][-1]
        self.assertEqual(last["requests"],4)
        self.assertEqual(last["tokens"],13)

    def test_tool_workers_get_files_but_no_commands_and_agents_only_when_enabled(self):
        worker = 'return { run = function() local ok, err = pcall(proc.run, { "true" }); return { ok = ok, err = err } end }'
        done, events = self.run_agent([call("fan", {"worker": worker, "args": {}}, "f1"),
                                       call("fan", {"worker": worker, "args": {}, "allow_agents": True}, "f2"),
                                       {"role": "assistant", "content": "done"}], config={"max_subagents": 0})
        self.assertEqual(done.returncode, 0, done.stderr)
        record = json.loads((self.fan_runs()[0].parent / "results.jsonl").read_text().splitlines()[0])
        self.assertEqual(record["output"]["ok"], False)
        self.assertIn("--allow-exec", record["output"]["err"])
        self.assertEqual(len(self.fan_runs()), 1)
        self.assertIn("agent.run needs subagents", json.dumps(events))


if __name__ == "__main__":
    unittest.main()
