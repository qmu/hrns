import json
import os
from pathlib import Path
import tempfile
import unittest

from development import TASKS, materialize
from grader import equal, grade, pairs, reject_constant


class GraderTests(unittest.TestCase):
    def test_six_strata_and_scenarios_are_explicit(self):
        from collections import Counter
        self.assertEqual(Counter(task["stratum"] for task in TASKS), {
            "bugfix": 4, "feature": 4, "multifile": 4, "diagnose": 4,
            "longcontext": 4, "recovery": 4,
        })
        for task in TASKS:
            if task["stratum"] == "longcontext":
                self.assertEqual(len(task["stages"]), 3)
                self.assertEqual(task["stages"][-1], task["requirement"])
                self.assertTrue(task["scenario"]["requires_observed_compaction"])
                with tempfile.TemporaryDirectory() as path:
                    materialize(task, path, stage=0)
                    text = (Path(path) / "README.md").read_text()
                    self.assertTrue(text.startswith(task["stages"][0]))
                    self.assertFalse(text.startswith(task["requirement"]))
            if task["stratum"] == "recovery":
                self.assertEqual(task["scenario"]["max_injections"], 1)
                self.assertTrue(task["scenario"]["requires_no_repeated_tool_effect"])

    def test_json_types_and_invalid_output_cannot_forge_verdict(self):
        self.assertFalse(equal([True], [1]))
        self.assertFalse(equal([1], [True]))
        self.assertFalse(equal({"x": 1}, {"x": 1, "y": 2}))
        self.assertTrue(equal([1, {"x": None}], [1.0, {"x": None}]))
        for text in ['{"x":1,"x":2}', '[NaN]', '[Infinity]', '[] passed']:
            with self.subTest(text=text), self.assertRaises(ValueError):
                json.loads(text, object_pairs_hook=pairs, parse_constant=reject_constant)

    def test_only_task_inputs_are_materialized(self):
        self.assertEqual(len({task["id"] for task in TASKS}), len(TASKS))
        for task in TASKS:
            with tempfile.TemporaryDirectory() as path:
                materialize(task, path)
                self.assertEqual({str(p.relative_to(path)) for p in Path(path).rglob('*') if p.is_file()},
                                 set(task["files"]) | {"README.md"})
                self.assertEqual((Path(path) / "solution.cjs").read_text(), task["files"]["solution.cjs"])
                self.assertNotEqual(task["files"], task["reference_files"])


@unittest.skipUnless(os.environ.get("HRNS_GRADER_IMAGE"), "explicit pinned Node grader image required")
class LiveTaskValidationTests(unittest.TestCase):
    def test_original_fails_and_reference_passes_for_every_development_task(self):
        image = os.environ["HRNS_GRADER_IMAGE"]
        docker = os.environ.get("HRNS_DOCKER_TEST_BINARY", "/usr/local/bin/docker")
        for task in TASKS:
            for reference in [False, True]:
                with self.subTest(task=task["id"], reference=reference), \
                     tempfile.TemporaryDirectory(prefix="hrns-grade-", dir="/tmp") as path:
                    materialize(task, path, reference=reference)
                    result = grade(task, path, image, docker)
                    self.assertTrue(result["cleanup_confirmed"], result)
                    self.assertEqual(result["passed"], reference, result)


if __name__ == "__main__":
    unittest.main()
