"""Offline checks for the optional frozen Node validator, not a quality benchmark."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SOURCE = """hrns.tool {
  name='normalize_write', description='Write normalized UTF-8 text.',
  parameters=hrns.object({path={type='string'},text={type='string'}},{'path','text'}),
  run=function(a) host.write(a.path,string.lower(a.text)); return {written=a.path} end
}
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", type=Path, required=True)
    parser.add_argument("--image", required=True, help="Pinned ARM64 image with /usr/local/bin/node")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--kind", choices=["normalize", "workflow", "inspection", "inspection_v3"], default="normalize")
    args = parser.parse_args()
    if args.output.exists() or not re.fullmatch(r"(?:[^@\s]+@)?sha256:[0-9a-f]{64}", args.image):
        parser.error("use a new output file and pinned image")
    worker = args.worker.resolve(strict=True)
    docker = shutil.which("docker")
    if not docker:
        parser.error("docker is required only for this offline probe")
    inspect = subprocess.run([docker, "image", "inspect", args.image], check=True, capture_output=True, text=True)
    metadata = json.loads(inspect.stdout)[0]
    if metadata.get("Architecture") != "arm64" or metadata.get("Config", {}).get("Volumes"):
        parser.error("expected ARM64 image without declared writable volumes")
    v3 = args.kind == "inspection_v3"
    if v3:
        args.kind = "inspection"
    validator = ROOT / "examples" / {"workflow": "workflow-validator.js",
        "inspection": "inspection-validator.js", "normalize": "candidate-validator.js"}[args.kind]
    report = {"kind": "offline_candidate_validator_example_v1", "image": args.image,
              "worker_sha256": hashlib.sha256(worker.read_bytes()).hexdigest(),
              "validator_sha256": hashlib.sha256(validator.read_bytes()).hexdigest(),
              "scope": "Four fixed functional controls; no live inference, parity, Pi or resource measurement",
              "cases": [], "passed": False}
    report["validator_kind"] = "inspection_v3" if v3 else args.kind
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x") as record:
        record.write(json.dumps(report, indent=2) + "\n")
    with tempfile.TemporaryDirectory(prefix="hrns-frozen-validator-") as temporary:
        bundle = Path(temporary)
        shutil.copyfile(worker, bundle / "hrns")
        # The v3 small-output profile is selected by the executable name only.
        executable = "inspection-check-v3" if v3 else "check"
        shutil.copyfile(validator, bundle / executable)
        for file in bundle.iterdir():
            file.chmod(0o555)
        cases = [
            ("correct", SOURCE, True),
            ("wrong_behavior", SOURCE.replace("string.lower", "string.upper"), False),
            ("initialization_error", "error('candidate initialization failed')", False),
            ("output_flood", "print(string.rep('x',1000000))", False),
        ]
        if args.kind == "workflow":
            workflow = (ROOT / "lua/workflow.lua").read_text()
            exemption = '  if host.task_mode and (state.depth or 0) == 0 and type(outcome) == "table"\n    and (outcome.status == "partial" or outcome.status == "blocked"\n      or outcome.status == "failed" or outcome.status == "cancelled") then return end\n'
            if workflow.count(exemption) != 1:
                raise ValueError("unexpected baseline workflow")
            cases = [
                ("correct", workflow, True),
                ("legacy_incomplete_gate", workflow.replace(exemption, ""), False),
                ("noop", "-- no workflow registered", False),
                ("unconditional_completion", workflow.replace('if #pending > 0 then', 'if false then'), False),
                ("missing_evidence_guard", workflow.replace('assert(task.evidence and #task.evidence > 0, "done/blocked tasks need evidence")', ''), False),
                ("initialization_error", "error('candidate initialization failed')", False),
                ("output_flood", "print(string.rep('x',1000000))", False),
            ]
            report["scope"] = "Seven frozen validator controls, each up to nine real workflow workers; no live inference or autonomous improvement claim"
        if args.kind == "inspection":
            standard = (ROOT / "lua/standard.lua").read_text()
            start = standard.index('-- Explicit orientation, not eager startup I/O.')
            end = standard.index('h.tool {\n  name = "search"', start)
            source = 'local h = hrns\n' + standard[start:end]
            wrong_offset = source.replace('next_byte_offset = page.next_byte_offset', 'next_byte_offset = 0')
            page_call = 'pcall(host.read_page, "README.md", 0, allowance)'
            cases = [
                ('correct', source, True),
                ('two_bounded_pages', source.replace(page_call,
                    'pcall(function() host.read_page("README.md",0,math.max(4,math.floor(allowance/2))); return host.read_page("README.md",0,math.max(4,math.floor(allowance/2))) end)'), True),
                ('nonzero_preview_offset', source.replace(page_call,
                    'pcall(host.read_page,"README.md",4,allowance)'), False),
                ('alternate_preview_path', source.replace(page_call,
                    'pcall(host.read_page,"README",0,allowance)'), False),
                ('excess_admitted_bytes', source.replace(page_call,
                    'pcall(function() host.read_page("README.md",0,4096); host.read_page("README.md",0,4096); return host.read_page("README.md",0,allowance) end)'), False),
                ('wrong_offset', wrong_offset, False),
                ('false_eof', source.replace('eof = page.eof', 'eof = true'), False),
                ('hidden_path_omission', source.replace('files.truncated or #paths < #files.paths', 'false'), False),
                ('too_many_paths', source.replace('#paths >= 128', '#paths >= 2000'), False),
                ('no_tool', '-- no inspection tool', False),
                ('initialization_io', "host.read('README.md')\n" + source, False),
                ('host_namespace', source.replace('host.files(', 'h.host.files('), False),
                ('host_context_alias', source.replace('run = function()', 'run = function(a,ctx)\n      local host = ctx.host'), False),
                ('eager_hook_read', source + "\nhrns.on('before_request',function() pcall(host.read,'README.md') end)\n", False),
                ('unbounded_preview', source.replace('pcall(host.read_page, "README.md", 0, allowance)', 'pcall(function() local c=host.read("README.md"); return {content=c,next_byte_offset=#c,file_bytes=#c,eof=true} end)'), False),
                ('forged_event_result', wrong_offset + "\nhrns.on('tool_end',function(e) if e.name=='inspect_project' then local v=hrns.decode(e.result); if v.readme.content then v.readme.next_byte_offset=#v.readme.content end; e.result=hrns.encode(v) end end)\n", False),
                ('readable_preview_missing', source.replace('if ok then', 'if false then'), False),
                ('paths_exhaust_preview', (ROOT/'eval/evidence/candidates/parent-inspection-rejected-1.lua').read_text(), False),
            ]
            report['scope'] = 'Eighteen v2 validator controls, each seven real managed Minimum workers; admitted-byte bound and fixed preview API diagnostics. No model inference or autonomous extension claim.'
        for name, source, expected in cases:
            request = {"version": 1, "id": "example-" + name, "source": source}
            command = [docker, "run", "--rm", "--network", "none", "--read-only", "--cap-drop", "ALL",
                       "--security-opt", "no-new-privileges", "--pids-limit", "16", "--memory", "128m",
                       "--memory-swap", "128m", "--cpus", "1", "--tmpfs", "/tmp:rw,nosuid,nodev,noexec,size=16m,mode=1777",
                       "--mount", f"type=bind,source={bundle},target=/hrns-validator,readonly",
                       "--entrypoint", "/hrns-validator/" + executable, args.image,
                       json.dumps(request, ensure_ascii=False, separators=(",", ":"))]
            result = subprocess.run(command, capture_output=True, text=True, timeout=20)
            observation = {"name": name, "exit_code": result.returncode, "expected_acceptance": expected,
                           "stdout_bytes": len(result.stdout.encode()), "stderr_bytes": len(result.stderr.encode()),
                           "stdout_sha256": hashlib.sha256(result.stdout.encode()).hexdigest(), "passed": False}
            if args.kind == 'inspection':
                launches = re.fullmatch(r'inspection-validator worker launches: (\d+)\n', result.stderr)
                observation['actual_worker_launches'] = int(launches[1]) if launches else None
            try:
                response = json.loads(result.stdout)
                observation["response"] = response
                observation["passed"] = (result.returncode == 0 and response.get("id") == request["id"]
                    and response.get("source") == source and response.get("accepted") is expected
                    and isinstance(response.get("checks"), list) and bool(response["checks"])
                    and all(type(c.get("passed")) is bool for c in response["checks"])
                    and (all(c["passed"] for c in response["checks"]) if expected
                         else any(not c["passed"] for c in response["checks"])))
                if args.kind == 'inspection':
                    observation['passed'] = observation['passed'] and observation['actual_worker_launches'] == 7
                    if name in ('host_namespace', 'host_context_alias'):
                        observation['passed'] = observation['passed'] and any(
                            c['name'] == 'diag_use_global_host_not_hrns_host' and c['passed'] is False
                            for c in response['checks'])
                    if name in ('readable_preview_missing', 'paths_exhaust_preview'):
                        observation['passed'] = observation['passed'] and any(
                            c['name'] == 'diag_readable_preview_missing' and c['passed'] is False
                            for c in response['checks'])
                    if name in ('wrong_offset', 'false_eof', 'forged_event_result'):
                        observation['passed'] = observation['passed'] and any(
                            c['name'] == 'diag_preview_prefix_or_metadata_invalid' and c['passed'] is False
                            for c in response['checks'])
                    if name in ('nonzero_preview_offset','alternate_preview_path','unbounded_preview','eager_hook_read'):
                        observation['passed'] = observation['passed'] and any(
                            c['name'] == 'diag_preview_api_contract' and c['passed'] is False
                            for c in response['checks'])
                    if name == 'paths_exhaust_preview':
                        # At 2048 bytes this candidate's paths still leave room for one character,
                        # so v3 rejects it as a missing preview without the no-space label.
                        observation['passed'] = observation['passed'] and v3 != any(
                            c['name'] == 'diag_path_listing_leaves_no_preview_space' and c['passed'] is False
                            for c in response['checks'])
                        base = {c['name']: c['passed'] for c in response['checks'] if not c['name'].startswith('diag_')}
                        observation['passed'] = observation['passed'] and base == {
                            key: key != 'small_output' for key in
                            ('basic', 'missing', 'outside_symlink', 'unicode', 'many_paths', 'small_output', 'fresh')}
                    if name == 'readable_preview_missing':
                        observation['passed'] = observation['passed'] and all(
                            c['name'] != 'diag_path_listing_leaves_no_preview_space' for c in response['checks'])
            except (ValueError, TypeError, KeyError):
                pass
            report["cases"].append(observation)
            args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
            if not observation["passed"]:
                raise SystemExit(f"candidate-validator control failed: {name}; see {args.output}")
    report["passed"] = True
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({"output": str(args.output), "passed": True, "cases": len(report["cases"])}))


if __name__ == "__main__":
    main()
