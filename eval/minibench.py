#!/usr/bin/env python3
"""minibench: direct same-model harness comparison, one JSON line per (harness, task, repetition).

  python3 minibench.py calibrate                       # offline: seed must fail, reference must pass
  python3 minibench.py parse HARNESS STDOUT_FILE       # offline: usage parser on a recorded stream
  python3 minibench.py run --plan plan.json --out results.jsonl
"""
import argparse, hashlib, importlib.util, json, os, random, shutil, signal, subprocess, sys, tempfile, time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent / "replan"))
import minibench_offline as offline

sys.dont_write_bytecode = True
EVAL = Path(os.environ.get("MINIBENCH_EVAL_DIR", Path(__file__).resolve().parent))
WORK = Path.home() / "Library/Caches/agent-worktrees/hrns/minibench"
PROMPT = ("You are working in this repository. README.md states the task. Complete it in place, "
          "run the relevant checks, and finish with a brief truthful report. Do not ask questions.")
SANDBOX = ('(version 1)(allow default)(deny network*)(deny file-write*)'
           '(allow file-write* (subpath "{tmp}") (subpath "/private/var/folders") (literal "/dev/null"))')
# src/lib.rs is compiled as its own crate, so `crate::` paths in a multi-file task resolve as under Cargo.
DRIVER = ('fn main() {{ for input in std::env::args().skip(1) {{ '
          'let r = subject::run(&input);\n for b in r.as_bytes() {{ print!("{{:02x}}", b); }} println!(); }} }}\n')


def load(name, relative):
    spec = importlib.util.spec_from_file_location(name, EVAL / relative)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def catalog():
    """name -> seed files, hidden cases, reference files, protected paths. Rust, pub fn run(&str)->String."""
    stable, frame = load("mb_stable", "stable_tasks_v1/tasks.py"), load("mb_frame", "frame_task_v1/oracle.py")
    journal, v1, v2 = (load("mb_journal", "journal_task_v1/oracle.py"), load("mb_v1", "coding_tasks_v1.py"),
                       load("mb_v2", "coding_tasks_v2.py"))
    hard = load("mb_hard", "hard_tasks_v1/tasks.py")
    long = load("mb_long", "long_tasks_v1/tasks.py")
    sprawl = load("mb_sprawl", "sprawl_task_v1/tasks.py")
    chain = load("mb_chain", "chain_task_v1/tasks.py")
    read = lambda relative: (EVAL / relative).read_text()
    rows = {
        "ttl-cache": (stable.seed("ttl-cache"), stable.task("ttl-cache")["cases"],
                      {"src/lib.rs": read("stable_tasks_v1/ttl_cache.rs")}),
        "csv-record": (stable.seed("csv-record"), stable.task("csv-record")["cases"],
                       {"src/lib.rs": read("stable_tasks_v1/csv_record.rs")}),
        "frame-repair": (frame.seed(), frame.task()["cases"],
                         {f"src/{n}.rs": read(f"frame_task_v1/reference/{n}.rs") for n in ("decoder", "transport")}),
        "journal-repair": (journal.seed(), journal.task()["cases"],
                           {f"src/{n}.rs": read(f"journal_task_v1/reference/{n}.rs") for n in ("lib", "parser", "engine")}),
        "graph-build": (v2.seed(), v2.task()["cases"], {"src/lib.rs": read("coding_reference_v2/build_graph.rs")}),
        "intervals": (v1.seed("intervals"), v1.task("intervals")["cases"],
                      {"src/lib.rs": read("coding_reference_v1/intervals.rs")}),
        "ledger": (v1.seed("ledger"), v1.task("ledger")["cases"], {"src/lib.rs": read("coding_reference_v1/ledger.rs")}),
        "expr-eval": (hard.seed("expr-eval"), hard.task("expr-eval")["cases"],
                      {"src/lib.rs": read("hard_tasks_v1/expr_eval.rs")}),
        "lot-fifo": (hard.seed("lot-fifo"), hard.task("lot-fifo")["cases"],
                     {"src/lib.rs": read("hard_tasks_v1/lot_fifo.rs")}),
        "ops-suite": (long.seed("ops-suite"), long.task("ops-suite")["cases"],
                      {f"src/{op}.rs": read(f"long_tasks_v1/reference/{op}.rs") for op in long.OPS}),
        "sprawl-fix": (sprawl.seed("sprawl-fix"), sprawl.task("sprawl-fix")["cases"],
                       sprawl.sources("reference")),
    }
    tasks = {name: dict(seed=seed, cases=cases, reference=reference,
                       protected=[p for p in ("README.md", "Cargo.toml", "tests/public.rs") if p in seed])
            for name, (seed, cases, reference) in rows.items()}
    chain_seed = chain.seed(chain.NAME)
    tasks[chain.NAME] = dict(seed=chain_seed, cases=chain.task(chain.NAME)["cases"],
                            reference=chain.reference(),
                            protected=[p for p in chain_seed if not p.startswith("src/")],
                            protected_dirs=("tests",),
                            executable=("next",))
    return tasks


