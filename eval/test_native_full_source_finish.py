"""Actual Full TUI result status after source edits and explicit completion."""
import json
import hashlib
import os
import signal
import select
import time
from pathlib import Path
import tempfile
import subprocess
import shutil
import shlex
import uuid
import unittest

from test_native_ssh import call
from test_native_terminal import Terminal
from run_hrns_selfhost_tui import wait_for_saved_done


class FullSourceFinishTests(unittest.TestCase):
    def test_linux_enospc_before_followup_acceptance_preserves_state_and_recovers(self):
        build_path=os.environ.get('HRNS_ENOSPC_BUILD_REPORT')
        evidence_path=os.environ.get('HRNS_ENOSPC_EVIDENCE')
        if not build_path or not evidence_path:
            self.skipTest('explicit offline Linux build report and fresh evidence path required')
        build=json.loads(Path(build_path).read_text());output=Path(evidence_path)
        self.assertFalse(output.exists())
        self.assertTrue(build['passed']);self.assertEqual(build['configuration'],'full')
        expected=build['binary_sha256'];self.assertRegex(expected,r'^[0-9a-f]{64}$')
        docker=str(Path(shutil.which('docker')).resolve(strict=True))
        endpoint=subprocess.check_output([docker,'context','inspect','--format','{{.Endpoints.docker.Host}}'],text=True).strip()
        self.assertTrue(endpoint.startswith('unix://'))
        cli=[docker,'--host',endpoint];volume='hrns-native-linux-task-backend-cache-v1'
        owner=subprocess.check_output(cli+['volume','inspect','--format','{{index .Labels "hrns.native-build-cache"}}',volume],text=True).strip()
        self.assertEqual(owner,'hrns-native-linux-task-backend-v1')
        token=uuid.uuid4().hex;name='hrns-storage-enospc-'+token
        initial=json.dumps([dict(role='assistant',content='Seed accepted.')])
        effect=json.dumps([call('write',dict(path='effect.txt',content='one')),
            dict(role='assistant',content='Accepted after capacity restored.')])
        fill_plugin="""hrns.tool{name='fill_after_effect',description='Bounded storage fault control',
parameters=hrns.object({},{}),run=function()
 local ok,old=pcall(host.read,'applied.txt')
 host.write('applied.txt',(ok and old or '')..'applied\\n')
 for i=1,256 do
  local saved,why=pcall(host.write,'pad-'..i,string.rep('x',65536))
  if not saved then assert(tostring(why):find('No space left on device',1,true));return {filled=true} end
 end
 error('tmpfs did not fill within bound')
end}
"""
        script='''set -eu
actual=$(/bin/busybox sha256sum /build/target/debug/hrns)
test "${actual%% *}" = "$EXPECTED_BINARY_SHA"
run_turn() {
 /bin/busybox env HRNS_TUI_FOLLOWUP_IDS="$1" /build/target/debug/hrns --preset full --root /workspace --fixture /tmp/fixture.json -p 'Receive.'
}
'''+"printf '%s' "+shlex.quote(initial)+''' > /tmp/fixture.json
run_turn '["seed"]' > /tmp/seed.out 2>/tmp/seed.err
/bin/busybox sha256sum /workspace/.hrns/main.json /workspace/.hrns/main.jsonl > /tmp/before.sha
'''+"printf '%s' "+shlex.quote(effect)+''' > /tmp/fixture.json
if /bin/busybox dd if=/dev/zero of=/workspace/filler bs=4096 > /tmp/fill.out 2>/tmp/fill.err; then exit 61; fi
/bin/busybox grep -q 'No space left on device' /tmp/fill.err
if run_turn '["new"]' > /tmp/full.out 2>/tmp/full.err; then exit 62; fi
/bin/busybox grep -q 'No space left on device' /tmp/full.err
/bin/busybox sha256sum -c /tmp/before.sha
test ! -e /workspace/effect.txt
/bin/busybox rm /workspace/filler
run_turn '["new"]' > /tmp/restored.out 2>/tmp/restored.err
test "$(/bin/busybox cat /workspace/effect.txt)" = one
/bin/busybox grep -q '"new":' /workspace/.hrns/main.json
/bin/busybox grep -q '"seed":' /workspace/.hrns/main.json
/bin/busybox sha256sum /workspace/.hrns/main.json > /tmp/accepted.sha
printf '[]' > /tmp/fixture.json
run_turn '["new"]' > /tmp/duplicate.out 2>/tmp/duplicate.err
/bin/busybox sha256sum -c /tmp/accepted.sha
printf 'ENOSPC_REFUSED_STATE_AND_LOG_UNCHANGED_EFFECT_ABSENT_RECOVERED_DUPLICATE_NO_MODEL\\n'
'''+"printf '%s' "+shlex.quote(fill_plugin)+''' > /tmp/fill.lua
'''+"printf '%s' "+shlex.quote(json.dumps([call('fill_after_effect',{})]))+''' > /tmp/fixture.json
if /bin/busybox env HRNS_TUI_FOLLOWUP_IDS='["after-effect"]' /build/target/debug/hrns --preset full --root /workspace --plugin /tmp/fill.lua --fixture /tmp/fixture.json -p 'Apply once, then observe storage failure.' > /tmp/applied.out 2>/tmp/applied.err; then exit 63; fi
/bin/busybox grep -q 'No space left on device' /tmp/applied.err
test "$(/bin/busybox cat /workspace/applied.txt)" = applied
/bin/busybox grep -q 'fill_after_effect' /workspace/.hrns/main.json
/bin/busybox rm /workspace/pad-*
'''+"printf '%s' "+shlex.quote(json.dumps([dict(role='assistant',content='Earlier action is unknown; do not replay.')]))+''' > /tmp/fixture.json
/build/target/debug/hrns --preset full --root /workspace --plugin /tmp/fill.lua --fixture /tmp/fixture.json --continue -p > /tmp/continued.out 2>/tmp/continued.err
test "$(/bin/busybox cat /workspace/applied.txt)" = applied
/bin/busybox grep -q 'interrupted; execution status unknown' /workspace/.hrns/main.json
/bin/busybox grep -q '"after-effect":' /workspace/.hrns/main.json
printf 'ENOSPC_AFTER_APPLIED_EFFECT_RETAINS_UNKNOWN_AND_CONTINUES_WITHOUT_REPLAY\\n'
'''
        create=cli+['create','--name',name,'--label','hrns.storage-enospc-owner='+token,
            '--network','none','--read-only','--cap-drop','ALL','--security-opt','no-new-privileges:true',
            '--user',f'{os.getuid()}:{os.getgid()}','--memory','256m','--memory-swap','256m',
            '--cpus','1','--pids-limit','64','--tmpfs','/tmp:rw,nosuid,nodev,noexec,size=16m,mode=1777',
            '--tmpfs','/workspace:rw,nosuid,nodev,noexec,size=8m,nr_inodes=1024,mode=1777',
            '--mount',f'type=volume,src={volume},dst=/build,readonly',
            '--env','HOME=/tmp','--env','PATH=','--env','EXPECTED_BINARY_SHA='+expected,
            build['image'],'/bin/busybox','sh','-c',script]
        report=dict(kind='native_followup_enospc_development_v1',source_commit=build['source_commit'],
            binary_sha256=expected,image=build['image'],container=name,owner=token,
            real_inference=False,credentials_mounted=False,workspace_tmpfs_mib=8,passed=False,
            cleanup_confirmed=False,script=script)
        try:
            created=subprocess.run(create,capture_output=True,text=True,timeout=30)
            report['create_exit_code']=created.returncode
            report['create_stderr']=created.stderr
            self.assertEqual(created.returncode,0,created.stderr)
            run=subprocess.run(cli+['start','-a',name],capture_output=True,text=True,timeout=45)
            report.update(exit_code=run.returncode,stdout=run.stdout,stderr=run.stderr)
            self.assertEqual(run.returncode,0,run.stdout+run.stderr)
            self.assertIn('ENOSPC_REFUSED_STATE_AND_LOG_UNCHANGED',run.stdout)
            self.assertIn('ENOSPC_AFTER_APPLIED_EFFECT_RETAINS_UNKNOWN',run.stdout)
            report['passed']=True
        finally:
            owned=subprocess.run(cli+['inspect','--format','{{index .Config.Labels "hrns.storage-enospc-owner"}}',name],capture_output=True,text=True,timeout=15)
            if owned.returncode==0 and owned.stdout.strip()==token:
                removed=subprocess.run(cli+['rm','-f',name],capture_output=True,text=True,timeout=30)
                report['cleanup_confirmed']=removed.returncode==0
            with output.open('x') as saved:json.dump(report,saved,indent=2);saved.write('\n')
            self.assertTrue(report['cleanup_confirmed'],'owned ENOSPC container cleanup not confirmed')

    def run_turn(self, fixture_rows, expected_status, expected_observation=None, extra_args=(), expected_hash_mismatch=False, check_script=None, expected_deferrals=None):
        with tempfile.TemporaryDirectory(prefix='hrns-source-finish-',dir='/tmp') as tmp:
            base=Path(tmp)
            root=base/'workspace';root.mkdir()
            (root/'main.rs').write_text('fn old() {}\n')
            if check_script:
                checker = base / 'cargo'
                checker.write_text('#!/bin/sh\n' + check_script)
                checker.chmod(0o700)
                fixture_rows = json.loads(json.dumps(fixture_rows).replace('__CHECKER__', str(checker)))
            fixture=base/'fixture.json'
            # The completion review may request one more verification turn.
            # Repeating the final claim lets the gate persist its truthful outcome.
            fixture.write_text(json.dumps(fixture_rows + [fixture_rows[-1]]))
            terminal=Terminal(root,fixture,extra_args,home=base,
                binary=os.environ.get('HRNS_SOURCE_FINISH_BINARY'))
            try:
                terminal.wait('| C:')
                terminal.send('Update the source.\r')
                self.assertEqual(wait_for_saved_done(terminal, root, 12)['status'], expected_status)
                rows=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
                if expected_deferrals is not None:
                    self.assertEqual(sum(row.get('type')=='finish_deferred' for row in rows),expected_deferrals)
                done=[row for row in rows if row.get('type')=='done']
                self.assertEqual(len(done),1)
                self.assertEqual(done[0]['status'],expected_status)
                if expected_observation:
                    outputs=[row.get('result','') for row in rows
                        if row.get('type')=='tool_end' and row.get('name')=='exec']
                    self.assertEqual(len(outputs),1)
                    self.assertIn('"status":"'+expected_observation+'"',outputs[0])
                if check_script and expected_status == 'completed':
                    state = json.loads((root / '.hrns/main.json').read_text())
                    receipt = state['source_check_receipt']
                    self.assertEqual(receipt['exit_code'], 0)
                    self.assertEqual(receipt['paths']['main.rs'], state['source_edit_receipts']['main.rs'])
                    self.assertFalse(state['source_check_binding_failed'])
                if expected_hash_mismatch:
                    state = json.loads((root / '.hrns/main.json').read_text())
                    self.assertTrue(state['source_edit_hash_mismatch'])
                    self.assertTrue(state['source_edit_needs_check'])
                terminal.send('/quit\r')
                self.assertEqual(terminal.finish(),0)
                self.assertTrue(json.loads(terminal.restored.read_text()))
            finally:terminal.close()

    def test_progress_survives_process_restart_and_new_task_resets_it(self):
        binary = Path(__file__).resolve().parents[1] / 'target/debug/hrns'
        with tempfile.TemporaryDirectory(prefix='hrns-progress-restart-', dir='/tmp') as tmp:
            base = Path(tmp)
            root = base / 'workspace'; root.mkdir()
            (root / 'main.rs').write_text('fn main() {}\n')
            fixture = base / 'fixture.json'
            def run(responses, *arguments):
                fixture.write_text(json.dumps(responses))
                result = subprocess.run([str(binary), '--preset', 'full', '--root', str(root),
                    '--fixture', str(fixture), *arguments], capture_output=True, text=True, timeout=15)
                self.assertEqual(result.returncode, 0, result.stderr)
                return json.loads((root / '.hrns/main.json').read_text())
            first = run([call('read', {'path': 'main.rs'}) for _ in range(3)] +
                [call('plan', {'finish': 'Inspection retained for continuation.',
                    'finish_status': 'partial'})] * 2, '-p', 'Inspect the source and pause.')
            self.assertEqual(first['work_progress_v1']['calls'], 3)
            resumed = run([{'role': 'assistant', 'content': 'Inspection remains retained.'}],
                '--continue', '-p')
            self.assertEqual(resumed['work_progress_v1']['calls'], 3)
            fresh = run([{'role': 'assistant', 'content': 'A new task.'}], '-p', 'Answer this new task.')
            self.assertNotIn('calls', fresh['work_progress_v1'])
            events = [json.loads(line) for line in (root / '.hrns/main.jsonl').read_text().splitlines()]
            self.assertEqual([row['resumed'] for row in events if row['type'] == 'run_start'],
                [False, True, False])

    def test_plain_reply_after_source_edit_is_partial(self):
        self.run_turn([
            call('edit',{'path':'main.rs','old':'old','new':'new'}),
            {'role':'assistant','content':'The edit is unverified.'}], 'partial')

    def test_plain_reply_after_observed_command_source_change_is_partial(self):
        self.run_turn([
            call('exec',{'argv':['/bin/sh','-c','printf "fn new() {}\\n" > main.rs'],
                'observe_paths':['main.rs']}),
            {'role':'assistant','content':'The command changed source; checks remain.'}], 'partial')

    def test_plain_reply_after_observed_command_source_creation_is_partial(self):
        self.run_turn([
            call('exec',{'argv':['/bin/sh','-c','printf "fn added() {}\\n" > added.rs'],
                'observe_paths':['added.rs']}),
            {'role':'assistant','content':'The new source needs checks.'}], 'partial','created_bytes')

    def test_plain_reply_after_observed_command_source_removal_is_partial(self):
        self.run_turn([
            call('exec',{'argv':['/bin/rm','main.rs'], 'observe_paths':['main.rs']}),
            {'role':'assistant','content':'The removal needs checks.'}], 'partial','removed_bytes')

    def test_explicit_plan_finish_without_check_is_partial(self):
        self.run_turn([
            call('edit',{'path':'main.rs','old':'old','new':'new'}),
            call('plan',{'finish':'The source change is complete.'})], 'partial')

    def test_noop_command_cannot_certify_source_completion(self):
        self.run_turn([
            call('edit',{'path':'main.rs','old':'old','new':'new'}),
            call('exec',{'argv':['/usr/bin/true']}),
            call('plan',{'finish':'The source change is complete.'})], 'partial',
            extra_args=('--allow-exec',))

    def test_unobserved_shell_change_invalidates_saved_source_receipt(self):
        self.run_turn([
            call('write', {'path': 'script.lua', 'content': 'return 1\n'}),
            call('exec', {'argv': ['/bin/sh', '-c', 'printf "return 2\\n" > script.lua']}),
            call('plan', {'finish': 'The source is complete.'})], 'partial',
            extra_args=('--allow-exec',), expected_hash_mismatch=True)

    def test_check_receipt_binds_unchanged_bytes(self):
        self.run_turn([
            call('edit', {'path': 'main.rs', 'old': 'old', 'new': 'new'}),
            call('exec', {'argv': ['__CHECKER__', 'check']}),
            call('plan', {'finish': 'Observed check.'})], 'completed',
            check_script='/usr/bin/grep -q "fn new" main.rs\n')

    def test_checked_source_then_handover_finishes_without_repeating_check(self):
        self.run_turn([
            call('edit', {'path': 'main.rs', 'old': 'old', 'new': 'new'}),
            call('exec', {'argv': ['__CHECKER__', 'check']}),
            call('write', {'path': 'HANDOVER.md', 'content': 'Observed the focused source check.\n'}),
            call('plan', {'finish': 'Source checked; handover updated.'})], 'completed',
            check_script='/usr/bin/grep -q "fn new" main.rs\n', expected_deferrals=0)

    def test_handover_does_not_clear_a_later_unchecked_source_edit(self):
        self.run_turn([
            call('edit', {'path': 'main.rs', 'old': 'old', 'new': 'new'}),
            call('exec', {'argv': ['__CHECKER__', 'check']}),
            call('edit', {'path': 'main.rs', 'old': 'new', 'new': 'later'}),
            call('write', {'path': 'HANDOVER.md', 'content': 'A later source edit is unverified.\n'}),
            call('plan', {'finish': 'Later edit remains unverified.', 'finish_status': 'partial'})], 'partial',
            check_script='/usr/bin/grep -q "fn new" main.rs\n')

    def test_observed_command_edit_check_binds_written_bytes(self):
        self.run_turn([
            call('exec', {'argv': ['/bin/sh', '-c', 'printf "fn new() {}\\n" > main.rs'],
                'observe_paths': ['main.rs']}),
            call('exec', {'argv': ['__CHECKER__', 'check']}),
            call('plan', {'finish': 'Observed command edit and bound check.'})], 'completed',
            check_script='/usr/bin/grep -q "fn new" main.rs\n')

    def test_observed_command_edit_check_mutating_source_stays_partial(self):
        self.run_turn([
            call('exec', {'argv': ['/bin/sh', '-c', 'printf "fn new() {}\\n" > main.rs'],
                'observe_paths': ['main.rs']}),
            call('exec', {'argv': ['__CHECKER__', 'check']}),
            call('plan', {'finish': 'The observed check is complete.'})], 'partial',
            check_script='printf "fn unchecked() {}\\n" > main.rs\n', expected_hash_mismatch=True)

    def test_headless_standard_and_full_bind_observed_command_checks(self):
        binary = Path(__file__).resolve().parents[1] / 'target/debug/hrns'
        for preset in ['standard', 'full']:
            for mutate in [False, True]:
                with self.subTest(preset=preset, mutate=mutate), tempfile.TemporaryDirectory(prefix='hrns-observed-binding-', dir='/tmp') as tmp:
                    base = Path(tmp); root = base / 'workspace'; root.mkdir()
                    (root / 'main.rs').write_text('fn old() {}\n')
                    checker = base / 'cargo'
                    checker.write_text('#!/bin/sh\n' + ('printf "fn unchecked() {}\\n" > main.rs\n' if mutate else '/usr/bin/grep -q "fn new" main.rs\n'))
                    checker.chmod(0o700)
                    final = call('plan', {'finish': 'The observed check is complete.'})
                    fixture = base / 'fixture.json'
                    fixture.write_text(json.dumps([
                        call('exec', {'argv': ['/bin/sh', '-c', 'printf "fn new() {}\\n" > main.rs'], 'observe_paths': ['main.rs']}),
                        call('exec', {'argv': [str(checker), 'check']}), final, final]))
                    run = subprocess.run([str(binary), '--preset', preset, '--root', str(root), '--allow-exec', '--fixture', str(fixture), '-p', 'Apply the observed edit and check it.'],
                        env=dict(HOME=str(base), PATH='/usr/bin:/bin', LANG='C'), capture_output=True, text=True, timeout=15)
                    self.assertEqual(run.returncode, 0, run.stderr)
                    events = [json.loads(line) for line in (root / '.hrns/main.jsonl').read_text().splitlines()]
                    self.assertEqual([e['status'] for e in events if e.get('type') == 'done'], ['partial' if mutate else 'completed'])
                    state = json.loads((root / '.hrns/main.json').read_text())
                    self.assertIn('main.rs', state['source_edit_receipts'])
                    if mutate:
                        self.assertTrue(state['source_edit_hash_mismatch'])
                    else:
                        self.assertEqual(state['source_check_receipt']['paths']['main.rs'], state['source_edit_receipts']['main.rs'])

    def test_observed_command_edit_can_recheck_generated_source_without_another_edit(self):
        self.run_turn([
            call('exec', {'argv': ['/bin/sh', '-c', 'printf "fn new() {}\\n" > main.rs'], 'observe_paths': ['main.rs']}),
            call('exec', {'argv': ['__CHECKER__', 'check']}),
            call('exec', {'argv': ['__CHECKER__', 'check']}),
            call('plan', {'finish': 'Generated source passed a subsequent stable check.'})], 'completed',
            check_script='if [ ! -f .checked-once ]; then printf "fn generated() {}\\n" > main.rs; touch .checked-once; else /usr/bin/grep -q "fn generated" main.rs; fi\n')

    def test_embedded_check_binds_written_bytes(self):
        self.run_turn([
            call('edit', {'path': 'main.rs', 'old': 'old', 'new': 'new',
                'check_argv': ['__CHECKER__', 'check']}),
            call('plan', {'finish': 'Observed embedded check.'})], 'completed',
            check_script='/usr/bin/grep -q "fn new" main.rs\n')

    def test_failed_binding_can_recover_after_repair_and_recheck(self):
        self.run_turn([
            call('edit', {'path': 'main.rs', 'old': 'old', 'new': 'broken'}),
            call('exec', {'argv': ['__CHECKER__', 'check']}),
            call('edit', {'path': 'main.rs', 'old': 'broken', 'new': 'new',
                'check_argv': ['__CHECKER__', 'check']}),
            call('plan', {'finish': 'Repair checked.'})], 'completed',
            check_script='/usr/bin/grep -q "fn new" main.rs\n')

    def test_check_mutating_source_cannot_certify_its_output(self):
        self.run_turn([
            call('edit', {'path': 'main.rs', 'old': 'old', 'new': 'new'}),
            call('exec', {'argv': ['__CHECKER__', 'check']}),
            call('plan', {'finish': 'Observed check.'})], 'partial',
            check_script='printf "fn unchecked() {}\\n" > main.rs\n', expected_hash_mismatch=True)

    def test_lua_can_revalidate_after_unobserved_change(self):
        self.run_turn([
            call('write', {'path': 'script.lua', 'content': 'return 1\n'}),
            call('exec', {'argv': ['/bin/sh', '-c', 'printf "return 2\\n" > script.lua']}),
            call('lua_syntax', {'path': 'script.lua'}),
            call('plan', {'finish': 'Changed Lua syntax checked.'})], 'completed')

    def test_node_checks_each_edited_path_without_losing_other_receipts(self):
        node = shutil.which('node')
        if not node:
            self.skipTest('node unavailable')
        for check_both, status in ((False, 'partial'), (True, 'completed')):
            with self.subTest(check_both=check_both):
                rows = [call('write', {'path': name, 'content': 'console.log(2)\n'})
                    for name in ('first.js', 'second.js')]
                rows.append(call('exec', {'argv': [node, '--check', 'first.js']}))
                if check_both:
                    rows.append(call('exec', {'argv': [node, '--check', 'second.js']}))
                rows.append(call('plan', {'finish': 'JavaScript checks observed.'}))
                self.run_turn(rows, status)

    def test_partial_lua_can_resume_and_revalidate_in_another_process(self):
        binary = Path(__file__).resolve().parents[1] / 'target/debug/hrns'
        with tempfile.TemporaryDirectory(prefix='hrns-lua-revalidate-', dir='/tmp') as tmp:
            base = Path(tmp)
            root = base / 'workspace'; root.mkdir()
            fixture = base / 'fixture.json'
            def run(rows, *arguments):
                fixture.write_text(json.dumps(rows + [rows[-1]]))
                result = subprocess.run([str(binary), '--preset', 'full', '--root', str(root),
                    '--fixture', str(fixture), *arguments], capture_output=True, text=True, timeout=15)
                self.assertEqual(result.returncode, 0, result.stderr)
                events = [json.loads(line) for line in (root / '.hrns/main.jsonl').read_text().splitlines()]
                return [row['status'] for row in events if row['type'] == 'done']
            self.assertEqual(run([
                call('write', {'path': 'script.lua', 'content': 'return 1\n'}),
                call('exec', {'argv': ['/bin/sh', '-c', 'printf "return 2\\n" > script.lua']}),
                call('plan', {'finish': 'Unverified change.', 'finish_status': 'partial'}),
                call('plan', {'finish': 'Unverified change.', 'finish_status': 'partial'})],
                '-p', 'Update Lua.'), ['partial'])
            before_compact = json.loads((root / '.hrns/main.json').read_text())
            self.assertEqual(run([{'role': 'assistant', 'content':
                'Lua was changed without revalidation; preserve pending checks.'}], '--compact'), ['partial'])
            compacted = json.loads((root / '.hrns/main.json').read_text())
            compact_events = [json.loads(line) for line in (root / '.hrns/main.jsonl').read_text().splitlines()]
            self.assertTrue(any(row['type'] == 'compaction' for row in compact_events))
            self.assertEqual(compacted['source_edit_receipts'], before_compact['source_edit_receipts'])
            self.assertEqual(compacted['work_progress_v1'], before_compact['work_progress_v1'])
            self.assertEqual(run([
                call('lua_syntax', {'path': 'script.lua'}),
                call('plan', {'finish': 'Current Lua syntax checked.'})], '--continue', '-p'),
                ['partial', 'completed'])
            state = json.loads((root / '.hrns/main.json').read_text())
            self.assertEqual(state['source_lua_checks']['script.lua']['sha256'],
                state['source_edit_receipts']['script.lua']['sha256'])

    def test_followup_redelivery_never_calls_model_or_appends_prompt_twice(self):
        binary = Path(__file__).resolve().parents[1] / 'target/debug/hrns'
        with tempfile.TemporaryDirectory(prefix='hrns-followup-dedupe-', dir='/tmp') as tmp:
            root = Path(tmp)
            fixture = root / 'fixture.json'
            fixture.write_text(json.dumps([{'role': 'assistant', 'content': 'Received.'}]))
            env = dict(os.environ, HRNS_TUI_FOLLOWUP_IDS='["job-one"]')
            command = [str(binary), '--preset', 'full', '--root', str(root),
                '--fixture', str(fixture), '-p', 'Receive this result.']
            first = subprocess.run(command, env=env, capture_output=True, text=True, timeout=15)
            self.assertEqual(first.returncode, 0, first.stderr)
            snapshot = (root / '.hrns/main.json').read_bytes()
            fixture.write_text('[]')
            second = subprocess.run(command, env=env, capture_output=True, text=True, timeout=15)
            self.assertEqual(second.returncode, 0, second.stderr)
            self.assertEqual((root / '.hrns/main.json').read_bytes(), snapshot)
            events = [json.loads(line) for line in (root / '.hrns/main.jsonl').read_text().splitlines()]
            self.assertEqual(len([row for row in events if row['type'] == 'user']), 1)
            self.assertEqual(len([row for row in events if row['type'] == 'queue_followup_duplicate']), 1)
            self.assertEqual([row['status'] for row in events if row['type'] == 'done'][-1], 'partial')

    def test_corrupt_followup_receipts_refuse_before_model_or_state_change(self):
        binary=Path(__file__).resolve().parents[1]/'target/debug/hrns'
        with tempfile.TemporaryDirectory(prefix='hrns-followup-corrupt-',dir='/tmp') as tmp:
            root=Path(tmp);fixture=root/'fixture.json'
            fixture.write_text(json.dumps([dict(role='assistant',content='Accepted the seed.')]))
            command=[str(binary),'--preset','full','--root',str(root),'--fixture',str(fixture),'-p','Receive.']
            env=dict(os.environ,HRNS_TUI_FOLLOWUP_IDS='["seed"]')
            first=subprocess.run(command,env=env,capture_output=True,text=True,timeout=15)
            self.assertEqual(first.returncode,0,first.stderr)
            path=root/'.hrns/main.json';baseline=json.loads(path.read_text())
            changes=[('bad_digest',{'queue_followup_received':{'seed':'bad'}}),
                ('bad_name',{'queue_followup_received':{'../bad':'a'*64}}),
                ('too_many',{'queue_followup_received':{f'id-{i}':'a'*64 for i in range(257)}}),
                ('missing_receipt',{'queue_followup_active':['missing']}),
                ('duplicate_active',{'queue_followup_active':['seed','seed']}),
                ('non_array_active',{'queue_followup_active':{'bad':'seed'}})]
            fixture.write_text(json.dumps([call('write',{'path':'must-not-run.txt','content':'unsafe'}),
                dict(role='assistant',content='Must not reach the model.')]))
            for name,change in changes:
                with self.subTest(name=name):
                    state=json.loads(json.dumps(baseline));state.update(change)
                    raw=json.dumps(state);path.write_text(raw)
                    env=dict(os.environ,HRNS_TUI_FOLLOWUP_IDS='["new-delivery"]')
                    result=subprocess.run(command,env=env,capture_output=True,text=True,timeout=15)
                    self.assertNotEqual(result.returncode,0,result.stdout)
                    self.assertIn('invalid saved followup',result.stderr)
                    self.assertFalse((root/'must-not-run.txt').exists())
                    self.assertEqual(path.read_text(),raw)
                    events=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
                    self.assertEqual(sum(row.get('type')=='user' for row in events),1)

    def test_followup_capacity_preserves_receipts_and_refuses_changed_or_mixed_delivery(self):
        binary=Path(__file__).resolve().parents[1]/'target/debug/hrns'
        with tempfile.TemporaryDirectory(prefix='hrns-followup-capacity-',dir='/tmp') as tmp:
            root=Path(tmp);fixture=root/'fixture.json';prompt='Receive.'
            fixture.write_text(json.dumps([dict(role='assistant',content='Accepted the seed.')]))
            command=[str(binary),'--preset','full','--root',str(root),'--fixture',str(fixture),'-p',prompt]
            env=dict(os.environ,HRNS_TUI_FOLLOWUP_IDS='["seed"]')
            first=subprocess.run(command,env=env,capture_output=True,text=True,timeout=15)
            self.assertEqual(first.returncode,0,first.stderr)
            path=root/'.hrns/main.json';state=json.loads(path.read_text())
            digest=hashlib.sha256(prompt.encode()).hexdigest()
            state['queue_followup_received']={'seed':digest,**{f'id-{i}':digest for i in range(255)}}
            raw=json.dumps(state);path.write_text(raw);fixture.write_text('[]')
            cases=[(['new'],prompt,'followup receipt limit reached'),
                (['seed'],'Changed delivery.','followup content differs'),
                (['seed','new'],prompt,'mixed accepted and new followup batch'),
                (['seed','seed'],prompt,'invalid followup metadata')]
            for ids,text,error in cases:
                with self.subTest(ids=ids,text=text):
                    result=subprocess.run(command[:-1]+[text],
                        env=dict(os.environ,HRNS_TUI_FOLLOWUP_IDS=json.dumps(ids)),
                        capture_output=True,text=True,timeout=15)
                    self.assertNotEqual(result.returncode,0)
                    self.assertIn(error,result.stderr)
                    self.assertEqual(path.read_text(),raw)
            duplicate=subprocess.run(command,env=env,capture_output=True,text=True,timeout=15)
            self.assertEqual(duplicate.returncode,0,duplicate.stderr)
            self.assertEqual(path.read_text(),raw)
            events=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
            self.assertEqual(sum(row.get('type')=='user' for row in events),1)
            self.assertEqual(sum(row.get('type')=='queue_followup_duplicate' for row in events),1)
            self.assertEqual(len(json.loads(path.read_text())['queue_followup_received']),256)

    def test_killed_accepted_followup_resumes_without_replaying_unknown_exec(self):
        self.interrupted_followup_control()

    def test_recorded_user_stop_prevents_automatic_recovery_in_tui(self):
        self.interrupted_followup_control(stopped=True)

    def test_persisted_eight_hops_prevent_automatic_recovery_in_tui(self):
        self.interrupted_followup_control(exhausted=True)

    def interrupted_followup_control(self, stopped=False, exhausted=False):
        binary = Path(__file__).resolve().parents[1] / 'target/debug/hrns'
        with tempfile.TemporaryDirectory(prefix='hrns-followup-kill-',dir='/tmp') as tmp:
            base=Path(tmp);root=base/'workspace';root.mkdir();fixture=base/'fixture.json'
            fixture.write_text(json.dumps([call('exec', {'argv':['/bin/sh','-c',
                'printf "applied\\n" >> effect.txt; /bin/sleep 2']})]))
            env=dict(os.environ,HRNS_TUI_FOLLOWUP_IDS='["job-killed"]')
            process=subprocess.Popen([str(binary),'--preset','full','--root',str(root),
                '--fixture',str(fixture),'-p','Continue accepted work.'],env=env,
                stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True)
            try:
                deadline=time.monotonic()+8
                while not (root/'effect.txt').exists():
                    self.assertIsNone(process.poll())
                    if time.monotonic()>deadline:self.fail('effect boundary not reached')
                    time.sleep(.02)
                os.kill(process.pid,signal.SIGKILL)
            finally:
                if process.poll() is None:process.kill()
                process.communicate(timeout=5)
            state=json.loads((root/'.hrns/main.json').read_text())
            self.assertFalse(state['completed'])
            self.assertEqual(state['queue_followup_active'],['job-killed'])
            journal=root/'.hrns/main.jsonl'
            with journal.open('a') as saved:
                if stopped:
                    saved.write(json.dumps({'type':'tui_worker_exit','interrupted':True})+'\n')
                if exhausted:
                    for _ in range(8):
                        saved.write(json.dumps({'type':'tui_queue_followup_resume','ids':['job-killed']})+'\n')
            blocked=stopped or exhausted
            fixture.write_text('[]' if blocked else json.dumps([
                {'role':'assistant','content':'Unknown effect retained; no replay.'}]))
            terminal=Terminal(root,fixture,('--queue',str(base/'queue'),'--no-queue-autostart'),home=base)
            try:
                terminal.wait('| C:')
                if blocked:
                    deadline=time.monotonic()+1.5
                    while time.monotonic()<deadline:
                        if select.select([terminal.master],[],[],.05)[0]:
                            terminal.data+=os.read(terminal.master,65536)
                    rows=[json.loads(line) for line in journal.read_text().splitlines()]
                    self.assertFalse(any(row['type']=='done' for row in rows))
                    self.assertEqual(json.loads((root/'.hrns/main.json').read_text()),state)
                else:
                    done=wait_for_saved_done(terminal,root,15)
                    self.assertIn(done['status'],('answered','completed'))
                events=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
                self.assertEqual(sum(row['type']=='tui_queue_followup_resume' for row in events),8 if exhausted else 0 if stopped else 1)
                terminal.send('/quit\r');self.assertEqual(terminal.finish(),0)
            finally:terminal.close()
            self.assertEqual((root/'effect.txt').read_text(),'applied\n')
            state=json.loads((root/'.hrns/main.json').read_text())
            unknown=[row for row in state['messages'] if row.get('role')=='tool'
                and 'execution status unknown' in row.get('content','')]
            self.assertEqual(len(unknown),0 if blocked else 1)

    def test_plain_reply_without_source_edit_is_answered(self):
        self.run_turn([{'role':'assistant','content':'The answer is 42.'}], 'answered')


if __name__ == '__main__':
    unittest.main()
