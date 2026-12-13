#!/usr/bin/env python3
"""The subagent cases S2, S3 and S5-S10 in docs/fan-and-subagents.md, each run end to end with a scripted model.

A scripted parent calls the `subagents` tool once; each child is a real Full hrns in its own directory, driven by a
scripted model that issues the tool calls the case needs (run commands, read their output, write and edit files,
run again). The case's own check command, run by the `subagents` tool, decides whether the child's work holds.
S1 and S4 are measured with a real model by the comparison suite.
"""
import http.server, json, os, pathlib, re, subprocess, tempfile, threading, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
BIN = os.environ.get("HRNS_BIN", str(ROOT / "target/debug/hrns"))


def tool(name, **arguments):
    return (name, arguments)


def sh(command):
    return tool("exec", argv=["sh", "-c", command])


# The steps each child takes, chosen by the case tag in its objective. Every step needs the previous one's effect.
SCRIPTS = {
    # S2: the same migration, done differently because each service stores its settings differently.
    "S2-ini": [sh("cat config.ini"), tool("write", path="config.toml", content='port = 8080\n'), sh("rm config.ini")],
    "S2-json": [sh("cat config.json"), tool("write", path="config.toml", content='port = 9090\n'), sh("rm config.json")],
    # S3: reproduce an intermittent failure by running it many times, then record the cause found in the output.
    "S3": [sh("for i in 1 2 3 4 5 6 7 8; do sh test.sh || echo FAILED_RUN $i; done > runs.txt; cat runs.txt"),
           sh("grep -c FAILED_RUN runs.txt"),
           tool("write", path="cause.md", content="Fails when the seed file is odd: test.sh reads an unsorted list.\n")],
    # S5: upgrade a dependency, see the build break, fix the call site, build again.
    "S5": [sh("sed -i.bak 's/lib=1/lib=2/' deps.txt && sh build.sh; echo exit $?"),
           sh("sed -i.bak 's/old_call/new_call/' app.txt && sh build.sh")],
    # S6: write an experiment for a hypothesis, run it, record what it showed.
    "S6": [tool("write", path="experiment.sh", content="n=0; for i in $(seq 1 1000); do n=$((n+i)); done; echo $n\n"),
           sh("sh experiment.sh > result.txt; cat result.txt"),
           sh("test \"$(cat result.txt)\" = 500500 && echo confirmed > verdict.txt")],
    # S7: run the subproject, then write its README from what it printed.
    "S7": [sh("sh run.sh > usage.txt; cat usage.txt"), sh("{ echo '# Tool'; echo; echo 'Usage:'; cat usage.txt; } > README.md")],
    # S8: measure, change the slow part, measure again.
    "S8": [sh("sh bench.sh"), tool("write", path="work.sh", content="echo done\n"), sh("sh bench.sh")],
    # S9: build a reproduction that shows the suspected issue really happens.
    "S9": [sh("cat handler.sh"), tool("write", path="repro.sh", content="out=$(sh handler.sh '../secret'); test \"$out\" = 'read ../secret'\n"),
           sh("sh repro.sh && echo reproduced")],
    # S10: one task, three different ways, each passing the same test.
    "S10-loop": [tool("write", path="sum.sh", content="n=0; for i in $(seq 1 \"$1\"); do n=$((n+i)); done; echo $n\n"), sh("sh test.sh")],
    "S10-formula": [tool("write", path="sum.sh", content="echo $(( $1 * ($1 + 1) / 2 ))\n"), sh("sh test.sh")],
    "S10-awk": [tool("write", path="sum.sh", content="seq 1 \"$1\" | awk '{s+=$1} END {print s}'\n"), sh("sh test.sh")],
}