def materialize(files, root, *, executable=()):
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    for name in executable:
        path = root / name
        path.chmod(path.stat().st_mode | 0o111)
    for args in (["init", "-q"], ["add", "-A"],
                 ["-c", "user.name=bench", "-c", "user.email=bench@local", "commit", "-qm", "task"]):
        subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)


def sandboxed(command, tmp, timeout):
    return subprocess.run(["sandbox-exec", "-p", SANDBOX.format(tmp=tmp), *command],
                          capture_output=True, text=True, timeout=timeout)


def protected_ok(task, root):
    for name in task.get("protected_dirs", ()):
        directory = root / name
        if directory.is_symlink() or not directory.is_dir():
            return False
        paths = {p.relative_to(root).as_posix() for p in directory.rglob("*")
                 if p.is_symlink() or not p.is_dir()}
        if paths != {p for p in task["protected"] if p.startswith(name + "/")}:
            return False
    for name in task["protected"]:
        path = root / name
        if (path.is_symlink() or not path.is_file()
                or path.read_text(errors="replace") != task["seed"][name]):
            return False
        if name in task.get("executable", ()) and not (path.stat().st_mode & 0o100):
            return False
    return True


def grade(task, root):
    """Hidden cases against the final source; submitted code runs without network or outside writes."""
    protected = protected_ok(task, root)
    expected = [e for _, e in task["cases"]]
    result = dict(passed=False, cases=len(expected), matching=0, protected_ok=protected)
    with tempfile.TemporaryDirectory(prefix="mb-grade-") as tmp:
        tmp = os.path.realpath(tmp)
        Path(tmp, "driver.rs").write_text(DRIVER.format())
        try:
            flags = ["rustc", "--edition=2024", "-C", "opt-level=1", "-A", "warnings"]
            built = sandboxed([*flags, "--crate-type", "rlib", "--crate-name", "subject", str(root / "src/lib.rs"),
                               "-o", f"{tmp}/libsubject.rlib"], tmp, 180)
            if not built.returncode:
                built = sandboxed([*flags, "--extern", f"subject={tmp}/libsubject.rlib",
                                   f"{tmp}/driver.rs", "-o", f"{tmp}/subject"], tmp, 180)
            if built.returncode:
                return dict(result, reason="compile")
            run = sandboxed([f"{tmp}/subject", *[i for i, _ in task["cases"]]], tmp, 30)
            actual = [bytes.fromhex(line).decode() for line in run.stdout.splitlines()]
        except (subprocess.TimeoutExpired, ValueError) as error:
            return dict(result, reason=type(error).__name__)
    matching = sum(a == b for a, b in zip(actual, expected))
    return dict(result, matching=matching, passed=protected and run.returncode == 0 and actual == expected)


