import json,os,sqlite3,subprocess,sys,tempfile,time,unittest,shutil
from pathlib import Path
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import patch
from receipt_archive import capture,sha
from receipt_observation import observe,read_observed_segment
from native_executor import RunningExecutor
from quiescence import suspended,members
from test_receipt_archive import seed

class GuardedObservation(unittest.TestCase):
    def setup_case(self,root,count=2):
        workspace=root/'workspace';workspace.mkdir();seed(root/'records',count)
        service=SimpleNamespace(poll=lambda:None)
        return RunningExecutor(service,root/'fixture.sock',workspace,root/'records')
    def test_guard_is_held_across_capture_checks_and_publication_follows_release(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);executor=self.setup_case(root,129);held=False;checks=[]
            @contextmanager
            def guard():
                nonlocal held
                held=True
                yield
                self.assertFalse((root/'out/observation.json').exists())
                held=False
            def ready():self.assertTrue(held);checks.append('quiescent')
            executor.require_quiescent=ready
            def guarded_capture(*args):self.assertTrue(held);return capture(*args)
            with patch('receipt_observation.capture',side_effect=guarded_capture):result=observe(executor,root/'out',observation_guard=guard,guard_id='fixture-v1',scope_id='goal-1')
            self.assertFalse(held);self.assertEqual(len(checks),2)
            self.assertEqual(read_observed_segment(root/'out',result['observation_sha256'],2)['page_count'],1)
    def test_entry_exit_pending_and_suppressed_failures_never_publish_success(self):
        for mode in ['entry','exit','before','after','suppressed']:
            with self.subTest(mode=mode),tempfile.TemporaryDirectory() as t:
                root=Path(t);executor=self.setup_case(root);calls=0
                def ready():
                    nonlocal calls
                    calls+=1
                    if (mode in ['before','suppressed'] and calls==1) or (mode=='after' and calls==2):raise RuntimeError('fixture not ready')
                executor.require_quiescent=ready
                @contextmanager
                def guard():
                    if mode=='entry':raise RuntimeError('entry')
                    try:yield
                    except RuntimeError:
                        if mode!='suppressed':raise
                    if mode=='exit':raise RuntimeError('exit')
                with self.assertRaises(RuntimeError):observe(executor,root/'out',observation_guard=guard,guard_id='fixture',scope_id='goal-1')
                status=json.loads((root/'out/observation.json').read_text());self.assertEqual(status['status'],'failed')
                if mode=='exit':self.assertTrue((root/'out/archive/manifest.json').exists())
                if mode=='exit' and os.environ.get('HRNS_RECEIPT_OBSERVATION_EVIDENCE'):
                    destination=Path(os.environ['HRNS_RECEIPT_OBSERVATION_EVIDENCE'])/'release-failure';destination.mkdir(parents=True,exist_ok=False);shutil.copytree(root/'out',destination/'out')
                raw=(root/'out/observation.json').read_bytes()
                with self.assertRaises(ValueError):read_observed_segment(root/'out',sha(raw),1)
    def test_association_tamper_candidate_paths_and_existing_output_are_rejected(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);executor=self.setup_case(root)
            @contextmanager
            def guard():yield
            with self.assertRaises(ValueError):observe(executor,executor.workspace/'bad',observation_guard=guard,guard_id='fixture',scope_id='goal-1')
            alias=root/'alias';alias.symlink_to(root/'records');executor.command_records=alias
            with self.assertRaises(ValueError):observe(executor,root/'symlink-out',observation_guard=guard,guard_id='fixture',scope_id='goal-1')
            executor.command_records=root/'records'
            result=observe(executor,root/'out',observation_guard=guard,guard_id='fixture',scope_id='goal-1')
            with self.assertRaises(FileExistsError):observe(executor,root/'out',observation_guard=guard,guard_id='fixture',scope_id='goal-1')
            path=root/'out/observation.json';path.write_text(path.read_text().replace('goal-1','goal-2'))
            with self.assertRaises(ValueError):read_observed_segment(root/'out',result['observation_sha256'],1)
    def test_existing_private_process_group_guard_stops_and_releases_a_real_process(self):
        with tempfile.TemporaryDirectory(prefix='hrns-observe-',dir='/tmp') as t:
            root=Path(t);executor=self.setup_case(root);heartbeat=root/'heartbeat'
            home=root/'home';home.mkdir();trace={}
            process=subprocess.Popen([sys.executable,'-c',"import pathlib,time,sys\np=pathlib.Path(sys.argv[1])\nwhile True:\n p.write_text(str(time.monotonic_ns()))\n time.sleep(.01)",str(heartbeat)],start_new_session=True,cwd=root,env=dict(PATH=os.defpath,HOME=str(home)))
            try:
                deadline=time.monotonic()+3
                while not heartbeat.exists() and time.monotonic()<deadline:time.sleep(.01)
                self.assertTrue(heartbeat.exists())
                def wallet():
                    db=sqlite3.connect(':memory:');db.execute('CREATE TABLE requests(id TEXT,usage TEXT)')
                    return SimpleNamespace(db=db,close=db.close)
                @contextmanager
                def guard():
                    with suspended(process,wallet,root/'guard.json'):
                        before=heartbeat.read_text();trace['held_before']=before;yield
                        trace['held_after']=heartbeat.read_text();self.assertEqual(trace['held_after'],before)
                        self.assertTrue(all('T' in state for _,state in members(process.pid)))
                result=observe(executor,root/'out',observation_guard=guard,guard_id='registered-private-group-v1',scope_id='fixture-1')
                self.assertEqual(read_observed_segment(root/'out',result['observation_sha256'],1)['page_count'],2)
                old=heartbeat.read_text();deadline=time.monotonic()+2
                while heartbeat.read_text()==old and time.monotonic()<deadline:time.sleep(.01)
                self.assertNotEqual(heartbeat.read_text(),old)
                trace['resumed_value']=heartbeat.read_text()
                if os.environ.get('HRNS_RECEIPT_OBSERVATION_EVIDENCE'):
                    destination=Path(os.environ['HRNS_RECEIPT_OBSERVATION_EVIDENCE'])/'process-guard';destination.mkdir(parents=True,exist_ok=False)
                    shutil.copytree(root/'out',destination/'out');shutil.copy2(root/'guard.json',destination/'guard.json')
                    (destination/'result.json').write_text(json.dumps(dict(pid=process.pid,receipt=result,heartbeat=trace,scope='Synthetic receipt source and executor liveness fixture; real owned writer suspension only'),indent=2)+'\n')
            finally:process.terminate();process.wait(timeout=5)
if __name__=='__main__':unittest.main()
