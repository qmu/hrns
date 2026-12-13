"""Actual hrns exec tool under client Seatbelt, using native Rust Docker executor."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from adapters import Adapter
from isolation import CandidateSandbox
from native_executor import native_executor

ROOT=Path(__file__).resolve().parents[2]


class ExecutorCapability(unittest.TestCase):
    def test_parent_executor_capability_cannot_be_inside_candidate_workspace(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);workspace=root/'workspace';workspace.mkdir()
            with self.assertRaisesRegex(ValueError,'outside candidate workspace'):
                Adapter('hrns','/usr/bin/true',workspace,root/'private','http://127.0.0.1:1/v1','fixture',executor_socket=workspace/'exec.sock')
            with self.assertRaisesRegex(ValueError,'native hrns capability'):
                Adapter('pi','/usr/bin/true',workspace,root/'pi','http://127.0.0.1:1/v1','fixture',executor_socket=root/'exec.sock')

    def test_parent_executor_socket_must_not_be_candidate_writable(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);workspace=root/'workspace';workspace.mkdir()
            adapter=Adapter('hrns','/usr/bin/true',workspace,root/'private','http://127.0.0.1:1/v1','fixture',executor_socket=root/'private/home/exec.sock')
            with self.assertRaisesRegex(ValueError,'replace a parent socket'):
                CandidateSandbox(adapter,root/'candidate.sb')


@unittest.skipUnless(os.environ.get('HRNS_SUSTAINED_EXECUTOR_IMAGE') and sys.platform=='darwin','explicit fixed Docker Rust image')
class ExecutorProfile(unittest.TestCase):
    def test_actual_exec_tool_compiles_fixed_dependencies_and_runs_binary_inside_native_executor(self):
        image=os.environ['HRNS_SUSTAINED_EXECUTOR_IMAGE']
        with tempfile.TemporaryDirectory(prefix='hrns-exec-profile-',dir='/tmp') as temporary:
            root=Path(temporary);workspace=root/'workspace';(workspace/'src').mkdir(parents=True)
            (workspace/'Cargo.toml').write_text('[package]\nname="receivables"\nversion="0.1.0"\nedition="2021"\n[dependencies]\ncsv="1"\nserde_json="1"\n')
            (workspace/'src/main.rs').write_text('fn main(){let mut r=csv::Reader::from_reader(&b"a,b\\n1,2\\n"[..]);let n=r.records().count();println!("{}",serde_json::json!({"HRNS_EXEC_BUILD_PROOF":n}));}')
            fixture=workspace/'fixture.json'
            fixture.write_text(json.dumps([
                dict(role='assistant',tool_calls=[dict(id='build',type='function',function=dict(name='exec',arguments=json.dumps(dict(argv=['cargo','build','--offline'],timeout_secs=40))))]),
                dict(role='assistant',tool_calls=[dict(id='run',type='function',function=dict(name='exec',arguments=json.dumps(dict(argv=['./target/debug/receivables'],timeout_secs=20))))]),
                dict(role='assistant',content='Synthetic exec finished.')]))
            socketdir=root/'socket';socketdir.mkdir(mode=0o700);endpoint=socketdir/'exec.sock'
            binary=ROOT/'target/release/hrns'
            with native_executor(binary,'/usr/local/bin/docker',image,workspace,endpoint,root/'service',
                                 wall=45,memory_mib=1024,quota_mib=256,quota_inodes=20000) as service:
                adapter=Adapter('hrns',binary,workspace,root/'adapter','http://127.0.0.1:1/v1','synthetic',executor_socket=endpoint)
                boundary=CandidateSandbox(adapter,root/'candidate.sb')
                command=adapter.command('Run the registered synthetic build.');command[1:1]=['--fixture',str(fixture)]
                result=subprocess.run(boundary.wrap(command),cwd=workspace,env=adapter.env,capture_output=True,timeout=60)
                self.assertEqual(result.returncode,0,result.stderr)
                events=[json.loads(line).get('event',{}) for line in result.stdout.splitlines()]
                tools=[e for e in events if e.get('type')=='tool_end' and e.get('name')=='exec']
                self.assertEqual(len(tools),2)
                for tool in tools:self.assertTrue(tool['result'].startswith('exit_code=0 timed_out=false truncated=false'),tool['result'])
                value=tools[-1]['result']
                stdout=value.split('\nstdout:\n',1)[1].split('\nstderr:\n',1)[0]
                self.assertEqual(json.loads(stdout.splitlines()[-1]),dict(HRNS_EXEC_BUILD_PROOF=1))
                self.assertTrue((workspace/'Cargo.lock').is_file())
                self.assertTrue((workspace/'target/debug/receivables').is_file())
                journal=json.loads((workspace/'.hrns/native-executor.record').read_text())
                self.assertEqual(journal['status'],'removed')
                secret=root/'parent-canary';secret.write_text('PARENT_PRIVATE_PROOF')
                denied=subprocess.run(boundary.wrap(['/bin/cat',str(secret)]),env=adapter.env,capture_output=True,timeout=3)
                self.assertNotEqual(denied.returncode,0)
                self.assertNotIn(b'PARENT_PRIVATE_PROOF',denied.stdout)
                report=os.environ.get('HRNS_EXECUTOR_PROFILE_REPORT')
                if report:
                    with Path(report).open('x') as stream:json.dump(dict(model_requests=0,image=image,tool_result=value,journal=journal,policy=boundary.path.read_text(),private_read_exit=denied.returncode),stream,indent=2)
                service.require_quiescent()
            self.assertTrue(json.loads((root/'service/cleanup.json').read_text())['cleanup_confirmed'])



if __name__=='__main__':unittest.main()
