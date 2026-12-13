import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import run_four_client_coding_pilot as pilot


class PilotStopTests(unittest.TestCase):
    def execute(self, uncertain, statuses):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary); plan = base / 'plan.json'
            plan.write_text(json.dumps(dict(max_output=4096, reservation_output=128000)))
            results = [dict(status=s) for s in statuses]
            with patch.object(pilot, 'validate'), patch.object(pilot, 'cell', side_effect=results) as cell, patch.object(pilot, 'uncertain', side_effect=uncertain):
                completed = pilot.run(plan, base / 'output')
            retained = json.loads((base / 'output/result.json').read_text())
            return completed, retained, cell.call_args_list

    def test_uncertain_cost_stops_without_retry_and_retains_unexercised_cells(self):
        complete, retained, calls = self.execute([False, True], ['unaccepted', 'inconclusive'])
        self.assertFalse(complete)
        self.assertEqual(len(calls), 2)
        self.assertEqual(retained['results'], [dict(status='unaccepted'), dict(status='inconclusive')])
        self.assertEqual(retained['unexercised'], pilot.ORDER[2:])

    def test_known_task_failure_continues_once_per_registered_cell(self):
        complete, retained, calls = self.execute([False] * 8, ['unaccepted'] + ['accepted'] * 7)
        self.assertFalse(complete)
        self.assertEqual(len(calls), 8)
        self.assertEqual(retained['unexercised'], [])
        self.assertEqual([[c.args[3], c.args[4]] for c in calls], pilot.ORDER)
        self.assertEqual(len({c.kwargs['run_id'] for c in calls}), 8)
        self.assertEqual(len({c.args[2] for c in calls}), 1)
        self.assertTrue(all(c.args[0]['reservation_output'] == 128000 for c in calls))
        self.assertTrue(all(c.kwargs['minimum_tests'] == 2 for c in calls))