class Model(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args): pass
    def do_POST(self):
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        text = json.dumps(request["messages"])
        tag = re.search(r"\[(S\d+(?:-[a-z]+)?)\]", text)
        steps = SCRIPTS.get(tag.group(1), []) if tag else []
        done = sum(1 for message in request["messages"] if message["role"] == "tool")
        if done < len(steps):
            name, arguments = steps[done]
            message = {"role": "assistant", "content": None, "tool_calls": [{"id": f"c{done}", "type": "function",
                       "function": {"name": name, "arguments": json.dumps(arguments)}}]}
        else:
            message = {"role": "assistant", "content": "Done."}
        body = json.dumps({"choices": [{"message": message, "finish_reason": "tool_calls" if message.get("tool_calls") else "stop"}],
                           "usage": {"total_tokens": 10}}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class SubagentCases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Model)
        cls.server.daemon_threads = True
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.dir = pathlib.Path(self.temp.name)
        self.root = self.dir / "ws"
        self.root.mkdir()
    def tearDown(self):
        self.temp.cleanup()
    def files(self, files):
        for path, text in files.items():
            (self.root / path).parent.mkdir(parents=True, exist_ok=True)
            (self.root / path).write_text(text)
    def subagents(self, tasks):
        fixture = self.dir / "fixture.json"
        fixture.write_text(json.dumps([
            {"role": "assistant", "content": None, "tool_calls": [{"id": "s", "type": "function",
             "function": {"name": "subagents", "arguments": json.dumps({"tasks": tasks})}}]},
            {"role": "assistant", "content": "All done."}]))
        config = self.dir / "config.json"
        config.write_text(json.dumps({"model": "scripted", "base_url": f"http://127.0.0.1:{self.server.server_port}/v1",
                                      "max_retries": 0, "max_subagents": 8}))
        done = subprocess.run([BIN, "--root", str(self.root), "--preset", "full", "--allow-exec", "--config", str(config),
                               "--fixture", str(fixture), "-p", "Do the tasks."], capture_output=True, text=True, timeout=180)
        self.assertEqual(done.returncode, 0, done.stderr[-3000:])
        for task in tasks:
            # Every child really ran in its directory, and the case's check holds afterwards.
            self.assertTrue((self.root / task["dir"] / ".hrns/main.jsonl").exists(), task["dir"])
            check = subprocess.run(["sh", "-c", task["check"]], cwd=self.root / task["dir"], capture_output=True, text=True)
            self.assertEqual(check.returncode, 0, f'{task["dir"]}: {task["check"]}')

    def test_s02_the_same_migration_in_services_built_differently(self):
        self.files({"svc-a/config.ini": "port=8080\n", "svc-b/config.json": '{"port": 9090}\n'})
        self.subagents([{"dir": "svc-a", "objective": "[S2-ini] Move settings to config.toml.", "check": "test -f config.toml && ! test -f config.ini"},
                        {"dir": "svc-b", "objective": "[S2-json] Move settings to config.toml.", "check": "test -f config.toml && ! test -f config.json"}])
        self.assertEqual((self.root / "svc-a/config.toml").read_text(), "port = 8080\n")
        self.assertEqual((self.root / "svc-b/config.toml").read_text(), "port = 9090\n")
        self.assertFalse((self.root / "svc-a/config.ini").exists())

    def test_s03_an_intermittent_failure_is_reproduced_and_explained(self):
        self.files({"flaky/test.sh": 'n=$(cat count 2>/dev/null || echo 0); n=$((n+1)); echo $n > count; test $((n % 3)) -ne 0\n'})
        self.subagents([{"dir": "flaky", "objective": "[S3] Find why test.sh fails sometimes.", "check": "grep -q FAILED_RUN runs.txt && test -s cause.md"}])
        self.assertEqual((self.root / "flaky/runs.txt").read_text().count("FAILED_RUN"), 2)

    def test_s05_dependency_upgrade_breaks_the_build_and_the_child_fixes_it(self):
        build = 'grep -q lib=2 deps.txt && grep -q new_call app.txt\n'
        self.files({f"pkg{n}/deps.txt": "lib=1\n" for n in (1, 2)} | {f"pkg{n}/app.txt": "old_call()\n" for n in (1, 2)}
                   | {f"pkg{n}/build.sh": build for n in (1, 2)})
        self.subagents([{"dir": f"pkg{n}", "objective": "[S5] Upgrade lib to 2 and keep the build passing.", "check": "sh build.sh"} for n in (1, 2)])
        for n in (1, 2):
            self.assertEqual((self.root / f"pkg{n}/app.txt").read_text(), "new_call()\n")

    def test_s06_hypotheses_tested_with_experiment_code(self):
        self.files({"h1/.keep": "", "h2/.keep": ""})
        self.subagents([{"dir": d, "objective": "[S6] Test the hypothesis that the sum is 500500.", "check": "grep -q confirmed verdict.txt"} for d in ("h1", "h2")])
        self.assertEqual((self.root / "h1/result.txt").read_text(), "500500\n")

    def test_s07_readmes_written_from_running_each_subproject(self):
        self.files({"tool-a/run.sh": "echo 'tool-a --input FILE'\n", "tool-b/run.sh": "echo 'tool-b serve PORT'\n"})
        self.subagents([{"dir": d, "objective": "[S7] Write README.md from running it.", "check": f"grep -q '{d} ' README.md"} for d in ("tool-a", "tool-b")])
        self.assertIn("tool-b serve PORT", (self.root / "tool-b/README.md").read_text())

    def test_s08_hot_spots_measured_changed_and_measured_again(self):
        bench = 'start=$(date +%s); sh work.sh >/dev/null; end=$(date +%s); echo $((end-start))\n'
        self.files({f"hot{n}/bench.sh": bench for n in (1, 2)} | {f"hot{n}/work.sh": "sleep 2; echo done\n" for n in (1, 2)})
        self.subagents([{"dir": f"hot{n}", "objective": "[S8] Make work.sh fast.", "check": 'test "$(sh bench.sh)" -lt 1'} for n in (1, 2)])
        self.assertEqual((self.root / "hot1/work.sh").read_text(), "echo done\n")

    def test_s09_a_suspected_issue_is_proved_with_a_reproduction(self):
        self.files({"svc/handler.sh": 'echo "read $1"\n'})
        self.subagents([{"dir": "svc", "objective": "[S9] Prove or refute path traversal in handler.sh.", "check": "sh repro.sh"}])
        self.assertTrue((self.root / "svc/repro.sh").exists())

    def test_s10_one_task_three_ways_each_passing_the_same_test(self):
        test = 'test "$(sh sum.sh 100)" = 5050\n'
        ways = ("loop", "formula", "awk")
        self.files({f"way-{w}/test.sh": test for w in ways})
        self.subagents([{"dir": f"way-{w}", "objective": f"[S10-{w}] Implement sum.sh.", "check": "sh test.sh"} for w in ways])
        bodies = {(self.root / f"way-{w}/sum.sh").read_text() for w in ways}
        self.assertEqual(len(bodies), 3)
        for w in ways:
            self.assertEqual(subprocess.run(["sh", "sum.sh", "10"], cwd=self.root / f"way-{w}", capture_output=True, text=True).stdout, "55\n")


if __name__ == "__main__":
    unittest.main()
