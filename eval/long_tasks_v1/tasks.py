"""Ops-suite seed and deterministic grading cases."""
import base64
import csv
import datetime as dt
import io
import itertools
import random
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
OPS = ("roman", "rle", "ini", "intervals", "spiral", "base64", "csvsum", "semver", "justify", "days")

# Literal examples are also the public tests. Hidden inputs exclude these.
PUBLIC = {
    "roman": [("enc 944", "CMXLIV"), ("dec IIII", "ERR"), ("dec MCMXCIX", "1999")],
    "rle": [("enc aa中中中", "2:a3:中"), (r"dec 2:\1", "11"), ("dec 01:a", "ERR")],
    "ini": [("db.port\n[db]\nport = 42", "42"), ("db.port\n[web]\nport=8", "MISSING"),
            ("db.port\nport=8", "ERR")],
    "intervals": [("8:9,0:3,4:5", "0:5,8:9"), ("2:1", "ERR")],
    "spiral": [("1,2,3;4,5,6", "1,2,3,6,5,4"), ("1;2,3", "ERR")],
    "base64": [("enc café", "Y2Fmw6k="), ("dec Zg==", "f"), ("dec Zh==", "ERR")],
    "csvsum": [('1\n"a,b",3\n"c""d",-1\n', "2"), ("0\n1\nmissing", "ERR")],
    "semver": [("1.0.0+z,1.0.0-b,1.0.0+a,1.0.0-2", "1.0.0-2,1.0.0-b,1.0.0+z,1.0.0+a"),
               ("1.0.00", "ERR")],
    "justify": [("7 a bb ccc d", "a    bb\nccc d"), ("2 長い文", "ERR")],
    "days": [("2000-02-28 2000-03-01", "2"), ("1900-02-29 1900-03-01", "ERR")],
}


def wire(op, payload):
    return op + " " + payload.replace("\\", "\\\\").replace("\n", r"\n").replace("\r", r"\r").replace("\t", r"\t")


def decimal(text, low, high, *, signed=False, canonical=False):
    if not re.fullmatch(r"-?[0-9]+" if signed else r"[0-9]+", text):
        raise ValueError(text)
    negative = text.startswith("-")
    digits = (text[1:] if negative else text).lstrip("0") or "0"
    if len(digits) > len(str(max(abs(low), abs(high)))):
        raise ValueError(text)
    n = int(digits) * (-1 if negative else 1)
    if not low <= n <= high or (canonical and str(n) != text):
        raise ValueError(text)
    return n


def i32(text):
    return decimal(text, -(2**31), 2**31 - 1, signed=True)


def mode_payload(payload):
    mode, text = payload.split(" ", 1)
    if mode not in ("enc", "dec"):
        raise ValueError(mode)
    return mode, text


