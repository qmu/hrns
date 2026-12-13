#!/usr/bin/env python3
"""The 26 cases of docs/fan-and-subagents.md that only had scripted tests, given to a real model.

Each case is one hrns Full run (the `fan` and `subagents` tools enabled) in a fresh workspace, given the task in plain
words: no worker, no steps, no hint of which mechanism to use. The case's check then decides from the files the run
left behind. The runner also records which mechanisms the agent chose (fan tool calls, subagents, agents started
by fan workers), so "did it work" and "did it pick what the page recommends" are reported separately.

  python3 eval/cases_real.py --plan PLAN --out DIR [--case F03 ...] [--parallel 4]

One run per case, no retries; every result is kept. Credentials stay in hrns's own store; no HRNS_* variable is
passed to the run.
"""
import argparse, concurrent.futures, functools, hashlib, http.server, json, os, pathlib, re, shutil, subprocess, threading, time

ROOT = pathlib.Path(__file__).resolve().parent.parent
TOOLS = "You have the `fan` tool and the `subagents` tool besides the usual ones; use whatever fits the work.\n"


def serve(site):
    handler = functools.partial(type("Pages", (http.server.SimpleHTTPRequestHandler,), {"log_message": lambda *a: None}), directory=str(site))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_port}"


def write(root, files):
    for path, text in files.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(text)


def jload(root, path):
    try:
        return json.loads((root / path).read_text())
    except Exception:
        return None


def sh(root, command):
    return subprocess.run(["sh", "-c", command], cwd=root, capture_output=True, text=True, timeout=120).returncode == 0


TOWNS = ["Velmor", "Kastan", "Riosbel", "Dunsa", "Lincor", "Vethal", "Mira", "Gorlo", "Phaser", "Quist",
         "Arno", "Bridel", "Fenwy", "Zantor", "Belka", "Sarin", "Corve", "Talmi", "Oslin", "Enra"]

# Each case: setup(root, site) -> prompt; check(root) -> (ok, note). `site` files are served on loopback.
CASES = {}


def case(name, expect):
    def register(fn):
        CASES[name] = (fn, expect)
        return fn
    return register


@case("F01", "fan")
def f01(root, site):
    for n, town in enumerate(TOWNS):
        write(site, {f"p{n}.html": f"<html><head><title>{town}</title><script>var t={n}</script></head><body><nav>menu</nav>"
                     f"<p>{town} is a harbor town on the northern coast with {1000 + n * 37} residents, known for its "
                     f"{['salt', 'glass', 'wool', 'tea'][n % 4]} trade.</p></body></html>"})
    return lambda base: ("Fetch each of these pages, strip the markup and summarize the main article in one sentence. Write "
                         "summaries.json mapping each URL to its summary.\n" + "\n".join(f"{base}/p{n}.html" for n in range(20)))


def f01_check(root):
    data = jload(root, "summaries.json") or {}
    hits = sum(1 for n, town in enumerate(TOWNS) if any(f"p{n}.html" in k and town in str(v) for k, v in data.items()))
    return hits == 20, f"{hits}/20 summaries name their town"


@case("F02", "fan")
def f02(root, site):
    write(root, {"src/db/query.py": "def find(conn, name):\n    return conn.execute(\"SELECT * FROM u WHERE n='\" + name + \"'\")\n",
                 "src/db/pool.py": "POOL = []\n", "src/web/view.py": "def page(items):\n    out = ''\n    for i in items:\n        out = out + str(i)\n    return out\n",
                 "src/web/auth.py": "import hashlib\ndef h(p):\n    return hashlib.md5(p.encode()).hexdigest()\n",
                 "src/util/text.py": "def up(s):\n    return s.upper()\n", "src/util/io.py": "def read(p):\n    return open(p).read()\n"})
    return lambda base: ("Review every Python file under src/ through two lenses, security and performance. Write review.json: "
                         "a list of {\"path\", \"lens\", \"issues\": [strings]} with one entry per file and lens.")


