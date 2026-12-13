"""Offline controls for the frozen scoped-Docker TUI grader."""
import json
from pathlib import Path
import tempfile
import unittest

from run_native_tui_delegate_docker_live import grade


class GradeTests(unittest.TestCase):
    def test_accepts_only_declared_completed_docker_execution(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-docker-grade-', dir='/tmp') as tmp:
            root = Path(tmp)
            state = root / '.hrns'; state.mkdir()
            (root / 'input.txt').write_text('saturn\n')
            (root / 'result.txt').write_text('SATURN\n')
            plan = {'input_file':'input.txt', 'input_bytes':'saturn\n',
                    'output_file':'result.txt', 'expected_bytes':'SATURN\n'}
            events = [
                {'type':'tool_start','name':'delegate_docker'},
                {'type':'tool_end','name':'delegate_docker','is_error':False,
                 'result':json.dumps({'workspace_scope':'declared_files_docker_exec',
                    'result':{'status':'completed'}, 'artifacts_complete':True,
                    'artifacts':[{'path':'result.txt'}], 'executor_receipts':[
                        {'surface':'command','exit_code':0,'cleanup_confirmed':True,'network':'none'}]})},
                {'type':'tool_start','name':'read'},
                {'type':'done','status':'completed','text':'SATURN\n'},
            ]
            journal = state / 'main.jsonl'
            journal.write_text(''.join(json.dumps(event)+'\n' for event in events))
            checks, _ = grade(root, plan)
            self.assertTrue(all(checks.values()), checks)
            (root / 'result.txt').write_text('wrong\n')
            checks, _ = grade(root, plan)
            self.assertFalse(checks['exact_output'])
            (root / 'result.txt').write_text('SATURN\n')
            events[1]['result'] = json.dumps({'workspace_scope':'declared_files_docker_exec',
                'result':{'status':'partial'}, 'artifacts_complete':False,
                'artifacts':[], 'executor_receipts':[]})
            journal.write_text(''.join(json.dumps(event)+'\n' for event in events))
            checks, _ = grade(root, plan)
            self.assertFalse(checks['scoped_child_completed'])
            self.assertFalse(checks['declared_publication'])
            self.assertFalse(checks['docker_command_confirmed'])


if __name__ == '__main__':
    unittest.main()
