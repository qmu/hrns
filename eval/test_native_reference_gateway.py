"""Actual native-tool reference runner with empty auth; never real inference."""
import json
import http.client
import os
import subprocess
from pathlib import Path
import sys
import tempfile
import unittest
from urllib.parse import urlsplit
from unittest.mock import patch
from hard_tasks import TASKS
from native_reference import fingerprint,toolchain_paths
from run_native_reference import run_task

ROOT=Path(__file__).resolve().parents[1]

class ReferenceControllerAdmissionTests(unittest.TestCase):
    def test_missing_or_changed_controller_stops_before_workspace_and_process_creation(self):
        task=next(task for task in TASKS if task['id']=='diagnose-restraint-no-change')
        with tempfile.TemporaryDirectory() as temporary,patch('run_native_reference.subprocess.Popen') as spawn:
            directory=Path(temporary)/'run'
            for plan in ({},{'native_controller':sys.executable,'native_controller_sha256':'0'*64}):
                with self.assertRaises(ValueError):run_task(plan,task,directory)
                self.assertFalse(directory.exists())
            spawn.assert_not_called()

@unittest.skipUnless(sys.platform=='darwin' and os.environ.get('HRNS_OPENCODE_BINARY') and os.environ.get('HRNS_TEST_BINARY'),'explicit installed native binaries and macOS boundary required')
class NativeReferenceGatewayTests(unittest.TestCase):
    def test_actual_readonly_probe_uses_native_gateway_and_retains_empty_auth_failure(self):
        with tempfile.TemporaryDirectory(prefix='hrns-probe-auth-',dir='/tmp') as temporary:
            home=Path(temporary);auth=home/'auth';auth.mkdir(mode=0o700)
            environment=dict(os.environ,HOME=str(home),PYTHONPATH=os.pathsep.join([str(ROOT/'eval'),str(ROOT/'eval/legacy_control')]))
            result=subprocess.run([sys.executable,str(ROOT/'eval/gateway_client_probe.py'),
                '--opencode',os.environ['HRNS_OPENCODE_BINARY'],'--binary',os.environ['HRNS_TEST_BINARY'],
                '--model','gpt-6-luna','--auth-dir',str(auth)],cwd=ROOT,env=environment,
                capture_output=True,text=True,timeout=75)
            self.assertEqual(result.returncode,1,result.stderr)
            lines=result.stdout.splitlines();self.assertTrue(lines,result.stderr)
            report=json.loads(lines[0]);directory=Path(lines[-1].removeprefix('Protected run directory: '))
            print('Protected native readonly probe:',directory)
            self.assertEqual(report['inference_controller'],'native')
            self.assertTrue(report['controller_unchanged'])
            self.assertTrue(report['gateway_capability_removed'])
            self.assertFalse(report['passed']);self.assertFalse(report['external_request_accounting_verified'])
            self.assertGreater(report['budget']['requests'],0);self.assertLessEqual(report['budget']['requests'],3)
            self.assertEqual(report['budget']['policy']['request_profile'],'opencode-mcp-v2')
            self.assertEqual(json.loads((directory/'gateway/inference/budget.json').read_text()),report['budget'])
            self.assertFalse((directory/'gateway/budget.json').exists())
            self.assertEqual(report['route_receipts'],[])
            self.assertEqual({path.name for path in auth.iterdir()},{'lock'})

    def test_actual_sandboxed_reference_reads_native_receipts_and_retains_auth_failure(self):
        binary=Path(os.environ['HRNS_OPENCODE_BINARY']).resolve(strict=True)
        controller=Path(os.environ.get('HRNS_NATIVE_CONTROLLER_BIN',ROOT/'target/debug/hrns-control')).resolve(strict=True)
        launcher=Path(os.environ.get('HRNS_REFERENCE_LAUNCHER',os.environ.get('HRNS_NATIVE_LAUNCHER',ROOT/'target/native-reference-limits'))).resolve(strict=True)
        compiler,node=toolchain_paths()
        task=next(task for task in TASKS if task['id']=='diagnose-restraint-no-change')
        home=Path(tempfile.mkdtemp(prefix='hrns-native-reference-auth-',dir='/tmp')).resolve()
        print('Protected empty-auth reference:',home)
        auth=home/'.local/share/hrns-control/auth';auth.mkdir(mode=0o700,parents=True)
        plan=dict(native_controller=str(controller),native_controller_sha256=fingerprint(controller),
            opencode=str(binary),opencode_sha256=fingerprint(binary),launcher=str(launcher),
            model='gpt-6-luna',max_requests_per_task=2,token_threshold_per_task=1000,wall_seconds_per_task=20,
            rust_image='not-executed',node_image='not-executed',docker='/usr/local/bin/docker',
            runtime_tool_sha256={str(path):fingerprint(path) for path in (compiler/'bin/rustc',node,launcher)})
        with patch.dict(os.environ,{'HOME':str(home)}),patch('native_reference.toolchain_paths',return_value=(compiler,node)),patch(
                'run_native_reference.grade_submission',return_value=dict(decision='inconclusive',reason='empty-auth transport control; no candidate grading')):
            result=run_task(plan,task,home/'run')
        self.assertEqual(result['inference_controller'],'native',result)
        self.assertNotIn('error_type',result)
        self.assertFalse(result['passed']);self.assertEqual(result['quality_decision'],'inconclusive')
        for name in ('gateway_cleanup_confirmed','native_server_cleanup_confirmed','capture_cleanup_confirmed','controller_unchanged','gateway_capability_removed'):
            self.assertTrue(result[name],(name,result))
        self.assertGreater(result['budget']['requests'],0);self.assertLessEqual(result['budget']['requests'],2)
        self.assertEqual(result['budget']['policy']['request_profile'],'opencode-native-v1')
        gateway=home/'run/gateway'
        self.assertEqual(json.loads((gateway/'inference/budget.json').read_text()),result['budget'])
        self.assertFalse((gateway/'budget.json').exists())
        self.assertEqual(list((gateway/'inference').glob('request-*.json')),[])
        self.assertEqual(list((gateway/'inference').glob('completion-*.json')),[])
        self.assertEqual({path.name for path in auth.iterdir()},{'lock'})

