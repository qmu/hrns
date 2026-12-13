import json
from pathlib import Path
import tempfile
import unittest

from native_agent_queue_watch import observe, recorded_reports, snapshot


class AgentQueueWatchTests(unittest.TestCase):
    def test_tracks_model_chosen_ids_and_all_followups(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            queue, journal = root / "queue.record", root / "main.jsonl"
            queue.write_text(json.dumps({"jobs": [
                {"id": "agent-first", "status": "returned", "session": "queue-a"},
                {"id": "agent-second", "status": "running", "session": "queue-b"}]}))
            journal.write_text(json.dumps({"type": "tui_queue_followup_start", "ids": ["agent-first"]}) + "\n")
            state = snapshot(queue, journal)
            self.assertEqual(state["pending"], ["agent-second"])
            self.assertEqual(state["jobs"][1]["session"], "queue-b")
            self.assertEqual(state["followups"][0]["ids"], ["agent-first"])

    def test_missing_record_is_not_a_completed_job(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            state = snapshot(root / "absent", root / "absent-journal")
            self.assertEqual(state["jobs"], [])

    def test_foreground_journal_is_seen_before_parent_queue_exists(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            journal = root / "main.jsonl"
            journal.write_text(json.dumps({"type": "user", "text": "plan work"}) + "\n")
            state = snapshot(root / "absent", journal)
            self.assertEqual(state["jobs"], [])
            self.assertEqual(state["events"][0]["type"], "user")

    def test_observe_accepts_multiple_terminal_jobs_after_final_followup(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            queue, journal = root / "queue.record", root / "main.jsonl"
            queue.write_text(json.dumps({"jobs": [
                {"id": "chosen-a", "status": "failed"},
                {"id": "chosen-b", "status": "returned"}]}))
            events = [
                {"type": "tool_end", "name": "queue_pipeline", "is_error": False},
                {"type": "tui_queue_followup_start", "ids": ["chosen-a"]},
                {"type": "tool_end", "name": "queue_job", "is_error": False},
                {"type": "tui_queue_followup_start", "ids": ["chosen-b"]},
                {"type": "done"},
            ]
            journal.write_text("".join(json.dumps(event) + "\n" for event in events))
            state = observe(queue, journal, lambda: None, lambda: True,
                            settle_seconds=0, wall_timeout=1)
            self.assertEqual([job["id"] for job in state["jobs"]], ["chosen-a", "chosen-b"])

    def test_report_selection_uses_saved_path_and_session(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "runs" / "work-queue-abc-1" / "report.json"
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps({"kind": "native_pipeline_v1",
                                        "run": "runs/work-queue-abc-1", "status": "failed"}))
            jobs = [{"id": "model-choice", "session": "queue-abc",
                     "pipeline_reports": ["runs/work-queue-abc-1/report.json"]}]
            selected = recorded_reports(root, jobs, "pipeline_reports")
            self.assertEqual(selected[0]["job_id"], "model-choice")
            self.assertEqual(selected[0]["report"]["status"], "failed")
            jobs[0]["session"] = "queue-other"
            with self.assertRaisesRegex(ValueError, "different parent session"):
                recorded_reports(root, jobs, "pipeline_reports")
            jobs[0]["pipeline_reports"] = ["../outside/report.json"]
            with self.assertRaisesRegex(ValueError, "invalid recorded report path"):
                recorded_reports(root, jobs, "pipeline_reports")


if __name__ == "__main__":
    unittest.main()
