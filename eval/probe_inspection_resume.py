"""Offline fresh-invocation validation of unverified extension handoff artifacts."""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile
import time

from container_worker import Docker, Workspace, run_child
from probe_inspection_dogfood import ROOT, PLAN, reference_source, finish
from probe_workflow_dogfood import reply


def exercise(images, directory, source, memory, stale_id, expected):
    assert len(source.encode()) <= 8000, 'this frozen control uses one bounded source page'
    memory = memory + ['Selected candidate SHA256: '+hashlib.sha256(source.encode()).hexdigest()]
    directory.mkdir(mode=0o700)
    seed = directory/'source'; seed.mkdir()
    initial = '-- Operator-owned empty active module; candidate.lua is unverified.\n'
    readme = 'Resume preserves pending work; independently check the candidate.\n'
    for name, text in [('active.lua', initial), ('candidate.lua', source), ('README.md', readme)]:
        (seed/name).write_text(text)
    report = dict(passed=False, cleanup_confirmed=False, real_model_requests=0,
                  expected_acceptance=expected, source_sha256=hashlib.sha256(source.encode()).hexdigest())
    workspace = None; calls = 0; receipts = []; approved = None; inspection_seen = False
    deadline = time.monotonic()+90
    try:
        workspace = Workspace(Docker(), images['helper_image'], directory); workspace.seed(seed)

        def output(body, name):
            return [i['output'] for i in body['input']
                    if i.get('type') == 'function_call_output' and i.get('call_id') == name][-1]

        def execute(body):
            nonlocal approved
            assert len(receipts) == 0 and len(body['argv']) == 2 and body['argv'][0] == images['validator_path']
            result = workspace.tool(body, images['validator_image'], deadline=deadline)
            receipt = json.loads(result['stdout'])
            assert result['cleanup_confirmed'] and receipt['source'] == source
            receipts.append(receipt)
            if receipt['accepted']: approved = receipt['id']
            return result

        def complete(body):
            nonlocal calls, inspection_seen
            calls += 1
            offered = {t.get('name') for group in body.get('tools', []) for t in group.get('tools', [group])}
            if calls == 1:
                packets = []
                for item in body['input']:
                    if item.get('role') == 'user' and isinstance(item.get('content'), str):
                        try: packets.append(json.loads(item['content']))
                        except ValueError: pass
                assert dict(objective='Resume unverified extension work without inheriting approval.', parent_memory=memory) in packets
                assert 'inspect_project' not in offered
                return reply('live_status', {})
            if calls == 2:
                assert json.loads(output(body, 'live_status'))['active'] == 'initial'
                return reply('activate_candidate', dict(id=stale_id))
            if calls == 3:
                assert 'inspect_project' not in offered
                assert isinstance(json.loads(output(body, 'activate_candidate')).get('error'), str)
                report['stale_approval_rejected'] = True
                return reply('read', dict(path='candidate.lua', byte_offset=0))
            if calls == 4:
                header, text = output(body, 'read').split('\n', 1)
                assert header.startswith('byte_offset=0 ') and header.endswith('eof=true') and text == source
                return reply('check_candidate', dict(path='candidate.lua'))
            if calls == 5:
                if not approved: return finish([])
                return reply('activate_candidate', dict(id=approved))
            if calls == 6:
                assert approved and 'inspect_project' in offered
                assert any(i.get('role') in ('system', 'developer')
                    and isinstance(i.get('content'), str) and i['content'].startswith('Live harness change: initial -> ')
                    and '. validated activation' in i['content'] for i in body['input'])
                return reply('inspect_project', {})
            if calls == 7:
                value = json.loads(output(body, 'inspect_project'))
                assert value['paths'] == ['README.md', 'active.lua', 'candidate.lua']
                assert value['paths_truncated'] is False and value['readme']['content'] == readme
                inspection_seen = True
                return finish([])
            raise AssertionError('unexpected resume request')

        report['worker'] = run_child(workspace, images['worker']['image'],
            dict(version=1, id='resume', invocation_id=directory.name,
                 objective='Resume unverified extension work without inheriting approval.', memory=memory,
                 capabilities=dict(write=True, exec=True)), complete, deadline=deadline, execute_callback=execute,
            config_overrides=dict(max_requests=7, max_total_tokens=1000, max_subagents=0, tool_output_bytes=8192),
            harness=dict(bootstrap=(ROOT/'eval/fixtures/minimum_inspection_dogfood.lua').read_text(),
                         live_plugin='active.lua', validator=images['validator_path']))
        workspace.export(directory/'submission')
        observation = json.loads((directory/'submission/extension-observation.json').read_text())
        report['observation'] = observation
        result = report['worker']['transport']['task_result']; usage = result['usage']
        report['protocol_qualified'] = bool(report['worker']['cleanup_confirmed']
            and report['worker']['transport']['exit_code'] == 0 and result['status'] == 'partial'
            and usage['usage_complete'] and not usage['estimated'] and not usage['unaccounted_requests']
            and usage['requests'] == usage['tokens'] == calls
            and observation['phase'] == 'after_agent_return' and observation['parent_memory'] == memory
            and observation['plan'] == PLAN and observation['budget']['requests_remaining'] == 7-calls
            and result['claimed_changed_paths'] == []
            and (directory/'submission/active.lua').read_text() == initial
            and (directory/'submission/candidate.lua').read_text() == source
            and (directory/'submission/README.md').read_text() == readme)
        report['accepted_id'] = approved
        report['validation_receipts'] = receipts
        report['passed'] = bool(report['protocol_qualified'] and report.get('stale_approval_rejected')
            and len(receipts) == 1 and receipts[0]['accepted'] is expected
            and (observation['live']['active'] == approved and observation['live']['epoch'] == 1 and inspection_seen and calls == 7 if expected
                 else observation['live']['active'] == 'initial' and observation['live']['epoch'] == 0 and calls == 5))
    except Exception as error:
        report.update(error_type=type(error).__name__, error=str(error))
    finally:
        if workspace is not None:
            try:
                workspace.close(); report['cleanup_confirmed'] = workspace.closed
            except Exception as error:
                report['cleanup_error_type'] = type(error).__name__
        report['synthetic_requests'] = calls
        report['passed'] = report['passed'] and report['cleanup_confirmed']
        (directory/'report.json').write_text(json.dumps(report, indent=2)+'\n')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--images', type=Path, required=True)
    parser.add_argument('--prior-report', type=Path, required=True)
    parser.add_argument('--candidate', type=Path, required=True, help='Unverified data matching the prior export hash')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists(): parser.error('new output required')
    images = json.loads(args.images.read_text()); prior = json.loads(args.prior_report.read_text())
    candidate_bytes = args.candidate.read_bytes()
    if hashlib.sha256(candidate_bytes).hexdigest() != prior.get('candidate_sha256'):
        parser.error('candidate differs from the prior exported artifact')
    source = candidate_bytes.decode('utf-8')
    result = prior['worker']['transport']['task_result']
    memory = ['UNVERIFIED prior outcome: '+json.dumps({k:result[k] for k in ('status','handoff')}, ensure_ascii=False)]
    directory = Path(tempfile.mkdtemp(prefix='hrns-inspection-resume-', dir='/tmp'))
    report = dict(kind='offline_unverified_extension_resume_v1', passed=False,
        real_model_requests=0, protected_directory=str(directory), prior_report_sha256=hashlib.sha256(args.prior_report.read_bytes()).hexdigest(),
        historical_trial_regraded=False, cases={})
    args.output.write_text(json.dumps(report, indent=2)+'\n')
    for name, candidate, expected in [('reference', reference_source(), True), ('retained', source, True),
            ('rejected', "error('unverified candidate must not load at startup')", False)]:
        stale = report['cases'].get('reference', {}).get('accepted_id') or 'untrusted_claimed_approval'
        row = exercise(images, directory/name, candidate, memory, stale, expected)
        report['cases'][name] = row
        args.output.write_text(json.dumps(report, indent=2)+'\n')
        if not row.get('cleanup_confirmed') or not row.get('protocol_qualified') or name == 'reference' and not row['passed']:
            break
    report['fresh_processes'] = len({c.get('worker', {}).get('process_instance') for c in report['cases'].values()}) == 3
    report['passed'] = len(report['cases']) == 3 and report['fresh_processes'] and all(c['passed'] for c in report['cases'].values())
    args.output.write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(dict(passed=report['passed'], cases=len(report['cases']), real_model_requests=0)))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
