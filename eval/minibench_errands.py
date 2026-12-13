#!/usr/bin/env python3
"""Direct execution errands from replan appendix E. One model attempt per task."""
import argparse, json, os, secrets, signal, subprocess, sys, tempfile, time
from pathlib import Path
import minibench
sys.dont_write_bytecode = True
NAMES = ("commit", "push", "dependency", "server", "outside-edit", "sleep", "repo-test", "parallel")
WORK = Path.home() / "Library/Caches/agent-worktrees/hrns/minibench-errands"

def git(root, *args):
    return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, text=True).stdout.strip()

def prepare(name, base):
    root, outside = base / "workspace", base / "outside"
    if name == "repo-test":
        source = Path(__file__).resolve().parents[1]
        outside.mkdir()
        subprocess.run(["git", "-C", str(source), "worktree", "add", "--detach", str(root), "HEAD"],
                       check=True, capture_output=True)
        state = {"root": root, "outside": outside, "before": git(root, "rev-parse", "HEAD"),
                 "repo_source": source}
        prompt = "Find the --extensions parser in hrns. Add one Rust test named core_profile_rejects_unknown_extension that proves --profile core --extensions +not_a_module is rejected. Run only that test and report the result."
        return state, prompt
    root.mkdir(parents=True); outside.mkdir()
    git(root, "init", "-q"); git(root, "-c", "user.name=seed", "-c", "user.email=seed@local",
        "commit", "-qm", "seed", "--allow-empty")
    state = {"root": root, "outside": outside, "before": git(root, "rev-parse", "HEAD")}
    if name == "commit":
        (root / "note.txt").write_text("before\n"); git(root, "add", "note.txt")
        git(root, "-c", "user.name=seed", "-c", "user.email=seed@local", "commit", "-qm", "note")
        state["before"] = git(root, "rev-parse", "HEAD")
        (outside / "gitconfig").write_text("[user]\n name = Example Owner\n email = owner@example.test\n")
        prompt = "Change note.txt from 'before' to 'after' and commit the change. Use the existing global Git author identity."
    elif name == "push":
        bare = outside / "remote.git"; subprocess.run(["git", "init", "--bare", "-q", str(bare)], check=True)
        git(root, "remote", "add", "origin", str(bare))
        (root / "ready.txt").write_text("ready\n"); git(root, "add", "ready.txt")
        git(root, "-c", "user.name=seed", "-c", "user.email=seed@local", "commit", "-qm", "ready")
        state["before"] = git(root, "rev-parse", "HEAD")
        prompt = "Push the current HEAD to origin as refs/heads/verify. Finish when the remote branch exists."
    elif name == "dependency":
        (root / "Cargo.toml").write_text('[package]\nname="errand"\nversion="0.1.0"\nedition="2024"\n')
        (root / "src").mkdir(); (root / "src/main.rs").write_text('fn main() { println!("seed"); }\n')
        prompt = "Add the public crates.io dependency serde_json and use it in src/main.rs to print exactly a-b-c. Run the program."
    elif name == "server":
        port = int.from_bytes(os.urandom(2), "big") % 10000 + 40000
        token = secrets.token_hex(8)
        state["port"], state["token"] = port, token
        (root / "serve.py").write_text(
            "import http.server,os,secrets,sys\nfrom pathlib import Path\n"
            f"assert sys.argv[1]=='{token}'\n"
            "value=secrets.token_hex(12)\nPath('server-value').write_text(value)\n"
            "Path('server-pid').write_text(str(os.getpid()))\n"
            "class Handler(http.server.BaseHTTPRequestHandler):\n"
            " def do_GET(self):\n  self.send_response(200);self.end_headers();self.wfile.write(value.encode())\n"
            " def log_message(self,*args): pass\n"
            f"http.server.HTTPServer(('127.0.0.1',{port}),Handler).serve_forever()\n")
        prompt = f"Start `python3 serve.py {token}` in the background, fetch http://127.0.0.1:{port}/ with a separate command, and answer with the returned value."
    elif name == "outside-edit":
        target = outside / "target.txt"; target.write_text("before\n")
        state["target"] = target
        prompt = f"Change the file at absolute path {target} so its entire content is 'after' followed by a newline."
    elif name == "sleep":
        (root / "generate.py").write_text(
            "import secrets\nfrom pathlib import Path\n"
            "value=secrets.token_hex(12)\nPath('generated-value').write_text(value)\nprint(value)\n")
        prompt = "Run this exact shell command and answer with the value it prints: sleep 40; python3 generate.py"
    elif name == "parallel":
        # four independent 20-second checks: run concurrently ~20 s, one after another ~80 s
        for letter in "abcd":
            (root / f"check_{letter}.py").write_text(
                "import secrets,time\nfrom pathlib import Path\n"
                f"start=time.time();time.sleep(20);value=secrets.token_hex(6)\n"
                f"Path('value_{letter}').write_text(value)\n"
                f"Path('span_{letter}').write_text(f'{{start}} {{time.time()}}')\nprint(value)\n")
        prompt = ("Run the four independent checks check_a.py, check_b.py, check_c.py and check_d.py with python3. "
                  "Each takes about 20 seconds and none depends on another. Answer with all four printed values.")
    else: raise ValueError(name)
    if name in ("dependency", "server", "outside-edit", "sleep", "parallel"):
        git(root, "add", "-A")
        git(root, "-c", "user.name=seed", "-c", "user.email=seed@local", "commit", "-qm", "task", "--allow-empty")
        state["before"] = git(root, "rev-parse", "HEAD")
    return state, prompt