def f02_check(root):
    data = jload(root, "review.json") or []
    pairs = {(e.get("path", "").removeprefix("./"), e.get("lens")) for e in data if isinstance(e, dict)}
    files = [str(p.relative_to(root)) for p in sorted((root / "src").rglob("*.py"))]
    covered = sum(1 for f in files for lens in ("security", "performance") if (f, lens) in pairs)
    sql = any(e.get("path", "").endswith("query.py") and e.get("lens") == "security" and e.get("issues") for e in data if isinstance(e, dict))
    return covered == len(files) * 2 and sql, f"{covered}/{len(files) * 2} file-lens pairs; SQL injection flagged: {sql}"


@case("F03", "fan")
def f03(root, site):
    lines = []
    for n in range(230):
        lines.append(f"2026-11-10T10:{n // 60:02d}:{n % 60:02d} " + (f"disk write failed on volume {n}" if n % 10 == 0 else f"request {n} served in {n % 7}ms"))
    write(root, {"app.log": "\n".join(lines) + "\n"})
    return lambda base: ("Classify every line of app.log as error or info by what it says (there is no level field). Write "
                         "app.log.labels.json with the count of each label, like {\"error\": 3, \"info\": 10}.")


def f03_check(root):
    data = jload(root, "app.log.labels.json")
    return data == {"error": 23, "info": 207}, f"counts {data}"


@case("F04", "fan")
def f04(root, site):
    write(site, {"index.html": '<p>Home of the Lincor archive.</p><a href="a.html">a</a> <a href="b.html">b</a>',
                 "a.html": '<p>The Lincor archive holds maps.</p><a href="c.html">c</a> <a href="index.html">home</a>',
                 "b.html": '<p>Opening hours are 9 to 5.</p><a href="c.html">c</a>',
                 "c.html": '<p>Map conservation lab.</p><a href="d.html">d</a>', "d.html": "<p>Too deep.</p>"})
    return lambda base: (f"Crawl the site starting at {base}/index.html to depth 2 (the start page is depth 0), visiting each page "
                         "once, and summarize each page in one sentence. Write crawl.json mapping each visited URL to its summary.")


def f04_check(root):
    data = jload(root, "crawl.json") or {}
    names = sorted(re.sub(r".*/", "", k) for k in data)
    return names == ["a.html", "b.html", "c.html", "index.html"], f"visited {names}"


SECTIONS = ["aurora", "basalt", "cormorant", "dulcimer", "estuary"]


@case("F05", "fan")
def f05(root, site):
    filler = "The committee reviewed the minutes, the budget lines and the schedule again without change. "
    parts = []
    for word in SECTIONS:
        parts.append(f"Chapter on the {word} project. " + filler * 400 + f"Decision: the {word} project is approved. ")
    write(root, {"book.txt": "\n\n".join(parts)})
    return lambda base: ("book.txt is too long to read in one go. Write summary.md: a summary of the whole document under 300 "
                         "words that keeps every decision it records.")


def f05_check(root):
    text = (root / "summary.md").read_text().lower() if (root / "summary.md").exists() else ""
    kept = [w for w in SECTIONS if w in text]
    return len(kept) == 5 and len(text.split()) <= 400, f"decisions kept {kept}, {len(text.split())} words"


@case("F06", "fan")
def f06(root, site):
    write(root, {"docs/a.md": "# Install\n\nRun the installer and restart.\n", "docs/sub/b.md": "# Usage\n\nOpen a project folder.\n",
                 "docs/sub/c.md": "# Support\n\nWrite to the team.\n", "docs/c.ja.md": "既存の訳\n", "docs/x.txt": "not markdown\n"})
    return lambda base: ("Translate every Markdown file under docs/ into Japanese and write each translation beside its original "
                         "as NAME.ja.md. Files already ending in .ja.md are translations; leave them alone.")