def roman_value(n):
    thousands, hundreds, tens, units = (
        ("", "M", "MM", "MMM"),
        ("", "C", "CC", "CCC", "CD", "D", "DC", "DCC", "DCCC", "CM"),
        ("", "X", "XX", "XXX", "XL", "L", "LX", "LXX", "LXXX", "XC"),
        ("", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX"),
    )
    return thousands[n // 1000] + hundreds[n // 100 % 10] + tens[n // 10 % 10] + units[n % 10]


ROMANS = {roman_value(n): n for n in range(1, 4000)}


def roman(payload):
    mode, text = mode_payload(payload)
    return roman_value(decimal(text, 1, 3999)) if mode == "enc" else str(ROMANS[text])


def rle(payload):
    mode, text = mode_payload(payload)
    if mode == "enc":
        if len(text) > 4096:
            raise ValueError("length")
        return "".join(f"{len(list(group))}:" + ("\\" if c in "0123456789:\\" else "") + c
                       for c, group in itertools.groupby(text))
    token = re.compile(r"([1-9][0-9]*):(?:\\([0-9:\\])|([^0-9:\\]))")
    parts, length, pos = [], 0, 0
    while pos < len(text):
        match = token.match(text, pos)
        if not match:
            raise ValueError("token")
        count, escaped, literal = match.groups()
        size = decimal(count, 1, 4096)
        length += size
        if length > 4096:
            raise ValueError("length")
        parts.append(size * (escaped or literal))
        pos = match.end()
    return "".join(parts)


def ini(payload):
    def name(s):
        if not re.fullmatch(r"[A-Za-z0-9_-]+", s):
            raise ValueError(s)
        return s

    query, *lines = payload.split("\n")
    section, key = map(name, query.split("."))
    current, entries = None, {}
    for line in lines:
        line = line.strip(" \t")
        if not line or line[0] in "#;":
            continue
        heading = re.fullmatch(r"\[(.*)\]", line)
        if heading:
            current = name(heading[1].strip(" \t"))
        elif current is not None:
            k, val = line.split("=", 1)
            entries[current, name(k.strip(" \t"))] = val.strip(" \t")
        else:
            raise ValueError(line)
    return entries.get((section, key), "MISSING")


def intervals(payload):
    if not payload:
        return ""
    events = []
    for item in payload.split(","):
        start, end = map(i32, item.split(":"))
        if start > end:
            raise ValueError(item)
        events.extend(((start, 1), (end + 1, -1)))
    depth, result = 0, []
    for x, group in itertools.groupby(sorted(events), key=lambda event: event[0]):
        after = depth + sum(delta for _, delta in group)
        if not depth and after:
            start = x
        elif depth and not after:
            result.append(f"{start}:{x - 1}")
        depth = after
    return ",".join(result)


def spiral(payload):
    rows = [list(map(i32, row.split(","))) for row in payload.split(";")]
    if any(len(row) != len(rows[0]) for row in rows):
        raise ValueError("ragged matrix")
    out = []
    while rows:
        out.extend(rows[0])
        rows = list(zip(*rows[1:]))[::-1]
    return ",".join(map(str, out))


def b64(payload):
    mode, text = mode_payload(payload)
    if mode == "enc":
        return base64.b64encode(text.encode()).decode()
    data = base64.b64decode(text, validate=True)
    if base64.b64encode(data).decode() != text:
        raise ValueError("noncanonical")
    return data.decode()


def csvsum(payload):
    column, records = payload.split("\n", 1)
    column = decimal(column, 0, 65535)
    field = r'(?:"(?:[^"]|"")*"|[^",\n]*)'
    record = f"{field}(?:,{field})*"
    if not records or not re.fullmatch(rf"{record}(?:\n{record})*", records):
        raise ValueError("CSV syntax")
    # Python's reader treats CR specially, so protect it via a reversible substitution.
    # The marker is chosen outside the input so it cannot alias a literal field value.
    marker = "\0"
    rows = csv.reader(io.StringIO(records.replace("\r", marker), newline=""), strict=True)
    return str(sum(i32(row[column].replace(marker, "\r")) for row in rows))


def semver(payload):
    version = re.compile(r"([0-9]+)\.([0-9]+)\.([0-9]+)"
                         r"(?:-([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*))?"
                         r"(?:\+[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*)?")
    def key(text):
        match = version.fullmatch(text)
        if not match:
            raise ValueError(text)
        major, minor, patch, pre = match.groups()
        core = tuple(decimal(s, 0, 2**32 - 1, canonical=True) for s in (major, minor, patch))
        ids = tuple((0, decimal(s, 0, 2**32 - 1, canonical=True)) if s.isdigit() else (1, s)
                    for s in pre.split(".")) if pre else ()
        return core, pre is None, ids

    return ",".join(sorted(payload.split(","), key=key))


def justify(payload):
    width, text = payload.split(" ", 1)
    width = decimal(width, 1, 120)
    words = re.findall(r"[^ \t\n\r\f]+", text)
    if any(len(word) > width for word in words):
        raise ValueError("word too wide")
    lines = []
    while words:
        count = 1
        while count < len(words) and len(" ".join(words[:count + 1])) <= width:
            count += 1
        line, words = words[:count], words[count:]
        if not words:
            lines.append(" ".join(line))
        elif count == 1:
            lines.append(line[0].ljust(width))
        else:
            gap, extra = divmod(width - sum(map(len, line)), count - 1)
            lines.append("".join(word + " " * (gap + (i < extra))
                                 for i, word in enumerate(line[:-1])) + line[-1])
    return "\n".join(lines)


def days(payload):
    a, b = payload.split(" ")
    if not all(re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", s) for s in (a, b)):
        raise ValueError("date format")
    return str((dt.date.fromisoformat(b) - dt.date.fromisoformat(a)).days)


BAD_WIRE = ("", "roman", "unknown a", " roman enc 1", r"roman enc \q", "rle enc \\")


ORACLES = dict(zip(OPS, (roman, rle, ini, intervals, spiral, b64, csvsum, semver, justify, days)))


def expected(op, payload):
    try:
        return ORACLES[op](payload)
    except (ValueError, IndexError, KeyError, csv.Error):
        return "ERR"


EDGES = {
    "roman": ["enc 0", "enc 4000", "enc +1", "enc 0004", "dec ", "dec IC", "dec iv", "dec MMMCMXCIX",
              "enc ٤", "enc\t4", "enc " + "0" * 5000 + "4"],
    "rle": ["enc ", "dec ", "dec 1::", "dec 1:9", r"dec 1:\a", "dec 1:a2:a",
            "dec 4096:界", "dec 4097:x", "dec 4096:x1:y", "enc " + "x" * 4097,
            "enc ٢٢", "dec 2:٢", "dec ٢:x"],
    "ini": ["a.b", "a.b\n[a]\nb=", "a.b\n[a]\nb=ok\n[bad", "a.b\n[ a ]\n b=x=y\t",
            "a.b\n # comment\n[a]\nb=1\n; ignore\n[a]\nb = 2", "a.b.c\n[a]\nb=1",
            "a.b\n", "a.b\n \t\n\t# comment\n ; comment", "a.b\n[a]\nb= \t\u00a0x\x0b\f\r\t ",
            "a.b\n[a]\r\nb=1", "a.b\n\u00a0# comment", "a.b\n[a]\nB=1\n[A]\nb=2",
            "é.b\n[é]\nb=1"],
    "intervals": ["", "1:1", "-2147483648:-2147483647,-2147483646:0",
                  "2147483647:2147483647,2147483646:2147483647", "0:2147483648", "1:2,", "+1:2", "-00:01",
                  "−1:2", "1:\t2"],
    "spiral": ["", "1", "1;2;3;4", "1,2,3,4", "1,2;3,4;5,6", "1,,2", "1;2;", "-0,002", "2147483648",
               "1,２", "1; 2"],
    "base64": ["enc ", "dec ", "dec YQ", "dec YQ===", "dec Y Q==", "dec YWJ=", "dec /w==",
               "dec YQ==YQ==", "dec AA==", "dec YWJj", "dec YQ==\n", "dec Y\u00a0Q=="],
    "csvsum": ["0\n", "0\n2\n\n", "1\n2", "0\n2147483647\n2147483647", '1\n"a\nb",4',
               '1\n"x"y,4', '1\na"b,4', '1\n"unfinished,4', "2\n,,-0", "0\n+2", "0\n1\r\n",
               '1\n",",2,', "65536\n0", "1\n\n,4", '1\nx\ry,2\n"a\rb",3',
               '0\n" 1"', "０\n1"],
    "semver": ["", "4294967296.0.0", "1.2.3-01", "1.2.3-4294967296", "1.2.3+001",
               "1.2.3-rc.10,1.2.3-rc.2,1.2.3-rc", "1.0.0+,1.2.3", "1.2.3-a..b", "1.2.3-a+A,1.2.3-a+B",
               "1.2.3-a,1.2.3-A,1.2.3-2,1.2.3--", "1.2.3-²", "1.2.3+é"],
    "justify": ["0 a", "121 a", "+4 x", "4 ", "4 aaaa b", "3 xx y", "8 a b c ddd", "3 a\x0bb",
                "3 a\u00a0b c", "3 界界界 界 界", "9 \t a\tb\nc\rd\fe \f",
                "5 \t\n\r\f ", "2 a\x0bb", "3 a\u0085b", "４ a", "4\ta"],
    "days": ["0001-01-01 9999-12-31", "9999-12-31 0001-01-01", "2000-02-29 2000-02-29",
             "0000-01-01 0001-01-01", "2024-02-29 2024-01-01", "2100-02-29 2100-03-01",
             "2024-2-09 2024-03-01", "2024-04-31 2024-05-01", "2024-12-31 2025-01-01",
             "２０２４-01-01 2024-01-02", "2024-01-01\t2024-01-02", "2024-01-01  2024-01-02"],
}


def generated(op, rng):
    for _ in range(12):
        if op == "roman":
            n = rng.randint(1, 3999)
            yield f"enc {n}"
            yield "dec " + roman_value(n)
        elif op in ("rle", "base64"):
            alphabet = "aaz09:\\\n\r\t中é🙂"
            text = "".join(rng.choice(alphabet) * rng.randint(1, 5) for _ in range(rng.randint(1, 10)))
            yield "enc " + text
            yield "dec " + ORACLES[op]("enc " + text)
        elif op == "ini":
            n = rng.randrange(10000)
            yield f"db.k\t\n[db]\nk={n}"
            yield f"db.k\n[db]\nk={n}\n[web]\nk=other\n[db]\nk = {n + 1}=é\t"
        elif op == "intervals":
            pairs = [(a, a + rng.randrange(8)) for a in rng.sample(range(-20, 20), rng.randint(3, 9))]
            yield ",".join(f"{a}:{b}" for a, b in pairs)
        elif op == "spiral":
            height, width = rng.randint(1, 6), rng.randint(1, 6)
            yield ";".join(",".join(str(rng.randint(-50, 50)) for _ in range(width))
                           for _ in range(height))
        elif op == "csvsum":
            column = rng.randrange(3)
            buffer = io.StringIO()
            writer = csv.writer(buffer, lineterminator="\n")
            for _ in range(rng.randint(2, 6)):
                row = rng.sample(["a,b", 'a"b', "", "a\nb", "café", r"x\n"], 3)
                row[column] = str(rng.randint(-999, 999))
                writer.writerow(row)
            yield f"{column}\n" + buffer.getvalue()
        elif op == "semver":
            versions = [f"{rng.randrange(3)}.{rng.randrange(3)}.{rng.randrange(2)}{pre}+b{i}"
                        for i, pre in enumerate(rng.choices(["", "-1", "-alpha", "-alpha.1", "-alpha.2"], k=10))]
            yield ",".join(versions)
        elif op == "justify":
            words = rng.choices(["a", "bb", "ccc", "dddd", "東京", "é", "🙂🙂🙂"], k=14)
            yield f"{rng.randint(4, 15)} " + rng.choice([" ", "\t", "\n", "  "]).join(words)
        elif op == "days":
            a, b = (dt.date.fromordinal(rng.randint(1, dt.date.max.toordinal())) for _ in range(2))
            yield f"{a} {b}"


def task(name):
    if name != "ops-suite":
        raise ValueError(f"unknown long task: {name}")
    cases = []
    for i, op in enumerate(OPS):
        public = {payload for payload, _ in PUBLIC[op]}
        payloads = dict.fromkeys(itertools.chain(EDGES[op], generated(op, random.Random(20261208 + i))))
        hidden = [(wire(op, payload), expected(op, payload)) for payload in payloads if payload not in public]
        assert len(hidden) >= 15, (op, len(hidden))
        cases.extend(hidden)
    cases.extend((bad, "ERR") for bad in BAD_WIRE)
    return dict(name=name, specification=(HERE / "README.md").read_text(), cases=cases,
                exposure="public_development_not_holdout", report_policy="native_end_and_brief_report_v1")


def rust_string(text):
    escaped = text.replace("\\", "\\\\").replace('"', '\\"')
    for char, escape in (("\n", r"\n"), ("\r", r"\r"), ("\t", r"\t")):
        escaped = escaped.replace(char, escape)
    return '"' + escaped + '"'


def seed(name):
    if name != "ops-suite":
        raise ValueError(f"unknown long task: {name}")
    dispatch = (HERE / "lib.rs").read_text()
    public = ["use coding_case::run;"]
    for op, examples in PUBLIC.items():
        public.extend(["", "#[test]", f"fn {op}() {{"])
        public.extend(f"    assert_eq!(run({rust_string(wire(op, payload))}), {rust_string(value)});"
                      for payload, value in examples)
        public.append("}")
    return {"README.md": (HERE / "README.md").read_text(),
            "Cargo.toml": '[package]\nname = "coding-case"\nversion = "0.1.0"\nedition = "2024"\n',
            "src/lib.rs": dispatch, "tests/public.rs": "\n".join(public) + "\n",
            **{f"src/{op}.rs": "pub(super) fn run(_input: &str) -> String {\n    String::new()\n}\n" for op in OPS}}


def selftest():
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(HERE.parent))
    import minibench

    row = minibench.catalog()["ops-suite"]
    counts = {op: sum(s.startswith(op + " ") and s not in BAD_WIRE for s, _ in row["cases"])
              for op in OPS}
    counts["dispatch"] = len(BAD_WIRE)
    print("hidden cases: " + ", ".join(f"{op}={n}" for op, n in counts.items()), flush=True)

    def write(files):
        for name, content in files.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)

    with tempfile.TemporaryDirectory(prefix=".ops-suite-", dir=HERE.parents[1]) as tmp:
        root = Path(tmp)
        write(row["seed"])
        bare = minibench.grade(row, root)
        print(f"bare seed: {bare}", flush=True)
        if bare["passed"] or not bare["protected_ok"] or "reason" in bare:
            raise SystemExit("expected a compiling seed that fails the cases")
        write(row["reference"])
        solved = minibench.grade(row, root)
        print(f"reference: {solved}", flush=True)
        if not solved["passed"] or solved["matching"] != solved["cases"]:
            raise SystemExit("reference failed hidden cases")
        subprocess.run(["cargo", "test"], cwd=root, check=True)


if __name__ == "__main__":
    if sys.argv[1:] != ["selftest"]:
        raise SystemExit("usage: tasks.py selftest")
    selftest()