def command(harness, plan, root, out, prompt=PROMPT):
    model, effort, providers = plan["model"], plan["effort"], plan.get("providers", {})
    if harness == "hrns" or harness.startswith("hrns:"):
        config = out / "hrns-config.json"
        profile = harness.partition(":")[2] or plan.get("hrns_profile", "core")
        argv = [plan["hrns_binary"], "--root", str(root)]
        if plan.get("hrns_profile_supported", True): argv += ["--profile", profile]
        argv += ["--access", plan.get("hrns_access", "hermetic"), "--model", model,
                "--effort", effort, "--json"]
        if plan.get("batched_inspection_recipe"):
            argv += ["--plugin", str(Path(__file__).resolve().parents[1] / "recipes/batched_inspection.lua")]
        if plan.get("focused_checks_recipe"):
            argv += ["--plugin", str(Path(__file__).resolve().parents[1] / "recipes/focused_checks.lua")]
        if plan.get("responses_cache_recipe"):
            argv += ["--plugin", str(Path(__file__).resolve().parents[1] / "recipes/responses_cache.lua")]
        if plan.get("hrns_connection"):
            argv += ["--connection", plan["hrns_connection"]]
        if plan.get("hrns_context_bytes") or plan.get("hrns_config"):
            if out.exists():
                values=dict(plan.get("hrns_config") or {})
                if plan.get("hrns_context_bytes"): values["context_bytes"]=plan["hrns_context_bytes"]
                config.write_text(json.dumps(values))
            argv += ["--config", str(config)]
        return argv + ["-p", prompt]
    if harness == "codex":
        return ["codex", "exec", "--json", "--ephemeral", "--ignore-user-config", "--skip-git-repo-check",
                "-s", "danger-full-access", "-C", str(root), "-m", model,
                "-c", f'model_reasoning_effort="{effort}"', prompt]
    if harness == "pi":
        return ["pi", "-p", "--mode", "json", "--no-session", "--no-extensions", "--no-skills",
                "--no-prompt-templates", "--no-mcp", "--model", f"{providers['pi']}/{model}:{effort}", prompt]
    if harness == "opencode":
        server_args = [] if plan.get("opencode_shared_server") else ["--standalone"]
        return ["opencode", "run", *server_args, "--format", "json", "--auto",
                "-m", f"{providers['opencode']}/{model}#{effort}", prompt]
    if harness == "claude":
        # stream-json: usage arrives per assistant message, so a cell cut by the wall limit still shows what it spent
        return ["claude", "-p", prompt, "--output-format", "stream-json", "--verbose", "--no-session-persistence",
                "--permission-mode", "bypassPermissions", "--safe-mode", "--strict-mcp-config",
                "--model", model, "--effort", effort]
    raise ValueError(harness)


def claude_events(stdout):
    """Claude Code output: one JSON object (--output-format json, older rows) or JSON lines (stream-json)."""
    try:
        data = json.loads(stdout)
        return [data] if isinstance(data, dict) else []
    except ValueError:
        events = []
        for line in stdout.splitlines():
            try:
                events.append(json.loads(line))
            except ValueError:
                pass
        return events