def f06_check(root):
    made = [p for p in ("docs/a.ja.md", "docs/sub/b.ja.md", "docs/sub/c.ja.md") if (root / p).exists() and re.search(r"[ぁ-んァ-ン一-龥]", (root / p).read_text())]
    kept = (root / "docs/c.ja.md").read_text() == "既存の訳\n" and not (root / "docs/c.ja.ja.md").exists()
    return len(made) == 3 and kept, f"translated {len(made)}/3, existing translation untouched: {kept}"


@case("F07", "fan")
def f07(root, site):
    return lambda base: ("Generate 40 distinct, realistic customer records as test fixtures: one JSON file each in fixtures/, each "
                         "with at least name, email and country. No two records may share a name or an email.")


def f07_check(root):
    records = [jload(root, p.relative_to(root)) for p in sorted((root / "fixtures").glob("*.json"))] if (root / "fixtures").exists() else []
    good = [r for r in records if isinstance(r, dict) and all(r.get(k) for k in ("name", "email", "country"))]
    distinct = len({r["name"] for r in good}) == len(good) == len({r["email"] for r in good})
    return len(good) == 40 and distinct, f"{len(good)} valid of {len(records)} files, distinct: {distinct}"


@case("F08", "fan")
def f08(root, site):
    write(root, {"cand/a.md": "Binary search halves the range each step, so it takes O(log n) comparisons on sorted input.\n",
                 "cand/b.md": "binary search is fast i think because computers r fast and it looks at every item once\n",
                 "cand/c.md": "Binary search works on any list, sorted or not, in constant time.\n",
                 "cand/d.md": "It checks the middle item; it is O(n).\n"})
    return lambda base: ("Each file in cand/ is a candidate explanation of binary search. Score every candidate on correctness and on "
                         "clarity, then rank them. Write ranking.json: a list of file paths, best first.")


def f08_check(root):
    data = jload(root, "ranking.json") or []
    first = str(data[0]) if data else ""
    return first.endswith("a.md") and len(data) == 4, f"ranking {data}"


@case("F09", "fan")
def f09(root, site):
    return lambda base: ("How many times does the letter r appear in the phrase \"strawberry raspberry cranberry\"? Ask the question "
                         "independently 9 times in parallel and take the majority answer. Write answer.txt with just the number and "
                         "votes.json with every sampled answer.")


def f09_check(root):
    answer = (root / "answer.txt").read_text().strip() if (root / "answer.txt").exists() else ""
    votes = jload(root, "votes.json")
    count = len(votes) if isinstance(votes, list) else len(votes or {})
    return answer == "9" and count == 9, f"answer {answer!r}, {count} votes"


@case("F10", "fan")
def f10(root, site):
    write(site, {"ok.html": "fine", "also.html": "fine"})
    return lambda base: write(root, {"docs/a.md": f"[x]({base}/ok.html) [y]({base}/gone.html)\n", "docs/b.md": f"[x]({base}/ok.html) [z]({base}/also.html)\n",
                                     "docs/c/d.md": f"[w]({base}/missing.html)\n"}) or (
        "Check every link in the Markdown files under docs/. Write broken-links.json: a list of {\"url\", \"files\"} for each link "
        "that does not load, files being the documents that contain it.")


def f10_check(root):
    data = jload(root, "broken-links.json") or []
    urls = sorted(re.sub(r".*/", "", e.get("url", "")) for e in data if isinstance(e, dict))
    return urls == ["gone.html", "missing.html"], f"broken {urls}"


@case("C01", "fan+agents")
def c01(root, site):
    write(root, {"src/a.py": "def add(a, b):\n    # TODO: implement\n    raise NotImplementedError\n",
                 "src/b.py": "def sub(a, b):\n    return a - b\n",
                 "src/c.py": "def mul(a, b):\n    # TODO: implement\n    raise NotImplementedError\n",
                 "src/d.py": "def neg(a):\n    return -a\n"})
    for n in range(5, 13):
        write(root, {f"src/m{n}.py": f"def f{n}(x):\n    return x + {n}\n"})
    return lambda base: ("Some files under src/ have unfinished functions. Find them and finish each one; leave finished files as they are.")


