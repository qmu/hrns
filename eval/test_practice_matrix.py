import unittest

from hard_tasks import fingerprint
from practice_tasks import PRACTICE, practice_task
from run_practice_matrix import validate, view


def base(cells):
    return dict(kind="practice_matrix_v1", reasoning_effort="low", verbosity="low", cells=cells,
                task_sha256={task["id"]: fingerprint(task) for task in PRACTICE}, codex_catalogs={})


class MatrixTests(unittest.TestCase):
    def test_rejects_unregistered_model_and_hrns_envelope_changes(self):
        cell = dict(frontend="hrns", model="gpt-5.5", scenario="practice-shelf-issue-fix",
                    max_requests=12, token_threshold=48000, wall_seconds=180)
        with self.assertRaisesRegex(ValueError, "model"):
            validate(base([cell]))
        with self.assertRaisesRegex(ValueError, "envelope"):
            validate(base([dict(cell, model="gpt-6.1-sol", token_threshold=96000)]))
        with self.assertRaisesRegex(ValueError, "envelope"):
            validate(base([dict(cell, model="gpt-6.1-sol", scenario="practice-shelf-interrupt-redirect")]))

    def test_codex_needs_a_catalog_per_model(self):
        cell = dict(frontend="codex", model="gpt-6-astra", scenario="practice-shelf-issue-fix", max_requests=12,
                    token_threshold=200000, wall_seconds=600, candidate_memory_mib=1024, candidate_pids=128,
                    gateway_timeout_seconds=120)
        with self.assertRaisesRegex(ValueError, "catalog"):
            validate(base([cell]))

    def test_view_switches_model_and_catalog(self):
        plan = dict(model="x", codex_catalog="old", codex_catalogs={"gpt-6-astra": dict(path="astra.json")})
        self.assertEqual(view(plan, dict(model="gpt-6-astra"))["codex_catalog"], "astra.json")
        self.assertEqual(view(plan, dict(model="gpt-6-luna"))["codex_catalog"], "old")
        self.assertEqual(practice_task("practice-tally-issue-fix")["language"], "rust")


if __name__ == "__main__":
    unittest.main()


class HardScenarioTests(unittest.TestCase):
    def test_oracle_counterexamples_differ_and_decoys_are_marked(self):
        import practice_hard
        self.assertTrue(all(practice_hard.oracle_counterexamples().values()))
        for identifier in practice_hard.HARD_IDS:
            task = practice_task(identifier)
            decisions = [text for name, text in task["files"].items() if name.startswith("docs/decisions/")]
            self.assertTrue(any("Status: accepted" in text for text in decisions))
            self.assertTrue(any("Status: rejected" in text or "Status: proposed" in text for text in decisions))
            self.assertEqual(task["family"], "hard-spec")


class ContinuationTests(unittest.TestCase):
    def test_provider_loss_continues_only_with_clean_state_and_available_account(self):
        import run_practice_matrix as matrix
        from run_child_development import controller_timeout
        loss = dict(error_type=None, last_provider_error_kind="transport", controller_cleanup_confirmed=True,
                    workspace_cleanup_confirmed=True, invocations=[])
        original = matrix.provider_available
        try:
            matrix.provider_available = lambda: True
            self.assertTrue(matrix.may_continue(loss, False))
            self.assertFalse(matrix.may_continue(dict(loss, error_type="RuntimeError"), False))
            self.assertFalse(matrix.may_continue(dict(loss, last_provider_error_kind="usage_pause"), False))
            self.assertFalse(matrix.may_continue(dict(loss, workspace_cleanup_confirmed=False), False))
            self.assertFalse(matrix.may_continue(dict(loss, invocations=[dict(candidate_oom_killed=True)]), False))
            self.assertFalse(matrix.may_continue(dict(loss, invocations=[dict()]), False))
            matrix.provider_available = lambda: False
            self.assertFalse(matrix.may_continue(loss, False))
            self.assertTrue(matrix.may_continue(loss, True))
        finally:
            matrix.provider_available = original
        self.assertEqual(controller_timeout({}), 30)
        self.assertEqual(controller_timeout({"controller_timeout_seconds": 120}), 120)
        with self.assertRaises(ValueError):
            controller_timeout({"controller_timeout_seconds": 301})
        with self.assertRaises(ValueError):
            controller_timeout({"controller_timeout_seconds": "30"})


class WorkerWaitTests(unittest.TestCase):
    def test_worker_waits_longer_than_the_registered_controller(self):
        from run_child_development import worker_wait
        self.assertEqual(worker_wait({}), {})
        self.assertEqual(worker_wait({"controller_timeout_seconds": 120}), {"http_timeout_secs": 130})
        self.assertEqual(worker_wait({"controller_timeout_seconds": 300}), {"http_timeout_secs": 300})


class RealisticScenarioTests(unittest.TestCase):
    def test_closures_scenario_counterexamples_differ(self):
        import practice_xl
        self.assertTrue(all(practice_xl.differs().values()))
        task = practice_task("practice-shelf-xl-closures")
        self.assertEqual(task["family"], "realistic-feature")
        self.assertIn("data/closures.json", task["files"])
        self.assertNotIn("src/calendar.cjs", task["files"])


class WorkerPluginTests(unittest.TestCase):
    def test_registered_plugins_are_hash_checked(self):
        import hashlib
        from pathlib import Path
        from run_child_development import worker_plugins
        path = Path(__file__).resolve().parents[1] / "recipes/budget_finisher.lua"
        sha = hashlib.sha256(path.read_bytes()).hexdigest()
        self.assertEqual(worker_plugins({}), [])
        self.assertIn("budget_finisher", worker_plugins({"worker_plugins": {"budget_finisher": sha}})[0])
        with self.assertRaises(ValueError):
            worker_plugins({"worker_plugins": {"budget_finisher": "0" * 64}})
        with self.assertRaises(ValueError):
            worker_plugins({"worker_plugins": {"../x": sha}})


class InvoiceScenarioTests(unittest.TestCase):
    def test_invoice_scenario_shape(self):
        import practice_xl
        self.assertTrue(all(practice_xl.invoice_differs().values()))
        task = practice_task("practice-tally-xl-invoice")
        self.assertIn("data/rates.txt", task["files"])
        self.assertNotIn("src/invoice.rs", task["files"])
        self.assertIn("src/invoice.rs", task["reference_files"])


class NativeAccountAdmissionTests(unittest.TestCase):
    def test_status_uses_selected_native_controller_and_rejects_failed_or_invalid_summary(self):
        import json
        from types import SimpleNamespace
        from unittest.mock import patch
        from run_practice_matrix import provider_available
        status=dict(signed_in=True,inference_scope=True,usage_paused=False,reauthentication_required=False)
        for code,body,expected in [(0,status,True),(1,status,False),(0,[],False),
                                  (0,dict(status,usage_paused=True),False),
                                  (0,dict(status,reauthentication_required=True),False)]:
            with self.subTest(code=code,body=body), patch('run_practice_matrix.subprocess.run',
                return_value=SimpleNamespace(returncode=code,stdout=json.dumps(body))) as run:
                self.assertEqual(provider_available('/frozen/hrns-control'),expected)
                self.assertEqual(run.call_args.args[0],['/frozen/hrns-control','status'])