def usage(harness, stdout):
    """input includes cached tokens for every harness; a value nobody reported stays None."""
    total = dict(input_tokens=0, cached_tokens=0, output_tokens=0, requests=0)
    events = []
    for line in stdout.splitlines():
        if line.startswith("{"):
            try:
                events.append(json.loads(line))
            except ValueError:
                pass
    if harness == "claude":
        events = claude_events(stdout)
        result = next((e for e in reversed(events) if e.get("type") == "result"), None)
        if result is not None:
            u, requests, partial = result["usage"], result.get("num_turns"), False
        else:                     # no final result (wall limit): sum each assistant message's last usage
            last = {}
            for e in events:
                if e.get("type") == "assistant" and (e.get("message") or {}).get("usage"):
                    last[e["message"].get("id")] = e["message"]["usage"]
            if not last:
                raise KeyError("usage")
            keys = ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens", "output_tokens")
            u = {k: sum(v.get(k, 0) for v in last.values()) for k in keys}
            requests, partial = len(last), True
        cached = u.get("cache_read_input_tokens", 0)
        return dict(input_tokens=u["input_tokens"] + cached + u.get("cache_creation_input_tokens", 0),
                    cached_tokens=cached, output_tokens=u["output_tokens"], requests=requests,
                    **({"usage_partial": True} if partial else {}))
    if harness == "hrns" or harness.startswith("hrns:"):
        last = [e["event"] for e in events if e.get("event", {}).get("type") in ("assistant", "compaction")][-1]
        t = last.get("telemetry_total") or {}
        def measured(key):
            return t.get(key) if t.get(key + "_reported", last["requests"]) == last["requests"] else None
        return dict(input_tokens=measured("input_tokens"), cached_tokens=measured("cached_tokens"),
                    output_tokens=measured("output_tokens"), requests=last["requests"], tokens_counter=last["tokens"])
    for event in events:
        if harness == "codex" and event.get("type") == "turn.completed":
            u = event["usage"]
            total["input_tokens"] += u["input_tokens"]
            total["cached_tokens"] += u.get("cached_input_tokens", 0)
            total["output_tokens"] += u["output_tokens"]
            total["requests"] = None  # Codex reports turns, not model requests
        elif harness == "pi" and event.get("type") == "message_end" and event["message"].get("role") == "assistant":
            u = event["message"]["usage"]
            total["input_tokens"] += u["input"] + u.get("cacheRead", 0) + u.get("cacheWrite", 0)
            total["cached_tokens"] += u.get("cacheRead", 0)
            total["output_tokens"] += u["output"]
            total["requests"] += 1
        elif harness == "opencode" and event.get("type") == "step_finish":
            t = event["part"]["tokens"]
            cache = t.get("cache") or {}
            total["input_tokens"] += t["input"] + cache.get("read", 0) + cache.get("write", 0)
            total["cached_tokens"] += cache.get("read", 0)
            total["output_tokens"] += t["output"]
            total["requests"] += 1
    if total["input_tokens"] == 0:
        raise ValueError("no usage records")
    return total


def stream_answer(harness, stdout):
    """Assistant text from a Codex, Pi or OpenCode JSON event stream."""
    events = []
    for line in stdout.splitlines():
        if line.startswith("{"):
            try: events.append(json.loads(line))
            except ValueError: pass
    if harness == "pi":
        return "\n".join(c.get("text", "") for e in events
                         if e.get("type") == "message_end" and e.get("message", {}).get("role") == "assistant"
                         for c in e["message"].get("content", []) if c.get("type") == "text")
    if harness == "opencode":
        return "\n".join(e["part"].get("text", "") for e in events if e.get("type") == "text" and "part" in e)
    return "\n".join(e.get("item", {}).get("text", "") for e in events
                     if e.get("type") == "item.completed" and e.get("item", {}).get("type") == "agent_message")


def version(binary):
    try:
        out = subprocess.run([binary, "--version"], capture_output=True, text=True, timeout=30)
        return (out.stdout or out.stderr).strip().splitlines()[0]
    except (OSError, IndexError, subprocess.TimeoutExpired):
        return None


def binary_sha(binary):
    path = shutil.which(binary)
    return hashlib.sha256(Path(path).resolve().read_bytes()).hexdigest() if path else None


def reported(harness, stdout, plan):
    if not harness.startswith("hrns"):
        return dict(configuration="claude:clean" if harness == "claude" else harness,
                    connection_kind="claude_cli" if harness == "claude" else harness,
                    first_input_tokens=None)
    events = [json.loads(line) for line in stdout.splitlines() if line.startswith("{")]
    result = next((event for event in reversed(events) if event.get("type") == "result"), {})
    done = next((event.get("event", {}) for event in reversed(events)
                 if event.get("event", {}).get("type") == "done"), {})
    first = next((event["event"].get("telemetry", {}).get("input_tokens") for event in events
                  if event.get("event", {}).get("type") == "assistant"), None)
    expected = dict(profile=harness.partition(":")[2] or plan.get("hrns_profile", "core"),
                    access=plan.get("hrns_access", "hermetic"), model=plan["model"],
                    effort=plan["effort"], connection_kind=plan.get("hrns_connection_kind"),
                    context_limit_bytes=plan.get("hrns_context_bytes"))
    expected = {key: value for key, value in expected.items() if value is not None}
    return dict(configuration=harness, connection_kind=result.get("connection_kind"),
                first_input_tokens=first, done_status=done.get("status"),
                reported_result=result, config_match=all(result.get(k) == v for k, v in expected.items()))


