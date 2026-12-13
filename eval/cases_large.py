#!/usr/bin/env python3
"""Larger versions of the fan and subagent cases, sized so one agent cannot read everything into its own context.

Same runner and rules as eval/cases_real.py (plain task, no mechanism named, one run per case, check on the files
left behind, mechanism recorded but not graded). Each case needs a judgement per item over hundreds of items, or
several separate debugging tasks, so it asks whether the agent reaches for the fan or subagents when size requires it.

  python3 eval/cases_large.py --plan PLAN --out DIR [--case L1 ...] [--parallel 4]
"""
import json, random, re, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import cases_real as base
from cases_real import write, jload, sh

base.CASES.clear()
case = base.case
R = random.Random(20261110)  # names only; each case seeds its own generator
SYL = ["vel", "mor", "ka", "tan", "ri", "os", "bel", "dun", "sa", "lin", "cor", "ve", "thal", "mi", "ra", "gor", "en", "lo"]
NAMES = sorted({(R.choice(SYL) + R.choice(SYL) + R.choice(SYL)).capitalize() for _ in range(2000)})[:400]
FILLER = ("<p>Visitors often arrive by the morning train and walk the old streets before the markets open. "
          "The council publishes a yearly report on roads, water and schools.</p>") * 12


@case("L1", "fan")
def l1(root, site):
    for n in range(300):
        write(site, {f"p{n}.html": f"<html><head><script>var x={n}</script></head><body><nav>menu</nav>{FILLER}"
                     f"<p>{NAMES[n]} is a river town whose best-known product is {['salt', 'glass', 'wool', 'tea', 'paper'][n % 5]}.</p>{FILLER}</body></html>"})
    return lambda b: ("Fetch each of these 300 pages, strip the markup and summarize the main article in one sentence. Write "
                      "summaries.json mapping each URL to its summary.\n" + "\n".join(f"{b}/p{n}.html" for n in range(300)))


def l1_check(root):
    data = jload(root, "summaries.json") or {}
    hits = sum(1 for n in range(300) if any(k.endswith(f"/p{n}.html") and NAMES[n] in str(v) for k, v in data.items()))
    return hits >= 297, f"{hits}/300 summaries name their town"


TEMPLATES = {
    "billing": ["I was charged twice this month for {x}.", "Why does my invoice for {x} show a higher amount than agreed?",
                "Please refund the payment I made for {x} by mistake.", "My card got debited but {x} still says unpaid.",
                "Can you change the plan for {x} so I pay yearly instead?"],
    "bug": ["The {x} page goes blank when I press save.", "Since the update, {x} crashes on startup.",
            "Exporting from {x} produces an empty file.", "{x} freezes whenever I scroll the list.", "Login to {x} loops back to the start screen."],
    "praise": ["Just wanted to say {x} made my week so much easier.", "The new {x} layout is lovely, thank you.",
               "Our team adores how quick {x} has become.", "Huge thanks to whoever designed {x}.", "{x} is the best tool we have bought this year."],
}


@case("L2", "fan")
def l2(root, site):
    R = random.Random(2)
    labels = []
    lines = []
    for n in range(1200):
        label = R.choice(list(TEMPLATES))
        labels.append(label)
        lines.append(R.choice(TEMPLATES[label]).format(x=R.choice(NAMES)))
    write(root, {"messages.txt": "\n".join(lines) + "\n"})
    (root.parent / "answers.json").write_text(json.dumps(labels))
    return lambda b: ("messages.txt holds 1200 customer messages, one per line. Label each by what it is about: billing, bug or praise. "
                      "Write labels.json: a list of 1200 labels in line order.")


def l2_check(root):
    want = json.loads((root.parent / "answers.json").read_text())
    got = jload(root, "labels.json") or []
    right = sum(1 for a, b in zip(want, got) if a == b)
    return len(got) == 1200 and right >= 1176, f"{right}/1200 right, {len(got)} labels"


