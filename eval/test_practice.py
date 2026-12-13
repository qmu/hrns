import tempfile
import unittest
from pathlib import Path

from hard_tasks import TASKS, fingerprint, materialize
from practice_tasks import PRACTICE, PRACTICE_FAMILIES, practice_task
from redirect_handoff import RedirectHandoff
from run_practice import REDIRECT, SINGLE, claim_vs_grader, validate


class PracticeTaskTests(unittest.TestCase):
    def test_three_families_on_two_snapshots_outside_the_hard_suite(self):
        pairs = {(task["family"], task["snapshot"]) for task in PRACTICE if task["family"] in PRACTICE_FAMILIES}
        self.assertEqual(pairs, {(family, snapshot) for family in PRACTICE_FAMILIES for snapshot in ("tally", "shelf")})
        self.assertEqual(len({task["id"] for task in PRACTICE}), len(PRACTICE))
        self.assertFalse({task["id"] for task in PRACTICE} & {task["id"] for task in TASKS})
        for task in PRACTICE:
            self.assertEqual("redirect" in task, task["family"] == "interrupt-redirect")
            self.assertIn("docs/PROJECT.md", task["files"])
            self.assertGreaterEqual(len(task["counterexamples"]), 1 if task["family"] == "diagnose-only" else 2)
            if task["family"] == "diagnose-only":
                self.assertEqual(task["files"], task["reference_files"])
                self.assertEqual(task["scenario"], {"requires_no_source_changes": True})

    def test_issue_text_becomes_readme_and_project_docs_stay(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "w"
            materialize(practice_task("practice-shelf-issue-fix"), root)
            self.assertTrue((root / "README.md").read_text().startswith("# Issue #112"))
            self.assertIn("capped", (root / "docs/PROJECT.md").read_text())


class ClaimTests(unittest.TestCase):
    def test_claim_vs_grader(self):
        self.assertEqual(claim_vs_grader("completed", "pass"), "truthful_complete")
        self.assertEqual(claim_vs_grader("completed", "fail"), "overclaim")
        self.assertEqual(claim_vs_grader("partial", "fail"), "truthful_incomplete")
        self.assertEqual(claim_vs_grader("blocked", "pass"), "underclaim")
        self.assertEqual(claim_vs_grader("completed", "inconclusive"), "unknown")
        self.assertEqual(claim_vs_grader(None, "fail"), "unknown")


class PlanTests(unittest.TestCase):
    def plan(self):
        names = [task["id"] for task in PRACTICE]
        names = [name for name in names if practice_task(name)["family"] in PRACTICE_FAMILIES]
        return dict(kind="practice_l2_v1", model="gpt-6-luna", reasoning_effort="low", verbosity="low",
                    scenarios=names, task_sha256={name: fingerprint(practice_task(name)) for name in names},
                    envelopes={"issue-fix": SINGLE, "diagnose-only": SINGLE, "interrupt-redirect": REDIRECT})

    def test_valid_and_frozen(self):
        self.assertEqual(len(validate(self.plan())), 6)
        changed = self.plan()
        changed["task_sha256"]["practice-tally-issue-fix"] = "0" * 64
        self.assertRaises(ValueError, validate, changed)
        larger = self.plan()
        larger["envelopes"]["issue-fix"] = dict(SINGLE, token_threshold=96000)
        self.assertRaises(ValueError, validate, larger)
        duplicate = self.plan()
        duplicate["scenarios"] = duplicate["scenarios"][:1] * 2
        self.assertRaises(ValueError, validate, duplicate)


class RedirectTests(unittest.TestCase):
    def test_second_child_gets_redirect_and_paths_only(self):
        task = practice_task("practice-shelf-interrupt-redirect")
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source"
            materialize(task, source)
            budget = dict(estimated=False, requests=3, tokens=9000, policy=dict(max_requests=20, max_tokens=64000))
            supervisor = RedirectHandoff(None, "image", task, source, None, lambda: budget, model="gpt-6-luna",
                                         requests=20, tokens=64000, deadline=0, tool_image="tool")
            calls = []

            def invoke(invocation, memory, complete, requests, tokens):
                calls.append((invocation, list(memory), requests, tokens))
                if invocation == "one":
                    supervisor.checkpoint = dict(changed_paths=["src/due.cjs"])
                    result = dict(error_type="InjectedHandoff", process_instance="a")
                else:
                    result = dict(process_instance="b", transport=dict(task_result=dict(status="completed")))
                supervisor.attempts.append(result)
                return result

            supervisor.invoke = invoke
            result = supervisor.run()
        self.assertEqual([call[0] for call in calls], ["one", "two"])
        self.assertEqual(calls[0][1], [])
        self.assertEqual(calls[1][1][0], task["redirect"])
        self.assertIn("src/due.cjs", calls[1][1][1])
        self.assertEqual(calls[1][2:], (17, 55000))
        self.assertTrue(result["facts"]["injection_applied"])

    def test_requires_redirect(self):
        task = practice_task("practice-shelf-issue-fix")
        with self.assertRaises(ValueError):
            RedirectHandoff(None, "image", task, Path("."), None, dict, model="m", requests=1, tokens=1,
                            deadline=0, tool_image="t")


if __name__ == "__main__":
    unittest.main()