@unittest.skipUnless(os.environ.get('HRNS_TEST_BINARY'),'explicit native controller required')
class NativeComparisonGatewayTests(unittest.TestCase):
    def test_frontend_and_narrow_profiles_use_native_nested_budget_and_remove_capability(self):
        from run_frontend_memory_compare import start_gateway
        from run_native_narrow_linux import start_gateway as start_narrow_gateway
        from run_hrns import stop
        controller=Path(os.environ.get('HRNS_NATIVE_CONTROLLER_BIN',ROOT/'target/debug/hrns-control')).resolve(strict=True)
        with tempfile.TemporaryDirectory(prefix='hrns-compare-gateway-',dir='/tmp') as temporary:
            home=Path(temporary);(home/'.local/share/hrns-control/auth').mkdir(mode=0o700,parents=True)
            plan=dict(native_controller=str(controller),native_controller_sha256=fingerprint(controller),model='gpt-6-luna')
            for case in ('opencode','codex','narrow'):
                frontend='opencode' if case=='narrow' else case
                directory=home/case;directory.mkdir(mode=0o700)
                run=directory/'gateway';run.mkdir(mode=0o700)
                cell=dict(frontend=frontend,max_requests=2,token_threshold=1000)
                with patch.dict(os.environ,{'HOME':str(home)}):
                    if case=='narrow':process,access=start_narrow_gateway(dict(plan,max_requests=2,token_threshold=1000),run)
                    else:process,access=start_gateway(plan,cell,run)
                try:
                    self.assertEqual(access['request_profile'],frontend+'-native-v1')
                    url=urlsplit(access['base_url'])
                    connection=http.client.HTTPConnection('127.0.0.1',url.port,timeout=8)
                    body=dict(model='gpt-6-luna',reasoning=dict(effort='low'),text=dict(verbosity='low'),
                        store=False,stream=True,include=['reasoning.encrypted_content'],input=[],tools=[])
                    connection.request('POST','/v1/responses',body=json.dumps(body),headers={
                        'Authorization':'Bearer '+access['token'],'Content-Type':'application/json'})
                    response=connection.getresponse();data=json.loads(response.read());connection.close()
                    self.assertEqual((response.status,data['error']['kind']),(401,'auth'))
                    budget=json.loads((run/'inference/budget.json').read_text())
                    self.assertEqual(budget['requests'],1)
                    self.assertEqual(budget['policy']['request_profile'],frontend+'-native-v1')
                    self.assertFalse((run/'budget.json').exists())
                    self.assertEqual(list((run/'inference').glob('request-*.json')),[])
                finally:self.assertTrue(stop(process))
                self.assertFalse((run/'http-access.json').exists())
