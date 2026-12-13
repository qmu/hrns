import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import run_l3_campaign as l3
from l3_campaign import pool_hash


class RunnerTests(unittest.TestCase):
    def test_clef_parent_revises_and_held_out_stays_hidden(self):
        held = ["practice-tally-hard-billing", "practice-shelf-xl-closures"]
        base = dict(resource_level=1, worker_limits=l3.LADDER[1], lua_modules=[], settings={},
                    capabilities=dict(write=True, exec=True), network="none", max_requests=12, max_total_tokens=48000,
                    credentials="controller")
        plan = dict(training=["practice-shelf-issue-fix"], held_out=held, held_out_sha256=pool_hash(held), rounds=1,
                    base_clone=base, margin=0.4, allowed_plugins={"budget_finisher": "0" * 64}, parent_decision=dict(url="x", token_file="x"))

        def fake_run(view, task, directory):
            good = bool(view["worker_plugins"])
            run = dict(task=task["id"], quality_decision="pass" if good else "fail", budget=dict(tokens=100), real_model_requests=3,
                       worker=dict(transport=dict(task_result=dict(status="completed" if good else "partial", handoff="h",
                                                                   usage=dict(requests=3, tokens=100), effects=[]))))
            return run, True

        report_path = Path(tempfile.mkdtemp()) / "r.json"
        with patch.object(l3, "run_single", fake_run), \
             patch.object(l3, "clef", lambda plan, state, q, options: (dict(choice="add_recipes", confidence=0.6), {})), \
             patch.object(l3, "worker_plugins", lambda view: []):
            report = dict(runs=[], decisions=[])
            seen = []

            def execute(clone, task_id):
                run, _ = fake_run(dict(plan, worker_plugins={n: 1 for n in clone["lua_modules"]}), dict(id=task_id), None)
                return dict(observable=l3.observable(run), grade=run["quality_decision"])

            from l3_campaign import Campaign
            def parent(clone, observations):
                seen.append(observations)
                answer, _ = l3.clef(plan, {}, "q", l3.REVISIONS)
                return {"lua_modules": sorted(plan["allowed_plugins"])} if answer["choice"] == "add_recipes" else {}
            result = Campaign(plan, parent, execute, lambda clone: True).run()
        self.assertEqual(result["outcome"], "improved")
        self.assertFalse(any(task in json.dumps(seen) for task in held))
        self.assertEqual(result["rounds"][-1]["clone"]["lua_modules"], ["budget_finisher"])

    def test_observable_has_no_grade(self):
        run = dict(task="t", quality_decision="pass", worker=dict(transport=dict(task_result=dict(status="completed", usage={}, effects=[]))))
        self.assertNotIn("pass", json.dumps(l3.observable(run)))


if __name__ == "__main__":
    unittest.main()
