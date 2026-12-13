"""Offline native Full completion controls for unfinished interactive plans."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

BIN = Path(__file__).resolve().parents[1] / 'target/debug/hrns'


def plan_call(arguments, name):
    return {'role': 'assistant', 'tool_calls': [{'id': name, 'type': 'function',
        'function': {'name': 'plan', 'arguments': json.dumps(arguments)}}]}


class PartialPlanFinishTests(unittest.TestCase):
    def run_fixture(self, responses):
        with tempfile.TemporaryDirectory(prefix='hrns-partial-plan-', dir='/tmp') as tmp:
            base = Path(tmp)
            root = base / 'workspace'
            root.mkdir()
            fixture = base / 'fixture.json'
            fixture.write_text(json.dumps(responses))
            result = subprocess.run([str(BIN), '--preset', 'full', '--root', str(root),
                '--fixture', str(fixture), '-p', 'Complete the task'],
                capture_output=True, text=True, timeout=15)
            events = [json.loads(line) for line in (root / '.hrns/main.jsonl').read_text().splitlines()]
            return result, events

    def test_success_statuses_preserve_completion_and_unfinished_plan_gates(self):
        for status in ['completed', 'done']:
            with self.subTest(status=status):
                result, events = self.run_fixture([
                    plan_call({'finish': 'Verified.', 'finish_status': status}, 'finish')])
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual([e['status'] for e in events if e['type']=='done'], ['completed'])
                result, events = self.run_fixture([
                    plan_call({'items': [{'id':'work','description':'Unfinished work','status':'in_progress'}]}, 'start'),
                    plan_call({'finish':'Premature.', 'finish_status':status}, 'premature'),
                    plan_call({'items':[{'id':'work','description':'Unfinished work','status':'done','evidence':'Observed result'}],
                               'finish':'Verified.', 'finish_status':status}, 'finish')])
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertTrue(any(e['type']=='finish_deferred' for e in events))
                self.assertEqual([e['status'] for e in events if e['type']=='done'], ['completed'])

    def test_explicit_success_cannot_bypass_unchecked_source(self):
        for status in ['completed', 'done']:
            with self.subTest(status=status):
                write={'role':'assistant','tool_calls':[{'id':'write','type':'function',
                    'function':{'name':'write','arguments':json.dumps({'path':'main.rs','content':'fn main() {}\n'})}}]}
                finish=plan_call({'finish':'Unchecked.', 'finish_status':status}, 'finish')
                result, events=self.run_fixture([write, finish, finish])
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual([e['status'] for e in events if e['type']=='done'], ['partial'])

    def test_explicit_partial_keeps_plan_and_returns_truthful_status(self):
        result, events = self.run_fixture([
            plan_call({'items': [{'id': 'edit', 'description': 'Edit source',
                                  'status': 'in_progress'}]}, 'start'),
            plan_call({'finish': 'No source was edited; continue later.',
                       'finish_status': 'partial'}, 'partial'),
            plan_call({'finish': 'No source was edited; continue later.',
                       'finish_status': 'partial'}, 'partial-again')])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), '[partial] No source was edited; continue later.')
        self.assertEqual([event['status'] for event in events if event['type'] == 'plan_incomplete'],
                         ['partial'])
        done = [event for event in events if event['type'] == 'done']
        self.assertEqual(len(done), 1)
        self.assertEqual(done[0]['status'], 'partial')
        # The first explicit partial asks once to continue; the second is accepted.
        self.assertEqual(sum(event['type'] == 'finish_deferred' for event in events), 1)

    def test_unqualified_finish_still_defers_until_plan_is_done(self):
        result, events = self.run_fixture([
            plan_call({'items': [{'id': 'edit', 'description': 'Edit source',
                                  'status': 'in_progress'}]}, 'start'),
            plan_call({'finish': 'Finished.'}, 'premature'),
            plan_call({'items': [{'id': 'edit', 'description': 'Edit source',
                                  'status': 'done', 'evidence': 'Fixture completion'}],
                       'finish': 'Finished after the plan update.'}, 'complete')])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), 'Finished after the plan update.')
        self.assertEqual(sum(event['type'] == 'finish_deferred' for event in events), 1)
        self.assertEqual([event['status'] for event in events if event['type'] == 'done'],
                         ['completed'])


if __name__ == '__main__':
    unittest.main()