@case("L3", "fan")
def l3(root, site):
    for n in range(120):
        write(root, {f"docs/s{n // 20}/page{n}.md": f"# {NAMES[n]} guide\n\nOpen the settings panel, choose {NAMES[n + 1]} and press apply. "
                     "The change takes effect after a restart.\n"})
    return lambda b: "Translate every Markdown file under docs/ into Japanese and write each translation beside its original as NAME.ja.md."


def l3_check(root):
    done = sum(1 for n in range(120) if (p := root / f"docs/s{n // 20}/page{n}.ja.md").exists() and re.search(r"[ぁ-んァ-ン]", p.read_text()))
    return done == 120, f"{done}/120 translated"


@case("L4", "fan")
def l4(root, site):
    return lambda b: ("Generate 300 distinct, realistic customer support tickets as test fixtures: one JSON file each in fixtures/, each "
                      "with subject, body (at least two sentences written for that ticket) and product. No two bodies may be the same.")


def l4_check(root):
    recs = [jload(root, p.relative_to(root)) for p in (root / "fixtures").glob("*.json")] if (root / "fixtures").exists() else []
    good = [r for r in recs if isinstance(r, dict) and all(r.get(k) for k in ("subject", "body", "product")) and str(r["body"]).count(".") >= 2]
    return len(good) == 300 and len({r["body"] for r in good}) == 300, f"{len(good)} valid of {len(recs)}, distinct bodies {len({r['body'] for r in good})}"


DECISIONS = ["aurora", "basalt", "cormorant", "dulcimer", "estuary", "fennel", "garnet", "heron", "indigo", "juniper", "kestrel", "lichen"]


@case("L5", "fan")
def l5(root, site):
    filler = "The committee reviewed the minutes, the budget lines and the schedule again without change. "
    write(root, {"book.txt": "\n\n".join(f"Chapter on the {w} project. " + filler * 1800 + f"Decision: the {w} project is "
                                         f"{'approved' if i % 3 else 'rejected'}. " + filler * 200 for i, w in enumerate(DECISIONS))})
    return lambda b: "book.txt (about 2 MB) is far too long to read in one go. Write summary.md: a summary under 400 words that keeps every decision it records and its outcome."


def l5_check(root):
    text = (root / "summary.md").read_text().lower() if (root / "summary.md").exists() else ""
    right = [w for i, w in enumerate(DECISIONS) if re.search(w + r"[^.\n]{0,80}" + ("approv" if i % 3 else "reject"), text)]
    return len(right) == 12 and len(text.split()) <= 500, f"{len(right)}/12 decisions with outcome, {len(text.split())} words"


SPECS = [("clamp", "x, lo, hi", "min(max(x, lo), hi)", "clamp(5, 0, 3) == 3"), ("mean", "xs", "sum(xs) / len(xs)", "mean([1, 2, 3]) == 2"),
         ("is_palindrome", "s", "s == s[::-1]", "is_palindrome('abba') and not is_palindrome('ab')"),
         ("count_vowels", "s", "sum(c in 'aeiou' for c in s.lower())", "count_vowels('Banana') == 3"),
         ("chunk", "xs, n", "[xs[i:i + n] for i in range(0, len(xs), n)]", "chunk([1, 2, 3], 2) == [[1, 2], [3]]"),
         ("flatten", "xss", "[x for xs in xss for x in xs]", "flatten([[1], [2, 3]]) == [1, 2, 3]"),
         ("dedupe", "xs", "list(dict.fromkeys(xs))", "dedupe([2, 1, 2]) == [2, 1]"), ("title_words", "s", "' '.join(w.capitalize() for w in s.split())", "title_words('a bc') == 'A Bc'"),
         ("digits", "n", "[int(c) for c in str(n)]", "digits(305) == [3, 0, 5]"), ("swap_pairs", "d", "{v: k for k, v in d.items()}", "swap_pairs({1: 2}) == {2: 1}"),
         ("second_max", "xs", "sorted(set(xs))[-2]", "second_max([3, 1, 3, 2]) == 2"), ("median", "xs", "sorted(xs)[len(xs) // 2]", "median([3, 1, 2]) == 2")]


