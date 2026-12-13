"""Register or execute one bounded four-client pilot; no retries or historical regrading."""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import sys

from probe_clients import runtime_digest
from run_coding_comparison_v1 import ROOT, cell, uncertain, write

ORDER = [['intervals', a] for a in ['pi', 'codex', 'hrns', 'opencode']] + [
    ['ledger', a] for a in ['opencode', 'hrns', 'codex', 'pi']]


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def register(path):
    qualified = ROOT / 'eval/evidence/provider-policy-matrix-20261114'
    assert json.loads((qualified / 'result.json').read_text())['qualified']
    assert json.loads((ROOT / 'eval/evidence/provider-policy-parent-20261114/result.json').read_text())['status'] == 'qualified'
    old = json.loads((qualified / 'plan.json').read_text())
    keys = ['docker', 'helper_image', 'rust_image', 'hrns', 'mac_hrns', 'pi_modules', 'opencode',
            'codex', 'codex_rg', 'codex_catalog', 'model', 'prices', 'input_bound', 'wall']
    plan = {k: old[k] for k in keys}
    plan.update(kind='four_client_coding_pilot_v1', order=ORDER, attempts_per_cell=1,
        native_request_limit=8, max_output=4096, reservation_output=128000,
        codex_reasoning_summary='auto', bind_tested_source=True,
        per_run=dict(requests=8, tokens=2000000, micro_usd=5000000),
        campaign=dict(requests=64, tokens=16000000, micro_usd=40000000),
        platform=platform.platform(), python=sys.version,
        scope='Two exposed Rust families, four configured Linux clients, common command backend; descriptive pilot, not broad ranking.',
        acceptance='Independent cases/API/unchanged Cargo.toml, native completion, at least2 source-bound local tests, known usage and cleanup.',
        stop='No retries. Unknown usage, source/runtime mismatch or uncertain cleanup stops all later cells as unexercised. Task-quality failure continues.',
        inference='gpt-6-luna, low effort, auto summary, low verbosity, stateless Responses. Native Codex namespaces/metadata/history preserved.',
        budget='Same full model envelope reserved per request:1050000 input +128000 output, uniform frozen1.65USD/M tokens. Per-cell5USD/campaign40USD conservative API equivalents; not invoice caps. Unknown usage retains reservation and halts.',
        limitations=['Both task families have been exposed; one attempt per cell does not support broad rank/statistical inference.',
            'Clients retain different native prompts/file tools/context policies. Same command backend is not exhaustive authority equivalence.',
            'Parent ChatGPT/Codex transport removes max_output_tokens on every route.4096client request fields are not wire output caps; reserve published128000 output envelope for all clients.',
            'Same reported model is not independent service attestation. Costs use frozen conservative assumptions from the preceding registered calibration.',
            'Claude Code native Messages is not included; persistence, scaling, elasticity and other axes remain open.',
            'Compare token/time ratios only within equally accepted task pairs; retain failed costs, unknown exposure and whole cell/setup/cleanup timing.'])
    files = [ROOT / 'Cargo.toml', ROOT / 'Cargo.lock', ROOT / 'control/vendor/moby-profiles/seccomp.json']
    for directory in ['src', 'lua', 'eval/sustained_goal', 'eval/legacy_control', 'eval/fixtures', 'eval/coding_reference_v1']:
        files += [f for f in (ROOT / directory).rglob('*') if f.is_file() and f.suffix in ['.rs', '.lua', '.py', '.js', '.cjs', '.mjs', '.ts', '.json', '.sh']]
    files += list((ROOT / 'eval').glob('*.py'))
    tracked = set(subprocess.check_output(['git', 'ls-files', '-z'], cwd=ROOT).decode().split('\0'))
    plan['sources'] = {str(f.relative_to(ROOT)): digest(f) for f in sorted(set(files)) if str(f.relative_to(ROOT)) in tracked}
    plan['runtimes'] = {plan[k]: runtime_digest(plan[k]) for k in ['hrns', 'mac_hrns', 'pi_modules', 'opencode', 'codex', 'codex_rg', 'codex_catalog']}
    with path.open('x') as stream:
        json.dump(plan, stream, indent=2); stream.write('\n')


def validate(path, plan):
    assert plan['kind'] == 'four_client_coding_pilot_v1' and plan['order'] == ORDER
    assert plan['model'] == 'gpt-6-luna' and plan['codex_reasoning_summary'] == 'auto'
    assert plan['native_request_limit'] == 8 and plan['reservation_output'] == 128000
    assert plan['max_output'] == 4096 and plan['input_bound'] == 1050000 and plan['wall'] == 300
    assert plan['per_run'] == dict(requests=8, tokens=2000000, micro_usd=5000000)
    assert plan['campaign'] == dict(requests=64, tokens=16000000, micro_usd=40000000)
    assert plan['prices'] == dict.fromkeys(['input','cached','cache_write','cache_write_12h','output'],1650000)
    assert plan['platform'] == platform.platform() and plan['python'] == sys.version
    for name, sha in plan['sources'].items():
        assert digest(ROOT / name) == sha, name
        assert subprocess.check_output(['git', 'show', '@{upstream}:' + name], cwd=ROOT) == (ROOT / name).read_bytes(), name
    for name, sha in plan['runtimes'].items():
        assert runtime_digest(name) == sha, name
    assert subprocess.check_output(['git', 'show', '@{upstream}:' + str(path.relative_to(ROOT))], cwd=ROOT) == path.read_bytes()


def run(path, output):
    plan = json.loads(path.read_text()); validate(path, plan)
    output.mkdir(mode=0o700); (output / 'plan.json').write_bytes(path.read_bytes())
    (output / 'driver.py').write_bytes(Path(__file__).read_bytes()); results = []
    for index, (name, arm) in enumerate(ORDER):
        validate(path, plan)
        effective = dict(plan, max_output=128000 if arm == 'codex' else 4096)
        result = cell(effective, output / f'{index:02}-{name}-{arm}', output / 'wallet.sqlite',
                      name, arm, False, run_id=f'four-client-{index:02}-{name}-{arm}', minimum_tests=2)
        results.append(result)
        write(output / 'result.json', dict(results=results, unexercised=ORDER[len(results):]))
        print(index, name, arm, result['status'], result.get('usage_upper'), flush=True)
        validate(path, plan)
        if uncertain(result): break
    return len(results) == len(ORDER) and all(r['status'] == 'accepted' for r in results)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--register', action='store_true')
    parser.add_argument('--check-only', action='store_true')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args(); path = args.plan.resolve()
    if args.register: register(path)
    elif args.check_only: validate(path, json.loads(path.read_text())); print('pushed registration matches')
    else:
        if args.output is None: parser.error('--output required')
        raise SystemExit(not run(path, args.output.resolve()))