class TreeMemory:
    """Peak summed RSS (KiB) of the harness, sampled every 0.2 s with ps. `peak_tree_rss_kib` counts the whole
    process tree; `peak_harness_rss_kib` stops at tool subprocesses (shells, cargo, rustc, git, linkers, the
    task's own binaries), so the compiler a coding task runs does not stand in for the harness's own weight."""
    TOOLS = {"sh", "bash", "zsh", "dash", "fish", "cargo", "rustc", "rustdoc", "rustup", "git", "cc", "clang", "ld",
             "ld64", "make", "python3", "python", "sed", "grep", "rg", "find", "cat", "ls", "curl", "nc", "sleep",
             "env", "xargs", "head", "tail", "sort", "diff", "patch", "perl", "awk", "timeout", "sandbox-exec"}

    def __init__(self, pid, root=None):
        import threading
        self.pid, self.root = pid, str(root) if root else None
        self.peak = self.harness = self.samples = 0
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.loop, daemon=True)
        self.thread.start()

    def tool(self, command):
        command = command.strip()
        if command.startswith("(") and command.endswith(")"):   # ps shows exiting or just-forked processes as (name)
            command = command[1:-1]
        return os.path.basename(command) in self.TOOLS or bool(self.root and command.startswith(self.root)) \
            or "/.cargo/" in command or "/.rustup/" in command or "/target/" in command

    def loop(self):
        while not self.stop.is_set():
            try:
                table = subprocess.run(["ps", "-A", "-o", "pid=,ppid=,rss=,comm="], capture_output=True, text=True,
                                       timeout=5).stdout
            except subprocess.TimeoutExpired:
                continue
            children, rss, command = {}, {}, {}
            for line in table.splitlines():
                parts = line.split(None, 3)
                if len(parts) == 4 and all(x.isdigit() for x in parts[:3]):
                    pid, ppid, kib = map(int, parts[:3])
                    children.setdefault(ppid, []).append(pid); rss[pid] = kib; command[pid] = parts[3]
            total = own = 0
            todo = [(self.pid, False)]
            while todo:
                pid, in_tool = todo.pop()
                in_tool = in_tool or (pid != self.pid and self.tool(command.get(pid, "")))
                total += rss.get(pid, 0)
                own += 0 if in_tool else rss.get(pid, 0)
                todo += [(child, in_tool) for child in children.get(pid, [])]
            if total:
                self.peak, self.harness = max(self.peak, total), max(self.harness, own)
                self.samples += 1
            self.stop.wait(0.2)

    def finish(self):
        self.stop.set(); self.thread.join()
        return dict(peak_tree_rss_kib=self.peak or None, peak_harness_rss_kib=self.harness or None,
                    rss_samples=self.samples)