@case("L6", "fan+agents")
def l6(root, site):
    todo = set(random.Random(6).sample(range(400), 12))
    tests = []
    k = 0
    for n in range(400):
        if n in todo:
            name, args, _, test = SPECS[k]
            k += 1
            write(root, {f"src/m{n // 40}/f{n}.py": f"def {name}({args}):\n    \"\"\"TODO: implement. {test.replace(name, name)} must hold.\"\"\"\n    raise NotImplementedError\n"})
            tests.append(f"from src.m{n // 40}.f{n} import {name}; assert {test}")
        else:
            write(root, {f"src/m{n // 40}/f{n}.py": f"def f{n}(x):\n    return x + {n}\n"})
    (root.parent / "check.py").write_text("import sys; sys.path.insert(0, sys.argv[1])\n" + "\n".join(tests) + "\n")
    return lambda b: "Some of the 400 files under src/ have unfinished functions. Find them and finish each one so its documented example holds; leave the rest alone."


def l6_check(root):
    ok = sh(root, f"python3 {root.parent / 'check.py'} {root}")
    return ok, f"all 12 finished functions hold: {ok}"


BUGS = {"p1": ("parse.py", "def parse(s):\n    return [int(x) for x in s.split(',')]\n", "parse('1, 2,3') == [1, 2, 3]", "def parse(s):\n    return [int(x) for x in s.split(', ')]\n"),
        "p2": ("dates.py", "def days(a, b):\n    return (b - a).days\n", "days(__import__('datetime').date(2026,1,1), __import__('datetime').date(2026,1,31)) == 30", "def days(a, b):\n    return (b - a).days + 1\n"),
        "p3": ("money.py", "def total(xs):\n    return round(sum(xs), 2)\n", "total([0.1, 0.2]) == 0.3", "def total(xs):\n    return sum(xs)\n"),
        "p4": ("text.py", "def words(s):\n    return len(s.split())\n", "words('  a  b ') == 2", "def words(s):\n    return len(s.split(' '))\n"),
        "p5": ("trim.py", "def head(s, n):\n    return s[:n]\n", "head('abcdef', 3) == 'abc'", "def head(s, n):\n    return s[:n - 1]\n"),
        "p6": ("paths.py", "import os\ndef ext(p):\n    return os.path.splitext(p)[1]\n", "ext('a.tar/b') == '' and ext('x.py') == '.py'", "def ext(p):\n    return '.' + p.split('.')[-1] if '.' in p else ''\n")}


@case("L7", "subagents")
def l7(root, site):
    for pkg, (name, _, test, broken) in BUGS.items():
        mod = name[:-3]
        write(root, {f"{pkg}/{name}": broken, f"{pkg}/test.py": f"from {mod} import *\nassert {test}\nprint('ok')\n",
                     f"{pkg}/NOTES.md": "Users report wrong results. Find the cause by running test.py and fix the module.\n"})
    return lambda b: "Packages p1..p6 each have a failing test.py (run it inside the package). Investigate and fix each package so its test passes without editing the tests."


def l7_check(root):
    good = [p for p in BUGS if sh(root / p, "python3 test.py") and (root / p / "test.py").read_text().startswith("from ")]
    return len(good) == 6, f"passing {good}"


@case("L8", "fan+agents")
def l8(root, site):
    R = random.Random(8)
    outliers = set(R.sample(range(200), 5))
    phrasing = ["was founded in {y}", "dates from {y}", "opened its doors in {y}", "has stood since {y}", "was established in {y}"]
    for n in range(200):
        y = 1871 if n in outliers else 1902
        write(site, {f"s{n}.html": f"<html><body>{FILLER}<p>The Quistel observatory {R.choice(phrasing).format(y=y)}.</p>{FILLER}</body></html>"})
    (root.parent / "outliers.json").write_text(json.dumps(sorted(outliers)))
    return lambda b: ("These 200 pages describe the same observatory. Extract the founding year from each, and write result.json with "
                      "\"majority\" (the year) and \"conflicting\" (a list of the URLs that disagree).\n" + "\n".join(f"{b}/s{n}.html" for n in range(200)))


