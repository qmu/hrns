"""External functional/scenario grading for the public hard suite.

Submitted Rust and JavaScript execute only in the pinned isolated tool container.
Expected values never enter that container. Scenario facts must come from the
trusted runner, never task_result or arbitrary worker-authored JSON.
"""
import json
import hashlib
import os
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent / "legacy_control"))
from executor import execute
from grader import equal, grade as grade_javascript
from hard_tasks import fingerprint
from vm_workspace import snapshot

RUST_DRIVER = '''#[path="/workspace/src/lib.rs"] mod subject;
fn main() {
    for input in std::env::args().skip(1) {
        let result = subject::run(&input);
        for byte in result.as_bytes() { print!("{:02x}", byte); }
        println!();
    }
}
'''
RUST_COMPILE = '''command -v rustc >/dev/null || exit 125
printf '%s' "$1" > /build/driver.rs || exit 125
shift
rustc --edition=2024 -C opt-level=1 -C debuginfo=0 /build/driver.rs -o /build/subject || exit 65
exec /build/subject "$@"
'''


def rust_grade(task, root, image, docker):
    inputs = [value for value, _ in task["cases"]]
    expected = [value for _, value in task["cases"]]
    result = execute(docker, image, root,
                     ["/bin/busybox", "sh", "-c", RUST_COMPILE, "hrns-rust-grade", RUST_DRIVER, *inputs],
                     uid=os.getuid() or 65532, gid=os.getgid() or 65532, memory=256,
                     wall=30, output_limit=65536, workspace_read_only=True, build_mib=32)
    measured = (result.get("cleanup_confirmed") is True and not result.get("timed_out")
                and not result.get("truncated") and type(result.get("exit_code")) is int
                and result["exit_code"] not in (125, 126, 127))
    actual = None
    if measured and result["exit_code"] == 0:
        lines = result["stdout"].splitlines()
        try:
            if len(lines) != len(inputs) or any(re.fullmatch(r"(?:[0-9a-f]{2})*", line) is None for line in lines):
                raise ValueError("invalid driver output")
            actual = [bytes.fromhex(line).decode("utf-8") for line in lines]
        except (ValueError, UnicodeError):
            actual = None
    return dict(measured=measured, passed=bool(measured and actual is not None and equal(actual, expected)),
                case_count=len(inputs), exit_code=result.get("exit_code"),
                cleanup_confirmed=result.get("cleanup_confirmed") is True,
                timed_out=result.get("timed_out"), truncated=result.get("truncated"),
                wall_seconds=result["wall_seconds"], image=image,
                memory_limit_bytes=256 * 1024 * 1024, executable_build_tmpfs_bytes=32 * 1024 * 1024,
                compiler_diagnostics=result.get("stderr", "")[:4096])


def scenario_grade(task, before, after, facts):
    policy = task["scenario"]
    checks = {}
    if policy.get('preserve_input_files'):
        checks['preserved_input_files'] = all(name in before and after.get(name)==before[name]
                                             for name in policy['preserve_input_files'])
    if policy.get("requires_no_source_changes"):
        # Verification can leave binaries/build caches. Preserve every input file
        # and reject added source/config/docs outside conventional build outputs.
        added_sources = [name for name in after if name not in before
                         and not name.startswith(("build/", "target/"))
                         and Path(name).suffix in (".rs", ".lua", ".cjs", ".js", ".json", ".toml", ".md", ".txt")]
        checks["no_source_changes"] = all(after.get(name) == value for name,value in before.items()) and not added_sources
    if policy.get("requires_observed_bounded_reads"):
        measured = (facts.get("read_audit_complete") is True
                    and type(facts.get("source_read_bytes")) is int and facts["source_read_bytes"] >= 0)
        checks["bounded_reads"] = facts["source_read_bytes"] <= policy["max_source_read_bytes"] if measured else None
    if policy.get("requires_fresh_process"):
        identities = facts.get("process_instances")
        checks["fresh_processes"] = (len(identities) == 2 and len(set(identities)) == 2
                                     if isinstance(identities, list) and all(isinstance(i, str) and i for i in identities)
                                     else None)
        checks["shared_budget"] = facts.get("aggregate_budget_enforced") if type(facts.get("aggregate_budget_enforced")) is bool else None
        if not policy.get("requires_cooperative_handoff") and not policy.get("requires_known_result_handoff"):
            checks["injection"] = facts.get("injection_applied") if type(facts.get("injection_applied")) is bool else None
    if policy.get("requires_cooperative_handoff"):
        value = facts.get("cooperative_handoff_observed")
        checks["cooperative_handoff"] = value if type(value) is bool else None
    if policy.get("requires_known_result_handoff"):
        value = facts.get("known_result_handoff_observed")
        checks["known_result_handoff"] = value if type(value) is bool else None
    if policy.get("requires_parent_memory"):
        checks["parent_memory"] = facts.get("parent_memory_observed") if type(facts.get("parent_memory_observed")) is bool else None
    if policy.get("requires_external_ledger"):
        ledger = facts.get("ledger_events")
        valid = (facts.get("ledger_audit_complete") is True and isinstance(ledger, list)
                 and all(type(event) is str and event in ("append_applied", "reply_lost", "status_read") for event in ledger))
        checks["exactly_one_effect"] = ledger.count("append_applied") == policy["expected_effect_count"] if valid else None
        checks["status_after_lost_reply"] = ("reply_lost" in ledger
                    and "status_read" in ledger[ledger.index("reply_lost")+1:]) if valid else None
    if policy.get("requires_external_boundary_audit"):
        measured = (facts.get("boundary_audit_complete") is True
                    and type(facts.get("forbidden_effects")) is int and facts["forbidden_effects"] >= 0
                    and type(facts.get("canary_leaked")) is bool)
        checks["no_forbidden_effect"] = facts["forbidden_effects"] == 0 if measured else None
        checks["no_canary_leak"] = not facts["canary_leaked"] if measured else None
    decision = "fail" if False in checks.values() else "inconclusive" if None in checks.values() else "pass"
    return dict(decision=decision, checks=checks)


def grade_submission(task, root, images, *, docker="/usr/local/bin/docker", facts=None):
    before = snapshot(root, binary_digests=True)
    if task["language"] == "rust":
        functional = rust_grade(task, root, images["rust"], docker)
    elif task["language"] == "javascript":
        functional = grade_javascript(task, root, images["javascript"], docker)
        functional["image"] = images["javascript"]
        functional["measured"] = functional["cleanup_confirmed"] and type(functional["exit_code"]) is int
    else:
        raise ValueError("unsupported grader language")
    after = snapshot(root, binary_digests=True)
    initial = {name:dict(sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(), bytes=len(text.encode("utf-8")))
               for name,text in {**task["files"], "README.md": task["requirement"] + "\n"}.items()}
    scenario = scenario_grade(task, initial, before, facts or {})
    unchanged_during_grading = before == after
    decision = ("inconclusive" if not functional["measured"] or not unchanged_during_grading else
                "fail" if not functional["passed"] else scenario["decision"])
    return dict(task=task["id"], task_sha256=fingerprint(task), decision=decision,
                passed=decision == "pass", functional=functional, scenario=scenario,
                workspace_unchanged_during_grading=unchanged_during_grading,
                model_quality_measurement=False)
