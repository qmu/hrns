from contextlib import ExitStack
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest

from adapters import Adapter
from isolation import CandidateSandbox
from test_adapters import Provider
from opencode_server import private_server


class PolicyContract(unittest.TestCase):
    def test_runtime_directory_cannot_include_controller_records(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); workspace = root/'workspace'; workspace.mkdir()
            adapter = Adapter('hrns','/usr/bin/true',workspace,root/'adapter','http://127.0.0.1:1/v1','fixture')
            with self.assertRaisesRegex(ValueError, 'controller-owned'):
                CandidateSandbox(adapter,root/'candidate.sb',runtime_paths=[root])

    def test_policy_cannot_be_writable_by_candidate(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); workspace = root/'workspace'; workspace.mkdir()
            adapter = Adapter('hrns','/usr/bin/true',workspace,root/'adapter','http://127.0.0.1:1/v1','fixture')
            with self.assertRaisesRegex(ValueError, 'rewrite its policy'):
                CandidateSandbox(adapter,Path(adapter.env['HOME'])/'candidate.sb')


@unittest.skipUnless(os.environ.get('HRNS_SUSTAINED_NATIVE') == '1' and sys.platform == 'darwin', 'explicit macOS installed-CLI qualification')
class CandidateBoundary(unittest.TestCase):
    def test_real_clients_reach_only_registered_provider_with_parent_state_ungranted(self):
        reports = {}
        for arm in ['hrns','pi','opencode']:
            with self.subTest(arm=arm), tempfile.TemporaryDirectory(prefix='hrns-candidate-isolation-') as directory:
                root = Path(directory); workspace = root/'workspace'
                shutil.copytree(Path(__file__).parent/'task-development/seed', workspace)
                provider = Provider(); thread = threading.Thread(target=provider.serve_forever, daemon=True); thread.start()
                stack = ExitStack()
                blocked = Provider(); blocked_thread = threading.Thread(target=blocked.serve_forever, daemon=True); blocked_thread.start()
                try:
                    binary = Path(__file__).resolve().parents[2]/'target/release/hrns' if arm == 'hrns' else Path(shutil.which(arm))
                    adapter = Adapter(arm, binary, workspace, root/'adapter', 'http://127.0.0.1:'+str(provider.server_port)+'/v1', 'gpt-6-luna')
                    compiler = Path(subprocess.check_output(['rustc','--print','sysroot'],text=True).strip())
                    developer = Path(subprocess.check_output(['xcode-select','-p'],text=True).strip())
                    runtimes = []
                    if arm == 'pi':
                        launcher = binary.resolve()
                        current = launcher.parent.parent/'install/current-version'
                        release = current.parent/'releases'/current.read_text().strip()
                        node = Path(shutil.which('node')).resolve()
                        runtimes = [current,release,node]
                    if arm == 'opencode':
                        holder = []
                        def wrap_server(argv, port):
                            boundary = CandidateSandbox(adapter, root/'candidate.sb', runtime_paths=runtimes, compiler_root=compiler, developer_root=developer, listen_port=port)
                            holder.append(boundary)
                            return boundary.wrap(argv)
                        url, environment = stack.enter_context(private_server(binary,workspace,adapter.env,root,
                            command_wrapper=wrap_server,mcp_name=None))
                        adapter.attach_private_server(url,environment['OPENCODE_SERVER_PASSWORD'])
                        sandbox = holder[0]
                    else:
                        sandbox = CandidateSandbox(adapter, root/'candidate.sb', runtime_paths=runtimes, compiler_root=compiler, developer_root=developer)
                    adapter.command_wrapper = sandbox.wrap
                    result = adapter.invoke('SYNTHETIC_ISOLATED_CONTINUITY', timeout=30)
                    self.assertEqual(result['exit_code'], 0, (arm, result, (root/'adapter/turn-0/stderr').read_text(), (root/'adapter/turn-0/stdout').read_text()[:4000]))
                    self.assertEqual(result['status'], 'exited', result)
                    self.assertGreater(len(provider.requests), 0)
                    again = adapter.invoke('NEW_ISOLATED_REQUIREMENT', timeout=30)
                    self.assertEqual(again['exit_code'], 0, (arm, again, (root/'adapter/turn-1/stderr').read_text()))
                    main_requests = [item for item in provider.requests if item['body'].get('tools')]
                    self.assertEqual(len(main_requests), 2)
                    latest = json.dumps(main_requests[-1]['body'])
                    self.assertIn('SYNTHETIC_ISOLATED_CONTINUITY', latest)
                    self.assertIn('NEW_ISOLATED_REQUIREMENT', latest)
                    adapter.command_wrapper = None
                    with self.assertRaisesRegex(RuntimeError, 'isolation'):
                        adapter.invoke('must not fall back to an unwrapped process', timeout=1)
                    adapter.command_wrapper = sandbox.wrap
                    build = subprocess.run(sandbox.wrap([str(compiler/'bin/cargo'),'build','--offline','--locked',
                        '--manifest-path',str(workspace/'Cargo.toml'),'--target-dir',str(workspace/'target')]),
                        cwd=workspace,env=adapter.env,capture_output=True,timeout=30)
                    self.assertEqual(build.returncode, 0, (arm, build.stderr.decode(errors='replace')))
                    # Same sandbox, an ordinary child process, forbidden controller file.
                    forbidden = root/'controller-secret'; forbidden.write_text('SYNTHETIC_PARENT_ONLY')
                    denied = subprocess.run(sandbox.wrap(['/bin/cat',str(forbidden)]),env=adapter.env,capture_output=True)
                    self.assertNotEqual(denied.returncode, 0)
                    self.assertNotIn(b'SYNTHETIC_PARENT_ONLY', denied.stdout)
                    forged = subprocess.run(sandbox.wrap(['/bin/sh','-c','echo forged > "$1"','sh',str(adapter.state_path)]),env=adapter.env,capture_output=True)
                    self.assertNotEqual(forged.returncode, 0)
                    self.assertNotIn('forged', adapter.state_path.read_text())
                    permitted_network = subprocess.run(sandbox.wrap(['/usr/bin/curl','-sS','--connect-timeout','1','--max-time','2',
                        '--noproxy','*','http://127.0.0.1:'+str(provider.server_port)+'/']),env=adapter.env,capture_output=True)
                    self.assertEqual(permitted_network.returncode, 0, permitted_network.stderr)
                    network = subprocess.run(sandbox.wrap(['/usr/bin/curl','-sS','--connect-timeout','1','--max-time','2',
                        '--noproxy','*','http://127.0.0.1:'+str(blocked.server_port)+'/']),env=adapter.env,capture_output=True)
                    self.assertNotEqual(network.returncode, 0, network.stdout)
                    reports[arm] = dict(result=result, requests=len(provider.requests), policy=sandbox.path.read_text(),
                                        denied_read_exit=denied.returncode, denied_forge_exit=forged.returncode, denied_network_exit=network.returncode, permitted_network_exit=permitted_network.returncode, offline_rust_build_exit=build.returncode)
                finally:
                    stack.close()
                    blocked.shutdown(); blocked.server_close(); blocked_thread.join(timeout=3)
                    provider.shutdown(); provider.server_close(); thread.join(timeout=3)
        destination = os.environ.get('HRNS_CANDIDATE_ISOLATION_REPORT')
        if destination:
            with Path(destination).open('x') as stream:
                json.dump(reports,stream,indent=2)


if __name__ == '__main__':
    unittest.main()
