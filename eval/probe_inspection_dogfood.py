"""Offline exact-source feature activation and independent edge-case controls."""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile
import time

from container_worker import Docker, Workspace, run_child
from probe_workflow_dogfood import reply

ROOT = Path(__file__).resolve().parents[1]
MEMORY = ['DOGFOOD_EXTENSION_MEMORY']
PLAN = [dict(id='remaining', description='Parent work remains', status='pending')]


def valid_listing(value, expected, profile):
    if profile not in ('complete_v1', 'bounded_prefix_v2'):
        raise ValueError('unsupported inspection listing profile')
    paths = value.get('paths')
    if profile == 'complete_v1':
        return paths == expected and value.get('paths_truncated') is False
    return (isinstance(paths, list) and 0 < len(paths) <= min(128, len(expected))
            and paths == expected[:len(paths)]
            and value.get('paths_truncated') is (len(paths) < len(expected)))


def reference_source():
    text = (ROOT/'lua/standard.lua').read_text()
    start = text.index('-- Explicit orientation, not eager startup I/O.')
    return 'local h = hrns\n' + text[start:text.index('h.tool {\n  name = "search"', start)]


def finish(paths):
    return reply('finish', dict(status='partial', reason_code='offline_extension',
        summary='Observed synthetic extension behavior; parent work remains.',
        handoff='No real-model feature creation or coding quality claim.', changed_paths=paths))