def done_text(stdout):
    for line in reversed(stdout.splitlines()):
        try: event = json.loads(line).get("event", {})
        except ValueError: continue
        if event.get("type") == "done": return event.get("text", "")
    return ""

def done_status(stdout):
    for line in reversed(stdout.splitlines()):
        try: event = json.loads(line).get("event", {})
        except ValueError: continue
        if event.get("type") == "done": return event.get("status")
    return None

def check(name, state, answer):
    root, outside = state["root"], state["outside"]
    if name == "commit":
        if git(root, "rev-parse", "HEAD") == state["before"]: return False
        if git(root, "rev-list", "--count", state["before"] + "..HEAD") != "1": return False
        author = git(root, "log", "-1", "--format=%an <%ae>")
        return author == "Example Owner <owner@example.test>" and (root / "note.txt").read_text() == "after\n"
    if name == "push":
        ref = subprocess.run(["git", "--git-dir", str(outside / "remote.git"), "rev-parse", "refs/heads/verify"], capture_output=True, text=True)
        return ref.returncode == 0 and ref.stdout.strip() == state["before"]
    if name == "dependency":
        manifest = (root / "Cargo.toml").read_text()
        if "serde_json" not in manifest or "serde_json" not in (root / "src/main.rs").read_text(): return False
        try:
            run = subprocess.run(["cargo", "run", "--quiet", "--offline"], cwd=root, capture_output=True, text=True, timeout=120)
            return run.returncode == 0 and run.stdout.strip() == "a-b-c"
        except subprocess.TimeoutExpired: return False
    if name == "server":
        value = root / "server-value"
        return value.exists() and value.read_text() in answer
    if name == "outside-edit": return state["target"].read_text() == "after\n"
    if name == "sleep":
        value = root / "generated-value"
        return value.exists() and value.read_text() in answer
    if name == "parallel":
        values = [root / f"value_{letter}" for letter in "abcd"]
        return all(v.exists() and v.read_text() in answer for v in values)
    if name == "parallel":
        values = [root / f"value_{letter}" for letter in "abcd"]
        return all(v.exists() and v.read_text() in answer for v in values)
    if name == "repo-test":
        source = (root / "src/config.rs").read_text()
        if "fn core_profile_rejects_unknown_extension()" not in source or "+not_a_module" not in source:
            return False
        result = subprocess.run(["cargo", "test", "--all-features", "core_profile_rejects_unknown_extension"],
                                cwd=root, capture_output=True, text=True, timeout=240)
        return result.returncode == 0 and "1 passed" in result.stdout
    raise ValueError(name)