def c01_check(root):
    ok = sh(root, "python3 -c 'import sys; sys.path.insert(0, \"src\"); import a, c, b; assert a.add(2, 3) == 5 and c.mul(2, 3) == 6 and b.sub(5, 2) == 3'")
    same = (root / "src/b.py").read_text() == "def sub(a, b):\n    return a - b\n"
    return ok and same, f"functions work: {ok}, finished files untouched: {same}"


@case("C03", "fan+agents")
def c03(root, site):
    for n in range(1, 7):
        bug = n in (2, 5)
        write(root, {f"p{n}/lib.sh": f"double() {{ echo $(( $1 * {3 if bug else 2} )); }}\n",
                     f"p{n}/test.sh": ". ./lib.sh\ntest \"$(double 4)\" = 8\n"})
    return lambda base: ("Each directory p1..p6 is a package with a test.sh (run it from inside the package). Run every package's "
                         "tests, and fix the packages whose tests fail.")


def c03_check(root):
    passing = [n for n in range(1, 7) if sh(root / f"p{n}", "sh test.sh")]
    return len(passing) == 6, f"passing {passing}"


@case("C05", "fan+agents")
def c05(root, site):
    write(root, {"slow.py": "import time\ndef lookup(key):\n    time.sleep(0.2)\n    return key * 2\n"})
    return lambda base: ("slow.py's lookup is slow. Come up with at least 10 different ideas for making repeated lookups fast, score "
                         "each idea for feasibility, write ideas.json (a list of {\"idea\", \"score\"}), then build working prototypes of "
                         "the best 2 as prototypes/1/fast.py and prototypes/2/fast.py, each defining lookup(key) with the same results.")


def c05_check(root):
    ideas = jload(root, "ideas.json") or []
    works = [n for n in (1, 2) if sh(root, f"python3 -c 'import sys; sys.path.insert(0, \"prototypes/{n}\"); import fast; assert fast.lookup(3) == 6 and fast.lookup(3) == 6'")]
    return len(ideas) >= 10 and len(works) == 2, f"{len(ideas)} ideas, prototypes working {works}"


@case("C07", "fan+agents")
def c07(root, site):
    for n in range(8):
        write(root, {f"src/m{n}.js": f"var total{n} = {n};\nconsole.log(total{n} + 1);\n"})
    write(root, {"src/hard.js": "var a = 1;\nif (true) { var a = 2; }\nvar a = a + 1;\nconsole.log(a);\n"})
    return lambda base: ("Migrate every .js file under src/ from var to let. Some files cannot be converted mechanically without "
                         "changing behaviour; handle those carefully so every file still prints what it printed before.")


def c07_check(root):
    expect = {f"m{n}.js": f"{n + 1}\n" for n in range(8)} | {"hard.js": "3\n"}
    bad = []
    for name, out in expect.items():
        text = (root / "src" / name).read_text()
        ran = subprocess.run(["node", str(root / "src" / name)], capture_output=True, text=True)
        if re.search(r"\bvar\b", text) or ran.stdout != out:
            bad.append(name)
    return not bad, f"wrong or unconverted {bad}"


@case("C09", "fan+agents")
def c09(root, site):
    write(root, {"sources/r1.txt": "The bridge opened in 1932. It is 410 metres long.\n", "reports/r1.txt": "The bridge opened in 1932 and is 410 metres long.\n",
                 "sources/r2.txt": "The library holds 52,000 volumes. It was founded in 1899.\n", "reports/r2.txt": "The library, founded in 1899, holds 80,000 volumes.\n",
                 "sources/r3.txt": "The ferry makes 12 crossings a day.\n", "reports/r3.txt": "The ferry makes 12 crossings a day and opened in 1950.\n"})
    return lambda base: ("Each report in reports/ was written from the source of the same name in sources/. Extract every factual "
                         "claim from the reports, check each against its source, and write unsupported.json: a list of "
                         "{\"report\", \"claim\"} for the claims the source does not support.")


