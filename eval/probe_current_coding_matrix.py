"""Fresh four-client coding-path qualification; synthetic responses, never live inference."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

from probe_codex_coding_cell import plan as development_plan, CodexScript
from run_coding_comparison_v1 import ROOT, cell, write
from probe_clients import runtime_digest


def run(build_path, output, matched_provider_policy=False):
    build = json.loads(build_path.read_text())
    revision = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    if not (build['passed'] and build['cleanup_confirmed'] and build['tests_executed']):
        raise ValueError('Linux build/control did not qualify')
    product_paths = ['Cargo.toml', 'Cargo.lock', 'build.rs', '.cargo', 'src', 'lua', 'recipes', 'control/vendor']
    if subprocess.run(['git', 'diff', '--quiet', build['source_commit'], '--', *product_paths], cwd=ROOT).returncode:
        raise ValueError('product source differs from the built revision')
    binary = Path(build['binary'])
    if hashlib.sha256(binary.read_bytes()).hexdigest() != build['binary_sha256']:
        raise ValueError('Linux binary hash mismatch')
    output.mkdir(mode=0o700)
    (output / 'driver.py').write_bytes(Path(__file__).read_bytes())
    plan = development_plan()
    for key in ['coding_plugin', 'coding_plugins', 'coding_efforts', 'coding_context_bytes']:
        plan.pop(key, None)
    plan.update(hrns=str(binary), kind='current_coding_matrix_synthetic_v1',
                order=[['intervals', arm] for arm in ['hrns', 'pi', 'opencode', 'codex']])
    plan['campaign'] = dict(requests=32, tokens=8000000, micro_usd=20000000)
    plan['qualification'] = dict(external_inference=False, source_commit=build['source_commit'], evaluation_revision=revision,
        build_record=str(build_path), binary_sha256=build['binary_sha256'],
        task_quality_measured=False, max_scripted_generations_per_cell=4,
        independent_qualification_wallets=True,
        client_output_limit_by_arm=dict(hrns=4096, pi=4096, opencode=4096, codex=128000),
        scope='native file tools plus common executor; Codex uses common MCP; not default products')
    if matched_provider_policy:
        plan['codex_reasoning_summary'] = 'auto'
        plan['reservation_output'] = 128000
        plan['qualification']['matched_provider_policy'] = dict(reasoning_summary='auto',
            output_wire_limit='none on the parent ChatGPT/Codex route; not a hard spending bound',
            output_reservation=128000, input_reservation=1050000)
    plan['qualification']['driver_sha256'] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    plan['qualification']['runtime_sha256'] = {
        plan[key]: runtime_digest(plan[key])
        for key in ['hrns', 'pi_modules', 'opencode', 'codex', 'codex_rg', 'codex_catalog']}
    sources = sorted((ROOT / 'eval').glob('*.py')) + sorted((ROOT / 'eval/sustained_goal').glob('*.py'))
    sources += sorted((ROOT / 'eval/fixtures').glob('*'))
    plan['qualification']['sources_sha256'] = {
        str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sources if path.is_file()}
    write(output / 'plan.json', plan)
    results = []
    for name, arm in plan['order']:
        effective = dict(plan, max_output=plan['qualification']['client_output_limit_by_arm'][arm])
        write(output / (arm + '-effective-plan.json'), effective)
        result = cell(effective, output / arm, output / (arm + '-wallet.sqlite'), name, arm, True,
                      script_factory=CodexScript if arm == 'codex' else None, minimum_tests=2)
        results.append(result)
        write(output / 'result.json', dict(external_model_requests=0, results=results,
            qualified=len(results) == 4 and all(r['status'] == 'accepted' for r in results)))
        print(arm, result['status'], result.get('submitted_requests'), flush=True)
    return all(r['status'] == 'accepted' for r in results)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--matched-provider-policy', action='store_true')
    args = parser.parse_args()
    raise SystemExit(not run(args.build.resolve(), args.output.resolve(), args.matched_provider_policy))
