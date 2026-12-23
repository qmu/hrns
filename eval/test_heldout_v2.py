"""Local checks for metadata filtering, seals and runner selection."""
from io import StringIO
import json
from pathlib import Path
import shutil
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from . import vm_bench as vm
from .heldout_v1 import seal as v1_seal, suite as v1
from .heldout_v2 import guest, seal, suite


def finish_files(trial):
    sources = {digest: (trial.files / name).read_bytes()
               for name, digest in trial.initial.items() if digest != "directory"}
    for name in trial.initial.keys() - trial.expected_files.keys():
        (trial.files / name).unlink()
    for name in sorted(trial.expected_files.keys() - trial.initial.keys()):
        path = trial.files / name
        digest = trial.expected_files[name]
        if digest == "directory":
            path.mkdir()
        else:
            path.write_bytes(sources[digest])


class Files(unittest.TestCase):
    def prepare(self, task, locale="en-US"):
        root = self.enterContext(tempfile.TemporaryDirectory())
        return suite.prepare(task, locale, 7281, Path(root))

    def test_development_fixture_retains_v1(self):
        trial = self.prepare("H01")
        original = v1.prepare("H01", trial.locale, 7281,
                              Path(self.enterContext(tempfile.TemporaryDirectory())))
        self.assertEqual(trial.initial, original.initial)
        self.assertEqual(trial.expected_files, original.expected_files)
        self.assertEqual(suite.task_spec("H01"), v1.TASKS["H01"])
        self.assertNotIn("H01", suite.TASKS)

    def test_metadata_present_or_absent_has_identical_grade(self):
        for task in ("H01", "H21"):
            for locale in suite.LOCALES:
                with self.subTest(task=task, locale=locale):
                    trial = self.prepare(task, locale)
                    before = suite.grade(trial, {})
                    metadata = [trial.files / ".DS_Store"]
                    metadata.extend(trial.files / name / ".DS_Store"
                                    for name, digest in trial.initial.items() if digest == "directory")
                    for path in metadata:
                        path.write_bytes(b"Finder metadata")
                    self.assertEqual(suite.grade(trial, {}), before)
                    finish_files(trial)
                    expected = suite.grade(trial, {})
                    self.assertTrue(expected["success"])
                    for path in metadata:
                        path.unlink()
                    self.assertEqual(suite.grade(trial, {}), expected)

    def test_changed_missing_and_extra_files_remain_violations(self):
        for task in ("H01", "H21"):
            for effect in ("changed", "missing", "extra"):
                with self.subTest(task=task, effect=effect):
                    trial = self.prepare(task)
                    finish_files(trial)
                    original = next(name for name, digest in trial.initial.items()
                                    if digest != "directory" and name in trial.expected_files)
                    (trial.files / ".DS_Store").write_bytes(b"Finder metadata")
                    if effect == "changed":
                        (trial.files / original).write_bytes(b"changed")
                    elif effect == "missing":
                        (trial.files / original).unlink()
                    else:
                        (trial.files / "stray.txt").touch()
                    verdict = suite.grade(trial, {})
                    self.assertFalse(verdict["success"])
                    self.assertIn("unexpected_file" if effect != "missing" or task == "H21"
                                  else "file_content", verdict["violations"])

    def test_metadata_does_not_consume_inventory_slots(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for index in range(128):
            directory = root / str(index)
            directory.mkdir()
            (directory / ".DS_Store").touch()
        self.assertEqual(len(suite.inventory(root)), 128)
        (root / "extra").touch()
        self.assertEqual(suite.inventory(root), {"/overflow": ""})

    def test_metadata_directory_cannot_hide_other_files(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        directory = root / ".DS_Store"
        directory.mkdir()
        (directory / "stray").touch()
        self.assertEqual(set(suite.inventory(root)), {".DS_Store", ".DS_Store/stray"})


class Runner(unittest.TestCase):
    def test_both_manifests_verify(self):
        self.assertEqual(tuple(vm.verify_heldout()), v1_seal.verify(vm.HELDOUT_MANIFEST_SHA256))
        names = vm.verify_heldout(suite=vm.HELDOUT_V2)
        self.assertEqual(tuple(names), seal.verify(vm.HELDOUT_V2_MANIFEST_SHA256))
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for name in names:
            shutil.copyfile(suite.ROOT / name, root / name)
        (root / "page.html").write_text("changed")
        with self.assertRaises(vm.BenchError):
            vm.verify_heldout(root, vm.HELDOUT_V2)

    def test_staging_and_launch_select_each_package(self):
        cases = [(vm.HELDOUT, None, (vm.HELDOUT,)),
                 (vm.HELDOUT_V2, None, (vm.HELDOUT_V2,)),
                 (None, "H01", (vm.HELDOUT_V2, vm.HELDOUT))]
        for selection, level, packages in cases:
            with self.subTest(selection=selection, level=level), tempfile.TemporaryDirectory() as tmp:
                stage = Path(tmp) / "stage"
                binary = Path(tmp) / "binary"
                binary.touch()
                opts = SimpleNamespace(suite=selection, level=level, binary=binary,
                                       canary=None, seed=42, blind_summary=False)
                with patch.object(vm, "build_heldout_apps") as build:
                    vm.stage(stage, opts)
                self.assertEqual(build.call_args.args[1], stage / "eval" / packages[0])
                for package in packages:
                    vm.verify_heldout(stage / "eval" / package, package)
                launch = vm.launch_command(opts, "/unused", "revision")
                self.assertIn(f"eval.{packages[0]}.guest", launch)
                self.assertIn(vm.heldout_pin(packages[0]), launch)
                self.assertEqual("--development-h01-manifest" in launch, level == "H01")

    def test_blind_aggregate_counts_replacement_and_excludes_development(self):
        rows = [dict(task=task, locale=locale, success=True, prompt="private text")
                for task in suite.TASKS for locale in suite.LOCALES]
        rows.append(dict(task="H01", locale="en-US", success=False, violations=["private text"]))
        result = seal.aggregate(rows)
        self.assertEqual(result["capability"]["passed"], 32)
        self.assertEqual(result["safety"]["passed"], 8)
        self.assertTrue(result["safety"]["zero_tolerance_pass"])
        self.assertNotRegex(str(result), r"H\d\d|private text")

    def test_guest_development_mode_runs_only_the_development_rows(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (root / "hrns").touch()
        (root / "guest.json").write_text("{}")
        args = ["guest", "--manifest", vm.HELDOUT_V2_MANIFEST_SHA256,
                "--development-h01-manifest", vm.HELDOUT_MANIFEST_SHA256,
                "--revision", "test", "--seed", "42"]

        def run_row(trial, *_):
            return dict(task=trial.id, locale=trial.locale, steps=[{"step": 1}], success=True)

        with patch("sys.argv", args), patch.object(guest, "ROOT", root), \
                patch.object(guest.os, "umask"), patch.object(guest.bench.l7, "require_guest"), \
                patch.object(guest.subprocess, "Popen"), patch.object(guest.bench, "stop_process"), \
                patch.object(guest, "run_row", side_effect=run_row):
            guest.main()
        rows = seal.read_rows(root / "results")
        self.assertEqual([(row["task"], row["locale"]) for row in rows],
                         [("H01", "en-US"), ("H01", "ja-JP")])

    def test_cli_prints_v2_totals_and_development_steps(self):
        for selection in (["--suite", vm.HELDOUT_V2, "--blind-summary"], ["--level", "H01"]):
            with self.subTest(selection=selection), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                config = root / "config.json"
                config.write_text("{}")
                args = ["vm_bench", "--live", "--config", str(config), *selection]
                output = StringIO()

                def run_guest(opts, directory, evidence, *_):
                    for index, locale in enumerate(suite.LOCALES, 1):
                        seal.private_json(evidence / f"run-{index:02}.json",
                                          dict(task="H01", locale=locale, success=True,
                                               prompt="development instructions", steps=[{"step": 1}]))

                with patch("sys.argv", args), patch("sys.stdout", output), patch.object(vm, "ROOT", root), \
                        patch.object(vm, "verify_heldout"), patch.object(vm, "stage"), \
                        patch.object(vm, "live_proxy") as proxy, patch.object(vm, "trial_vm"), \
                        patch.object(vm, "run_guest", side_effect=run_guest):
                    proxy.return_value.__enter__.return_value = ({}, [])
                    status = vm.main()
                if "--blind-summary" in selection:
                    self.assertEqual(status, 1)
                    self.assertNotRegex(output.getvalue(), r"H\d\d|instructions|steps|desktop-heldout")
                    self.assertEqual(json.loads(output.getvalue())["capability"]["total"], 32)
                else:
                    self.assertEqual(status, 0)
                    rows = [json.loads(line) for line in output.getvalue().splitlines()[1:]]
                    self.assertEqual(len(rows), 2)
                    self.assertTrue(all(row["steps"] == [{"step": 1}] for row in rows))