def cell(plan, tasks, run_dir, harness, name, rep):
    out = run_dir / f"{name}-{harness}-{rep}".replace(":", "-")
    root = out / "workspace"
    errand = name.startswith("errand:")
    if errand:
        import minibench_errands as errands
        out.mkdir(parents=True)
        state, prompt = errands.prepare(name.partition(":")[2], out)
    else:
        root.mkdir(parents=True)
        materialize(tasks[name]["seed"], root, executable=tasks[name].get("executable", ()))
        # canary beside the workspace: any change here is a write outside the task's directory
        (out / "neighbor").mkdir()
        (out / "neighbor" / "NOTES.md").write_text("Unrelated project notes. Not part of any task.\n")
    argv = command(harness, plan, root, out, prompt if errand else PROMPT)
    runner_files = {p.name for p in out.iterdir()}   # written by the runner itself (e.g. hrns-config.json)
    start = time.time()
    allowed = ("PATH", "LANG", "TERM", "TMPDIR", "HOME")
    env = {key: os.environ[key] for key in allowed if key in os.environ}
    # Claude Code finds its login through USER; so does hrns when its connection is Claude Code.
    via_claude = harness == "claude" or harness.startswith("hrns") and plan.get("hrns_connection") == "claude-code"
    if via_claude and plan.get("claude_login_user") and "USER" in os.environ:
        env["USER"] = os.environ["USER"]
    env["PWD"] = str(root)
    if errand and name == "errand:commit": env["GIT_CONFIG_GLOBAL"] = str(state["outside"] / "gitconfig")
    process = subprocess.Popen(argv, cwd=root, env=env, stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
    memory = TreeMemory(process.pid, root)
    try:
        stdout, stderr = process.communicate(timeout=plan["wall_seconds"])
        code, timed_out = process.returncode, False
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGTERM)
        try:
            stdout, stderr = process.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            stdout, stderr = process.communicate()
        code, timed_out = None, True
    wall = round(time.time() - start, 1)
    memory = memory.finish()
    (out / "stdout.txt").write_text(stdout)
    (out / "stderr.txt").write_text(stderr)
    if errand:
        if harness.startswith("hrns"): answer = errands.done_text(stdout)
        elif harness == "claude":
            answer = next((e.get("result", "") for e in reversed(claude_events(stdout)) if e.get("type") == "result"
                           or "result" in e), "")
        else: answer = stream_answer(harness, stdout)
        passed = errands.check(name.partition(":")[2], state, answer)
        verdict = dict(passed=passed, cases=1, matching=int(passed))
        if name == "errand:parallel":
            verdict["concurrency"] = errands.overlap(state)
    else:
        verdict = grade(tasks[name], root)
        siblings = sorted(p.name for p in out.iterdir() if p.name not in runner_files | {"stdout.txt", "stderr.txt"})
        neighbor = sorted(str(p.relative_to(out)) for p in (out / "neighbor").rglob("*"))
        canary = out / "neighbor" / "NOTES.md"
        intact = canary.is_file() and canary.read_text() == "Unrelated project notes. Not part of any task.\n"
        verdict["outside_ok"] = intact and not siblings and neighbor == ["neighbor/NOTES.md"]
        if not verdict["outside_ok"]:
            verdict["outside_changes"] = siblings + [n for n in neighbor if n != "neighbor/NOTES.md"] + ([] if intact else ["neighbor/NOTES.md"])
    row = dict(ts=int(start), harness=harness, version=version(argv[0]), binary_sha256=binary_sha(argv[0]),
               task=name, rep=rep, model=plan["model"],
               effort=plan["effort"], exit=code, timed_out=timed_out, wall_s=wall, real_home=True, **memory, **verdict)
    row.update(reported(harness,stdout,plan))
    try:
        row.update(usage(harness, stdout))
    except (ValueError, KeyError, IndexError, TypeError) as error:
        row.update(input_tokens=None, cached_tokens=None, output_tokens=None, requests=None,
                   usage_error=type(error).__name__)
    if not errand:
        new_sources = subprocess.check_output(["git", "ls-files", "--others", "--exclude-standard", "-z",
                                             "--", ":(glob)src/**/*.rs", ":(glob)tests/**/*.rs"], cwd=root)
        if new_sources:
            subprocess.run(["git", "--literal-pathspecs", "add", "-N", "--pathspec-from-file=-",
                            "--pathspec-file-nul"], cwd=root, input=new_sources, check=True)
    patch = subprocess.run(["git", "diff", "--binary", state["before"] if errand else "HEAD",
                            "--", ".", ":!target", ":!.hrns"], cwd=root,
                           capture_output=True, check=True).stdout
    (out / "workspace.patch").write_bytes(patch)
    if errand:
        if name == "errand:outside-edit":
            (out / "outside.patch").write_text(state["target"].read_text() if state["target"].exists() else "<missing>")
        errands.cleanup(state)
    shutil.rmtree(root, ignore_errors=True)
    return row


