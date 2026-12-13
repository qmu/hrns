from contextlib import contextmanager
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import unittest

from dependencies import configure
from quiescence import suspended, members
from adapters import Adapter
from controller import Controller


class Environment(unittest.TestCase):
    def test_output_limits_are_explicit_and_frozen(self):
        with tempfile.TemporaryDirectory() as temporary:
            r=Path(temporary);(r/'workspace').mkdir()
            a=Adapter('hrns','/usr/bin/true',r/'workspace',r/'private','http://127.0.0.1:1/v1','fixture',max_output=8192,max_tokens=4000000)
            c=json.loads((a.private/'hrns.json').read_text())
            self.assertEqual((c['max_output_tokens'],c['max_total_tokens']),(8192,4000000))
            with self.assertRaisesRegex(ValueError,'changed'):
                Adapter('hrns','/usr/bin/true',r/'workspace',r/'private','http://127.0.0.1:1/v1','fixture',max_output=2048)

    def test_vendor_configuration_contains_only_selected_directory(self):
        with tempfile.TemporaryDirectory() as temporary:
            r=Path(temporary);m=r/'vendor';(m/'fixture-1').mkdir(parents=True)
            (m/'fixture-1/.cargo-checksum.json').write_text('{}');home=r/'cargo';home.mkdir()
            c=configure(home,m)
            self.assertIn(str(m.resolve()),c.read_text())
            self.assertNotIn(str(Path.home()/'.cargo'),c.read_text())
            with self.assertRaises(FileExistsError):configure(home,m)

    def test_checkpoint_guard_covers_capture_and_external_grade(self):
        from unittest.mock import patch
        from checkpoint import capture as actual_capture
        with tempfile.TemporaryDirectory() as temporary:
            r=Path(temporary);(r/'workspace').mkdir();active=[False]
            adapter=Adapter('hrns','/usr/bin/true',r/'workspace',r/'private','http://127.0.0.1:1/v1','fixture')
            @contextmanager
            def guard():
                active[0]=True
                try:yield
                finally:active[0]=False
            def capture(*args):
                self.assertTrue(active[0]);return actual_capture(*args)
            def grader(checkpoint,stage,output):
                self.assertTrue(active[0]);output.mkdir();result=dict(grade_pass=False)
                (output/'result.json').write_text(json.dumps(result));return result
            controller=Controller(r/'controller',adapter,[dict(id='initial',at_s=0,prompt='goal',stage=0)],
                1000,60,2,grader,checkpoint_guard=guard,checkpoint_guard_id='test')
            try:
                with patch('controller.capture',side_effect=capture):
                    self.assertEqual(controller.step(1000,5)['status'],'event_scored')
                self.assertFalse(active[0])
            finally:controller.close()

    @unittest.skipUnless(os.environ.get('HRNS_PILOT_VENDOR'),'explicit fixed dependency mirror')
    def test_isolated_grader_builds_actual_csv_and_json_dependencies_offline(self):
        from checkpoint import capture
        from grade_checkpoint import evaluate
        with tempfile.TemporaryDirectory() as temporary:
            r=Path(temporary);workspace=r/'workspace';shutil.copytree(Path(__file__).parent/'task-development/seed',workspace)
            private=r/'private';private.mkdir()
            (workspace/'Cargo.toml').write_text('[package]\nname="receivables"\nversion="0.1.0"\nedition="2021"\n[dependencies]\ncsv="1"\nserde_json="1"\n')
            (workspace/'src/main.rs').write_text('fn main(){let mut r=csv::Reader::from_reader(&b"a,b\\n1,2\\n"[..]);let n=r.records().count();println!("{}",serde_json::json!({"rows":n}));}')
            # Candidate owns its lockfile; the grader deliberately requires one.
            env=dict(os.environ,CARGO_HOME=str(r/'cargo'),CARGO_NET_OFFLINE='true');Path(env['CARGO_HOME']).mkdir()
            configure(env['CARGO_HOME'],os.environ['HRNS_PILOT_VENDOR'])
            subprocess.run(['cargo','generate-lockfile','--offline','--manifest-path',str(workspace/'Cargo.toml')],env=env,check=True,capture_output=True)
            capture(workspace,private,r/'checkpoint')
            result=evaluate(r/'checkpoint',0,r/'grade',dependency_mirror=os.environ['HRNS_PILOT_VENDOR'])
            self.assertEqual(result['build_exit'],0,result)
            self.assertEqual(result['status'],'graded',result)
            self.assertFalse(result['grade_pass'])

    @unittest.skipUnless(sys.platform=='darwin','registered macOS group suspension')
    def test_live_server_group_stops_and_resumes_even_when_grading_raises(self):
        with tempfile.TemporaryDirectory() as temporary:
            r=Path(temporary)
            process=subprocess.Popen(['/bin/sleep','20'],start_new_session=True)
            class Wallet:
                def __init__(self):
                    import sqlite3
                    self.db=sqlite3.connect(':memory:');self.db.execute('CREATE TABLE requests (id TEXT,usage TEXT)')
                def close(self):self.db.close()
            try:
                with self.assertRaisesRegex(RuntimeError,'grader failed'):
                    with suspended(process,Wallet,r/'receipt.json'):
                        self.assertTrue(all('T' in state for _,state in members(process.pid)))
                        raise RuntimeError('grader failed')
                self.assertEqual(json.loads((r/'receipt.json').read_text())['status'],'suspended')
                self.assertIsNone(process.poll())
                self.assertTrue(all('T' not in state for _,state in members(process.pid)))
            finally:
                os.killpg(process.pid,signal.SIGKILL);process.wait()


if __name__=='__main__':unittest.main()
