import json,tempfile,unittest
from pathlib import Path
from tui_observation import worker_terminal_event

class WorkerObservationTests(unittest.TestCase):
    def test_old_exit_does_not_end_new_attempt_and_fresh_failed_exit_does(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'session.jsonl'
            old=json.dumps(dict(type='tui_worker_exit',exit_code=0))+'\n'
            path.write_text(old);offset=path.stat().st_size
            self.assertIsNone(worker_terminal_event(path,offset))
            fresh=dict(type='tui_worker_exit',exit_code=1,final_event=False,final_status='in_progress')
            with path.open('a') as stream:stream.write(json.dumps(fresh)+'\n')
            self.assertEqual(worker_terminal_event(path,offset),fresh)
    def test_partial_row_and_done_are_not_worker_exit(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'session.jsonl'
            path.write_text('{"type":"done"}\n{"type":"tui_worker_exit","exit_code":0}')
            self.assertIsNone(worker_terminal_event(path,0))
            with path.open('a') as stream:stream.write('\n')
            self.assertEqual(worker_terminal_event(path,0)['exit_code'],0)

if __name__=='__main__':unittest.main()
