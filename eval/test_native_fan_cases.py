#!/usr/bin/env python3
"""The fan use cases in docs/fan-and-subagents.md, run end to end against a scripted model and local pages.

Each test runs one worker from examples/fan/cases (or the fan-100 and review workers) through `hrns fan` with a
Chat Completions model served here. The server answers by what the system prompt asks, so every branch of a worker
(flagged or not, safe or not, supported or not) is exercised without a real model. Workers that hand items to full
agents run real hrns children against the same server, which answer without tools.
"""
import http.server, json, os, pathlib, re, shutil, signal, subprocess, sys, tempfile, threading, time, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
BIN = os.environ.get("HRNS_BIN", str(ROOT / "target/debug/hrns"))
CASES = ROOT / "examples/fan/cases"


def answer(system, prompt):
    """What the scripted model says, chosen by the instruction it was given."""
    if "Label each numbered line" in system:
        return json.dumps({"labels": ["error" if "ERROR" in line else "info" for line in prompt.splitlines()]})
    if "Translate" in system:
        return "訳: " + prompt.splitlines()[0]
    if "Invent one realistic" in system:
        return json.dumps({"name": "record", "seed": prompt})
    if "Score the text" in system:
        return json.dumps({"score": 9 if "best" in prompt else 3, "reason": "scripted"})
    if "Think briefly" in system:
        return json.dumps({"answer": "42"})
    if "needs_work" in system:
        return json.dumps({"needs_work": "TODO" in prompt, "why": "has a TODO"})
    if "Propose one distinct approach" in system:
        n = re.search(r"idea (\d+)", prompt).group(1)
        return json.dumps({"title": f"idea {n}", "plan": f"plan {n}"})
    if "feasibility" in system:
        return json.dumps({"score": int(re.search(r"idea (\d+)", prompt).group(1))})
    if "Apply the rule" in system:
        if "HARD" in prompt:
            return json.dumps({"safe": False, "why": "touches other files"})
        body = prompt.split(":\n", 1)[1]
        return json.dumps({"safe": True, "text": body.replace("var ", "let ")})
    if "factual claims" in system:
        return json.dumps({"facts": ["claim A", "claim B"]})
    if "supported" in system:
        return json.dumps({"supported": "claim B" not in prompt})
    if system.startswith("Extract the"):
        return json.dumps({"value": "1850" if "outlier" in prompt else "1900"})
    if "review code for" in system:
        return json.dumps({"issues": ["unwrap"] if "unwrap" in prompt else []})
    if "Summarize" in system or prompt.startswith("Summarize") or "Summarize the main article" in prompt:
        return "A short summary."
    return "child answer"


class Model(http.server.BaseHTTPRequestHandler):
    calls = 0
    lock = threading.Lock()
    def log_message(self, *args): pass
    def do_POST(self):
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        system = next((m["content"] for m in request["messages"] if m["role"] == "system" and isinstance(m["content"], str)), "")
        prompt = next((m["content"] for m in reversed(request["messages"]) if m["role"] == "user" and isinstance(m["content"], str)), "")
        with Model.lock: Model.calls += 1
        body = json.dumps({"choices": [{"message": {"role": "assistant", "content": answer(system, prompt)}, "finish_reason": "stop"}],
                           "usage": {"total_tokens": 10}}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class Pages(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args): pass


def start(handler, **kwargs):
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), lambda *a: handler(*a, **kwargs))
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


