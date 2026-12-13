#!/usr/bin/env python3
"""Dynamic fan-out of `hrns fan`: roles, fan.spawn and fan.map, host operations and their bounds, with no real model."""
import json, os, pathlib, subprocess, sys, tempfile, threading, time, unittest
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from fan_mock_server import serve

ROOT = pathlib.Path(__file__).resolve().parent.parent
BIN = os.environ.get("HRNS_BIN", str(ROOT / "target/debug/hrns"))
WORKER = ROOT / "eval/fixtures/fan_dynamic_worker.lua"
REVIEW = ROOT / "examples/fan/review-tree.lua"


class FanDynamic(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.dir = pathlib.Path(self.temp.name)
        self.root = self.dir / "root"
        self.root.mkdir()
    def tearDown(self):
        self.temp.cleanup()
    def fan(self, args, nodes="local:4", extra=(), worker=WORKER, model="fixture:10", env=None):
        out = self.dir / f"out{time.monotonic_ns()}"
        done = subprocess.run([BIN, "fan", "--worker", str(worker), "--args", json.dumps(args), "--root", str(self.root),
            "--nodes", nodes, "--out", str(out), "--model", model, "--retries", "0", *extra], capture_output=True, text=True, timeout=120, env=env)
        results = [json.loads(line) for line in (out / "results.jsonl").read_text().splitlines()]
        return done, results, json.loads((out / "summary.json").read_text())

    def test_a_tree_decides_the_fan_out_and_one_slot_is_enough(self):
        for name in ("a/x", "b"):
            (self.root / name).mkdir(parents=True)
        for path in ("a/one.rs", "a/x/two.rs", "b/three.rs", "b/notes.txt"):
            (self.root / path).write_text("fn f() {}\n")
        done, results, summary = self.fan({"lenses": ["security", "performance", "style"]}, nodes="local:1",
                                          extra=("--allow-write",), worker=REVIEW)
        self.assertEqual(done.returncode, 0, done.stderr)
        # Root, two directories, three .rs files times three lenses: the .txt file adds nothing.
        self.assertEqual(summary["jobs"], 1 + 2 + 9)
        self.assertEqual(results[0]["output"], {"dirs": 2, "reviews": 9, "issues": 0})
        self.assertEqual((self.root / "review/summary.txt").read_text(), "9 reviews, 0 issues\n")
        self.assertTrue(all(record["parent"] is not None for record in results[1:]))

    def test_a_deep_chain_of_waiting_jobs_does_not_deadlock_on_one_slot(self):
        done, results, summary = self.fan({"role": "chain", "depth": 30}, nodes="local:1")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(results[0]["output"], {"depth": 30})
        self.assertEqual(summary["jobs"], 31)

    def test_map_returns_results_in_order_at_width(self):
        done, results, summary = self.fan({"role": "many", "count": 500}, nodes="local:64")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(results[0]["output"], {"total": 500 * 501 // 2})

    def test_spawn_does_not_wait_and_its_jobs_still_settle(self):
        done, results, summary = self.fan({"role": "spawn"})
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(results[0]["output"], {"ids": [1, 2, 3]})
        self.assertEqual([record["output"]["n"] for record in results[1:]], [1, 2, 3])

    def test_a_retried_job_gets_its_children_back_instead_of_new_ones(self):
        done, results, summary = self.fan({"role": "retry"}, extra=("--retries", "1"))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(results[0]["attempts"], 2)
        self.assertEqual(summary["jobs"], 3)

    def test_failure_after_parent_command_does_not_retry_its_effect(self):
        worker = self.dir / "effect.lua"
        worker.write_text("""return { run = function()
          proc.run({"sh", "-c", "printf x >> marker"})
          error("lost worker result after effect", 0)
        end }""")
        done, results, _ = self.fan({}, worker=worker, extra=("--allow-exec", "--retries", "1"))
        self.assertNotEqual(done.returncode, 0)
        self.assertEqual(results[0]["attempts"], 1)
        self.assertTrue(results[0]["effects_may_have_occurred"])
        self.assertIn("lost worker result after effect", results[0]["error"])
        self.assertEqual((self.root / "marker").read_text(), "x")

    def test_max_jobs_bounds_fan_out(self):
        done, results, summary = self.fan({"role": "many", "count": 50}, extra=("--max-jobs", "20"))
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("--max-jobs 20", results[0]["error"])
        self.assertEqual(summary["jobs"], 1)

    def test_files_stay_inside_the_root(self):
        (self.root / "in.txt").write_text("inside")
        (self.dir / "secret.txt").write_text("SECRET-CONTENT")
        os.symlink(self.dir / "secret.txt", self.root / "link.txt")
        os.symlink(self.dir, self.root / "linkdir")
        done, results, _ = self.fan({"role": "read", "path": "in.txt"})
        self.assertEqual(results[0]["output"], {"text": "inside"})
        for path in ("../secret.txt", str(self.dir / "secret.txt"), "link.txt", "linkdir/secret.txt"):
            done, results, _ = self.fan({"role": "read", "path": path})
            self.assertFalse(results[0]["ok"], path)
            self.assertNotIn("SECRET-CONTENT", json.dumps(results[0]))
        done, results, _ = self.fan({"role": "write", "path": "linkdir/new.txt", "text": "x"}, extra=("--allow-write",))
        self.assertFalse(results[0]["ok"])
        self.assertFalse((self.dir / "new.txt").exists())

    def test_listing_skips_git_and_hrns_state(self):
        for name in (".git", ".hrns", "src"):
            (self.root / name).mkdir()
        (self.root / "src/a.rs").write_text("")
        done, results, _ = self.fan({"role": "list", "recursive": True})
        self.assertEqual([entry["path"] for entry in results[0]["output"]["entries"]], ["src", "src/a.rs"])

    def test_writes_commands_and_agents_are_off_unless_allowed(self):
        cases = [({"role": "write", "path": "w.txt", "text": "hello"}, "--allow-write"),
                 ({"role": "exec", "argv": ["sh", "-c", "echo hi; exit 3"]}, "--allow-exec"),
                 ({"role": "agent", "dir": "."}, "--allow-agents")]
        for args, flag in cases:
            done, results, _ = self.fan(args)
            self.assertFalse(results[0]["ok"])
            self.assertIn(flag, results[0]["error"])
        done, results, _ = self.fan(cases[0][0], extra=("--allow-write",))
        self.assertTrue(results[0]["ok"])
        self.assertEqual((self.root / "w.txt").read_text(), "hello")
        done, results, _ = self.fan(cases[1][0], extra=("--allow-exec",))
        self.assertEqual((results[0]["output"]["exit_code"], results[0]["output"]["stdout"]), (3, "hi\n"))

    def test_command_keeps_bounded_output_tails(self):
        script = "head -c 1048576 /dev/zero | tr '\\000' x; printf END-OUT; " \
                 "head -c 1048576 /dev/zero | tr '\\000' y >&2; printf END-ERR >&2"
        done, results, _ = self.fan({"role": "exec", "argv": ["sh", "-c", script]}, extra=("--allow-exec",))
        self.assertEqual(done.returncode, 0, done.stderr)
        output = results[0]["output"]
        self.assertEqual(output["exit_code"], 0)
        self.assertFalse(output["timed_out"])
        for stream, marker in (("stdout", "END-OUT"), ("stderr", "END-ERR")):
            self.assertTrue(output[stream].startswith("[... "))
            self.assertTrue(output[stream].endswith(marker))
            self.assertLess(len(output[stream]), 65536 + 80)

    def test_the_model_budget_refuses_calls_past_it(self):
        worker = self.dir / "budget.lua"
        worker.write_text('return { run = function(job)\n'
                          '  local ok = 0\n'
                          '  for _ = 1, 5 do if pcall(model.complete, { prompt = "x" }) then ok = ok + 1 end end\n'
                          '  return { ok = ok }\nend }\n')
        done, results, summary = self.fan({}, worker=worker, extra=("--max-model-calls", "3"))
        self.assertEqual(results[0]["output"], {"ok": 3})
        self.assertEqual(summary["model_calls"], 5)

    def test_allowed_command_runs_without_controller_credentials_in_its_environment(self):
        env = {"PATH":os.environ["PATH"], "HOME":str(self.dir), "LANG":"C",
               "HRNS_API_KEY":"synthetic-only", "HRNS_API_KEY_FILE":"synthetic-path-only",
               "AWS_SECRET_ACCESS_KEY":"synthetic-only", "UNRECOGNIZED_CREDENTIAL":"synthetic-only",
               "SSH_AUTH_SOCK":"synthetic-socket-only"}
        script = 'test -n "$PATH" && test -n "$HOME"'
        for key in ("HRNS_API_KEY", "HRNS_API_KEY_FILE", "AWS_SECRET_ACCESS_KEY", "UNRECOGNIZED_CREDENTIAL", "SSH_AUTH_SOCK"):
            script += ' && test -z "${' + key + '+x}"'
        script += ' && printf usable'
        done, results, _ = self.fan({"role":"exec", "argv":["/bin/sh","-c",script]}, extra=("--allow-exec",), env=env)
        self.assertEqual(done.returncode,0,done.stderr)
        self.assertEqual(results[0]["output"]["exit_code"],0)
        self.assertEqual(results[0]["output"]["stdout"],"usable")

    def test_ssh_transport_keeps_its_agent_socket_but_not_inference_credentials(self):
        commands = self.dir / "bin"
        commands.mkdir()
        marker = self.dir / "ssh-observations.jsonl"
        wrapper = commands / "ssh"
        wrapper.write_text(f'#!{sys.executable}\n'
            'import json, os, sys\n'
            f'path = {str(marker)!r}\n'
            'keys = ["HRNS_API_KEY", "AWS_SECRET_ACCESS_KEY", "UNRECOGNIZED_CREDENTIAL"]\n'
            'entry = {key: key in os.environ for key in keys}\n'
            'entry["ssh_agent_available"] = os.environ.get("SSH_AUTH_SOCK") == "synthetic-socket-only"\n'
            'with open(path, "a") as stream: stream.write(json.dumps(entry) + "\\n")\n'
            'script = sys.argv[-1]\n'
            'if script.startswith("test -x "): sys.exit(1)\n'
            f'if script.endswith(" fan-node"): os.execv({str(BIN)!r}, [{str(BIN)!r}, "fan-node"])\n'
            'sys.stdin.buffer.read()\n')
        wrapper.chmod(0o700)
        env = {"PATH":str(commands), "HOME":str(self.dir), "LANG":"C", "SSH_AUTH_SOCK":"synthetic-socket-only",
               "HRNS_API_KEY":"synthetic-only", "AWS_SECRET_ACCESS_KEY":"synthetic-only", "UNRECOGNIZED_CREDENTIAL":"synthetic-only"}
        done, results, _ = self.fan({"role":"chain", "depth":2}, nodes="fixture-ssh:2",
                                     extra=("--node-binary",str(BIN)), env=env)
        self.assertEqual(done.returncode,0,done.stderr)
        observations = [json.loads(line) for line in marker.read_text().splitlines()]
        self.assertEqual(len(observations),3)  # Probe, upload, node transport.
        for observation in observations:
            self.assertTrue(observation.pop("ssh_agent_available"))
            self.assertFalse(any(observation.values()))

    def test_http_scope(self):
        server = serve(delay_ms=0)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            url = f"http://127.0.0.1:{server.server_address[1]}/page?1"
            done, results, _ = self.fan({"role": "http", "url": url}, extra=("--http", "loopback"))
            self.assertEqual(results[0]["output"], {"status": 200})
            done, results, _ = self.fan({"role": "http", "url": url}, extra=("--http", "none"))
            self.assertIn("not allowed", results[0]["error"])
        finally:
            server.shutdown()


    def test_workers_can_hand_items_to_full_agents_with_their_stderr_kept(self):
        import http.server
        class Model(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args): pass
            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"]))
                body = json.dumps({"choices": [{"message": {"role": "assistant", "content": "child answer"}, "finish_reason": "stop"}],
                                   "usage": {"total_tokens": 12}}).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Model)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            config = self.dir / "agent.json"
            config.write_text(json.dumps({"base_url": f"http://127.0.0.1:{server.server_port}/v1", "model": "scripted", "max_retries": 0}))
            for name in ("a", "b", "c"):
                (self.root / name).mkdir()
            worker = self.dir / "agents.lua"
            worker.write_text('return { roles = { item = function(job) return agent.run { dir = job.dir, objective = "say hi" } end },\n'
                              '  run = function(args) local out = {}\n'
                              '    for _, r in ipairs(fan.map({ { role = "item", dir = "a" }, { role = "item", dir = "b" }, { role = "item", dir = "c" } })) do\n'
                              '      out[#out + 1] = r.output.answer end\n'
                              '    return { answers = out } end }\n')
            out = self.dir / "agents-out"
            done = subprocess.run([BIN, "fan", "--worker", str(worker), "--root", str(self.root), "--nodes", "local:4", "--out", str(out),
                "--model", "fixture:1", "--allow-agents", "--agent-parallel", "2", "--agent-start-interval-ms", "250", "--agent-checkpoint-slots", "--agent-config", str(config)],
                capture_output=True, text=True, timeout=120)
            self.assertEqual(done.returncode, 0, done.stderr)
            results = [json.loads(line) for line in (out / "results.jsonl").read_text().splitlines()]
            self.assertEqual([answer.strip() for answer in results[0]["output"]["answers"]], ["child answer"] * 3)
            for result in results[1:]:
                self.assertEqual((result["output"]["requests"], result["output"]["tokens"]), (1, 12))
            summary = json.loads((out / "summary.json").read_text())
            self.assertEqual(summary["agent_start_interval_ms"], 250)
            self.assertEqual(summary["agent_usage_observed"], {
                "attempts": 3, "exits_observed": 3, "request_reports": 3, "token_reports": 3,
                "requests": 3, "tokens": 36,
            })
            self.assertFalse(summary["usage_complete"])
            self.assertEqual(summary["requests"], 0)
            for name in ("a", "b", "c"):
                self.assertTrue((self.root / name / ".hrns/main.json").read_bytes().startswith(b"HRNSCP02"))
            self.assertGreaterEqual(summary["elapsed_ms"], 500)
            logs = [out / result["output"]["stderr_file"] for result in results[1:]]
            self.assertEqual(len(set(logs)), 3)
            self.assertEqual(set(logs), set((out / "agents").iterdir()))
            self.assertTrue(all(path.parent == out / "agents" and path.suffix == ".stderr"
                                and path.is_file() and path.stat().st_mode & 0o077 == 0 for path in logs))
            self.assertTrue(all(results[index]["output"]["exit_code"] == 0 for index in (1, 2, 3)))
        finally:
            server.shutdown()
            server.server_close()


    def test_child_usage_never_reads_a_linked_journal(self):
        child = self.root / "child"
        state = child / ".hrns"
        child.mkdir()
        state.mkdir(mode=0o700)
        outside = self.dir / "outside.jsonl"
        canary = "outside-usage-canary"
        outside.write_text(json.dumps({"type": "assistant", "requests": 99, "tokens": canary}) + "\n")
        (state / "main.jsonl").symlink_to(outside)
        config = self.dir / "agent.json"
        config.write_text(json.dumps({"model": "scripted", "base_url": "http://127.0.0.1:1/v1", "max_retries": 0}))
        done, results, summary = self.fan({"role": "agent", "dir": "child"},
            extra=("--allow-agents", "--agent-config", str(config)))
        self.assertEqual(done.returncode, 0, done.stderr)
        output = results[0]["output"]
        self.assertNotEqual(output["exit_code"], 0)
        self.assertIsNone(output["requests"])
        self.assertIsNone(output["tokens"])
        self.assertEqual(summary["agent_usage_observed"], {
            "attempts": 1, "exits_observed": 1, "request_reports": 0, "token_reports": 0,
            "requests": None, "tokens": None,
        })
        self.assertFalse(summary["usage_complete"])
        self.assertNotIn(canary, json.dumps(results))
        self.assertIn(canary, outside.read_text())

    def test_queued_agents_do_not_start_after_the_fan_deadline(self):
        import http.server
        requests = []

        class Model(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args): pass

            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"]))
                requests.append(self.path)
                time.sleep(2)
                body = json.dumps({"choices": [{"message": {"role": "assistant", "content": "done"},
                                                "finish_reason": "stop"}]}).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        with http.server.ThreadingHTTPServer(("127.0.0.1", 0), Model) as server:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                config = self.dir / "agent.json"
                config.write_text(json.dumps({"base_url": f"http://127.0.0.1:{server.server_port}/v1",
                                              "model": "scripted", "max_retries": 0}))
                for name in ("first", "queued"):
                    (self.root / name).mkdir()
                worker = self.dir / "agent.lua"
                worker.write_text('return {run = function(job) return agent.run {dir = job.dir, objective = "say hi"} end}')
                jobs = self.dir / "agent-jobs.jsonl"
                jobs.write_text('{"dir":"first"}\n{"dir":"queued"}\n')
                out = self.dir / "deadline-out"
                done = subprocess.run([BIN, "fan", "--worker", str(worker), "--jobs", str(jobs),
                    "--root", str(self.root), "--nodes", "local:2", "--out", str(out), "--model", "fixture:0",
                    "--model-parallel", "1", "--allow-agents", "--agent-parallel", "1",
                    "--agent-start-interval-ms", "250", "--agent-config", str(config), "--deadline", "1", "--retries", "0"],
                    capture_output=True, text=True, timeout=25)
                self.assertNotEqual(done.returncode, 0)
                self.assertEqual(len(requests), 1)
                self.assertEqual(len(list((out / "agents").glob("*.stderr"))), 1)
                results = [json.loads(line) for line in (out / "results.jsonl").read_text().splitlines()]
                self.assertEqual([r["error"] for r in results], ["deadline passed"] * 2)
            finally:
                server.shutdown()


if __name__ == "__main__":
    unittest.main()