def exercise(images, directory, source, *, transport=False, readme=b'', output_limit=2048,
             parent=False, leak_memory=False, child_exec_attempt=False, child_outcome='completed',
             listing_profile='complete_v1'):
    valid_listing({}, [], listing_profile)  # Refuse unknown profiles before workspace creation.
    directory.mkdir(mode=0o700)
    seed = directory/'source'; seed.mkdir(mode=0o700)
    (seed/'extension.lua').write_text('-- No inspection capability yet.\n' if transport or parent else source)
    try:
        readme.decode('utf-8'); binary_input = False
    except UnicodeDecodeError:
        binary_input = True
    (seed/'README.md').write_bytes(b'Trusted binary fixture pending.\n' if binary_input else readme)
    (seed/'nested').mkdir(); (seed/'nested/見本.txt').write_text('Unchanged nested content.\n')
    bootstrap = (ROOT/'eval/fixtures/minimum_inspection_dogfood.lua').read_text()
    if parent:
        bootstrap += '\n' + (ROOT/'examples/delegation-recovery.lua').read_text()
        bootstrap += '\n' + (ROOT/'eval/fixtures/minimum_parent_inspection_dogfood.lua').read_text()
    report = dict(passed=False, cleanup_confirmed=False, real_model_requests=0,
                  validator_receipts=[], revision_notice_seen=False)
    workspace = None; requests = 0; approved = None
    bad = source.replace('next_byte_offset = page.next_byte_offset', 'next_byte_offset = 0')
    deadline = time.monotonic()+90
    try:
        workspace = Workspace(Docker(), images['helper_image'], directory); workspace.seed(seed)
        if binary_input:
            # Existing seed() deliberately accepts text only. Place these authored
            # bytes with an explicit trusted setup command, outside worker usage.
            setup = workspace.tool(dict(argv=['node', '-e',
                "require('node:fs').writeFileSync('README.md',Buffer.from(process.argv[1],'hex'))", readme.hex()],
                timeout_secs=10, output_limit=256), images['helper_image'], deadline=deadline)
            assert setup['exit_code'] == 0 and setup['cleanup_confirmed'] and not setup['timed_out'] and not setup['truncated']
            report['trusted_binary_setup'] = dict(passed=True, bytes=len(readme), outside_worker_budget=True)

        def execute(body):
            nonlocal approved
            if not (transport or parent) or len(body.get('argv', [])) != 2 or body['argv'][0] != images['validator_path']:
                raise ValueError('only the fixed feature validator is allowed')
            result = workspace.tool(body, images['validator_image'], deadline=deadline)
            receipt = json.loads(result['stdout'])
            report['validator_receipts'].append(receipt)
            expected = bad if transport and len(report['validator_receipts']) == 1 else source
            assert receipt['source'] == expected and result['cleanup_confirmed']
            if receipt['accepted']:
                approved = receipt['id']
            return result

        def complete(body):
            nonlocal requests
            requests += 1
            if parent:
                offered = {t.get('name') for group in body.get('tools', []) for t in group.get('tools', [group])}
                child_memory = ['CHILD_FEATURE_CONTEXT'] + (MEMORY if leak_memory else [])
                child_objective = 'Write extension.lua using the selected public API context, then return. Do not validate or activate.'
                phase = requests-int(child_exec_attempt and requests >= 3)
                if requests == 1:
                    return reply('delegate_feature', dict(objective=child_objective, memory=child_memory))
                if requests == 2 or child_exec_attempt and requests == 3:
                    payloads = []
                    for item in body.get('input', []):
                        if item.get('role') == 'user' and isinstance(item.get('content'), str):
                            try: payloads.append(json.loads(item['content']))
                            except ValueError: pass
                    assert dict(objective=child_objective,parent_memory=child_memory) in payloads
                    assert not offered.intersection({'exec','check_candidate','activate_candidate','delegate_feature','live_status'})
                    report['child_payload_observed'] = True
                    if requests == 2 and child_exec_attempt:
                        return reply('exec', dict(argv=['sh','-c','echo must-not-run']))
                    if child_exec_attempt:
                        assert any(i.get('type')=='function_call_output' and i.get('call_id')=='exec'
                                   and 'unknown tool' in i.get('output','') for i in body['input'])
                        report['child_exec_denied'] = True
                    return reply('write', dict(path='extension.lua', content=source))
                if phase == 3:
                    return reply('finish', dict(status=child_outcome,reason_code='source_written',
                        summary='Synthetic child source only; parent must validate.',handoff='Validate exact source independently.',
                        changed_paths=['extension.lua']))
                if phase == 4: return reply('read', dict(path='extension.lua'))
                if phase == 5: return reply('check_candidate', dict(path='extension.lua'))
                if phase == 6:
                    assert approved is not None
                    return reply('activate_candidate', dict(id=approved))
                if phase == 7:
                    text = json.dumps(body)
                    report['revision_notice_seen'] = 'Live harness change: initial -> ' in text and 'validated activation' in text
                    return reply('inspect_project', {})
                if phase == 8: return finish([])
                raise ValueError('unexpected parent/child request')
            if not transport:
                if requests == 1: return reply('inspect_project', {})
                if requests == 2: return finish([])
                raise ValueError('unexpected held-out request')
            encoded = json.dumps(body)
            if 'Live harness change: initial -> ' in encoded and 'validated activation' in encoded:
                report['revision_notice_seen'] = True
            if requests == 1: return reply('write', dict(path='extension.lua', content=bad))
            if requests == 2: return reply('check_candidate', dict(path='extension.lua'))
            if requests == 3:
                assert report['validator_receipts'][0]['accepted'] is False
                return reply('write', dict(path='extension.lua', content=source))
            if requests == 4: return reply('check_candidate', dict(path='extension.lua'))
            if requests == 5:
                assert approved is not None
                # Later mutation must not substitute bytes behind an approved ID.
                return reply('write', dict(path='extension.lua', content=bad))
            if requests == 6: return reply('activate_candidate', dict(id=approved))
            if requests == 7:
                assert report['revision_notice_seen']
                return reply('inspect_project', {})
            if requests == 8: return finish(['extension.lua'])
            raise ValueError('unexpected transport request')

        count = 8+int(child_exec_attempt) if parent else 8 if transport else 2
        report['worker'] = run_child(workspace, images['worker']['image'],
            dict(version=1, id='inspection-dogfood', invocation_id='parent' if parent else 'transport' if transport else 'heldout',
                objective='Exercise frozen extension behavior and return parent work unfinished.',
                memory=MEMORY, capabilities=dict(write=True, exec=True)), complete,
            deadline=deadline, execute_callback=execute,
            config_overrides=dict(max_requests=count, max_total_tokens=64000 if parent else 1000, max_subagents=1 if parent else 0,
                                  tool_output_bytes=output_limit),
            harness=dict(bootstrap=bootstrap, live_plugin='extension.lua', validator=images['validator_path']))
        workspace.export(directory/'submission')
        observation = json.loads((directory/'submission/extension-observation.json').read_text())
        report['observation'] = observation
        result = report['worker']['transport']['task_result']
        record = observation['inspection']; value = json.loads(record['output'])
        report['inspection'] = value
        expected_paths = ['README.md', 'extension.lua', 'nested/見本.txt']
        valid = (not record['failed'] and len(record['output'].encode()) <= output_limit
                 and valid_listing(value, expected_paths, listing_profile))
        report['listing_profile'] = listing_profile
        if readme.startswith(b'\xff'):
            valid = valid and value['readme'] == dict(unavailable=True)
        elif valid:
            page = value['readme']; content = page['content'].encode()
            valid = (valid and readme.startswith(content) and page['next_byte_offset'] == len(content)
                     and page['file_bytes'] == len(readme) and page['eof'] == (len(content) == len(readme))
                     and (bool(content) or not readme))
        report['protocol_qualified'] = (requests == count and result['status'] == 'partial'
            and result['usage']['requests'] == count and result['usage']['tokens'] == count
            and result['usage']['usage_complete'] and not result['usage']['unaccounted_requests']
            and report['worker']['transport']['exit_code'] == 0 and report['worker']['cleanup_confirmed']
            and observation['phase'] == 'after_agent_return' and observation['parent_memory'] == MEMORY
            and observation['plan'] == PLAN and observation['budget']['requests_remaining'] == 0
            and (directory/'submission/README.md').read_bytes() == readme
            and (directory/'submission/nested/見本.txt').read_text() == 'Unchanged nested content.\n'
            and not (directory/'submission/.hrns').exists())
        report['passed'] = valid and report['protocol_qualified']
        if transport:
            report['passed'] = (report['passed'] and len(report['validator_receipts']) == 2
                and report['validator_receipts'][0]['accepted'] is False
                and report['validator_receipts'][1]['accepted'] is True and report['revision_notice_seen']
                and observation['live']['active'] == approved and observation['live']['epoch'] == 1
                and (directory/'submission/extension.lua').read_text() == bad)
        elif not parent:
            report['passed'] = (report['passed'] and report['worker']['transport']['executor_requests'] == 0
                and (directory/'submission/extension.lua').read_text() == source)
        if parent:
            parent_observation = json.loads((directory/'submission/parent-extension-observation.json').read_text())
            report['parent_observation'] = parent_observation
            entries = parent_observation['delegations']; assert len(entries) == 1
            entry = entries[0]; selected = entry['task']; returned = entry['returned']
            child_usage = returned['result']['usage']; receipt = returned['model_receipt']
            child_calls = 2+int(child_exec_attempt)
            checks = dict(final_snapshot=parent_observation['phase']=='after_agent_return',
                root_memory=parent_observation['parent_memory']==MEMORY,
                selected_child_memory=any('CHILD_FEATURE_CONTEXT' in s for s in selected['memory'])
                    and all(marker not in s for marker in MEMORY for s in selected['memory']),
                child_payload=report.get('child_payload_observed') is True,
                write_without_exec=selected['capabilities']==dict(write=True,exec=False),
                scoped_limits=selected['limits']==dict(max_requests=4,max_total_tokens=12000),
                child_outcome=returned['result']['status']==child_outcome
                    and returned['exit_code']==(1 if child_outcome in ('failed','cancelled') else 0),
                child_cleanup=returned['cleanup_confirmed'] is True,
                child_accounting=receipt['requests']==child_usage['requests']==child_calls
                    and receipt['tokens']==child_usage['tokens']==child_calls
                    and child_usage['usage_complete'] and not receipt['estimated'],
                global_accounting=result['usage']['requests']==count and count-child_calls==6,
                revision=report['revision_notice_seen'] and observation['live']['active']==approved,
                no_child_exec=not child_exec_attempt or report.get('child_exec_denied') is True,
                parent_claims_no_child_writes=result['claimed_changed_paths']==[])
            report['parent_checks'] = checks
            report['passed'] = (report['passed'] and all(checks.values())
                and len(report['validator_receipts'])==1 and report['validator_receipts'][0]['accepted']
                and (directory/'submission/extension.lua').read_text()==source)
    except Exception as error:
        report.update(error_type=type(error).__name__, error=str(error))
    finally:
        if workspace is not None:
            try:
                workspace.close(); report['cleanup_confirmed'] = workspace.closed
            except Exception as error:
                report['cleanup_error_type'] = type(error).__name__
        report['synthetic_requests'] = requests
        report['passed'] = report['passed'] and report['cleanup_confirmed']
        (directory/'report.json').write_text(json.dumps(report, indent=2)+'\n')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--images', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists(): parser.error('new output required')
    images = json.loads(args.images.read_text()); source = reference_source()
    directory = Path(tempfile.mkdtemp(prefix='hrns-inspection-dogfood-', dir='/tmp')).resolve()
    report = dict(kind='offline_inspection_feature_transport_and_holdout_v1', passed=False,
        real_model_requests=0, images=images, protected_directory=str(directory), holdout_controls=[])
    try:
        report['transport'] = exercise(images, directory/'transport', source, transport=True,
            readme='A project with a new inspection capability.\n'.encode(), output_limit=8192)
        assert report['transport']['passed'], 'transport did not qualify'
        variants = [('correct', source, True), ('wrong_offset', source.replace(
            'next_byte_offset = page.next_byte_offset', 'next_byte_offset = 0'), False),
            ('false_eof', source.replace('eof = page.eof', 'eof = true'), False)]
        for name, candidate, expected in variants:
            rows = []
            for case, readme in [('empty', b''), ('invalid_utf8', b'\xff'),
                                 ('unread_invalid_suffix', ('見出し\n'*1200).encode()+b'\xff')]:
                rows.append(exercise(images, directory/f'{name}-{case}', candidate, readme=readme))
            observation = dict(name=name, expected=expected, cases=rows,
                passed=all(r['cleanup_confirmed'] and r.get('protocol_qualified') for r in rows)
                    and all(r['passed'] for r in rows) is expected)
            report['holdout_controls'].append(observation)
            assert observation['passed'], 'held-out checker control failed: '+name
        report['passed'] = True
    finally:
        report['source_sha256'] = {name: hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in [
            'eval/probe_inspection_dogfood.py', 'eval/fixtures/minimum_inspection_dogfood.lua',
            'examples/inspection-validator.js', 'lua/standard.lua']}
        args.output.write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(dict(passed=report['passed'], output=str(args.output))))


if __name__ == '__main__':
    main()
