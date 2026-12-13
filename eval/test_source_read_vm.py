"""Seized sidecar must preserve ordinary shared-VM exec and failed-exec recovery."""
import os
from pathlib import Path
import tempfile
import time
import unittest
import uuid

from container_worker import Docker
from executor import execute
from source_read_sidecar import SourceReadSidecar


@unittest.skipUnless(all(os.environ.get(name) for name in (
    "HRNS_SOURCE_READ_TRACER", "HRNS_SOURCE_READ_PROBE", "HRNS_SOURCE_READ_GATE",
    "HRNS_CONTAINER_HELPER_IMAGE")), "explicit static binaries and pinned helper required")
class SharedVmSidecarTests(unittest.TestCase):
    def exercise(self, mode, expected_bytes, *, complete=True, private_peer=False):
        docker = Docker()
        image = os.environ["HRNS_CONTAINER_HELPER_IMAGE"]
        probe = Path(os.environ["HRNS_SOURCE_READ_PROBE"]).resolve(strict=True)

        class FixtureSidecar(SourceReadSidecar):
            def wrap(self, args, image):
                args = super().wrap(args, image)
                index = args.index(image)
                args[index:index] = ["--mount", f"type=bind,src={probe},dst=/probe,readonly"]
                return args

        with tempfile.TemporaryDirectory(prefix="hrns-vm-sidecar-", dir="/tmp") as directory:
            root = Path(directory).resolve()
            root.chmod(0o755)
            (root / "input.txt").write_text("abcdefghij")
            (root / "input.txt").chmod(0o755 if mode=="namespace-source-exec" else 0o644)
            owner = uuid.uuid4().hex + uuid.uuid4().hex
            audit = FixtureSidecar(docker, image, os.environ["HRNS_SOURCE_READ_TRACER"],
                os.environ["HRNS_SOURCE_READ_GATE"], owner, time.monotonic()+20, role="tool")
            try:
                build_options=dict(workspace_read_only=True,build_mib=4) if mode=='fork-generated-exec' else {}
                result = execute(docker.program, image, root, ["/probe", mode, "sidecar"],
                    uid=65532, gid=65532, memory=256, wall=10, owner=owner,
                    source_read_audit=audit,**build_options)
                self.assertTrue(result["cleanup_confirmed"], result)
                self.assertTrue(result["source_read_audit_cleanup_confirmed"], result)
                observation = result["source_read_audit"]
                if not complete:
                    self.assertFalse(observation["complete"], result)
                    self.assertIsNotNone(observation["rejected_report"], result)
                    return
                self.assertEqual(result["exit_code"], 0, result)
                self.assertTrue(observation["complete"], result)
                self.assertEqual(observation["report"]["source_read_upper_bound_bytes"], expected_bytes)
                if private_peer:
                    # One stop can belong to launching /probe. The nested fork's
                    # exec must additionally stop its parent and timeout peer.
                    self.assertGreaterEqual(observation["report"].get("exec_private_vm_peer_stops", 0), 3, result)
            finally:
                audit.close()

    def test_peer_wait_is_interrupted_and_resumed_around_child_exec(self):
        self.exercise("vm-child-exec", 2)

    def test_failed_exec_releases_shared_vm_peer(self):
        self.exercise("vm-child-failed-exec", 2)

    def test_vfork_exec_splits_vm_before_parent_exec(self):
        self.exercise("vfork-exec-split", 0)

    def test_absolute_symlink_to_source_is_resolved_inside_candidate_root(self):
        self.exercise("namespace-source-exec", 0, complete=False)

    def test_absolute_symlink_to_normal_tool_remains_usable(self):
        self.exercise("namespace-tool-exec", 0)

    def test_private_vm_peer_is_stopped_and_resumes_after_successful_exec(self):
        self.exercise("fork-exec-rename", 2, private_peer=True)

    def test_private_vm_peer_resumes_after_failed_exec(self):
        self.exercise("fork-child-failed-exec", 2, private_peer=True)

    def test_stopped_private_vm_peer_preserves_generated_script_execution(self):
        self.exercise('fork-generated-exec',2,private_peer=True)

    def test_async_context_setup_is_incomplete_in_attached_mode_too(self):
        for mode in ('async-aio-setup','async-aio-fault'):
            with self.subTest(mode=mode):
                self.exercise(mode,0,complete=False)

    def test_repeated_vfork_parent_exec_preserves_event_order_and_peer_cleanup(self):
        for iteration in range(4):
            with self.subTest(iteration=iteration):
                self.exercise("vfork-exec-split", 0)