class FanCases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = start(Model)
        cls.base = f"http://127.0.0.1:{cls.model.server_port}/v1"
    @classmethod
    def tearDownClass(cls):
        cls.model.shutdown()
        cls.model.server_close()
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.dir = pathlib.Path(self.temp.name)
        self.root = self.dir / "root"
        self.root.mkdir()
        self.agent_config = self.dir / "agent.json"
        self.agent_config.write_text(json.dumps({"base_url": self.base, "model": "scripted", "max_retries": 0}))
    def tearDown(self):
        self.temp.cleanup()
    def write(self, files):
        for path, text in files.items():
            (self.root / path).parent.mkdir(parents=True, exist_ok=True)
            (self.root / path).write_text(text)
    def pages(self, files):
        site = self.dir / "site"
        for path, text in files.items():
            (site / path).parent.mkdir(parents=True, exist_ok=True)
            (site / path).write_text(text)
        server = start(Pages, directory=str(site))
        self.addCleanup(server.shutdown)
        return f"http://127.0.0.1:{server.server_port}"
    def fan(self, worker, args=None, jobs=None, extra=()):
        out = self.dir / f"out{time.monotonic_ns()}"
        command = [BIN, "fan", "--worker", str(worker), "--root", str(self.root), "--nodes", "local:16", "--out", str(out),
                   "--model", "scripted", "--retries", "0", "--allow-write", *extra]
        if jobs is not None:
            (self.dir / "jobs.jsonl").write_text("".join(json.dumps(job) + "\n" for job in jobs))
            command += ["--jobs", str(self.dir / "jobs.jsonl")]
        else:
            command += ["--args", json.dumps(args or {})]
        env = dict(os.environ, HRNS_BASE_URL=self.base, HRNS_API_KEY="scripted")
        done = subprocess.run(command, capture_output=True, text=True, timeout=180, env=env)
        records = [json.loads(line) for line in (out / "results.jsonl").read_text().splitlines()]
        self.assertEqual(done.returncode, 0, done.stderr + json.dumps([r for r in records if not r["ok"]])[:2000])
        return records, json.loads((out / "summary.json").read_text()), out
    def agents(self):
        return ("--allow-agents", "--agent-config", str(self.agent_config), "--agent-parallel", "4")

    def agent_budget_worker(self):
        worker = self.dir / "agent-budget.lua"
        worker.write_text("return {run=function() local ok,result=pcall(agent.run,{dir='child',objective='Reply once without tools.',timeout_s=10}); return {launched=ok,result=result} end}")
        (self.root / "child").mkdir()
        config = json.loads(self.agent_config.read_text())
        config.update(max_requests=1, max_total_tokens=10000)
        self.agent_config.write_text(json.dumps(config))
        return worker

    def test_empty_fan_budget_rejects_agents_before_effect_or_model_request(self):
        worker = self.agent_budget_worker()
        for requests,tokens in [(0,10000),(1,0)]:
            with self.subTest(requests=requests,tokens=tokens):
                with Model.lock: before = Model.calls
                records, summary, out = self.fan(worker, extra=(*self.agents(),
                    "--max-model-calls",str(requests),"--max-tokens",str(tokens)))
                with Model.lock: self.assertEqual(Model.calls, before)
                self.assertFalse(records[0]["output"]["launched"])
                self.assertIn("agent model budget is empty",records[0]["output"]["result"])
                self.assertEqual(summary["agent_usage_observed"]["attempts"],0)
                self.assertFalse((self.root/"child/.hrns").exists())
                self.assertFalse((out/"agents").exists())
                journal = [json.loads(line) for line in (out/"settled.jsonl").read_text().splitlines()]
                self.assertFalse(any(row.get("t")=="effect_intent" and row.get("operation")=="agent.run" for row in journal))

    def test_positive_fan_budget_still_allows_one_agent(self):
        worker = self.agent_budget_worker()
        with Model.lock: before = Model.calls
        records, summary, _ = self.fan(worker, extra=(*self.agents(),
            "--max-model-calls","1","--max-tokens","10000"))
        with Model.lock: self.assertEqual(Model.calls,before+1)
        self.assertTrue(records[0]["output"]["launched"])
        self.assertEqual(records[0]["output"]["result"]["exit_code"],0)
        self.assertEqual(summary["agent_usage_observed"]["attempts"],1)

    def test_resume_preserves_failed_child_diagnostic_and_uses_a_new_log(self):
        worker = self.dir/"resume-agent.lua"
        worker.write_text("return {run=function(job) return agent.run({dir=job.dir,objective='Reply once without tools.',timeout_s=10}) end}")
        for name in ["child0","child1"]:(self.root/name).mkdir()
        jobs = self.dir/"resume-jobs.jsonl"
        jobs.write_text(''.join(json.dumps({"dir":name})+'\n' for name in ["child0","child1"]))
        config=json.loads(self.agent_config.read_text());config.update(max_requests=1,invalid_resume_fixture=True)
        self.agent_config.write_text(json.dumps(config))
        out=self.dir/"resume-out"
        argv=[BIN,"fan","--worker",str(worker),"--jobs",str(jobs),"--root",str(self.root),"--out",str(out),
              "--nodes","local:2","--model","fixture:0","--allow-agents","--agent-config",str(self.agent_config),
              "--agent-parallel","1","--agent-start-interval-ms","60000","--deadline","15","--retries","0"]
        env=dict(os.environ,HRNS_BASE_URL=self.base,HRNS_API_KEY="scripted")
        with (self.dir/"first.stdout").open('wb') as stdout,(self.dir/"first.stderr").open('wb') as stderr:
            process=subprocess.Popen(argv,stdout=stdout,stderr=stderr,env=env,start_new_session=True)
            try:
                deadline=time.monotonic()+10;settled=[]
                while time.monotonic()<deadline:
                    journal=out/"settled.jsonl"
                    if journal.exists():
                        rows=[json.loads(line) for line in journal.read_text().splitlines(keepends=True) if line.endswith('\n') and line.strip()]
                        settled=[row for row in rows if 'ok' in row]
                        if settled:break
                    self.assertIsNone(process.poll(),"first fan ended before controlled interruption")
                    time.sleep(.01)
                self.assertEqual(len(settled),1)
                first=settled[0];self.assertNotEqual(first["output"]["exit_code"],0)
                retained=out/first["output"]["stderr_file"];before=retained.read_bytes();self.assertTrue(before)
            finally:
                if process.poll() is None:os.killpg(process.pid,signal.SIGKILL)
                process.wait(timeout=5)
        evidence=os.environ.get('HRNS_FAN_RESUME_EVIDENCE')
        if evidence:
            evidence=pathlib.Path(evidence);evidence.mkdir(parents=True,exist_ok=False)
            shutil.copytree(out,evidence/'before')
            (evidence/'original-diagnostic.bin').write_bytes(before)
        config.pop('invalid_resume_fixture');self.agent_config.write_text(json.dumps(config))
        done=subprocess.run([*argv,"--resume","--agent-start-interval-ms","0"],capture_output=True,text=True,env=env,timeout=20)
        self.assertEqual(done.returncode,0,done.stderr)
        records=[json.loads(line) for line in (out/"results.jsonl").read_text().splitlines()]
        self.assertEqual(json.loads(done.stdout)["resumed"],1)
        self.assertEqual(next(row for row in records if row["id"]==first["id"]),first)
        remaining=[row for row in records if row["id"]!=first["id"]]
        self.assertEqual(len(remaining),1)
        self.assertEqual(remaining[0]["output"]["exit_code"],0)
        if evidence:
            shutil.copytree(out,evidence/'after')
            (evidence/'resume.stdout').write_text(done.stdout);(evidence/'resume.stderr').write_text(done.stderr)
        self.assertEqual(retained.read_bytes(),before,"resumed child overwrote prior failed-child diagnostic")
        paths=[row["output"]["stderr_file"] for row in records]
        self.assertEqual(len(set(paths)),2)
        self.assertTrue(all((out/path).is_file() for path in paths))
        self.assertTrue(all(((out/path).stat().st_mode & 0o077)==0 for path in paths))

    # F1: the fan-100 worker, one job per URL.
    def test_f01_urls_are_fetched_stripped_and_summarized(self):
        base = self.pages({f"p{n}.html": f"<html><title>P{n}</title><script>x=1</script><p>Town {n}</p></html>" for n in range(30)})
        rule = "Summarize the main article of this web page."
        records, summary, _ = self.fan(ROOT / "eval/fan/fan100-worker.lua",
                                       jobs=[{"url": f"{base}/p{n}.html", "rule": rule} for n in range(30)])
        self.assertEqual(summary["passed"], 30)
        self.assertTrue(all(record["output"]["summary"] == "A short summary." for record in records))

    # F2: a tree decides the fan-out: directories, then files times lenses.
    def test_f02_tree_review_fans_out_by_directory_file_and_lens(self):
        self.write({"a/one.rs": "fn f() { x.unwrap() }", "a/b/two.rs": "fn g() {}", "c/three.rs": "fn h() {}", "c/readme.md": "x"})
        records, summary, _ = self.fan(ROOT / "examples/fan/review-tree.lua", {"lenses": ["security", "performance"]})
        self.assertEqual(records[0]["output"], {"dirs": 2, "reviews": 6, "issues": 2})

    def test_f03_log_lines_are_classified_in_batches(self):
        self.write({"app.log": "".join(("ERROR boom\n" if n % 10 == 0 else "ok\n") for n in range(230))})
        records, summary, _ = self.fan(CASES / "f03-classify.lua", {"path": "app.log", "batch": 50, "labels": ["error", "info"]})
        self.assertEqual(records[0]["output"], {"lines": 230, "batches": 5})
        self.assertEqual(json.loads((self.root / "app.log.labels.json").read_text()), {"error": 23, "info": 207})

    def test_f04_crawl_follows_the_links_it_finds_level_by_level(self):
        pages = {"index.html": '<a href="a.html">a</a><a href="b.html">b</a>',
                 "a.html": '<a href="c.html">c</a><a href="index.html">home</a>', "b.html": '<a href="c.html">c</a>',
                 "c.html": '<a href="d.html">d</a>', "d.html": "end"}
        base = self.pages(pages)
        records, summary, _ = self.fan(CASES / "f04-crawl.lua", {"start": f"{base}/index.html", "depth": 2}, extra=("--http", "loopback"))
        # Depth 2 reaches index, a, b and c, once each; d is one level further.
        self.assertEqual(records[0]["output"], {"pages": 4})
        self.assertEqual(summary["jobs"], 5)

    def test_f05_map_reduce_adds_levels_as_the_document_needs(self):
        self.write({"book.txt": "word " * 20000})
        records, summary, _ = self.fan(CASES / "f05-map-reduce.lua", {"path": "book.txt", "chunk": 1000, "group": 8})
        # 100 chunks, then 13 groups, then 2, then 1.
        self.assertEqual(records[0]["output"], {"levels": 4})
        self.assertEqual(summary["jobs"], 1 + 100 + 13 + 2 + 1)
        self.assertEqual((self.root / "book.txt.summary.md").read_text(), "A short summary.")

    def test_f06_every_markdown_file_is_translated_beside_itself(self):
        self.write({"docs/a.md": "# A", "docs/sub/b.md": "# B", "docs/c.ja.md": "既存", "docs/x.txt": "no"})
        records, summary, _ = self.fan(CASES / "f06-translate.lua", {"dir": "docs", "language": "Japanese", "suffix": ".ja.md"})
        self.assertEqual(records[0]["output"], {"files": 2, "written": 2})
        self.assertEqual((self.root / "docs/sub/b.ja.md").read_text(), "訳: # B")

    def test_f07_fixtures_are_generated_one_file_each(self):
        records, summary, _ = self.fan(CASES / "f07-generate.lua", {"count": 120, "kind": "customer record", "dir": "fixtures"})
        self.assertEqual(records[0]["output"], {"written": 120})
        self.assertEqual(len(list((self.root / "fixtures").iterdir())), 120)

    def test_f08_candidates_are_scored_on_every_criterion_and_ranked(self):
        self.write({"cand/a.txt": "plain", "cand/b.txt": "the best one", "cand/c.txt": "plain too"})
        records, summary, _ = self.fan(CASES / "f08-judge.lua", {"dir": "cand", "criteria": ["correctness", "clarity"]})
        ranking = records[0]["output"]["ranking"]
        self.assertEqual((ranking[0]["path"], ranking[0]["total"]), ("cand/b.txt", 18))
        self.assertEqual(summary["jobs"], 1 + 6)

    def test_f09_majority_of_parallel_samples(self):
        records, summary, _ = self.fan(CASES / "f09-vote.lua", {"question": "6 x 7?", "samples": 15})
        self.assertEqual(records[0]["output"], {"answer": "42", "votes": 15, "samples": 15})

    def test_f10_links_are_checked_without_a_model(self):
        base = self.pages({"ok.html": "fine"})
        self.write({"docs/a.md": f"[x]({base}/ok.html) [y]({base}/gone.html)", "docs/b.md": f"[x]({base}/ok.html)"})
        calls = Model.calls
        records, summary, _ = self.fan(CASES / "f10-links.lua", {"dir": "docs"}, extra=("--http", "loopback"))
        self.assertEqual(records[0]["output"], {"links": 2, "broken": 1})
        self.assertEqual(Model.calls, calls)
        self.assertEqual(json.loads((self.root / "broken-links.json").read_text())[0]["files"], ["docs/a.md"])

    def test_c01_triage_by_fan_then_agents_only_for_flagged_files(self):
        self.write({"src/a/one.rs": "// TODO finish", "src/b/two.rs": "fn ok() {}", "src/c/three.rs": "// TODO too"})
        records, summary, out = self.fan(CASES / "c01-triage-then-fix.lua", {"dir": "src", "suffix": "%.rs$", "ask": "Finish the open items."},
                                         extra=self.agents())
        self.assertEqual(records[0]["output"], {"triaged": 3, "flagged": 2, "fixed": 2})
        self.assertEqual(len(list((out / "agents").iterdir())), 2)

    def test_c03_tests_run_at_once_and_only_failures_go_to_agents(self):
        self.write({"p1/ok": "", "p2/x": "", "p3/ok": "", "p4/x": ""})
        records, summary, out = self.fan(CASES / "c03-tests-then-fix.lua",
                                         {"packages": ["p1", "p2", "p3", "p4"], "test": ["sh", "-c", "test -f ok"]},
                                         extra=("--allow-exec", *self.agents()))
        # The scripted agents answer without editing, so the failures stay: the point is who was asked.
        self.assertEqual(records[0]["output"], {"packages": 4, "failing": 2, "fixed": 0})
        self.assertEqual(len(list((out / "agents").iterdir())), 2)

    def test_c05_many_ideas_scored_then_few_prototyped_by_agents(self):
        for n in (1, 2, 3):
            (self.root / f"prototypes/{n}").mkdir(parents=True)
        records, summary, out = self.fan(CASES / "c05-ideas-then-prototype.lua", {"problem": "Cache it.", "ideas": 20, "keep": 3},
                                         extra=self.agents())
        self.assertEqual(records[0]["output"], {"ideas": 20, "scored": 20, "prototyped": 3})
        prototypes = [r for r in records if r["input"].get("role") == "prototype"]
        self.assertEqual(sorted(r["input"]["idea"]["title"] for r in prototypes), ["idea 18", "idea 19", "idea 20"])

    def test_c07_mechanical_rewrites_with_hard_files_escalated(self):
        self.write({"src/a.js": "var x = 1;\n", "src/b.js": "var y = 2; // HARD\n", "src/c/d.js": "var z = 3;\n"})
        records, summary, out = self.fan(CASES / "c07-rewrite-then-escalate.lua", {"dir": "src", "suffix": "%.js$", "rule": "var to let"},
                                         extra=self.agents())
        self.assertEqual(records[0]["output"], {"files": 3, "rewritten": 2, "escalated": 1})
        self.assertEqual((self.root / "src/c/d.js").read_text(), "let z = 3;\n")
        self.assertEqual((self.root / "src/b.js").read_text(), "var y = 2; // HARD\n")

    def test_c09_staged_pipeline_widths_follow_each_stage(self):
        self.write({"reports/r1.txt": "one", "reports/r2.txt": "two", "reports/r3.txt": "three"})
        records, summary, out = self.fan(CASES / "c09-pipeline.lua", {"dir": "reports", "agents": True}, extra=self.agents())
        self.assertEqual(records[0]["output"], {"documents": 3, "facts": 6, "unsupported": 3})
        self.assertEqual(summary["jobs"], 1 + 3 + 6 + 3)

    def test_c10_crawl_then_agents_for_conflicting_sources(self):
        base = self.pages({f"s{n}.html": ("outlier" if n == 4 else "normal") for n in range(6)})
        records, summary, out = self.fan(CASES / "c10-crawl-then-investigate.lua",
                                         {"urls": [f"{base}/s{n}.html" for n in range(6)], "field": "founding year", "agents": True},
                                         extra=("--http", "loopback", *self.agents()))
        self.assertEqual(records[0]["output"], {"pages": 6, "majority": "1900", "conflicting": 1})


if __name__ == "__main__":
    unittest.main()