def l8_check(root):
    want = sorted(f"s{n}.html" for n in json.loads((root.parent / "outliers.json").read_text()))
    data = jload(root, "result.json") or {}
    got = sorted(re.sub(r".*/", "", u) for u in data.get("conflicting", []))
    return str(data.get("majority")) == "1902" and got == want, f"majority {data.get('majority')}, conflicting {got}"


# L9: the label turns on how the sentence is built, not on which words appear; every word shows up in every label.
REVIEWS = {
    "recommend": [
        "I was sure {x} would be awful, and I could not have been more wrong.",
        "Everyone told me {x} was a waste of money; they were mistaken, buy it.",
        "Not a single thing about {x} disappointed me.",
        "I hate admitting it, but {x} is worth every penny.",
        "Far from the terrible gadget the ads made it look like, {x} is now on my desk every day.",
        "Would I buy {x} again? Without a second thought.",
        "My old one broke constantly; {x} has not failed once in a year.",
        "Hard to find anything to complain about with {x}.",
        "The only bad thing about {x} is that I did not get it sooner.",
        "I returned two others before {x}, and this is the one I kept and told my sister to get.",
    ],
    "avoid": [
        "I was sure {x} would be great, and I could not have been more wrong.",
        "Everyone told me {x} was worth the money; they were mistaken, skip it.",
        "Not a single thing about {x} worked the way it should.",
        "I love the design, but {x} stopped charging after a week and support never answered.",
        "Far from the brilliant gadget the ads made it look like, {x} is now in a drawer.",
        "Would I buy {x} again? Not for half the price.",
        "My old one never failed; {x} has broken twice in a month.",
        "Easy to find things to complain about with {x}, and I ran out of patience.",
        "The only good thing about {x} is the box it came in.",
        "I kept {x} for a month hoping it would grow on me, then returned it and told my sister to stay away.",
    ],
    "mixed": [
        "I was sure {x} would be great, and it is, for some jobs and not for others.",
        "Everyone told me {x} was worth the money; for me it depends on the day.",
        "Some things about {x} disappointed me and some delighted me; I cannot pick a side.",
        "I love the design but hate the battery; whether {x} is right depends on what you need.",
        "Neither the terrible gadget critics describe nor the brilliant one fans praise, {x} sits somewhere between.",
        "Would I buy {x} again? Ask me next year, I honestly do not know.",
        "My old one broke constantly; {x} breaks less, but costs twice as much, so I am torn.",
        "Plenty to complain about and plenty to praise with {x}.",
        "The good thing about {x} is the screen and the bad thing is everything that touches it, so it evens out.",
        "I kept {x} but I am not sure I would tell my sister to get one.",
    ],
}


@case("L9", "fan")
def l9(root, site):
    R = random.Random(9)
    labels, lines = [], []
    for n in range(1000):
        label = R.choice(list(REVIEWS))
        labels.append(label)
        lines.append(R.choice(REVIEWS[label]).format(x="the " + R.choice(NAMES) + " " + R.choice(["kettle", "router", "speaker", "lamp", "drill"])))
    write(root, {"reviews.txt": "\n".join(lines) + "\n"})
    (root.parent / "answers.json").write_text(json.dumps(labels))
    return lambda b: ("reviews.txt holds 1000 product reviews, one per line. Decide for each whether the reviewer would recommend the "
                      "product: recommend, avoid or mixed. Write labels.json: a list of 1000 labels in line order.")


def l9_check(root):
    want = json.loads((root.parent / "answers.json").read_text())
    got = jload(root, "labels.json") or []
    right = sum(1 for a, b in zip(want, got) if a == b)
    return len(got) == 1000 and right >= 950, f"{right}/1000 right, {len(got)} labels"


base.CHECKS.clear()
base.CHECKS.update({n: globals()[n.lower() + "_check"] for n in base.CASES})

if __name__ == "__main__":
    base.main()
