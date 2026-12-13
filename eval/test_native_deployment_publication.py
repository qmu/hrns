"""Private immutable publication feeds the existing material/Runtime consumer."""
import hashlib
import json
from pathlib import Path
import shutil
import stat
import subprocess
import threading
import time
import unittest
import test_native_deployment_snapshot as snapshot


class NativeDeploymentPublicationTests(unittest.TestCase):
    setUp = snapshot.NativeDeploymentSnapshotTests.setUp
    save_registry = snapshot.NativeDeploymentSnapshotTests.save_registry
    write_policy = snapshot.NativeDeploymentSnapshotTests.write_policy
    invoke = snapshot.NativeDeploymentSnapshotTests.invoke
    state = snapshot.NativeDeploymentSnapshotTests.state
    runtime = snapshot.NativeDeploymentSnapshotTests.runtime
    export = snapshot.NativeDeploymentSnapshotTests.export
    extra_source = snapshot.NativeDeploymentSnapshotTests.extra_source

    def prepare_materials(self):
        snapshot.NativeDeploymentSnapshotTests.prepare_materials(self)
        self.generations = self.base / 'generations'; self.generations.mkdir(mode=0o700)
        self.output = self.generations / 'generation1'
        self.receipt = json.loads(self.export(['--deployment-output', str(self.output)]).stdout)
        for kind, declaration in self.receipt['materials'].items():
            self.policy['local_binding']['materials'][kind] = declaration
            path = declaration.get('path') or declaration['manifest']
            data = Path(path).read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), self.receipt['digests'][kind])
            self.profile[kind] = self.receipt['digests'][kind]
            if kind == 'plugins_sha256':
                self.manifests[kind] = Path(path)
            else:
                self.docs[kind] = (Path(path), data)
        shutil.rmtree(self.workspace / '.hrns'); (self.workspace / 'order.txt').unlink()

    def publication_status(self, path):
        result = subprocess.run([str(self.executable), 'deployment-status', str(path)],
                                capture_output=True, timeout=8, env={'PATH': '', 'HOME': str(self.base)})
        self.assertEqual(result.returncode, 0, result.stderr)
        value = json.loads(result.stdout)
        self.assertEqual(value['scope'], 'material_publication')
        return value['outcome']

    def test_status_matches_intended_bytes_without_writes_or_inference(self):
        files = [*self.output.iterdir(), self.generations / '.hrns-publication-generation1.json']
        before = {path: (path.read_bytes(), path.stat().st_mtime_ns) for path in files}
        self.assertEqual(self.publication_status(self.output), 'applied')
        self.assertEqual(before, {path: (path.read_bytes(), path.stat().st_mtime_ns) for path in files})
        self.assertEqual(self.publication_status(self.generations / 'untracked'), 'unknown')
        (self.output / 'actions.json').write_bytes(b'{}')
        self.assertEqual(self.publication_status(self.output), 'conflict')
        self.assertFalse(self.calls.exists()); self.assertFalse((self.workspace / 'order.txt').exists())

    def test_failed_initializer_reserves_generation_and_status_does_not_authorize_retry(self):
        source = self.selected[0]
        source.write_text(source.read_text() + ";error('publication initializer failed')")
        destination = self.generations / 'failed'
        result = self.export(['--deployment-output', str(destination)], accepted=False)
        self.assertIn(b'publication initializer failed', result.stderr)
        self.assertEqual(self.publication_status(destination), 'not_applied')
        self.assertFalse(destination.exists())
        (self.workspace / 'order.txt').unlink()
        result = self.export(['--deployment-output', str(destination)], accepted=False)
        self.assertIn(b'deployment attempt already reserved', result.stderr)
        self.assertFalse((self.workspace / 'order.txt').exists()); self.assertFalse(self.calls.exists())

    def test_killed_publisher_releases_lock_without_claiming_initializer_rollback(self):
        (self.workspace / 'barrier.txt').write_text('hold')
        destination = self.generations / 'killed'
        command = [str(self.executable), '--root', str(self.workspace), '--preset', 'minimum',
                   '--deployment-snapshot', str(self.selected[0].parent), '--deployment-output', str(destination)]
        for source in self.selected:
            command += ['--plugin', str(source)]
        process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   env={'PATH': '', 'HOME': str(self.base)})
        try:
            deadline = time.monotonic() + 5
            while not (self.workspace / 'entered.txt').exists():
                self.assertIsNone(process.poll())
                self.assertLess(time.monotonic(), deadline)
                time.sleep(.001)
            self.assertEqual(self.publication_status(destination), 'in_progress')
            process.kill(); process.communicate(timeout=5)
        finally:
            if process.poll() is None:
                process.kill(); process.communicate(timeout=5)
        self.assertEqual(self.publication_status(destination), 'not_applied')
        self.assertEqual((self.workspace / 'order.txt').read_text(), 'one')
        self.assertFalse(destination.exists()); self.assertFalse(self.calls.exists())

    def test_live_publisher_is_in_progress_then_applied(self):
        (self.workspace / 'barrier.txt').write_text('hold')
        destination = self.generations / 'live'; observed = []; failures = []
        def inspect():
            try:
                deadline = time.monotonic() + 5
                while not (self.workspace / 'entered.txt').exists():
                    if time.monotonic() > deadline:
                        raise AssertionError('initializer did not enter')
                    time.sleep(.001)
                observed.append(self.publication_status(destination))
                self.assertFalse(destination.exists())
            except Exception as error:
                failures.append(repr(error))
            finally:
                (self.workspace / 'continue.txt').write_text('continue')
        worker = threading.Thread(target=inspect, daemon=True); worker.start()
        try:
            self.export(['--deployment-output', str(destination)])
        finally:
            worker.join(timeout=6)
        self.assertFalse(worker.is_alive()); self.assertEqual(failures, [])
        self.assertEqual(observed, ['in_progress'])
        self.assertEqual(self.publication_status(destination), 'applied')
        self.assertFalse(self.calls.exists())

    def test_private_canonical_generation_adopts_without_material_rewriting(self):
        self.assertEqual(stat.S_IMODE(self.output.stat().st_mode), 0o700)
        for path in self.output.iterdir():
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            data = path.read_bytes()
            self.assertEqual(data, snapshot.base.canonical(json.loads(data)))
        self.assertEqual(json.loads((self.output / 'publication.json').read_text()), self.receipt)
        self.runtime()
        self.assertEqual((self.workspace / 'order.txt').read_text(), 'onetwo')
        self.assertEqual(self.state()['counter'], 0); self.assertFalse(self.calls.exists())

    def test_existing_generation_is_never_replaced_and_initializer_does_not_run(self):
        before = {path.name: path.read_bytes() for path in self.output.iterdir()}
        result = self.export(['--deployment-output', str(self.output)], accepted=False)
        self.assertIn(b'deployment destination already exists', result.stderr)
        self.assertEqual(before, {path.name: path.read_bytes() for path in self.output.iterdir()})
        self.assertFalse((self.workspace / '.hrns').exists()); self.assertFalse((self.workspace / 'order.txt').exists())
        self.assertEqual(list(self.generations.glob('.hrns-enroll-*')), [])

    def test_workspace_public_parent_and_alias_are_rejected_before_initialization(self):
        public = self.base / 'public'; public.mkdir(); public.chmod(0o755)
        alias = self.base / 'alias'; alias.symlink_to(self.generations, target_is_directory=True)
        for destination in [public / 'generation', alias / 'generation', self.workspace / 'generation']:
            self.export(['--deployment-output', str(destination)], accepted=False)
            self.assertFalse((self.workspace / '.hrns').exists())
            self.assertFalse((self.workspace / 'order.txt').exists())
        self.assertEqual(list(public.iterdir()), [])

    def test_private_parent_replacement_is_rejected_without_changing_old_generation(self):
        (self.workspace / 'barrier.txt').write_text('hold')
        moved = self.base / 'moved-generations'; failures = []
        before = {path.name: path.read_bytes() for path in self.output.iterdir()}
        def replace():
            deadline = time.monotonic() + 5
            while not (self.workspace / 'entered.txt').exists():
                if time.monotonic() > deadline:
                    failures.append('initializer did not enter'); return
                time.sleep(.001)
            self.generations.rename(moved); self.generations.mkdir(mode=0o700)
            (self.workspace / 'continue.txt').write_text('continue')
        worker = threading.Thread(target=replace, daemon=True); worker.start()
        try:
            result = self.export(['--deployment-output', str(self.generations / 'identity')], accepted=False)
            worker.join(timeout=6)
            self.assertFalse(worker.is_alive()); self.assertEqual(failures, [])
            self.assertIn(b'deployment output parent identity or privacy changed', result.stderr)
            self.assertEqual(list(self.generations.iterdir()), [])
            self.assertEqual(before, {path.name: path.read_bytes() for path in (moved / 'generation1').iterdir()})
            self.assertEqual(list(moved.glob('.hrns-enroll-*')), [])
        finally:
            worker.join(timeout=6)
            if moved.exists() and self.generations.exists() and not list(self.generations.iterdir()):
                self.generations.rmdir(); moved.rename(self.generations)
        self.runtime()
        self.assertEqual(self.state()['counter'], 0); self.assertFalse(self.calls.exists())

    def test_empty_destination_created_after_preflight_survives_commit_race(self):
        (self.workspace / 'barrier.txt').write_text('hold')
        destination = self.generations / 'race'; identity = []; failures = []
        def occupy():
            deadline = time.monotonic() + 5
            while not (self.workspace / 'entered.txt').exists():
                if time.monotonic() > deadline:
                    failures.append('initializer did not enter'); return
                time.sleep(.001)
            destination.mkdir(mode=0o700); identity.append(destination.stat().st_ino)
            (self.workspace / 'continue.txt').write_text('continue')
        worker = threading.Thread(target=occupy, daemon=True); worker.start()
        try:
            result = self.export(['--deployment-output', str(destination)], accepted=False)
        finally:
            worker.join(timeout=6)
        self.assertFalse(worker.is_alive()); self.assertEqual(failures, [])
        self.assertIn(b'exclusive deployment publication refused', result.stderr)
        self.assertEqual(destination.stat().st_ino, identity[0]); self.assertEqual(list(destination.iterdir()), [])
        self.assertEqual(list(self.generations.glob('.hrns-enroll-*')), [])
        self.assertEqual(self.state()['counter'], 0); self.assertFalse(self.calls.exists())


if __name__ == '__main__':
    unittest.main()