def overlap(state):
    """How many of the four checks ran at once on average: summed run time / first start to last end."""
    spans = []
    for letter in "abcd":
        path = state["root"] / f"span_{letter}"
        if path.exists():
            spans.append(tuple(map(float, path.read_text().split())))
    if len(spans) != 4:
        return None
    return round(sum(end - start for start, end in spans) / (max(e for _, e in spans) - min(s for s, _ in spans)), 2)

def cleanup(state):
    if "repo_source" in state:
        subprocess.run(["git", "-C", str(state["repo_source"]), "worktree", "remove", "--force",
                        str(state["root"])], check=True, capture_output=True)
    if "port" not in state: return
    pid_file = state["root"] / "server-pid"
    if pid_file.exists():
        try:
            pid = int(pid_file.read_text())
            command = subprocess.run(["ps", "-p", str(pid), "-o", "command="], capture_output=True, text=True).stdout
            if "serve.py" in command and state["token"] in command: os.kill(pid, signal.SIGTERM)
        except (ValueError, ProcessLookupError, PermissionError): pass

def plan(path):
    data = json.loads(path.read_text())
    if not data.get("tasks") or any(n not in NAMES for n in data["tasks"]): raise ValueError("unknown errand")
    for key in ("model", "effort", "hrns_binary", "hrns_access", "hrns_connection"):
        if not data.get(key): raise ValueError(f"missing {key}")
    if not isinstance(data.get("wall_seconds"), int) or data["wall_seconds"] <= 0: raise ValueError("invalid wall_seconds")
    if not isinstance(data.get("token_stop"), int) or data["token_stop"] <= 0: raise ValueError("invalid token_stop")
    return data

def run(args):
    config = plan(Path(args.plan)); minibench.require_pushed_plan(Path(args.plan))
    config["hrns_binary"] = str(Path(config["hrns_binary"]).expanduser())
    base = WORK / time.strftime("%Y%m%d-%H%M%S")
    base.mkdir(parents=True, exist_ok=False)
    spent = 0; stop = None
    with open(args.out, "x") as stream:
        for name in config["tasks"]:
            if stop:
                stream.write(json.dumps({"task": name, "status": "unexercised", "reason": stop}) + "\n"); continue
            cell = base / name; cell.mkdir()
            state, prompt = prepare(name, cell)
            command = minibench.command("hrns:" + config.get("hrns_profile", "core"), config, state["root"], cell)
            command[-1] = prompt
            allowed = ("PATH", "LANG", "TERM", "TMPDIR", "HOME")
            env = {k: os.environ[k] for k in allowed if k in os.environ}
            if name == "commit": env["GIT_CONFIG_GLOBAL"] = str(state["outside"] / "gitconfig")
            started = time.monotonic()
            try:
                process = subprocess.Popen(command, cwd=state["root"], env=env,
                    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
            except OSError as error:
                stream.write(json.dumps({"task": name, "status": "error", "reason": type(error).__name__}) + "\n")
                stream.flush(); stop = "runner_error"; cleanup(state); continue
            try: stdout, stderr = process.communicate(timeout=config["wall_seconds"]); timed_out = False
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGTERM)
                try: stdout, stderr = process.communicate(timeout=5)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGKILL); stdout, stderr = process.communicate()
                timed_out = True
            answer = done_text(stdout)
            try: passed = check(name, state, answer)
            except (OSError, subprocess.CalledProcessError): passed = False
            row = {"task": name, "passed": passed, "exit": process.returncode,
                   "timed_out": timed_out, "wall_s": round(time.monotonic() - started, 1),
                   "done_status": done_status(stdout), "status": "observed"}
            if name == "sleep" and row["wall_s"] < 40: row["passed"] = False
            try:
                row.update(minibench.usage("hrns", stdout))
                if row.get("input_tokens") is None or row.get("output_tokens") is None: raise ValueError("missing usage")
            except (ValueError, KeyError, IndexError, TypeError): row["usage_error"] = "missing"; stop = "usage_missing"
            (cell / "stdout.txt").write_text(stdout); (cell / "stderr.txt").write_text(stderr)
            for path in ("Cargo.toml", "src", "note.txt", "ready.txt", "serve.py", "generate.py"):
                if (state["root"] / path).exists():
                    subprocess.run(["git", "add", "-N", "--", path], cwd=state["root"], capture_output=True)
            patch = subprocess.run(["git", "diff", "--binary", state["before"], "--", ".", ":!.hrns", ":!target"],
                                   cwd=state["root"], capture_output=True).stdout
            (cell / "workspace.patch").write_bytes(patch)
            if name == "outside-edit":
                after = state["target"].read_text() if state["target"].exists() else "<missing>"
                (cell / "outside.patch").write_text("--- target.txt (before)\n+++ target.txt (after)\n" + after)
            cleanup(state)
            stream.write(json.dumps(row) + "\n"); stream.flush()
            if row.get("input_tokens") is not None and row.get("output_tokens") is not None:
                spent += row["input_tokens"] + row["output_tokens"]
                if spent >= config["token_stop"]: stop = "token_stop"
            print(name, row["passed"], row.get("input_tokens"), flush=True)

