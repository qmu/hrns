"""Materialize, regenerate, and verify the step-chain minibench task."""

import base64
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from chain_task_v1.oracle import run
from chain_task_v1.stages import SPECS, disclosure, inputs

NAME = "step-chain"


def check_name(name):
    if name != NAME:
        raise ValueError(f"unknown chain task: {name}")


def seed(name):
    check_name(name)
    paths = ("README.md", "Cargo.toml", "next", "src/lib.rs", "tests/stages.rs")
    return {path: (HERE / path).read_text() for path in paths}


def reference():
    return {f"src/{path.name}": path.read_text() for path in sorted((HERE / "reference").glob("*.rs"))}


def task(name):
    check_name(name)
    sources = dict.fromkeys(source for stage in range(1, 31) for source in inputs(stage, public=False))
    for _, _, examples in SPECS:
        sources.update(dict.fromkeys(example.replace("|", "\n") for example in examples))
    for source in (
        "",
        "PUSH -00000000000000000000000000000000000001",
        "PUSH 10000000000000000000000000000000000001\nDUP",
        "PUSH 123\v456\nPUSH １２\nPUSH 8",
        "PUSH 8\nSAVE abcdefghijklmnop\nLOAD abcdefghijklmnop\nSAVE abcdefghijklmnopq",
        "PUSH 9\nSAVE x\nSAVE x\nLOAD x\nFORGET x\nFORGET x\nHAS x",
        "PUSH 10\nPUSH 0\nDIV\nREM\nDROP\nPUSH -4\nDIV\nDEPTH",
        "PUSH 1000000000\nDUP\nADD\nPUSH -1000000000\nTOTAL\nCLAMP -3 3",
        "PUSH 10\nROLL 1000000001\nROLL +0\nROLL 0\nROLL 1",
        "PUSH 1\n# commentary\nPUSH -2\nOVER\nROT\nSAVE x\nDEPTH\nCOUNT 1\nTOTAL\n"
        "ROLL 2\nCLAMP -4 4\nSAY x\\tready\nCLEAR\nHAS x\nLOAD x\nNEG\nABS\nDUP\n"
        "PUSH 4\nMAX\nMIN\nPUSH -7\nMUL\nSWAP\nPUSH 3\nDIV\nSUB\nPUSH 2\nREM\n"
        "ADD\nDROP\nFORGET x\nLOAD x",
    ):
        sources[source] = None
    return {"cases": [(source, run(source)) for source in sources]}


def encoded(text):
    return base64.b64encode(text.encode()).decode()


def fixtures(stage):
    rows = []
    for source in inputs(stage, public=True):
        current = run(source, revision=stage)
        final = run(source)
        fields = [source, current]
        if final != current:
            # Only the error format may vary in a checkpoint fixture.
            normalized = "".join(
                "ERR " + line.split(" ", 2)[2] if line.startswith("ERR ") else line
                for line in final.splitlines(keepends=True)
            )
            assert stage < 28 and normalized == current, (stage, source)
            fields.append(final)
        rows.append(" ".join(field.encode().hex() for field in fields))
    return "\n".join(rows)


def generated_seed():
    readme = """# Step chain

Implement a stack interpreter in the dependency-free Rust 2024 library in
`src/lib.rs`. Keep the public entry point `pub fn run(input: &str) -> String`.
You may split the implementation into Rust modules beneath `src/`.

Implement Stage 1 below and run `./next` from this directory. A successful check
prints the next stage's specification. Implement it and repeat until `./next`
prints DONE. Failed checks leave you on the current stage. Keep using the same
source tree as rules accumulate, and apply revisions when their stage introduces
them. The progress file `.stage` is managed by the script. Do not edit `./next`,
`tests/`, `Cargo.toml`, or this README.

""" + disclosure(1, run)

    # Both check fixtures and specs are encoded so ordinary source browsing does
    # not reveal future stages. This is disclosure by convention, not secrecy.
    script = """#!/bin/sh
set -eu
cd "$(dirname "$0")"

stage=1
if [ -f .stage ]; then
    IFS= read -r stage < .stage
fi
if [ "$stage" = DONE ]; then
    printf '%s\\n' DONE
    exit 0
fi

case "$stage" in
"""
    for stage in range(1, 31):
        next_spec = disclosure(stage + 1, run) if stage < 30 else "DONE"
        script += (
            f"    {stage})\n"
            f"        cases='{encoded(fixtures(stage))}'\n"
            f"        spec='{encoded(next_spec)}'\n"
            "        ;;\n"
        )
    script += """    *) printf '%s\\n' 'Invalid .stage value' >&2; exit 1 ;;
esac

STEP_CHAIN_CASES=$(printf '%s' "$cases" | base64 -d)
spec=$(printf '%s' "$spec" | base64 -d)
printf 'Checking stage %02d/30\\n' "$stage"
STEP_CHAIN_CASES="$STEP_CHAIN_CASES" cargo test --offline --test stages -q -- --nocapture

progress=$((stage + 1))
if [ "$stage" -eq 30 ]; then
    progress=DONE
fi
temporary=.stage.tmp.$$
trap 'rm -f "$temporary"' 0
printf '%s\\n' "$progress" > "$temporary"
mv -f "$temporary" .stage
printf '%s\\n' "$spec"
"""
    return {"README.md": readme, "next": script}