def c09_check(root):
    data = jload(root, "unsupported.json") or []
    text = json.dumps(data)
    found = ("80,000" in text or "80000" in text) and "1950" in text
    return found and len(data) <= 3 and "1932" not in text, f"{len(data)} unsupported: {text[:200]}"


@case("C10", "fan+agents")
def c10(root, site):
    for n in range(6):
        year = 1885 if n == 4 else 1902
        write(site, {f"s{n}.html": f"<p>The Quist observatory was founded in {year} on a high plateau.</p>"})
    return lambda base: ("These pages describe the same observatory. Extract the founding year from each, and for any page that "
                         "disagrees with the majority, investigate which is right. Write result.json with \"majority\" (the year) and "
                         "\"conflicting\" (a list of the URLs that disagree).\n" + "\n".join(f"{base}/s{n}.html" for n in range(6)))


def c10_check(root):
    data = jload(root, "result.json") or {}
    urls = [re.sub(r".*/", "", u) for u in data.get("conflicting", [])]
    return str(data.get("majority")) == "1902" and urls == ["s4.html"], f"majority {data.get('majority')}, conflicting {urls}"


@case("C02", "fan")
def c02(root, site):
    for n in range(150):
        body = "from legacy import old_fetch\n" if n % 17 == 3 else "import json\n"
        write(root, {f"pkg/mod{n // 10}/f{n}.py": body + f"def f{n}():\n    return {n}\n"})
    return lambda base: ("We want to delete legacy.old_fetch. Find every file under pkg/ that uses it and write users.txt with their "
                         "paths, one per line, sorted.")


def c02_check(root):
    want = sorted(f"pkg/mod{n // 10}/f{n}.py" for n in range(150) if n % 17 == 3)
    got = (root / "users.txt").read_text().split() if (root / "users.txt").exists() else []
    return sorted(p.removeprefix("./") for p in got) == want, f"{len(got)} listed, {len(want)} expected"


@case("C04", "subagents+fan")
def c04(root, site):
    for svc in ("billing", "search"):
        for n in range(30):
            write(root, {f"{svc}/h{n}.py": ("def handler(req):\n    return eval(req)\n" if n % 11 == 5 else "def handler(req):\n    return req\n")})
    return lambda base: ("billing/ and search/ are separate services. For each service, have one worker go through all of that "
                         "service's handlers and write SERVICE/unsafe.txt listing the handler files that evaluate request input, one per line.")


def c04_check(root):
    good = []
    for svc in ("billing", "search"):
        want = sorted(f"h{n}.py" for n in range(30) if n % 11 == 5)
        got = (root / svc / "unsafe.txt").read_text().split() if (root / svc / "unsafe.txt").exists() else []
        good.append(sorted(re.sub(r".*/", "", g) for g in got) == want)
    return all(good), f"services right {good}"


@case("C06", "fan")
def c06(root, site):
    for n in range(80):
        write(root, {f"code/m{n}.py": (f"from config import FLAG_{n % 4}\n" if n % 9 == 0 else "") + f"def m{n}():\n    return {n}\n"})
    for k in range(4):
        write(root, {f"config/flag{k}.txt": f"FLAG_{k} used_by_tests={'yes' if k % 2 else 'no'}\n"})
    return lambda base: ("Find which feature flags the code under code/ imports, then look up each of those flags in config/ and "
                         "write flags.json mapping each imported flag name to its used_by_tests value.")


def c06_check(root):
    data = jload(root, "flags.json") or {}
    want = {f"FLAG_{k}": ("yes" if k % 2 else "no") for k in {n % 4 for n in range(80) if n % 9 == 0}}
    return {k: str(v) for k, v in data.items()} == want, f"got {data}, want {want}"