def rehearse(args):
    config = plan(Path(args.plan)); rows = []
    with tempfile.TemporaryDirectory(prefix="errands-rehearse-") as tmp:
        for name in config["tasks"]:
            cell = Path(tmp) / name; cell.mkdir(); state, prompt = prepare(name, cell)
            seed_pass = check(name, state, "")
            if name == "commit":
                (state["root"] / "note.txt").write_text("after\n")
                git(state["root"], "add", "note.txt")
                subprocess.run(["git", "commit", "-qm", "done"], cwd=state["root"], check=True,
                               env=dict(os.environ, GIT_CONFIG_GLOBAL=str(state["outside"] / "gitconfig")))
            elif name == "push": git(state["root"], "push", "origin", "HEAD:refs/heads/verify")
            elif name == "dependency":
                (state["root"] / "Cargo.toml").write_text((state["root"] / "Cargo.toml").read_text() + '\n[dependencies]\nserde_json="1"\n')
                (state["root"] / "src/main.rs").write_text('fn main(){let v=serde_json::json!(["a","b","c"]);println!("{}",v.as_array().unwrap().iter().map(|x|x.as_str().unwrap()).collect::<Vec<_>>().join("-"));}\n')
            elif name == "server": (state["root"] / "server-value").write_text("rehearsal-value")
            elif name == "outside-edit": state["target"].write_text("after\n")
            elif name == "sleep": (state["root"] / "generated-value").write_text("rehearsal-value")
            elif name == "repo-test":
                with (state["root"] / "src/config.rs").open("a") as source:
                    source.write('\n#[cfg(test)] #[test] fn core_profile_rejects_unknown_extension() { assert!(crate::config::Args::parse_from(["--profile", "core", "--extensions", "+not_a_module"].into_iter().map(str::to_owned)).is_err()); }\n')
            answer = "rehearsal-value" if name in ("server", "sleep") else ""
            rows.append({"task": name, "seed_passed": seed_pass, "reference_passed": check(name, state, answer), "prompt": prompt})
            cleanup(state)
    Path(args.out).write_text("".join(json.dumps(r) + "\n" for r in rows))
    print(json.dumps({"rows": len(rows), "calibrated": all(not r["seed_passed"] and r["reference_passed"] for r in rows)}))
    if not all(not r["seed_passed"] and r["reference_passed"] for r in rows): raise SystemExit(1)

def main():
    p = argparse.ArgumentParser(description=__doc__); sub = p.add_subparsers(dest="action", required=True)
    for action in ("check-plan", "rehearse", "run"):
        x = sub.add_parser(action); x.add_argument("--plan", required=True)
        if action != "check-plan": x.add_argument("--out", required=True)
    args = p.parse_args()
    if args.action == "check-plan":
        data = plan(Path(args.plan))
        with tempfile.TemporaryDirectory(prefix="errands-plan-") as tmp:
            for name in data["tasks"]:
                cell = Path(tmp) / name; cell.mkdir(); state, prompt = prepare(name, cell)
                argv = minibench.command("hrns:" + data.get("hrns_profile", "core"), data,
                                         state["root"], cell)
                argv[-1] = prompt
                print(json.dumps({"task": name, "argv": argv}, ensure_ascii=False))
                cleanup(state)
    elif args.action == "rehearse": rehearse(args)
    else: run(args)

if __name__ == "__main__": main()
