import hashlib
import http.client
import json
import os
from pathlib import Path
import signal
import tempfile
import unittest
from .comparison import CLIENTS, PROFILES
from .parent import ParentSession, command, policy

ROOT=Path(__file__).resolve().parents[2]
BIN=ROOT/'target/debug/hrns'


class ParentCommand(unittest.TestCase):
    def test_every_route_uses_the_prospective_grant(self):
        for client in CLIENTS:
            args=command('/parent',client,'/auth','/run')
            for flag,value in [('--timeout','180'),('--input-token-bound','65536'),('--max-tokens','557056'),('--max-requests','8')]:
                self.assertEqual(args[args.index(flag)+1],value)
            self.assertEqual(args[args.index('--request-profile')+1],PROFILES[client])
            self.assertEqual('--messages-beta' in args,client=='claude')
        with self.assertRaises(ValueError):policy('unknown')


class NativeParentLifecycle(unittest.TestCase):
    def setUp(self):
        self.temporary=tempfile.TemporaryDirectory(prefix='frame-parent-test-');self.addCleanup(self.temporary.cleanup)
        self.root=Path(self.temporary.name)
        if os.environ.get('HRNS_FRAME_PARENT_RECORDS'):
            def preserve_attempt():
                import shutil
                out=Path(os.environ['HRNS_FRAME_PARENT_RECORDS'])/'attempts'/self.root.name
                out.parent.mkdir(parents=True,exist_ok=True);shutil.copytree(self.root,out)
            self.addCleanup(preserve_attempt)

    def test_all_five_actual_gateways_start_with_exact_grants_and_stop_cleanly(self):
        records=[]
        for client in CLIENTS:
            session=ParentSession(BIN,client,self.root/client)
            with session:
                self.assertEqual(session.mode,'credential_free_qualification')
                self.assertEqual(json.loads((session.run_dir/'inference/budget.json').read_text())['policy'],policy(client))
                self.assertNotEqual(session.auth,Path.home()/'.local/share/hrns-control/auth')
                # A nonzero inferred-use count would contradict this no-provider startup control.
                self.assertEqual(json.loads((session.run_dir/'inference/budget.json').read_text())['requests'],0)
            record=session.close();self.assertTrue(record['clean'],record)
            self.assertFalse(session.base.exists());self.assertFalse((session.output/'records/http-access.json').exists())
            with self.assertRaisesRegex(ValueError,'cannot restart'):session.start()
            records.append(dict(client=client,**record))
        self.save('idle-five',records)

    def test_force_kill_preserves_unknown_record_and_does_not_claim_clean_shutdown(self):
        session=ParentSession(BIN,'hrns',self.root/'kill').start()
        self.addCleanup(session.close)
        os.killpg(session.process.pid,signal.SIGKILL);session.process.wait(timeout=5)
        # Explicit post-loss injected state tests byte preservation, not provider fault generation.
        path=session.run_dir/'inference/budget.json';value=json.loads(path.read_text())
        value.update(requests=1,tokens=69632,estimated=True,halted=True)
        raw=(json.dumps(value)+'\n').encode();path.write_bytes(raw)
        report=session.close()
        self.assertFalse(report['clean']);self.assertFalse(report['access_removed_by_parent'])
        self.assertTrue(report['process_group_absent']);self.assertTrue(report['records_retained'])
        self.assertEqual((session.output/'records/inference/budget.json').read_bytes(),raw)
        self.assertEqual(report['exit_code'],-signal.SIGKILL)
        self.assertFalse(session.base.exists())
        self.save('killed-injected-reservation',report)

    def test_auth_refusal_has_no_model_charge_and_does_not_leak_capability(self):
        session=ParentSession(BIN,'hrns',self.root/'auth').start();self.addCleanup(session.close)
        from urllib.parse import urlsplit
        url=urlsplit(session.access['base_url']);token=session.access['token']
        body=dict(model='claude-sonnet-4-6',input=[dict(role='user',content='Credential-free fixture.')],
            reasoning=dict(effort='high'),include=['reasoning.encrypted_content'],max_output_tokens=4096,store=False,stream=True)
        connection=http.client.HTTPConnection(url.hostname,url.port,timeout=5)
        try:
            connection.request('POST','/v1/responses',body=json.dumps(body),headers={'Content-Type':'application/json','Authorization':'Bearer '+token})
            response=connection.getresponse();data=response.read(65537)
        finally:connection.close()
        self.assertLessEqual(len(data),65536)
        value=json.loads(data);self.assertEqual(value['error']['kind'],'auth',value)
        report=session.close();self.assertTrue(report['clean'],report)
        budget=json.loads((session.output/'records/inference/budget.json').read_text())
        self.assertEqual((budget['requests'],budget['tokens']),(0,0))
        self.assertFalse(list((session.output/'records/inference').glob('request-*.json')))
        for path in session.output.rglob('*'):
            if path.is_file():self.assertNotIn(token.encode(),path.read_bytes())
        self.save('auth-refusal',dict(response_status=response.status,response=value,shutdown=report))

    def save(self,name,result):
        destination=os.environ.get('HRNS_FRAME_PARENT_RECORDS')
        if destination:
            import shutil
            out=Path(destination)/name;out.mkdir(parents=True,exist_ok=False)
            (out/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
            for path in self.root.iterdir():
                if path.is_dir():shutil.copytree(path,out/path.name)
            (out/'binary-sha256.txt').write_text(hashlib.sha256(BIN.read_bytes()).hexdigest()+'\n')

class ParentFailureControls(unittest.TestCase):
    def test_unregistered_plan_cannot_select_real_auth_or_allocate_a_session(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);binary=root/'parent';binary.write_bytes(b'not executed')
            output=root/'output'
            with patch('frame_task_v1.parent.verify_pushed',side_effect=ValueError('not pushed')):
                with self.assertRaisesRegex(ValueError,'not pushed'):
                    ParentSession(binary,'hrns',output,registration=root/'plan.json')
            self.assertFalse(output.exists())

    def test_unretained_file_preserves_private_source_and_refuses_clean(self):
        import shutil
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);binary=root/'parent';binary.write_bytes(b'not executed')
            session=ParentSession(binary,'hrns',root/'output')
            payload=session.run_dir/'unexpected.bin';payload.write_bytes(b'known test payload')
            try:
                result=session.close()
                self.assertFalse(result['clean']);self.assertFalse(result['records_retained'])
                self.assertFalse(result['private_removed']);self.assertEqual(result['retention_error_type'],'ValueError')
                self.assertEqual(payload.read_bytes(),b'known test payload')
            finally:
                # Discard only this known synthetic payload after asserting preservation.
                shutil.rmtree(session.base)
