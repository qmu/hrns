"""Exact-inventory artifact cleanup; never run guest code or inspect other jobs."""
import copy
import hashlib
import os
from pathlib import Path
import tempfile
import unittest

from vm_runtime_copies import FILES, copy_runtime, remove_runtime_copies


def elf():
    return b'\x7fELF\x02\x01' + b'\0' * 12 + b'\xb7\0' + b'public-runtime' * 10000


class RuntimeCopiesTests(unittest.TestCase):
    def setup_copies(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        base = Path(temporary.name)
        source, root = base / 'source', base / 'root'
        source.mkdir(mode=0o700); root.mkdir(mode=0o700)
        for name in FILES:
            file = source / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(elf())
        return source, root, copy_runtime(source, root)

    def test_removes_only_owned_copies_and_preserves_source_and_other_artifacts(self):
        source, root, inventory = self.setup_copies()
        other = root / 'public-report'; other.write_text('keep')
        result = remove_runtime_copies(root, inventory, cleanup_confirmed=True)
        self.assertEqual(result['status'], 'removed')
        self.assertEqual(result['logical_bytes_removed'], len(elf()) * 4)
        self.assertEqual(set(result['removed_paths']), set(FILES))
        for name in FILES:
            self.assertFalse((root / name).exists())
            self.assertEqual((source / name).read_bytes(), elf())
        self.assertEqual(other.read_text(), 'keep')
        self.assertEqual(inventory['files'][0]['sha256'], hashlib.sha256(elf()).hexdigest())

    def test_retention_and_non_true_cleanup_confirmation_never_delete(self):
        for confirmed, retain in ((False, False), (None, False), (1, False), (True, True)):
            source, root, inventory = self.setup_copies()
            result = remove_runtime_copies(root, inventory, cleanup_confirmed=confirmed, retain=retain)
            self.assertEqual(result['status'], 'retained')
            self.assertEqual(result['logical_bytes_removed'], 0)
            self.assertTrue(all((root / name).exists() for name in FILES))

    def test_whole_inventory_is_checked_before_deletion(self):
        for mutation in ('content', 'hardlink', 'leaf_symlink', 'parent_symlink', 'inventory', 'wrong_root'):
            source, root, inventory = self.setup_copies()
            last = root / FILES[-1]
            target = source / FILES[-1]
            if mutation == 'content':
                last.write_bytes(elf() + b'changed')
            elif mutation == 'hardlink':
                os.link(last, root / 'extra-link')
            elif mutation == 'leaf_symlink':
                last.unlink(); last.symlink_to(target)
            elif mutation == 'parent_symlink':
                directory = last.parent
                directory.rename(root / 'moved-lib')
                directory.symlink_to(source / 'usr/lib', target_is_directory=True)
            elif mutation == 'inventory':
                inventory = copy.deepcopy(inventory)
                inventory['files'][-1]['path'] = '../outside'
            elif mutation == 'wrong_root':
                root = source
            result = remove_runtime_copies(root, inventory, cleanup_confirmed=True)
            self.assertEqual(result['status'], 'retained', mutation)
            self.assertEqual(result['removed_paths'], [], mutation)
            self.assertTrue((root / FILES[0]).is_file(), mutation)
            self.assertEqual(target.read_bytes(), elf(), mutation)

    def test_copy_rejects_non_elf_and_links_without_replacing_existing_files(self):
        for mutation in ('header', 'symlink', 'hardlink', 'fifo', 'destination_exists'):
            source, root, _ = self.setup_copies()
            destination = root.parent / ('new-' + mutation); destination.mkdir(mode=0o700)
            item = source / FILES[0]
            if mutation == 'header':
                item.write_bytes(b'not an ELF file' * 20)
            elif mutation == 'symlink':
                item.unlink(); item.symlink_to(source / FILES[1])
            elif mutation == 'hardlink':
                os.link(item, source / 'second-link')
            elif mutation == 'fifo':
                item.unlink(); os.mkfifo(item)
            else:
                file = destination / FILES[0]
                file.parent.mkdir(parents=True)
                file.write_bytes(b'keep')
            with self.subTest(mutation=mutation), self.assertRaises((OSError, ValueError)):
                copy_runtime(source, destination)
            if mutation == 'destination_exists':
                self.assertEqual((destination / FILES[0]).read_bytes(), b'keep')

    def test_cleanup_error_subclass_keeps_all_copies_in_the_actual_probe(self):
        import subprocess
        from unittest.mock import patch
        from arm64_vm_probe import main
        from baseline_probe import CaptureCleanupError
        class Unconfirmed(CaptureCleanupError):
            pass
        source, _, _ = self.setup_copies()
        base = source.parent
        bundle = base / 'bundle'
        (bundle / 'bin').mkdir(parents=True)
        (bundle / 'examples').mkdir()
        for name in ('hrns', 'hrns-control'):
            (bundle / 'bin' / name).write_bytes(elf())
        (bundle / 'examples/offline.json').write_text('[]')
        for name in ('zig', 'qemu', 'kernel'):
            (base / name).write_bytes(b'trusted probe fixture')
        output = base / 'probe-output'; output.mkdir(mode=0o700)
        def capture(command, *args, **kwargs):
            if command[0] == 'rustc':
                Path(command[command.index('-o') + 1]).write_bytes(b'fixture-init')
                return subprocess.CompletedProcess(command, 0, b'', b'')
            self.assertTrue((output / 'runtime-copy-inventory.json').exists())
            raise Unconfirmed('owned process cleanup not proved')
        reports = []
        arguments = ['--bundle', str(bundle), '--zig', str(base / 'zig'), '--qemu', str(base / 'qemu'),
                     '--kernel', str(base / 'kernel'), '--node-runtime', str(source)]
        with patch('arm64_vm_probe.capture', side_effect=capture), patch(
                'arm64_vm_probe.tempfile.mkdtemp', return_value=str(output)):
            self.assertEqual(main(arguments, report_sink=lambda report, directory: reports.append(report)), 1)
        self.assertFalse(reports[0]['capture_cleanup_confirmed'])
        self.assertEqual(reports[0]['runtime_copy_cleanup']['reason'], 'process_cleanup_unconfirmed')
        self.assertTrue((output / 'runtime-copy-inventory.json').exists())
        self.assertTrue(all((output / 'root' / name).exists() for name in FILES))


if __name__ == '__main__':
    unittest.main()
