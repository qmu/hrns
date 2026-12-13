#!/usr/bin/env python3
"""Fan-out and fan-in behaviour of `hrns fan` on a local node, with no real model."""
import json, os, pathlib, subprocess, sys, tempfile, threading, time, unittest
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from fan_mock_server import serve

ROOT = pathlib.Path(__file__).resolve().parent.parent
BIN = os.environ.get("HRNS_BIN", str(ROOT / "target/debug/hrns"))
WORKER = ROOT / "eval/fixtures/fan_probe_worker.lua"


class Fan(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.dir = pathlib.Path(self.temp.name)
        self.server = serve(delay_ms=300)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"
    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.temp.cleanup()
    def fan(self, jobs, nodes="local:50", model="fixture:50", extra=(), worker=WORKER):
        path = self.dir / "jobs.jsonl"
        path.write_text("".join(json.dumps(job) + "\n" for job in jobs))
        out = self.dir / f"out{time.monotonic_ns()}"
        started = time.monotonic()
        done = subprocess.run([BIN, "fan", "--worker", str(worker), "--jobs", str(path), "--nodes", nodes, "--out", str(out),
            "--model", model, *extra], capture_output=True, text=True, timeout=120)
        results = [json.loads(line) for line in (out / "results.jsonl").read_text().splitlines()]
        return done, results, json.loads((out / "summary.json").read_text()), out, time.monotonic() - started
    def stats(self):
        import urllib.request
        return json.load(urllib.request.urlopen(self.base + "/stats"))

    def test_workers_really_run_at_once_and_results_keep_input_order(self):
        jobs = [{"url": f"{self.base}/page?{index}"} for index in range(200)]
        done, results, summary, out, elapsed = self.fan(jobs, nodes="local:200",
            extra=("--http-start-batch", "16"))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual([result["id"] for result in results], list(range(200)))
        self.assertTrue(all(result["ok"] and result["output"]["chars"] > 100 for result in results))
        # The server, not hrns, counts the concurrency: 200 sequential sleeps would take 60 s.
        self.assertEqual(self.stats()["peak"], 200)
        self.assertLess(elapsed, 10)
        self.assertEqual(summary["model_calls"], 200)
        self.assertEqual((out / "report.md").read_text().count("true"), 200)

    def test_window_bounds_concurrency(self):
        done, _, _, _, _ = self.fan([{"url": f"{self.base}/page?{i}", "no_model": True} for i in range(20)], nodes="local:4")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.stats()["peak"], 4)

    def test_http_start_batch_counts_queue_time_and_preserves_overlap(self):
        worker = self.dir / "worker.lua"
        worker.write_text("""
return {run = function(job)
  local reply, err = http.get(job.url, {timeout_ms = job.timeout_ms})
  if not reply then error(err, 0) end
  return {status = reply.status}
end}
""")
        jobs = [{"url": self.base + "/page", "timeout_ms": 2000} for _ in range(12)]
        jobs.append({"url": self.base + "/page", "timeout_ms": 5})
        done, results, summary, _, _ = self.fan(jobs, model="fixture:0", worker=worker,
            extra=("--retries", "0", "--http", "loopback", "--http-start-batch", "1"))
        self.assertNotEqual(done.returncode, 0)
        self.assertEqual(summary["http_start_batch"], 1)
        self.assertEqual([r["ok"] for r in results], [True] * 12 + [False])
        self.assertIn("timed out", results[-1]["error"])
        self.assertEqual(self.stats()["peak"], 12)

    def test_http_start_batch_requires_a_compatible_node(self):
        fake = self.dir / "bin"
        fake.mkdir()
        ssh = fake / "ssh"
        ssh.write_text("""#!/bin/sh
case "$*" in *"test -x"*) exit 0;; esac
read -r hello
printf '%s\\n' '{"t":"ready"}'
""")
        ssh.chmod(0o755)
        jobs = self.dir / "jobs.jsonl"
        jobs.write_text(json.dumps({"url": self.base + "/page"}) + "\n")
        out = self.dir / "unsupported"
        done = subprocess.run([BIN, "fan", "--worker", str(WORKER), "--jobs", str(jobs),
            "--nodes", "old:1", "--node-binary", str(ssh), "--out", str(out), "--model", "fixture:0",
            "--http-start-batch", "1"], capture_output=True, text=True, timeout=20,
            env=dict(os.environ, PATH=f"{fake}:{os.environ['PATH']}"))
        self.assertNotEqual(done.returncode, 0)
        record = json.loads((out / "results.jsonl").read_text())
        self.assertEqual(record["attempts"], 0)
        self.assertIn("node does not support the requested --http-start-batch", record["error"])

    def test_failures_are_kept_and_one_worker_cannot_hurt_the_others(self):
        jobs = [{"url": f"{self.base}/page"}, {"url": f"{self.base}/redirect"}, {"url": f"{self.base}/chunked"},
            {"url": f"{self.base}/missing"}, {"explode": True}, {"bad_output": True, "url": "x"},
            {"url": "http://127.0.0.1:1/refused"}, {"spin": True}, {"url": "http://no-such-host.invalid/"}]
        done, results, summary, out, _ = self.fan(jobs, extra=("--retries", "0"))
        self.assertNotEqual(done.returncode, 0)
        self.assertEqual([result["ok"] for result in results], [True, True, True] + [False] * 6)
        self.assertIn("HTTP 404", results[3]["error"])
        self.assertIn("boom", results[4]["error"])
        self.assertIn("schema", results[5]["error"])
        self.assertIn("instruction limit", results[7]["error"])
        self.assertEqual(summary["failed"], 6)
        self.assertEqual(len((out / "report.md").read_text().splitlines()), 9)

    def test_retry_is_bounded_and_recorded(self):
        done, results, _, _, _ = self.fan([{"explode": True}], extra=("--retries", "2"))
        self.assertNotEqual(done.returncode, 0)
        self.assertEqual(results[0]["attempts"], 3)
        self.assertEqual(results[0]["earlier_errors"], ["boom", "boom"])

    def test_deadline_settles_every_job(self):
        self.server.shutdown()
        self.server.server_close()
        slow = serve(delay_ms=5000)
        threading.Thread(target=slow.serve_forever, daemon=True).start()
        jobs = [{"url": f"http://127.0.0.1:{slow.server_address[1]}/page"} for _ in range(3)]
        self.server = slow
        done, results, summary, _, elapsed = self.fan(jobs, extra=("--deadline", "1"))
        self.assertNotEqual(done.returncode, 0)
        self.assertEqual(summary["failed"], 3)
        self.assertTrue(all(result["error"] == "deadline passed" for result in results))
        self.assertLess(elapsed, 20)

    def test_lost_node_gives_its_jobs_to_a_live_node(self):
        # A fake ssh runs a real node, then kills it while it holds the job.
        fake = self.dir / "bin"
        fake.mkdir()
        (fake / "ssh").write_text(f"""#!/bin/sh
case "$*" in *"test -x"*) exit 0;; esac
{BIN} fan-node <&0 &
pid=$!
sleep 0.15
kill -9 $pid
exit 1
""")
        (fake / "ssh").chmod(0o755)
        binary = self.dir / "node-binary"
        binary.write_text("x")
        path = dict(os.environ, PATH=f"{fake}:{os.environ['PATH']}")
        (self.dir / "jobs.jsonl").write_text((json.dumps({"url": f"{self.base}/page"}) + "\n") * 2)
        out = self.dir / "lost"
        done = subprocess.run([BIN, "fan", "--worker", str(WORKER), "--jobs", str(self.dir / "jobs.jsonl"), "--nodes", "dying:1,local:1",
            "--node-binary", str(binary), "--out", str(out), "--model", "fixture:0"], capture_output=True, text=True, timeout=60, env=path)
        self.assertEqual(done.returncode, 0, done.stderr)
        results = [json.loads(line) for line in (out / "results.jsonl").read_text().splitlines()]
        self.assertTrue(all(result["ok"] and result["node"] == "local" for result in results))
        result = next(result for result in results if result["attempts"] == 2)
        self.assertIn("node dying lost", result["earlier_errors"][0])

    def test_child_stops_when_its_parent_is_gone(self):
        # PID 1 is never this child's parent, so the child sees its parent as gone.
        started = time.monotonic()
        child = subprocess.Popen([BIN, "--web", "--root", str(self.dir)], env=dict(os.environ, HRNS_PARENT_PID="1"),
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
        child.wait(timeout=20)
        self.assertLess(time.monotonic() - started, 20)

    def test_a_killed_parent_keeps_settled_jobs_and_resume_runs_only_the_rest(self):
        jobs = [{"url": f"{self.base}/page?{i}", "no_model": True} for i in range(12)]
        path, out = self.dir / "jobs.jsonl", self.dir / "run"
        path.write_text("".join(json.dumps(job) + "\n" for job in jobs))
        argv = [BIN, "fan", "--worker", str(WORKER), "--jobs", str(path), "--nodes", "local:2", "--out", str(out), "--model", "fixture:0"]
        parent = subprocess.Popen(argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        settled = out / "settled.jsonl"
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline and (not settled.exists() or len(settled.read_text().splitlines()) < 4):
            time.sleep(0.05)
        parent.kill()
        parent.wait()
        kept = {json.loads(line)["id"] for line in settled.read_text().splitlines() if line.endswith("}")}
        self.assertGreaterEqual(len(kept), 4)
        self.assertLess(len(kept), 12)
        self.assertFalse((out / "summary.json").exists())
        before = self.stats()["requests"]
        done = subprocess.run(argv + ["--resume"], capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        results = [json.loads(line) for line in (out / "results.jsonl").read_text().splitlines()]
        self.assertEqual([result["id"] for result in results], list(range(12)))
        self.assertTrue(all(result["ok"] for result in results))
        summary = json.loads((out / "summary.json").read_text())
        self.assertEqual(summary["resumed"], len(kept))
        self.assertFalse(summary["usage_complete"])
        # Only the jobs that had not settled were fetched again.
        self.assertEqual(self.stats()["requests"] - before, 12 - len(kept))
        again = subprocess.run(argv + ["--resume"], capture_output=True, text=True)
        self.assertNotEqual(again.returncode, 0)
        self.assertIn("already finished", again.stderr)

    def test_resume_preserves_the_unconfirmed_effect_after_parent_kill(self):
        worker, marker, out = self.dir / "effect.lua", self.dir / "marker", self.dir / "run"
        worker.write_text("""return { run = function()
          proc.run({"sh", "-c", "printf x >> marker"})
          sleep(10000)
          return {}
        end }""")
        argv = [BIN, "fan", "--worker", str(worker), "--root", str(self.dir), "--nodes", "local:1",
                "--out", str(out), "--allow-exec", "--model", "fixture:0"]
        parent = subprocess.Popen(argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            deadline = time.monotonic() + 8
            while parent.poll() is None and time.monotonic() < deadline:
                if marker.exists() and marker.read_text() == "x":
                    break
                time.sleep(0.05)
            self.assertEqual(marker.read_text(), "x")
        finally:
            if parent.poll() is None:
                parent.kill()
            parent.wait(timeout=5)
        journal = out / "settled.jsonl"
        self.assertEqual(json.loads(journal.read_text())["t"], "effect_intent")
        # Reopening also repairs an incomplete tail before further append.
        with journal.open("a") as file:
            file.write('{"partial":')
        resumed = subprocess.run(argv + ["--resume"], capture_output=True, text=True, timeout=20)
        self.assertNotEqual(resumed.returncode, 0)
        record = json.loads((out / "results.jsonl").read_text())
        self.assertFalse(record["ok"])
        self.assertTrue(record["effects_may_have_occurred"])
        self.assertEqual(record["attempts"], 1)
        self.assertEqual(marker.read_text(), "x")
        self.assertEqual(json.loads(journal.read_text())["t"], "effect_intent")

    def test_resume_refuses_different_jobs(self):
        path, out = self.dir / "jobs.jsonl", self.dir / "run"
        path.write_text("{}\n")
        argv = [BIN, "fan", "--worker", str(WORKER), "--jobs", str(path), "--nodes", "local:1", "--out", str(out), "--model", "fixture:0"]
        subprocess.run(argv, capture_output=True, text=True)
        (out / "summary.json").unlink()
        path.write_text("{}\n{}\n")
        done = subprocess.run(argv + ["--resume"], capture_output=True, text=True)
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("differ", done.stderr)

    def test_output_directory_is_never_reused(self):
        (self.dir / "jobs.jsonl").write_text("{}\n")
        done = subprocess.run([BIN, "fan", "--worker", str(WORKER), "--jobs", str(self.dir / "jobs.jsonl"), "--nodes", "local:1",
            "--out", str(self.dir), "--model", "fixture:0"], capture_output=True, text=True)
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("new directory", done.stderr)


if __name__ == "__main__":
    unittest.main()