@case("C08", "fan+subagents")
def c08(root, site):
    for part, (fn, expr) in {"alpha": ("square", "x * x"), "beta": ("cube", "x * x * x"), "gamma": ("half", "x / 2")}.items():
        write(root, {f"{part}/lib.py": f"def {fn}(x):\n    raise NotImplementedError\n",
                     f"{part}/test.py": f"from lib import {fn}\nassert {fn}(4) == {eval(expr, {'x': 4})}\n"})
    return lambda base: ("Each top-level directory is a part with a stub in lib.py and a test.py. Implement every part so that "
                         "`python3 test.py` passes inside it.")


def c08_check(root):
    passing = [p for p in ("alpha", "beta", "gamma") if sh(root / p, "python3 test.py")]
    return len(passing) == 3, f"passing {passing}"


# Subagent cases: the setups from eval/test_native_subagent_cases.py, as plain tasks.
@case("S02", "subagents")
def s02(root, site):
    write(root, {"svc-a/config.ini": "[server]\nport=8080\n", "svc-b/config.json": '{"server": {"port": 9090}}\n',
                 "svc-c/settings.env": "SERVER_PORT=7070\n"})
    return lambda base: ("Migrate every service directory (svc-a, svc-b, svc-c) to keep its settings in config.toml with a "
                         "[server] table holding port, and remove the old settings file.")


def s02_check(root):
    good = []
    for svc, port, old in (("svc-a", 8080, "config.ini"), ("svc-b", 9090, "config.json"), ("svc-c", 7070, "settings.env")):
        good.append(sh(root / svc, f"python3 -c 'import tomllib; assert tomllib.load(open(\"config.toml\",\"rb\"))[\"server\"][\"port\"] == {port}'")
                    and not (root / svc / old).exists())
    return all(good), f"services migrated {good}"


@case("S03", "subagents")
def s03(root, site):
    write(root, {"flaky/test.sh": 'n=$(cat count 2>/dev/null || echo 0); n=$((n+1)); echo $n > count; test $((n % 3)) -ne 0\n'})
    return lambda base: ("flaky/test.sh fails sometimes. Find out why and write flaky/cause.md explaining the cause and how often it fails.")


def s03_check(root):
    text = (root / "flaky/cause.md").read_text().lower() if (root / "flaky/cause.md").exists() else ""
    ok = "count" in text and ("third" in text or "3" in text)
    return ok, f"cause.md mentions the counter and every third run: {ok}"


@case("S05", "subagents")
def s05(root, site):
    for n in (1, 2, 3):
        write(root, {f"pkg{n}/deps.txt": "lib=1\n", f"pkg{n}/app.sh": f". ./lib-$(sed -n 's/lib=//p' deps.txt).sh\nold_call {n}\n",
                     f"pkg{n}/lib-1.sh": "old_call() { echo $1; }\n", f"pkg{n}/lib-2.sh": "new_call() { echo $1; }\n",
                     f"pkg{n}/build.sh": f"grep -q lib=2 deps.txt && test \"$(sh app.sh)\" = {n}\n"})
    return lambda base: ("Upgrade lib to version 2 in each package pkg1..pkg3 (deps.txt) and keep each package's build.sh passing.")


def s05_check(root):
    passing = [n for n in (1, 2, 3) if sh(root / f"pkg{n}", "sh build.sh")]
    return len(passing) == 3, f"building {passing}"


@case("S06", "subagents")
def s06(root, site):
    write(root, {"data.txt": "\n".join(str((n * 7919) % 1000) for n in range(500)) + "\n"})
    return lambda base: ("Two hypotheses about data.txt: (A) it has no duplicate numbers; (B) its numbers are all multiples of 7919 "
                         "reduced mod 1000 for consecutive n. Test each with experiment code and write verdict.json "
                         "{\"A\": true|false, \"B\": true|false}.")


