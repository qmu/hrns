import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

from development import TASKS, materialize
from scenarios import budget_evidence, compaction_evidence, journal_events, publish_contract, run_stages, stage_prompt, terminal_outcome


class ScenarioTests(unittest.TestCase):
    def test_budget_diagnosis_requires_controlled_error_and_tracks_overshoot(self):
        self.assertEqual(terminal_outcome(1, "hrns: model token budget exhausted"), "budget_exhausted")
        self.assertEqual(terminal_outcome(1, '[main] {"text":"model token budget exhausted"}'), "crash")
        self.assertEqual(terminal_outcome(0, "hrns: model token budget exhausted"), "completed")
        record = {"policy": {"max_tokens": 80000, "max_requests": 24},
                  "tokens": 80446, "requests": 13, "estimated": False}
        self.assertEqual(budget_evidence(record)["terminal_token_overshoot"], 446)
        self.assertFalse(budget_evidence(record)["request_limit_exceeded"])
        record["estimated"] = True
        self.assertIsNone(budget_evidence(record)["terminal_token_overshoot"])

    def setUp(self):
        self.task = next(task for task in TASKS if task["stratum"] == "longcontext")

    def test_bounded_deterministic_prompts_and_ordered_cumulative_contracts(self):
        prompts = [stage_prompt(self.task, i) for i in range(3)]
        for i, prompt in enumerate(prompts):
            self.assertGreaterEqual(len(prompt.encode()), 20 * 1024)
            self.assertLessEqual(len(prompt.encode()), 24 * 1024)
            self.assertIn(self.task["stages"][i], prompt)
            self.assertEqual(prompt, stage_prompt(self.task, i))
        self.assertNotIn(self.task["stages"][1], prompts[0])

    def test_stage_failure_stops_later_stages_and_keeps_shared_deadline(self):
        with tempfile.TemporaryDirectory() as root:
            materialize(self.task, root, stage=0)
            calls = []
            def invoke(prompt, stage, remaining):
                calls.append((stage, remaining))
                return {"outcome": "completed" if stage == 0 else "crash", "exit_code": stage}
            result = run_stages(self.task, root, invoke, time.monotonic() + 30)
            self.assertEqual(result["outcome"], "crash")
            self.assertEqual(result["stages_completed"], 1)
            self.assertEqual([stage for stage, _ in calls], [0, 1])
            self.assertLessEqual(calls[1][1], calls[0][1])

    def test_stage_progress_preserves_completed_work_when_invoke_raises(self):
        with tempfile.TemporaryDirectory() as root:
            materialize(self.task, root, stage=0)
            snapshots = []
            def invoke(prompt, stage, remaining):
                if stage == 1:
                    raise RuntimeError('synthetic interrupted client')
                return dict(outcome='completed', exit_code=0)
            with self.assertRaises(RuntimeError):
                run_stages(self.task, root, invoke, time.monotonic()+30,
                           on_progress=snapshots.append)
            self.assertEqual(snapshots[0]['stages'], [])
            self.assertEqual(snapshots[-1]['active_stage'], 1)
            self.assertEqual(snapshots[-1]['stages_completed'], 1)
            self.assertEqual(snapshots[-1]['outcome'], 'in_progress')
            self.assertEqual(len(snapshots[-1]['stages']), 1)
            self.assertNotIn('Historical archive', json.dumps(snapshots))

    def test_progress_write_failure_prevents_model_invocation(self):
        with tempfile.TemporaryDirectory() as root:
            materialize(self.task, root, stage=0)
            original = (Path(root)/'README.md').read_bytes()
            calls = []
            def save(value):
                raise OSError('synthetic storage failure')
            with self.assertRaises(OSError):
                run_stages(self.task, root, lambda *args: calls.append(args), time.monotonic()+30,
                           on_progress=save)
            self.assertEqual(calls, [])
            self.assertEqual((Path(root)/'README.md').read_bytes(), original)

    def test_terminal_stage_progress_does_not_count_a_failed_stage(self):
        with tempfile.TemporaryDirectory() as root:
            materialize(self.task, root, stage=0)
            snapshots = []
            result = run_stages(self.task, root,
                lambda prompt, stage, remaining: dict(outcome='completed' if stage==0 else 'budget_exhausted'),
                time.monotonic()+30, on_progress=snapshots.append)
            self.assertEqual(snapshots[-1], result)
            self.assertEqual(result['stages_completed'], 1)
            self.assertIsNone(result['active_stage'])
            self.assertEqual(result['outcome'], 'budget_exhausted')

    def test_expired_preparation_does_not_start_another_client(self):
        with tempfile.TemporaryDirectory() as root:
            materialize(self.task, root, stage=0)
            calls, snapshots = [], []
            with patch('scenarios.time.monotonic', side_effect=[0, 2]):
                result = run_stages(self.task, root, lambda *args: calls.append(args), 1,
                                    on_progress=snapshots.append)
            self.assertEqual(calls, [])
            self.assertEqual(result['outcome'], 'timeout')
            self.assertEqual(result['stages_completed'], 0)
            self.assertIsNone(snapshots[-1]['active_stage'])

    def test_contract_publication_rejects_submission_links(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "task"
            root.mkdir()
            outside = Path(directory) / "outside"
            outside.write_text("unchanged")
            (root / "README.md").symlink_to(outside)
            with self.assertRaises(ValueError):
                publish_contract(root, "new requirement")
            self.assertEqual(outside.read_text(), "unchanged")

    def test_partial_journal_is_not_evidence_and_invalid_sizes_do_not_count(self):
        with tempfile.TemporaryDirectory() as root:
            state = Path(root) / ".hrns"
            state.mkdir(mode=0o700)
            path = state / "main.jsonl"
            path.write_text(json.dumps({"type": "compaction", "before_bytes": True, "after_bytes": 1}) +
                            '\n{"type":"compaction","before_bytes":100,"after_bytes":20}')
            self.assertFalse(compaction_evidence(root)["observed"])
            with path.open("a") as stream:
                stream.write("\n")
            self.assertEqual(compaction_evidence(root)["count"], 1)
            self.assertEqual(len(list(journal_events(root))), 2)


@unittest.skipUnless(os.environ.get("HRNS_TEST_BINARY"), "explicit Rust binary required")
class RustStagedTests(unittest.TestCase):
    def test_three_processes_resume_one_session_and_actually_compact(self):
        task = next(task for task in TASKS if task["stratum"] == "longcontext")
        binary = str(Path(os.environ["HRNS_TEST_BINARY"]).resolve())
        with tempfile.TemporaryDirectory(prefix="hrns-stage-", dir="/tmp") as directory:
            root = Path(directory) / "workspace"
            materialize(task, root, stage=0)
            fixture = Path(directory) / "fixture.json"
            fixture.write_text(json.dumps([
                {"role": "assistant", "content": "Retain requirements; inspect source before claiming correctness."},
                {"role": "assistant", "content": "Phase acknowledged."},
            ]))
            progress_path = Path(directory) / 'stages-progress.json'
            def save_progress(value):
                progress_path.write_text(json.dumps(value))
            def invoke(prompt, index, remaining):
                progress = json.loads(progress_path.read_text())
                self.assertEqual(progress['active_stage'], index)
                self.assertEqual(progress['stages_completed'], index)
                result = subprocess.run([binary, "--root", str(root), "--fixture", str(fixture),
                                         "--read-only", "-p", prompt],
                                        capture_output=True, timeout=remaining,
                                        env={"PATH": os.defpath})
                self.assertEqual(result.returncode, 0, result.stderr.decode())
                return {"outcome": "completed", "exit_code": 0}
            result = run_stages(task, root, invoke, time.monotonic() + 30, on_progress=save_progress)
            self.assertEqual(result["stages_completed"], 3)
            self.assertEqual(json.loads(progress_path.read_text()), result)
            self.assertTrue(compaction_evidence(root)["observed"])
            events = list(journal_events(root))
            self.assertEqual(sum(e.get("type") == "user" for e in events), 3)
            self.assertEqual(sum(e.get("type") == "run_start" for e in events), 3)


if __name__ == "__main__":
    unittest.main()
