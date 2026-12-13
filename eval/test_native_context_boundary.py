"""Actual Full CLI native-history boundary and explicit source recovery, offline only."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
BIN = Path(os.environ.get('HRNS_TEST_NATIVE_EXECUTABLE', str(ROOT / 'target/debug/hrns')))


class NativeContextBoundary(unittest.TestCase):
    def test_boundary_preserves_native_history_then_explicit_transition_recovers_source(self):
        self.boundary(False)

    def test_parent_automatic_transition_continues_and_recovers_source_after_restart(self):
        self.boundary(True)

    def test_parent_transition_preserves_goal_context_stop_lifecycle(self):
        self.boundary(True, goal=True)

    def boundary(self, automatic, goal=False):
        with tempfile.TemporaryDirectory(prefix='hrns-context-', dir=os.environ.get('HRNS_CONTEXT_BOUNDARY_TMPDIR', '/tmp')) as temporary:
            base = Path(temporary)
            root = base / 'workspace'; root.mkdir(mode=0o700)
            home = base / 'home'; home.mkdir(mode=0o700)
            config = base / 'config.json'
            config.write_text(json.dumps(dict(context_bytes=65536, tool_output_bytes=2048,
                recoverable_compaction=True, max_requests=8, max_total_tokens=200000)))
            fixture = base / 'fixture.json'
            marker = '雪-RETAIN-ORIGINAL-CONSTRAINT'
            native = dict(type='reasoning', _hrns_anthropic_block=dict(block=dict(
                type='thinking', thinking='Synthetic original thought', signature='synthetic-not-vendor-signed')))
            fixture.write_text(json.dumps([dict(role='assistant', content=('historical detail ' * 1800) + marker,
                _hrns_responses_output=[native])]))
            command = [str(BIN), '--root', str(root), '--preset', 'full', '--config', str(config),
                '--fixture', str(fixture), '--session', 'boundary', '--json', '--no-exec']
            if goal:
                command += ['--plugin', str(ROOT / 'examples/goal.lua')]
            runs = []
            def run(*args):
                result = subprocess.run(command + list(args), capture_output=True, timeout=20,
                    env=dict(PATH='/usr/bin:/bin', HOME=str(home)))
                runs.append(result)
                return result
            first = run('-p', 'Preserve the original constraint and continue the goal.')
            self.assertEqual(first.returncode, 0, first.stderr)
            state_path = root / '.hrns/boundary.json'
            before = json.loads(state_path.read_text())
            original_messages = before['messages']
            settings = json.loads(config.read_text()); settings['context_bytes'] = 32768 if goal else 16384
            config.write_text(json.dumps(settings))
            self.assertTrue(any(m.get('_hrns_responses_output') for m in original_messages))
            fixture.write_text(json.dumps([dict(role='assistant', content='MUST-NOT-BE-CONSUMED')]))
            blocked = run('--continue')
            self.assertNotEqual(blocked.returncode, 0)
            self.assertIn(b'context_boundary_stop', blocked.stdout)
            self.assertNotIn(b'runtime error', blocked.stderr)
            self.assertNotIn(b'MUST-NOT-BE-CONSUMED', blocked.stdout)
            blocked_state = json.loads(state_path.read_text())
            self.assertEqual(blocked_state['last_outcome']['status'], 'partial')
            self.assertEqual(blocked_state['last_outcome']['source'], 'context')
            self.assertEqual(blocked_state['context_stop']['reason_code'], 'native_memory_transition_required')
            if goal:
                self.assertEqual(blocked_state['goal_v1']['status'], 'blocked')
                self.assertEqual(blocked_state['goal_v1']['outcome_source'], 'context')
            # Resume may append current rules/continuation; the original prefix must be exact.
            self.assertEqual(blocked_state['messages'][:len(original_messages)], original_messages)
            fixture.write_text(json.dumps([dict(role='assistant', content='Unverified history: earlier details omitted; task remains open.')]))
            if automatic:
                settings['automatic_native_compaction'] = True
                config.write_text(json.dumps(settings))
                # Exercise the real retention quota before spending a summary call.
                fillers = [root / '.hrns' / f'recall-filler-{i}.txt' for i in range(128)]
                for path in fillers: path.write_bytes(b'')
                fixture.write_text(json.dumps([dict(role='assistant', content='MUST-NOT-SUMMARIZE-WITHOUT-RETENTION')]))
                failed = run('--continue')
                self.assertNotEqual(failed.returncode, 0)
                self.assertIn(b'native_memory_transition_failed', failed.stdout)
                self.assertNotIn(b'MUST-NOT-SUMMARIZE-WITHOUT-RETENTION', failed.stdout)
                failed_state = json.loads(state_path.read_text())
                self.assertEqual(failed_state['messages'][:len(blocked_state['messages'])], blocked_state['messages'])
                self.assertNotIn('native_memory_transition', failed_state)
                for path in fillers: path.unlink()
                fixture.write_text(json.dumps([dict(role='assistant', content='')]))
                failed_summary = run('--continue')
                self.assertNotEqual(failed_summary.returncode, 0)
                self.assertIn(b'native_memory_transition_failed', failed_summary.stdout)
                failed_summary_state = json.loads(state_path.read_text())
                self.assertEqual(failed_summary_state['messages'][:len(failed_state['messages'])], failed_state['messages'])
                fixture.write_text(json.dumps([
                    dict(role='assistant', content='Unverified history: earlier details omitted; task remains open.'),
                    dict(role='assistant', content='Continued after the parent-selected memory transition.')]))
                compacted = run('--continue')
            else:
                compacted = run('--compact')
            self.assertEqual(compacted.returncode, 0, compacted.stderr)
            state = json.loads(state_path.read_text())
            transition = state['native_memory_transition']
            self.assertFalse(transition['signed_continuity'])
            self.assertEqual(transition['reason'], 'parent_automatic_compaction' if automatic else 'explicit_compaction')
            self.assertNotIn('context_stop', state)
            self.assertFalse(any(m.get('_hrns_responses_output') for m in state['messages']))
            self.assertNotIn(marker, json.dumps(state['messages'], ensure_ascii=False))
            self.assertLessEqual(len(json.dumps(state['messages'], ensure_ascii=False, separators=(',', ':')).encode()), settings['context_bytes'])
            source_id = transition['source_id']
            source = next((root / '.hrns').glob(f'recall-*-{source_id}.txt'))
            saved = source.read_bytes()
            self.assertEqual(hashlib.sha256(saved).hexdigest(), source_id)
            self.assertEqual(json.loads(saved)[:len(original_messages)], original_messages)
            self.assertEqual(json.loads(saved)[:len(blocked_state['messages'])], blocked_state['messages'])
            if automatic:
                self.assertEqual(json.loads(saved)[:len(failed_summary_state['messages'])], failed_summary_state['messages'])
            fixture.write_text(json.dumps([
                dict(role='assistant', tool_calls=[dict(id='recover-original', type='function', function=dict(
                    name='history_read', arguments=json.dumps(dict(id=source_id, query=marker))))]),
                dict(role='assistant', content='Original source recovered after process restart.')]))
            recovered = run('-p', 'Look up the retained original constraint without treating it as verified work.')
            self.assertEqual(recovered.returncode, 0, recovered.stderr)
            events = [json.loads(line) for line in (root / '.hrns/boundary.jsonl').read_text().splitlines()]
            compactions = [e for e in events if e.get('type') == 'compaction']
            self.assertTrue(compactions)
            for event in compactions:
                self.assertIs(type(event['summary_body_budget_bytes']), int)
                self.assertGreater(event['summary_body_budget_bytes'], 0)
                self.assertLess(event['summary_body_budget_bytes'], settings['context_bytes'] // 4)
            found = json.loads(next(e['result'] for e in events if e.get('type') == 'tool_end' and e.get('call_id') == 'recover-original'))
            self.assertTrue(found['match_found']); self.assertTrue(found['sha256_verified'])
            self.assertIn(marker, found['content'])
            self.assertEqual(found['content'].encode(), saved[found['byte_offset']:found['next_byte_offset']])
            self.assertLess(len(json.dumps(found).encode()), 2048)
            self.assertEqual(source.read_bytes(), saved)
            records = os.environ.get('HRNS_CONTEXT_BOUNDARY_RECORDS')
            if records:
                out = Path(records) / ('automatic-goal' if goal else 'automatic' if automatic else 'explicit'); out.mkdir(parents=True, exist_ok=False)
                for i, result in enumerate(runs):
                    (out / f'run-{i}.stdout').write_bytes(result.stdout)
                    (out / f'run-{i}.stderr').write_bytes(result.stderr)
                for name, value in [('before', before), ('blocked', blocked_state), ('compacted', state), ('events', events)]:
                    (out / f'{name}.json').write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')
                (out / 'source.json').write_bytes(saved)
                (out / 'config.json').write_bytes(config.read_bytes())
                (out / 'result.json').write_text(json.dumps(dict(status='passed', exit_codes=[r.returncode for r in runs],
                    binary_sha256=hashlib.sha256(BIN.read_bytes()).hexdigest(), source_id=source_id,
                    recovered=found, external_model_requests=0, synthetic_native_metadata=True), ensure_ascii=False, indent=2) + '\n')


if __name__ == '__main__':
    unittest.main()