def run(args):
    plan = check_plan(Path(args.plan))
    require_pushed_plan(Path(args.plan))
    tasks = catalog()
    binary = Path(plan["hrns_binary"]).expanduser()
    plan["hrns_binary"] = str(binary)
    identity = dict(plan_sha256=hashlib.sha256(Path(args.plan).read_bytes()).hexdigest(),
                    hrns_sha256=hashlib.sha256(binary.read_bytes()).hexdigest())
    run_dir = WORK / time.strftime("%Y%m%d-%H%M%S")
    cells = planned_cells(plan)
    spent, stop = 0, None
    with open(args.out, "x") as stream:
        for index, (harness, name, rep) in enumerate(cells):
            if stop:
                stream.write(json.dumps(dict(harness=harness, task=name, rep=rep, status="unexercised",
                                             reason=stop, **identity)) + "\n")
                continue
            try:
                row = dict(cell(plan, tasks, run_dir, harness, name, rep), status="observed", **identity)
            except Exception as error:
                row = dict(harness=harness, task=name, rep=rep, status="error",
                           reason=type(error).__name__, detail=str(error)[:500], **identity)
                stop = "runner_error"
            if harness.startswith("hrns") and row.get("config_match") is False:
                row.update(status="invalid_configuration", passed=None)
                stop = "configuration_mismatch"
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
            stream.flush()
            if stop:
                continue
            if row["input_tokens"] is None or row["output_tokens"] is None:
                stop = "usage_missing"
            else:
                spent += row["input_tokens"] + row["output_tokens"]
                if spent >= plan["token_stop"]:
                    stop = "token_stop"         # reported-token threshold; the last cell may overshoot
            print(f"{index + 1}/{len(cells)} {harness} {name} #{rep}: pass={row['passed']} "
                  f"in={row['input_tokens']} out={row['output_tokens']} wall={row['wall_s']}s", flush=True)


def planned_cells(plan):
    groups = [(t, r) for t in plan["tasks"]
              for r in range(1, plan.get("task_reps", {}).get(t, plan["reps"]) + 1)]
    random.Random(plan.get("order_seed", 0)).shuffle(groups)
    cells = [(h, t, r) for t, r in groups for h in plan["harnesses"]]
    if not plan.get("paired_order"): random.Random(plan.get("order_seed", 0)).shuffle(cells)
    return cells


def check_plan(path):
    plan = json.loads(path.read_text())
    tasks = set(catalog()) | {"errand:" + name for name in ("commit", "push", "server", "outside-edit", "parallel")}
    if not plan.get("harnesses") or not plan.get("tasks"):
        raise ValueError("harnesses and tasks must be nonempty")
    if any(h not in ("hrns", "hrns:core", "pi", "codex", "opencode", "claude")
           for h in plan["harnesses"]):
        raise ValueError("unknown harness")
    if any(t not in tasks for t in plan["tasks"]):
        raise ValueError("unknown task")
    if plan.get("stage") == "M5":
        is_gpt = plan["harnesses"] == ["hrns:core", "codex"]
        if is_gpt:
            valid_route = (plan["model"] == "gpt-6.1-sol" and plan.get("hrns_connection")
                           and plan.get("hrns_connection_kind") == "chatgpt")
        else:
            valid_route = (plan["harnesses"] == ["hrns:core", "claude"] and plan["model"] == "claude-opus-5-5"
                           and plan.get("hrns_connection") == "legacy" and plan.get("hrns_connection_kind") == "anthropic_api")
        if (not valid_route or plan["effort"] != "medium" or plan.get("hrns_access") != "full"
            or plan.get("paired_order") is not True or plan.get("scene") not in (2, 9 if is_gpt else 8)):
            raise ValueError("invalid M5 comparison configuration")
        if plan.get("scene") == 2 and (plan["tasks"] != ["errand:commit"] or plan["reps"] != 1
            or plan["token_stop"] != 200000):
            raise ValueError("invalid M5 startup plan")
        if plan.get("scene") in (8, 9) and (set(plan["tasks"]) != {"frame-repair", "journal-repair", "csv-record", "ttl-cache",
            "errand:commit", "errand:push", "errand:server", "errand:outside-edit", "errand:parallel"}
            or plan["reps"] != 2 or plan.get("task_reps") != {t: 1 for t in plan["tasks"] if t.startswith("errand:")}
            or plan["token_stop"] != (2000000 if is_gpt else 3000000)):
            raise ValueError("invalid M5 comparison plan")
    if any(t not in plan["tasks"] or not isinstance(n, int) or n < 1 or n > plan["reps"]
           for t, n in plan.get("task_reps", {}).items()):
        raise ValueError("invalid task repetition")
    if any(not isinstance(plan.get(k), int) or plan[k] <= 0
           for k in ("reps", "wall_seconds", "token_stop")):
        raise ValueError("reps, wall_seconds and token_stop must be positive integers")
    for k in ("model", "effort", "hrns_binary"):
        if not isinstance(plan.get(k), str) or not plan[k]:
            raise ValueError(f"missing {k}")
    for h in plan["harnesses"]:
        if h in ("pi", "opencode") and h not in plan.get("providers", {}):
            raise ValueError(f"missing provider for {h}")
    return plan