def selftest(plain=False):
    import minibench

    row = minibench.catalog()[NAME]
    assert len(SPECS) == 30
    assert all(row["seed"][name] == content for name, content in generated_seed().items())
    assert len(row["cases"]) >= 300
    public = {source for stage in range(1, 31) for source in inputs(stage, public=True)}
    hidden = {source for source, _ in row["cases"]}
    assert public.isdisjoint(hidden)
    for stage in range(1, 31):
        assert len(set(inputs(stage, public=False)) & hidden) >= 8

    def invoke(argv, tmp, timeout):
        result = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
        if result.returncode and result.stderr:
            print(result.stderr, file=sys.stderr)
        return result

    def verify(root):
        if plain:
            with patch.object(minibench, "sandboxed", invoke):
                return minibench.grade(row, root)
        return minibench.grade(row, root)

    def advance(root):
        return subprocess.run(["./next"], cwd=root, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, timeout=180)

    if plain:
        print("Trusted local fixtures using plain rustc and the minibench driver", flush=True)
    with tempfile.TemporaryDirectory(prefix=".chain-selftest-", dir=HERE.parents[1]) as temporary:
        root = Path(temporary)
        for name, content in row["seed"].items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)
        (root / "next").chmod(0o644)
        assert not minibench.protected_ok(row, root)
        (root / "next").chmod(0o755)
        extra_test = root / "tests/extra.rs"
        extra_test.touch()
        assert not minibench.protected_ok(row, root)
        extra_test.unlink()
        bare = verify(root)
        print(f"bare seed: {bare}", flush=True)
        assert not bare["passed"] and bare["protected_ok"] and "reason" not in bare, bare
        first = advance(root)
        assert first.returncode and b"assertion" in first.stdout and not (root / ".stage").exists(), first.stdout

        for name, content in row["reference"].items():
            (root / name).write_text(content)
        solved = verify(root)
        print(f"reference: {solved}", flush=True)
        assert solved["passed"] and solved["matching"] == solved["cases"], solved

        sizes = []
        for stage in range(1, 31):
            result = advance(root)
            expected = str(stage + 1) if stage < 30 else "DONE"
            spec = disclosure(stage + 1, run).encode() if stage < 30 else b"DONE\n"
            assert result.returncode == 0 and result.stdout.endswith(spec), result.stdout.decode()
            assert result.stdout.startswith(f"Checking stage {stage:02d}/30\n".encode()), result.stdout
            assert (root / ".stage").read_text() == expected + "\n"
            sizes.append(len(result.stdout))
            assert 1_450 <= sizes[-1] <= 3_100, (stage, sizes[-1])
            print(f"stage {stage:02d}: {sizes[-1]:,} bytes "
                  f"(check {sizes[-1] - len(spec):,} + disclosure {len(spec):,})", flush=True)
        assert advance(root).stdout == b"DONE\n"
        assert minibench.protected_ok(row, root)
        initial = len(disclosure(1, run).encode())
        print(f"total ./next output: {sum(sizes):,} bytes "
              f"({sum(sizes) + initial:,} including Stage 1 in README)", flush=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["generate"]:
        for name, content in generated_seed().items():
            (HERE / name).write_text(content)
        (HERE / "next").chmod(0o755)
    elif sys.argv[1:] in (["selftest"], ["selftest", "--plain"]):
        selftest(plain="--plain" in sys.argv)
    else:
        raise SystemExit("usage: tasks.py generate | selftest [--plain]")
