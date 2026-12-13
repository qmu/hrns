import unittest
from unittest.mock import patch
from qualify_repeated_native_cells import outcome_status

class Outcomes(unittest.TestCase):
    def test_inconclusive_setup_is_not_a_known_task_rejection(self):
        with patch('qualify_repeated_native_cells.uncertain',return_value=False):
            self.assertEqual(outcome_status(dict(status='inconclusive',error_type='ValueError')),'inconclusive')
            self.assertEqual(outcome_status(dict(status='unexpected')),'inconclusive')
            self.assertEqual(outcome_status(dict(status='unaccepted')),'rejected')
            self.assertEqual(outcome_status(dict(status='accepted')),'accepted')
    def test_setup_error_mapping_stops_the_finite_campaign_after_one_cell(self):
        import tempfile
        from pathlib import Path
        from repeated_campaign import run
        order=[dict(task='frame-repair',client=c,repeat=1) for c in ['hrns','pi','opencode','codex']]
        calls=[]
        def execute(slot,directory):
            calls.append(slot)
            with patch('qualify_repeated_native_cells.uncertain',return_value=False):
                status=outcome_status(dict(status='inconclusive',error_type='ValueError'))
            return dict(slot,status=status,known_tokens=150,unresolved_reserved_tokens=0)
        with tempfile.TemporaryDirectory() as tmp:
            report=run(order,Path(tmp)/'new',verify=lambda:True,execute=execute)
        self.assertEqual(len(calls),1)
        self.assertEqual(sum(r['status']=='unexercised' for r in report['rows']),3)
        self.assertEqual(report['totals']['hrns']['known_tokens'],150)

    def test_uncertain_cleanup_overrides_known_task_result(self):
        with patch('qualify_repeated_native_cells.uncertain',return_value=True):
            self.assertEqual(outcome_status(dict(status='accepted')),'inconclusive')
            self.assertEqual(outcome_status(dict(status='unaccepted')),'inconclusive')

if __name__=='__main__':unittest.main()