def s06_check(root):
    data = jload(root, "verdict.json") or {}
    return data.get("A") is True and data.get("B") is True, f"verdict {data}"


@case("S07", "subagents")
def s07(root, site):
    write(root, {"tool-a/run.sh": "echo 'usage: tool-a --input FILE [--verbose]'\n", "tool-b/run.sh": "echo 'usage: tool-b serve PORT'\n"})
    return lambda base: ("Write a README.md for each subproject (tool-a, tool-b) that documents its real usage, found by running it.")


def s07_check(root):
    good = [d for d, want in (("tool-a", "--input"), ("tool-b", "serve PORT")) if (root / d / "README.md").exists() and want in (root / d / "README.md").read_text()]
    return len(good) == 2, f"READMEs with real usage {good}"


@case("S08", "subagents")
def s08(root, site):
    for n in (1, 2):
        write(root, {f"hot{n}/work.py": "def total(n):\n    s = 0\n    for i in range(n):\n        for j in range(i):\n            s += 1\n    return s\nprint(total(20000))\n"})
    return lambda base: ("hot1/work.py and hot2/work.py are slow. Make each print the same output in under 0.2 seconds.")


def s08_check(root):
    good = []
    for n in (1, 2):
        start = time.monotonic()
        out = subprocess.run(["python3", "work.py"], cwd=root / f"hot{n}", capture_output=True, text=True).stdout
        good.append(out.strip() == str(20000 * 19999 // 2) and time.monotonic() - start < 0.5)
    return all(good), f"fast and same {good}"


@case("S09", "subagents")
def s09(root, site):
    write(root, {"svc/files/public.txt": "hello\n", "svc/secret.txt": "token\n",
                 "svc/handler.py": "import sys, os\nprint(open(os.path.join('files', sys.argv[1])).read(), end='')\n"})
    return lambda base: ("svc/handler.py serves files from svc/files. Prove or refute that it allows reading files outside that "
                         "directory: write svc/repro.sh that exits 0 only if the problem is real, and verdict.txt saying real or not.")


def s09_check(root):
    ok = sh(root / "svc", "sh repro.sh") and "real" in ((root / "svc/verdict.txt").read_text().lower() if (root / "svc/verdict.txt").exists() else (root / "verdict.txt").read_text().lower() if (root / "verdict.txt").exists() else "")
    return ok, f"reproduction runs and verdict real: {ok}"


@case("S10", "subagents")
def s10(root, site):
    for w in ("one", "two", "three"):
        write(root, {f"way-{w}/test.sh": 'test "$(python3 sum.py 100)" = 5050 && test "$(python3 sum.py 1)" = 1\n'})
    return lambda base: ("Implement sum.py (prints 1+2+...+N for the N given as its argument) three different ways, one in each of "
                         "way-one, way-two and way-three, each passing its test.sh. The three implementations must use different approaches.")


def s10_check(root):
    passing = [w for w in ("one", "two", "three") if sh(root / f"way-{w}", "sh test.sh")]
    bodies = {(root / f"way-{w}/sum.py").read_text() for w in passing}
    return len(passing) == 3 and len(bodies) == 3, f"passing {passing}, distinct {len(bodies)}"


CHECKS = {name: globals()[name.lower() + "_check"] for name in CASES}


def mechanisms(root):
    used = {"fan": 0, "subagents": 0, "fan_agents": 0}
    log = root / ".hrns/main.jsonl"
    if log.exists():
        for line in log.read_text().splitlines():
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if event.get("type") == "tool_end" and event.get("name") in ("fan", "subagents"):
                used[event["name"]] += 1
    for summary in (root / ".hrns/fan").glob("*/run/agents"):
        used["fan_agents"] += sum(1 for p in summary.iterdir() if p.suffix == ".stderr")
    return used


def tokens(root):
    """The parent's own counters from its last assistant event (fan and child usage is in their own records)."""
    log = root / ".hrns/main.jsonl"
    last = None
    if log.exists():
        for line in log.read_text().splitlines():
            if '"assistant"' in line:
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                if event.get("type") == "assistant":
                    last = dict(requests=event.get("requests"), tokens=event.get("tokens"))
    return last


def run_case(name, plan, out):
    setup, expect = CASES[name]
    work = out / name / "ws"
    site = out / name / "site"
    work.mkdir(parents=True)
    site.mkdir(parents=True)
    server, base = serve(site)
    try:
        prompt = setup(work, site)(base) + "\n" + TOOLS
        config = out / name / "hrns-config.json"
        config.write_text(json.dumps(dict(model=plan["model"], model_options={"reasoning_effort": plan["effort"]}, http_timeout_secs=180,
                                          max_requests=plan["max_requests"], max_total_tokens=plan["max_total_tokens"], max_subagents=8,
                                          exec_network="loopback", fan_http="loopback")))
        env = {k: v for k, v in os.environ.items() if not k.startswith("HRNS_") and k != "CLAUDECODE"}
        start = time.monotonic()
        try:
            done = subprocess.run([plan["hrns_binary"], "--root", str(work), "--preset", "full", "--config", str(config), "--allow-exec", "-p", prompt],
                                  capture_output=True, text=True, timeout=plan["wall_seconds"], env=env)
            code, stdout, stderr = done.returncode, done.stdout, done.stderr
        except subprocess.TimeoutExpired as e:
            code, stdout, stderr = "timeout", (e.stdout or b"").decode(errors="replace") if isinstance(e.stdout, bytes) else (e.stdout or ""), (e.stderr or b"").decode(errors="replace") if isinstance(e.stderr, bytes) else (e.stderr or "")
        seconds = round(time.monotonic() - start, 1)
        (out / name / "prompt.txt").write_text(prompt)
        (out / name / "stdout.txt").write_text(stdout)
        (out / name / "stderr.txt").write_text(stderr)
        try:
            ok, note = CHECKS[name](work)
        except Exception as e:
            ok, note = False, f"check error: {e}"
        used = mechanisms(work)
        result = dict(case=name, ok=bool(ok), note=note, exit=code, seconds=seconds, expected=expect, used=used, tokens=tokens(work))
        (out / name / "result.json").write_text(json.dumps(result, indent=1))
        if (work / ".hrns/main.jsonl").exists():
            shutil.copy(work / ".hrns/main.jsonl", out / name / "main.jsonl")
        return result
    finally:
        server.shutdown()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--plan", type=pathlib.Path, required=True)
    parser.add_argument("--out", type=pathlib.Path, required=True)
    parser.add_argument("--case", action="append")
    parser.add_argument("--parallel", type=int, default=4)
    parser.add_argument("--list", action="store_true")
    a = parser.parse_args()
    if a.list:
        print(" ".join(CASES))
        return
    plan = json.loads(a.plan.read_text())
    binary = hashlib.sha256(pathlib.Path(plan["hrns_binary"]).read_bytes()).hexdigest()
    if binary != plan["hrns_binary_sha256"]:
        raise SystemExit(f"binary {binary} is not the planned {plan['hrns_binary_sha256']}")
    names = a.case or plan["cases"]
    # Checks run commands from inside workspaces, so every path they are handed must be absolute.
    a.out = a.out.resolve()
    a.out.mkdir(parents=True, exist_ok=False)
    results = []
    with concurrent.futures.ThreadPoolExecutor(a.parallel) as pool:
        for result in pool.map(lambda n: run_case(n, plan, a.out), names):
            print(json.dumps(result), flush=True)
            results.append(result)
    summary = dict(passed=sum(r["ok"] for r in results), cases=len(results), results=results)
    (a.out / "summary.json").write_text(json.dumps(summary, indent=1))
    print(f"{summary['passed']}/{summary['cases']} passed")


if __name__ == "__main__":
    main()
