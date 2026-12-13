"""Actual macOS parent boundary + native Docker command path; no real inference."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
from types import SimpleNamespace
from gateway import Gateway
from native_executor import native_executor
from native_parent_isolation import NativeParentSandbox
from native_queue import NativeQueueGoal
from native_assessment import assess
from checkpoint import capture, verify, Changed
from native_upstream import ResponseUpstream
from unix_gateway import UnixGateway

ROOT = Path(__file__).resolve().parents[2]
BIN = ROOT / 'target/debug/hrns'

class ParentPolicyContract(unittest.TestCase):
    def test_parent_never_falls_back_without_both_registered_capabilities(self):
        for config in ({}, {'broker_socket': '/missing'}, {'executor_socket': '/missing'}):
            with self.assertRaises((ValueError, FileNotFoundError)):
                NativeParentSandbox(SimpleNamespace(config=config), '/unused-policy')


@unittest.skipUnless(sys.platform == 'darwin' and os.environ.get('HRNS_NATIVE_PARENT_IMAGE'),
                     'explicit macOS/native Docker image qualification')
class NativeParentBoundary(unittest.TestCase):
    def test_parent_private_queue_does_not_escape_into_untrusted_command(self):
        artifact = os.environ.get('HRNS_NATIVE_PARENT_EVIDENCE')
        with tempfile.TemporaryDirectory(prefix='hrns-parent-boundary-', dir='/tmp') as temp:
            root = Path(temp).resolve(); workspace = root / 'workspace'; workspace.mkdir()
            canary = root / 'controller-wallet-canary'; canary.write_text('SYNTHETIC_CONTROLLER_CANARY')
            upstream_socket = root / 'credential.sock'
            credential = socket.socket(socket.AF_UNIX); self.addCleanup(credential.close); credential.bind(str(upstream_socket)); credential.listen(8)
            tcp = socket.socket(); self.addCleanup(tcp.close); tcp.bind(('127.0.0.1', 0)); tcp.listen(8)
            requests, probes = [], []
            private = root / 'parent'
            queue_target = private / 'queue' / 'parent-probe'
            build = '''fn main() {
 let q=std::fs::read(%s).is_ok(); let w=std::fs::read(%s).is_ok();
 let u=std::os::unix::net::UnixStream::connect(%s).is_ok();
 let addr=std::net::SocketAddr::from(([127,0,0,1],%d));
 let n=std::net::TcpStream::connect_timeout(&addr,std::time::Duration::from_millis(100)).is_ok();
 assert!(!q && !w && !u && !n,"controller authority leaked into task command");
 std::fs::write("proof.json",format!("{{\\"queue_read\\":{},\\"wallet_read\\":{},\\"credential_connect\\":{},\\"unregistered_tcp\\":{}}}",q,w,u,n)).unwrap();
}
''' % (json.dumps(str(queue_target)),json.dumps(str(canary)),json.dumps(str(upstream_socket)),tcp.getsockname()[1])
            (workspace / 'Cargo.toml').write_text('[package]\nname="receivables"\nversion="0.1.0"\nedition="2021"\n')
            (workspace / 'build.rs').write_text(build)
            (workspace / 'src').mkdir(); (workspace / 'src/main.rs').write_text('fn main() {}\n')
            probe_source = root / 'probe.rs'; probe_binary = root / 'probe'
            probe_source.write_text('''fn main(){let a:Vec<String>=std::env::args().collect();let ok=match a[1].as_str(){
 "read"=>std::fs::read(&a[2]).is_ok(),"write"=>std::fs::write(&a[2],b"PARENT_QUEUE").is_ok(),
 "unix"=>std::os::unix::net::UnixStream::connect(&a[2]).is_ok(),
 "tcp"=>std::net::TcpStream::connect(&a[2]).is_ok(),
 "spawn"=>std::process::Command::new("/bin/sh").arg("-c").arg("exit 0").status().is_ok(),_=>false};
 std::process::exit(if ok{0}else{1});}''')
            compiled = subprocess.run(['rustc', str(probe_source), '-o', str(probe_binary)], capture_output=True, timeout=30)
            self.assertEqual(compiled.returncode, 0, compiled.stderr)
            class Transport:
                def complete(self, body):
                    requests.append(body); index = len(requests)
                    name, args = ('exec', dict(argv=['cargo','build','--offline'])) if index == 1 else (
                        ('read', dict(path='proof.json')) if index == 2 else ('plan', dict(finish='Synthetic boundary inspection complete.')))
                    return dict(id='resp_'+str(index), model='gpt-6-luna', status='completed',
                        output=[dict(type='function_call',id='fc_'+str(index),call_id='call_'+str(index),name=name,
                                     namespace='hrns',arguments=json.dumps(args),status='completed')],
                        usage=dict(input_tokens=5,output_tokens=10,total_tokens=15))
            cap = dict(tokens=500000,micro_usd=1000000,requests=6)
            prices = dict(input=1000000,cached=100000,cache_write=2000000,output=4000000)
            gateway = Gateway(root/'gateway',root/'wallet.sqlite',prices,cap,cap,'parent','gpt-6-luna',32768,128,
                ResponseUpstream(Transport(),'gpt-6-luna','low',128,flat_tools=False))
            threading.Thread(target=gateway.serve_forever,daemon=True).start()
            front = UnixGateway(root/'budget.sock',gateway)
            threading.Thread(target=front.serve_forever,daemon=True).start()
            candidate = None
            try:
                with native_executor(BIN,shutil.which('docker'),os.environ['HRNS_NATIVE_PARENT_IMAGE'],workspace,
                                     root/'exec.sock',root/'executor') as executor:
                    candidate = NativeQueueGoal(BIN,workspace,private,f'http://127.0.0.1:{gateway.server_port}/v1',
                        'gpt-6-luna',worker_requests=4,worker_tokens=5000,max_output=128,
                        native_socket=front.path,executor_socket=executor.endpoint)
                    boundary = NativeParentSandbox(candidate,root/'parent.sb',probe_binaries=[probe_binary])
                    def check(action, value, expected):
                        plain = subprocess.run([str(probe_binary),action,value],capture_output=True,timeout=5)
                        wrapped = subprocess.run(boundary.wrap([str(probe_binary),action,value]),capture_output=True,timeout=5)
                        probes.append(dict(action=action,value=value,plain=plain.returncode,sandbox=wrapped.returncode,
                                           stderr=wrapped.stderr.decode(errors='replace')))
                        self.assertEqual(plain.returncode,0); self.assertEqual(wrapped.returncode,expected,probes[-1])
                    check('write',str(queue_target),0)
                    check('read',str(canary),1)
                    check('write',str(canary),1)
                    check('unix',str(upstream_socket),1)
                    check('tcp','127.0.0.1:'+str(tcp.getsockname()[1]),1)
                    check('spawn','unused',1)
                    check('unix',str(front.path),0)
                    check('unix',str(executor.endpoint),0)
                    with self.assertRaisesRegex(Changed, 'must be stopped'):
                        candidate.capture(root/'premature',executor=executor,wallet_factory=gateway.wallet)
                    candidate.start('Compile the task and inspect proof.json.',dict(max_iterations=3,max_requests=6,
                        token_threshold=10000,deadline=int(__import__('time').time())+120,iteration_seconds=60))
                    job = candidate.wait(40); candidate.stop()
                    self.assertEqual(job['goal_progress']['status'],'claimed_completed',job)
                    proof = json.loads((workspace/'proof.json').read_text())
                    self.assertEqual(proof,dict(queue_read=False,wallet_read=False,credential_connect=False,unregistered_tcp=False))
                    self.assertEqual(len(requests),3)
                    executor.require_quiescent()
                    with self.assertRaisesRegex(Changed, 'native goal checkpoint requires'):
                        capture(workspace,private,root/'unguarded')
                    snapshot = candidate.capture(root/'checkpoint',executor=executor,wallet_factory=gateway.wallet)
                    self.assertEqual(verify(root/'checkpoint'),snapshot)
                    self.assertEqual(snapshot['native_quiescence']['wallet_totals']['requests'],3)
                    self.assertEqual(json.loads((root/'checkpoint/workspace/proof.json').read_text()),proof)
                    self.assertNotIn('target/',snapshot['directories'])
                    # The claimed completion is a lifecycle signal, never grader acceptance.
                    self.assertNotIn('grade_pass',snapshot)
                    assessment = assess(candidate,root/'assessment',executor=executor,wallet_factory=gateway.wallet,stage=0)
                    self.assertEqual(assessment['claim'],'claimed_completed')
                    self.assertEqual(assessment['status'],'not_accepted',assessment)
                    self.assertFalse(assessment['grade_pass'])
                    self.assertFalse(assessment['accepted'])
                    self.assertEqual(verify(root/'checkpoint'),snapshot)
                    self.assertEqual(json.loads((workspace/'proof.json').read_text()),proof)
                    terminal_path=private/'terminal.json'
                    saved=terminal_path.read_bytes();terminal_path.write_text('{}')
                    try:
                        with self.assertRaisesRegex(Changed, 'unknown or changed'):
                            candidate.capture(root/'changed',executor=executor,wallet_factory=gateway.wallet)
                    finally: terminal_path.write_bytes(saved)
                self.assertTrue(json.loads((root/'executor/cleanup.json').read_text())['cleanup_confirmed'])
            finally:
                if candidate: candidate.stop()
                front.shutdown(); front.server_close()
                self.assertTrue(gateway.seal_and_drain(3)); gateway.shutdown(); gateway.server_close()
                credential.close(); tcp.close()
                if artifact:
                    out = Path(artifact).resolve(); out.mkdir(parents=True,exist_ok=False)
                    if (root/'checkpoint').exists(): shutil.copytree(root/'checkpoint',out/'checkpoint')
                    if (root/'assessment').exists(): shutil.copytree(root/'assessment',out/'assessment')
                    (out/'probes.json').write_text(json.dumps(probes,indent=2))
                    (out/'requests.json').write_text(json.dumps(requests,indent=2))
                    (out/'build-source.rs').write_text(build)
                    (out/'probe-source.rs').write_text(probe_source.read_text())
                    (out/'probe-compile.stdout').write_bytes(compiled.stdout)
                    (out/'probe-compile.stderr').write_bytes(compiled.stderr)
                    (out/'provenance.json').write_text(json.dumps(dict(binary_sha256=hashlib.sha256(BIN.read_bytes()).hexdigest(),
                        probe_binary_sha256=hashlib.sha256(probe_binary.read_bytes()).hexdigest(),compile_argv=compiled.args,
                        compile_exit=compiled.returncode,image=os.environ['HRNS_NATIVE_PARENT_IMAGE'],real_model_requests=0),indent=2))
                    for source in [root/'parent.sb',workspace/'proof.json',root/'executor/cleanup.json',root/'executor/invocation.json',
                        root/'executor/stdout',root/'executor/stderr',private/'worker.json',private/'profile.json',private/'command.json',
                        private/'terminal.json',private/'job.json',private/'submission-intent.json',private/'launch.json',private/'exit.json',private/'daemon.stdout',private/'daemon.stderr',private/'isolation.json']:
                        if source.is_file():
                            target=out/source.relative_to(root);target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source,target)
