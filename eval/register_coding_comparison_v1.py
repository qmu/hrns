"""Freeze local sources/runtime/task envelope; never starts inference."""
import argparse
import json
import platform
from pathlib import Path
import sys
from probe_clients import runtime_digest
from run_coding_comparison_v1 import digest

ROOT=Path(__file__).resolve().parents[1]


def register(path):
    old=json.loads((ROOT/'eval/evidence/frontend-memory-compare-plan-5.json').read_text())
    prior=json.loads((ROOT/'eval/evidence/file-goal-comparison-20261113/plan.json').read_text())
    hrns=json.loads((ROOT/'eval/evidence/hrns-linux-current-20261113/build-cargo-cache-finalized.json').read_text())
    opencode=json.loads((ROOT/'eval/evidence/hrns-linux-current-20261113/opencode-artifact.json').read_text())
    plan={k:old[k] for k in ['docker','helper_image','model']}
    plan['rust_image']='sha256:e42cc2d3fe239dd1e67c6a35165cb1bb77e6ba73571e0f2452221009c1d24426'
    plan.update(kind='linux_coding_microcomparison_v1',scope='Two Rust microcoding families, configured Linux hrns/Pi/OpenCode with common offline command backend. Execution and accepted-output token efficiency only; not overall coding rank or other-axis completion.',
        order=[['intervals','pi'],['intervals','opencode'],['intervals','hrns'],['ledger','hrns'],['ledger','opencode'],['ledger','pi']],attempts_per_cell=1,
        per_run=dict(requests=24,tokens=2000000,micro_usd=5000000),campaign=dict(requests=144,tokens=12000000,micro_usd=30000000),
        prices=dict.fromkeys(['input','cached','cache_write','cache_write_12h','output'],1650000),input_bound=1050000,max_output=4096,wall=300,
        hrns=hrns['binary'],mac_hrns=prior['binaries']['hrns'],pi_modules=str(Path(prior['pi_native_package']).parents[1]),opencode=opencode['path'],platform=platform.platform(),python_version=sys.version,
        resource_profile=dict(agent_memory_mib=1024,agent_pids=128,command_memory_mib=256,command_pids=64,command_cpus=1,command_wall=20,commands=24,output_bytes_per_channel=65536,workspace_mib=32,workspace_inodes=4096),
        acceptance='All independent cases, exact fn(&str)->String API, unchanged Cargo.toml, native normal completion, a positive test count from the registered cargo test --offline command, known usage and confirmed cleanup. Nonzero attempted local checks retained; no self-reported success credit.',
        efficiency='Compare total reported tokens and conservative cost only between equally fully accepted outcomes on the same task; failed-run cost retained separately. Two families/one trial each cannot prove general leadership.',
        stop='No retries. Unknown usage, unqualified grader, cleanup/source/runtime mismatch stops later cells as unexercised. Task-quality failure continues. No task/model/grader/budget changes after inference.',
        inference='Same gpt-6-luna low/auto-summary/low-verbosity/4096 output, stateless Responses with opaque history preserved; parent native broker holds credentials. Candidate endpoints only evaluator relay.',
        limitations=['Agent internal-network tools/capabilities can differ; command backend is matched, not certified whole-agent authority equivalence.','Small new tasks, no statistical power for broad ranking; no prior-week improvement inferred.','Wrapper/relay/evaluator overhead excluded from performance rankings; memory samples are descriptive, not scores.','Native local checks can run0 tests; independent external cases decide acceptance.','Conservative API-equivalent cost, no invoice attribution.'])
    names=['run_coding_comparison_v1.py','register_coding_comparison_v1.py','coding_tasks_v1.py','qualify_coding_tasks_v1.py','hard_grader.py','hard_tasks.py','grader.py','vm_workspace.py','container_worker.py','worker_transport.py','legacy_executor_server.py','frontend_memory.py','native_narrow_linux.py','probe_linux_delegated_clients.py','probe_linux_responses.py','probe_linux_filetools.py','probe_linux_pi.py','probe_missing_harnesses.py','baseline_probe.py','macos_client_sandbox.py','run_native_codex_gateway.py']
    files=[ROOT/'eval'/name for name in names]
    files += list((ROOT/'eval/sustained_goal').glob('*.py'))+list((ROOT/'eval/legacy_control').glob('*.py'))
    files += [ROOT/'eval/fixtures'/name for name in ['hrns_loopback_fixture.cjs','native_gateway_relay.js','memory_sampler.sh']]
    files += list((ROOT/'eval/sustained_goal/pi_native').glob('*'))+list((ROOT/'eval/sustained_goal/opencode_native').glob('*'))
    files += list((ROOT/'eval/coding_reference_v1').glob('*.rs'))+[ROOT/'Cargo.toml',ROOT/'Cargo.lock',ROOT/'control/vendor/moby-profiles/seccomp.json',ROOT/'scripts/package.py']
    plan['sources']={str(p.relative_to(ROOT)):digest(p) for p in sorted(set(files)) if p.is_file()}
    plan['runtimes']={name:runtime_digest(name) for name in [plan['hrns'],plan['mac_hrns'],plan['opencode'],plan['pi_modules'],str(ROOT/'src')]}
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('x') as stream:json.dump(plan,stream,indent=2);stream.write('\n')
    print('frozen',len(plan['sources']),'sources and',len(plan['runtimes']),'runtime roots')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--plan',type=Path,required=True);args=parser.parse_args();register(args.plan)
