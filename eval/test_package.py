"""Bundle assembly allowlist and integrity; no cargo/network/credentials."""
import importlib.util
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("hrns_package", Path(__file__).resolve().parents[1] / "scripts/package.py")
package = importlib.util.module_from_spec(spec)
spec.loader.exec_module(package)


class PackageTests(unittest.TestCase):
    def test_source_audit_distinguishes_changed_added_and_removed_inputs(self):
        with tempfile.TemporaryDirectory() as temporary:
            bundle = Path(temporary)
            recorded = {'same.rs':'a'*64, 'changed.rs':'b'*64, 'removed.rs':'c'*64}
            manifest = dict(schema_version=1, kind='local_native_development_bundle',
                            metadata=dict(source_sha256=recorded))
            (bundle/'manifest.json').write_text(json.dumps(manifest))
            with patch.object(package, 'source_snapshot', return_value=recorded):
                self.assertTrue(package.audit_source(bundle)['snapshot_matches'])
            current = {'same.rs':'a'*64, 'changed.rs':'d'*64, 'added.rs':'e'*64}
            with patch.object(package, 'source_snapshot', return_value=current):
                report = package.audit_source(bundle)
            self.assertFalse(report['snapshot_matches'])
            self.assertEqual(report['changed_paths'], ['changed.rs'])
            self.assertEqual(report['added_paths'], ['added.rs'])
            self.assertEqual(report['removed_paths'], ['removed.rs'])

    def test_source_audit_cannot_accept_missing_or_malformed_provenance(self):
        with tempfile.TemporaryDirectory() as temporary:
            bundle = Path(temporary)
            for snapshot in [None, {}, [], {'x':'bad'}, {'x':True}]:
                manifest = dict(schema_version=1, kind='local_native_development_bundle',
                                metadata=dict(source_sha256=snapshot))
                (bundle/'manifest.json').write_text(json.dumps(manifest))
                with self.subTest(snapshot=snapshot), self.assertRaises(ValueError):
                    package.audit_source(bundle)
    def test_profiles_copy_only_declared_modules_and_exact_hashed_bytes(self):
        for profile in ("minimum", "standard", "full"):
            with self.subTest(profile=profile), tempfile.TemporaryDirectory() as temporary:
                base = Path(temporary)
                worker, controller = base / "worker", base / "controller"
                worker.write_bytes(b"synthetic-worker")
                controller.write_bytes(b"synthetic-controller")
                # An adjacent credential-like file must never be picked up.
                (base / "account.json").write_text('{"access_token":"SYNTHETIC_SECRET"}')
                output = base / "bundle"
                selected_controller = None if profile == "full" else controller
                manifest, size = package.assemble(output, worker, selected_controller, profile, {"test": True})
                actual = {str(path.relative_to(output)) for path in output.rglob("*") if path.is_file()}
                self.assertEqual(actual, {item["path"] for item in manifest["files"]} | {"manifest.json"})
                self.assertNotIn("account.json", actual)
                self.assertEqual("lua/standard.lua" in actual, profile in ("standard", "full"))
                self.assertEqual("bin/hrns-control" in actual, profile != "full")
                self.assertEqual("lua/pipeline.lua" in actual, profile == "full")
                self.assertEqual("lua/project.lua" in actual, profile == "full")
                self.assertEqual("lua/patch.lua" in actual, profile == "full")
                self.assertEqual("lua/boost.lua" in actual, profile == "full")
                self.assertEqual("recipes/browser.lua" in actual, profile == "full")
                self.assertFalse(any(path.endswith('.py') for path in actual))
                self.assertEqual(sum(path.stat().st_size for path in output.rglob("*") if path.is_file()), size)
                for item in manifest["files"]:
                    data = (output / item["path"]).read_bytes()
                    self.assertEqual(item["sha256"], hashlib.sha256(data).hexdigest())
                    self.assertEqual(item["bytes"], len(data))
                    self.assertNotIn(b"SYNTHETIC_SECRET", data)
                self.assertEqual((output / "bin/hrns").stat().st_mode & 0o777, 0o755)
                self.assertEqual(json.loads((output / "manifest.json").read_text()), manifest)
                if profile == "full":
                    with self.assertRaises(ValueError):
                        package.assemble(base / "invalid", worker, controller, profile, {})

    def test_existing_destination_and_symlink_or_oversized_inputs_are_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            worker = base / "worker"
            worker.write_bytes(b"fixture")
            output = base / "existing"
            output.mkdir()
            sentinel = output / "keep"
            sentinel.write_text("keep")
            with self.assertRaises(FileExistsError):
                package.assemble(output, worker, None, "minimum", {})
            self.assertEqual(sentinel.read_text(), "keep")
            link = base / "link"
            link.symlink_to(worker)
            with self.assertRaises(OSError):
                package.bounded_read(link)
            with self.assertRaises(ValueError):
                package.bounded_read(worker, 1)
            fifo = base / "fifo"
            os.mkfifo(fifo)
            with self.assertRaises(ValueError):
                package.bounded_read(fifo)


if __name__ == "__main__":
    unittest.main()
