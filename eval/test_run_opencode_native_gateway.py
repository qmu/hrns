"""Actual development runner with empty parent auth: charged refusal, no inference."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]

@unittest.skipUnless(all(os.environ.get(key) for key in ('HRNS_OPENCODE_BINARY','HRNS_TEST_BINARY','HRNS_NATIVE_DOCKER_IMAGE')),'explicit installed client/binary/image required')
class NativeOpenCodeRunnerTests(unittest.TestCase):
    def test_actual_runner_uses_native_gateway_receipts_and_preserves_auth_failure(self):
        self.exercise_runner('docker')

    @unittest.skipUnless(sys.platform=='darwin','explicit macOS boundary control')
    def test_explicit_external_executor_keeps_macos_client_boundary(self):
        self.exercise_runner('docker-external','macos-seatbelt')

    @unittest.skipUnless(sys.platform=='darwin','explicit macOS boundary control')
    def test_native_executor_service_keeps_macos_client_boundary(self):
        self.exercise_runner('docker','macos-seatbelt')

    def test_native_socket_recovery_is_rejected_before_startup(self):
        result=subprocess.run([sys.executable,str(ROOT/'eval/run_opencode.py'),
            '--task','transfer-replay','--opencode',os.environ['HRNS_OPENCODE_BINARY'],
            '--binary',os.environ['HRNS_TEST_BINARY'],'--image',os.environ['HRNS_NATIVE_DOCKER_IMAGE'],
            '--model','gpt-6-luna','--client-boundary','macos-seatbelt'],
            cwd=ROOT,env={**os.environ,'PYTHONPATH':os.pathsep.join([str(ROOT/'eval'),str(ROOT/'eval/legacy_control')])},
            capture_output=True,text=True,timeout=10)
        self.assertEqual(result.returncode,2)
        self.assertIn('no evaluation checkpoint',result.stderr)
        self.assertEqual(result.stdout,'')

    @unittest.skipUnless(os.environ.get('HRNS_BAD_GRADER_IMAGE'),'explicit installed image without grading runtime required')
    def test_missing_grader_runtime_blocks_before_gateway_or_model_start(self):
        self.exercise_runner('docker',image=os.environ['HRNS_BAD_GRADER_IMAGE'],expect_grading_failure=True)

    def exercise_runner(self,backend,boundary='none',image=None,expect_grading_failure=False):
        with tempfile.TemporaryDirectory(prefix='hrns-oc-native-parent-',dir='/tmp') as tmp:
            home=Path(tmp);auth=home/'.local/share/hrns-control/auth'
            auth.mkdir(mode=0o700,parents=True)
            environment={key:os.environ[key] for key in ('PATH','LANG','LC_ALL') if key in os.environ}
            environment.update(HOME=str(home),PYTHONPATH=os.pathsep.join([str(ROOT/'eval'),str(ROOT/'eval/legacy_control')]))
            image=image or os.environ['HRNS_NATIVE_DOCKER_IMAGE']
            result=subprocess.run([sys.executable,str(ROOT/'eval/run_opencode.py'),
                '--task','interval-union','--opencode',os.environ['HRNS_OPENCODE_BINARY'],
                '--binary',os.environ['HRNS_TEST_BINARY'],'--image',image,
                '--executor-backend',backend,'--client-boundary',boundary,
                '--model','gpt-6-luna','--max-requests','2','--max-tokens','1000','--wall','20'],
                cwd=ROOT,env=environment,capture_output=True,text=True,timeout=75)
            self.assertEqual(result.returncode,1,result.stderr)
            lines=result.stdout.splitlines();self.assertTrue(lines,result.stderr)
            report=json.loads(lines[0]);directory=Path(lines[-1].removeprefix('Protected run directory: '))
            print('Protected empty-auth runner:',directory)
            self.assertEqual(report['inference_controller'],'native')
            if expect_grading_failure:
                self.assertEqual(report['outcome'],'setup_failed')
                self.assertFalse(report['grading_preflight']['passed'])
                self.assertEqual(report['grading_preflight']['reference']['exit_code'],127)
                self.assertIsNone(report['grading_preflight']['invalid'])
                self.assertFalse(report['passed'])
                self.assertIsNone(report['budget'])
                self.assertFalse((directory/'gateway/http-access.json').exists())
                self.assertEqual(list((directory/'gateway/inference').iterdir()),[])
                self.assertEqual(list((directory/'execution').iterdir()),[])
                self.assertEqual(list(auth.iterdir()),[])
                self.assertEqual(report['native_executor_cleanup']['status'],'no_command_intent')
                return
            self.assertTrue(report['grading_preflight']['passed'])
            policy=json.loads((directory/'tools.json').read_text())
            client=json.loads((directory/'client-policy.json').read_text())
            if backend=='docker':
                self.assertEqual(report['executor_implementation'],'native')
                self.assertEqual(report['executor_resource_profile'],
                    'native_docker_128m_v1' if boundary=='macos-seatbelt' else 'native_docker_512m_v1')
                if boundary=='macos-seatbelt':
                    self.assertEqual(report['executor_transport'],'native_unix_service')
                    self.assertIn('executor_socket',policy)
                    self.assertNotIn('--exec-image',client['mcp']['servers']['hrns_eval']['command'])
                    self.assertTrue(report['operating_system_isolation_of_client'])
                else:
                    self.assertEqual(report['executor_transport'],'native_direct')
                    self.assertNotIn('executor_socket',policy)
                    self.assertEqual(policy['docker']['images'],[image])
                    self.assertIn('--exec-image',client['mcp']['servers']['hrns_eval']['command'])
                self.assertFalse((directory/'execution/exec.sock').exists())
                self.assertEqual(report['native_executor_cleanup']['status'],'no_command_intent')
            else:
                self.assertEqual(report['executor_implementation'],'python')
                self.assertEqual(report['executor_resource_profile'],'external_docker_128m_v1')
                self.assertIn('executor_socket',policy)
                self.assertNotIn('--exec-image',client['mcp']['servers']['hrns_eval']['command'])
                self.assertTrue(report['operating_system_isolation_of_client'])
            self.assertFalse(report['passed'])
            self.assertTrue(report['gateway_capability_removed'])
            self.assertTrue(report['executor_cleanup_confirmed'])
            self.assertTrue(report['native_server_cleanup_confirmed'])
            self.assertTrue(report['binary_digests_unchanged'])
            self.assertGreater(report['budget']['requests'],0)
            self.assertLessEqual(report['budget']['requests'],2)
            self.assertEqual(report['budget']['policy']['request_profile'],'opencode-mcp-v2')
            self.assertEqual(json.loads((directory/'gateway/inference/budget.json').read_text()),report['budget'])
            self.assertFalse((directory/'gateway/budget.json').exists())
            self.assertEqual(list((directory/'gateway/inference').glob('request-*.json')),[])
            self.assertEqual(list((directory/'gateway/inference').glob('completion-*.json')),[])
            self.assertEqual({path.name for path in auth.iterdir()},{'lock'})
