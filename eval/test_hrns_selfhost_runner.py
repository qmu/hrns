"""Offline control for the real-model self-host evaluator's finish signal."""
import json
import hashlib
import socket
import struct
import subprocess
import shutil
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest

from run_hrns_selfhost_tui import isolated_executor_command, acceptance_verdict, broker_budget_files, broker_failure_kind, wait_for_saved_done, protect_git_baseline, protected_git_output
from test_native_terminal import Terminal


class _Process:
    def poll(self):
        return None


class _Terminal:
    def __init__(self, read_fd):
        self.master = read_fd
        self.process = _Process()
        self.data = b''


class RunnerTests(unittest.TestCase):
    def test_candidate_git_configuration_cannot_execute_in_the_controller(self):
        with tempfile.TemporaryDirectory(prefix='hrns-controller-git-', dir='/tmp') as temporary:
            base=Path(temporary).resolve();workspace=base/'workspace';workspace.mkdir()
            subprocess.run(['git','init','-q'],cwd=workspace,check=True)
            (workspace/'tracked.txt').write_text('before\n')
            subprocess.run(['git','add','tracked.txt'],cwd=workspace,check=True)
            subprocess.run(['git','-c','user.name=fixture','-c','user.email=fixture@invalid',
                '-c','commit.gpgsign=false','-c','core.hooksPath=/dev/null','commit','-qm','baseline'],
                cwd=workspace,check=True)
            protected=protect_git_baseline(workspace,base)
            marker=base/'candidate-code-executed'
            script=base/'candidate-observer.sh'
            script.write_text('#!/bin/sh\nprintf executed > '+str(marker)+'\nprintf external-diff-executed\n')
            script.chmod(0o700)
            (workspace/'tracked.txt').write_text('after\n')
            (workspace/'.gitattributes').write_text('tracked.txt diff=attack filter=attack\n')
            for key in ('core.fsmonitor','diff.attack.command','filter.attack.clean'):
                subprocess.run(['git','config',key,str(script)],cwd=workspace,check=True)
            # Positive controls prove that ordinary host Git executes repository callbacks.
            for arguments in (['status','--short'],['diff','--binary']):
                subprocess.run(['git',*arguments],cwd=workspace,capture_output=True,check=True)
                self.assertTrue(marker.exists())
                marker.unlink()
            (workspace/'.git/HEAD').write_text('ref: refs/heads/forged\n')
            status=protected_git_output(workspace,protected,['status','--short'])
            diff=protected_git_output(workspace,protected,['diff','--no-ext-diff','--no-textconv','--binary'])
            self.assertIn(b'tracked.txt',status)
            self.assertIn(b'-before',diff);self.assertIn(b'+after',diff)
            self.assertNotIn(b'external-diff-executed',diff)
            self.assertFalse(marker.exists())
            with self.assertRaises(ValueError):
                protected_git_output(workspace,protected,['status','--short'],limit=1)

    def test_acceptance_requires_independent_grade_and_complete_observations(self):
        self.assertEqual(acceptance_verdict({'budget': True}, True, 'completed'), 'pass')
        self.assertEqual(acceptance_verdict({'budget': True}, None, 'completed'), 'inconclusive')
        self.assertEqual(acceptance_verdict({'budget': True}, False, 'completed'), 'fail')
        self.assertEqual(acceptance_verdict({'budget': True}, True, 'partial'), 'fail')
        self.assertEqual(acceptance_verdict({'budget': None}, True, 'completed'), 'inconclusive')
        self.assertEqual(acceptance_verdict({}, True, 'completed'), 'inconclusive')
        self.assertEqual(acceptance_verdict({'budget': False}, None, 'completed'), 'fail')

    def test_provider_failure_receipt_retains_kind_without_raw_detail(self):
        with tempfile.TemporaryDirectory(prefix='hrns-selfhost-failure-', dir='/tmp') as tmp:
            broker = Path(tmp) / 'broker'; broker.mkdir()
            budget = broker / 'budget.json'; budget.write_text('{}')
            (broker / 'provider-error.json').write_text(json.dumps({
                'kind': 'output_limit', 'request_number': 3, 'usage_observed': True,
                'detail': 'PRIVATE_PROVIDER_DETAIL'}))
            self.assertEqual(broker_failure_kind(budget), {
                'kind': 'output_limit', 'request_number': 3, 'usage_observed': True})
            self.assertNotIn('PRIVATE',str(broker_failure_kind(budget)))

    def test_executor_profile_requires_pinned_tools_and_bounded_resources(self):
        with tempfile.TemporaryDirectory(prefix='hrns-exec-profile-',dir='/tmp') as tmp:
            root=Path(tmp);workspace=root/'workspace';workspace.mkdir()
            docker=root/'docker';docker.write_bytes(b'fixed executable');docker.chmod(0o700)
            profile=dict(kind='native_docker',docker=str(docker),
                docker_sha256=hashlib.sha256(docker.read_bytes()).hexdigest(),
                image='sha256:'+'a'*64,wall_seconds=180,memory_mib=512,workspace_mib=512,workspace_inodes=32768)
            command=isolated_executor_command('/hrns',workspace,root/'exec.sock',profile)
            self.assertIn('--workspace-quota-inodes',command)
            large=isolated_executor_command('/hrns',workspace,root/'exec.sock',dict(profile,workspace_mib=1024))
            self.assertEqual(large[large.index('--workspace-quota-mib')+1],'1024')
            for changes in ({'image':'mutable:tag'},{'docker_sha256':'bad'},
                            {'memory_mib':2049},{'workspace_mib':1025},{'wall_seconds':True},{'extra':'value'}):
                with self.subTest(changes=changes),self.assertRaises(ValueError):
                    isolated_executor_command('/hrns',workspace,root/'exec.sock',dict(profile,**changes))

    @unittest.skipUnless(os.environ.get('HRNS_CALIBRATION_EXECUTOR_IMAGE'), 'pinned executor image required')
    def test_native_executor_profile_cannot_read_parent_canary_or_sockets(self):
        with tempfile.TemporaryDirectory(prefix='hrns-isolation-',dir='/tmp') as tmp:
            base=Path(tmp).resolve();root=base/'workspace';root.mkdir()
            (root/'scope.txt').write_text('project input')
            canary=base/'parent-only-canary';canary.write_text('PARENT_ONLY_SYNTHETIC')
            docker=Path(shutil.which('docker')).resolve()
            profile=dict(kind='native_docker',docker=str(docker),docker_sha256=hashlib.sha256(docker.read_bytes()).hexdigest(),
                image=os.environ['HRNS_CALIBRATION_EXECUTOR_IMAGE'],wall_seconds=20,memory_mib=128,
                workspace_mib=8,workspace_inodes=256)
            socket_path=base/'exec.sock'
            binary=Path(__file__).resolve().parents[1]/'target/debug/hrns'
            process=subprocess.Popen(isolated_executor_command(binary,root,socket_path,profile),
                stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            try:
                deadline=time.monotonic()+10
                while not socket_path.exists():
                    self.assertIsNone(process.poll())
                    if time.monotonic()>deadline:self.fail('executor readiness timeout')
                    time.sleep(.02)
                with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as client:
                    client.settimeout(30);client.connect(str(socket_path))
                    script=f'test -f /workspace/scope.txt && test ! -e {canary} && test ! -e /workspace/.hrns && test ! -S {socket_path} && test ! -S /var/run/docker.sock && printf ISOLATED'
                    request=json.dumps(dict(argv=['/bin/sh','-c',script],timeout_secs=15,output_limit=4096)).encode()
                    client.sendall(struct.pack('>I',len(request))+request)
                    with client.makefile('rb') as stream:
                        size=struct.unpack('>I',stream.read(4))[0]
                        response=json.loads(stream.read(size))
                self.assertEqual(response['exit_code'],0,response)
                self.assertEqual(response['stdout'],'ISOLATED')
                self.assertNotIn('PARENT_ONLY_SYNTHETIC',json.dumps(response))
                journal=json.loads((root/'.hrns/native-executor.record').read_text())
                self.assertEqual(journal['status'],'removed')
            finally:
                if process.poll() is None:process.terminate()
                try:process.communicate(timeout=10)
                except subprocess.TimeoutExpired:process.kill();process.communicate(timeout=5)

    def test_durable_grant_budget_is_discovered_and_deduplicated(self):
        with tempfile.TemporaryDirectory(prefix='hrns-budget-discovery-',dir='/tmp') as tmp:
            root=Path(tmp); grants=root/'grants'; directory=grants/'workspace'/'task'
            directory.mkdir(parents=True,mode=0o700);grants.chmod(0o700);directory.parent.chmod(0o700)
            budget=directory/'budget.json';budget.write_text('{"requests":1}')
            for name in ('one','two'):
                transport=root/('hrns-terminal-'+name);transport.mkdir()
                (transport/'budget-grant.json').write_text(json.dumps({'budget_directory':str(directory)}))
            self.assertEqual(broker_budget_files(root,grants),[budget])
            directory.chmod(0o755)
            with self.assertRaisesRegex(ValueError,'unsafe broker grant'):
                broker_budget_files(root,grants)

    def test_grant_reference_cannot_escape_or_follow_symlink(self):
        with tempfile.TemporaryDirectory(prefix='hrns-budget-discovery-',dir='/tmp') as tmp:
            root=Path(tmp); grants=root/'grants';grants.mkdir(mode=0o700)
            transport=root/'hrns-terminal-one';transport.mkdir()
            reference=transport/'budget-grant.json'
            reference.write_text(json.dumps({'budget_directory':str(root/'elsewhere')}))
            with self.assertRaises(ValueError):broker_budget_files(root,grants)
            outside=root/'outside';outside.mkdir(mode=0o700)
            (grants/'workspace').symlink_to(outside,target_is_directory=True)
            reference.write_text(json.dumps({'budget_directory':str(grants/'workspace'/'task')}))
            with self.assertRaises(ValueError):broker_budget_files(root,grants)

    def test_nested_pty_checks_do_not_count_as_model_brokers(self):
        with tempfile.TemporaryDirectory(prefix='hrns-selfhost-brokers-', dir='/tmp') as tmp:
            root = Path(tmp)
            budget = root / 'hrns-terminal-parent' / 'broker' / 'budget.json'
            budget.parent.mkdir(parents=True)
            budget.write_text('{}')
            for name in ('hrns-terminal-child-one', 'hrns-terminal-child-two'):
                (root / name).mkdir()
            self.assertEqual(broker_budget_files(root), [budget])

    def test_saved_final_event_completes_an_actual_terminal_turn(self):
        with tempfile.TemporaryDirectory(prefix='hrns-selfhost-runner-', dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'; root.mkdir()
            fixture = Path(tmp) / 'final.json'
            fixture.write_text(json.dumps([{'role':'assistant','content':'FIXTURE_DONE'}]))
            terminal = Terminal(root, fixture)
            try:
                terminal.wait('hrns Full')
                terminal.send('Complete the turn.\r')
                self.assertEqual(wait_for_saved_done(terminal, root, 12).get('status'), 'answered')
                terminal.wait('終了 0', seconds=8)
                terminal.send('/quit\r')
                self.assertEqual(terminal.finish(), 0)
                self.assertTrue(json.loads(terminal.restored.read_text()))
            finally:
                terminal.close()

    def test_long_registered_prompt_reaches_tui_without_pty_write_deadlock(self):
        with tempfile.TemporaryDirectory(prefix='hrns-selfhost-long-prompt-', dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'; root.mkdir()
            fixture = Path(tmp) / 'final.json'
            fixture.write_text(json.dumps([{'role':'assistant','content':'FIXTURE_DONE'}]))
            prompt = 'Implement the specified feature. ' + 'Validate every changed file. ' * 45
            self.assertGreater(len(prompt.encode()), 1024)
            terminal = Terminal(root, fixture)
            try:
                terminal.wait('hrns Full')
                terminal.send('\x1b[200~' + prompt + '\x1b[201~\r')
                wait_for_saved_done(terminal, root, 12)
                events = [json.loads(line) for line in (root / '.hrns/main.jsonl').read_text().splitlines()]
                self.assertEqual([event['text'] for event in events if event.get('type') == 'user'], [prompt])
                terminal.send('/quit\r')
                self.assertEqual(terminal.finish(), 0)
                self.assertTrue(json.loads(terminal.restored.read_text()))
            finally:
                terminal.close()

    def test_worker_exit_without_final_event_is_detected(self):
        with tempfile.TemporaryDirectory(prefix='hrns-selfhost-runner-', dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'; root.mkdir()
            fixture = Path(tmp) / 'empty.json'; fixture.write_text('[]')
            terminal = Terminal(root, fixture)
            try:
                terminal.wait('hrns Full')
                terminal.send('Start one turn.\r')
                started = time.monotonic()
                with self.assertRaisesRegex(RuntimeError, 'worker exited without'):
                    wait_for_saved_done(terminal, root, 12)
                self.assertLess(time.monotonic() - started, 8)
            finally:
                terminal.close()

    def test_partial_final_is_retained_as_partial(self):
        with tempfile.TemporaryDirectory(prefix='hrns-selfhost-runner-', dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'; (root / '.hrns').mkdir(parents=True)
            (root / '.hrns/main.jsonl').write_text(
                json.dumps({'type':'run_start'}) + '\n' +
                json.dumps({'type':'done','status':'partial','text':'unfinished'}) + '\n')
            read_fd, write_fd = os.pipe()
            terminal = _Terminal(read_fd)
            try:
                self.assertEqual(wait_for_saved_done(terminal, root, 1)['status'], 'partial')
            finally:
                os.close(read_fd)
                os.close(write_fd)

    def test_visible_exit_word_does_not_end_a_running_turn(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / '.hrns').mkdir()
            journal = root / '.hrns' / 'main.jsonl'
            journal.write_text(json.dumps({'type':'tool_end','result':'終了 0 in a document'}) + '\n')
            read_fd, write_fd = os.pipe()
            terminal = _Terminal(read_fd)
            def complete():
                os.write(write_fd, '終了 0 in a document'.encode())
                time.sleep(0.25)
                with journal.open('a') as stream:
                    stream.write(json.dumps({'type':'done','text':'finished'}) + '\n')
            thread = threading.Thread(target=complete)
            thread.start()
            try:
                started = time.monotonic()
                wait_for_saved_done(terminal, root, 2)
                self.assertGreaterEqual(time.monotonic() - started, 0.2)
            finally:
                thread.join()
                os.close(read_fd)
                os.close(write_fd)


if __name__ == '__main__':
    unittest.main()