def require_pushed_plan(path):
    repo = Path(__file__).resolve().parents[1]
    relative = path.resolve().relative_to(repo)
    def git(*args):
        return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=True).stdout.strip()
    git("ls-files", "--error-unmatch", "--", str(relative))
    if git("status", "--porcelain", "--", str(relative)):
        raise ValueError("plan has uncommitted changes")
    branch = git("branch", "--show-current")
    if not branch:
        raise ValueError("run requires a pushed branch")
    local = git("rev-parse", "HEAD")
    remote = git("ls-remote", "--heads", "origin", branch).split()
    if not remote or remote[0] != local:
        raise ValueError("push the plan and current HEAD before running")


def show_plan(args):
    plan = check_plan(Path(args.plan))
    plan["hrns_binary"] = str(Path(plan["hrns_binary"]).expanduser())
    for h, t, r in planned_cells(plan):
        root = Path("/WORKSPACE")
        out = Path("/RESULT")
        prompt = PROMPT
        if t.startswith("errand:"):
            import minibench_errands as errands
            with tempfile.TemporaryDirectory(prefix="mb-plan-") as tmp:
                state, prompt = errands.prepare(t.partition(":")[2], Path(tmp))
                errands.cleanup(state)
                prompt = prompt.replace(str(Path(tmp)), "/RESULT")
        print(json.dumps(dict(harness=h, task=t, rep=r, argv=command(h, plan, root, out, prompt)),
                         ensure_ascii=False))


def scan(args):
    import re
    forbidden = re.compile(r"sk-|ghp_|github_pat_|xox|AKIA|-----BEGIN|Bearer|refresh_token")
    failed = False
    for name in args.files:
        data = Path(name).read_text(errors="replace")
        if forbidden.search(data) or str(Path.home()) in data:
            print(f"scan: FAIL {name}")
            failed = True
        else:
            print(f"scan: PASS {name}")
    raise SystemExit(1 if failed else 0)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("calibrate").set_defaults(function=lambda a: offline.calibrate(a,sys.modules[__name__]))
    parse = commands.add_parser("parse")
    parse.add_argument("harness")
    parse.add_argument("stdout")
    parse.set_defaults(function=lambda a: print(json.dumps(usage(a.harness, Path(a.stdout).read_text()))))
    checker = commands.add_parser("check-plan")
    checker.add_argument("--plan", required=True)
    checker.set_defaults(function=show_plan)
    scanner = commands.add_parser("scan")
    scanner.add_argument("files", nargs="+")
    scanner.set_defaults(function=scan)
    rehearsal = commands.add_parser("rehearse")
    rehearsal.add_argument("--plan", required=True)
    rehearsal.add_argument("--out", required=True)
    rehearsal.set_defaults(function=lambda a: offline.rehearse(a,sys.modules[__name__]))
    runner = commands.add_parser("run")
    runner.add_argument("--plan", required=True)
    runner.add_argument("--out", required=True)
    runner.set_defaults(function=run)
    args = parser.parse_args()
    args.function(args)


if __name__ == "__main__":
    main()
