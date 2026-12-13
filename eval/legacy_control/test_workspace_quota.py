import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from executor import command, execute, ExecutorError, workspace_limits, WORKSPACE_GUARD


class WorkspacePolicyTests(unittest.TestCase):
    def test_limits_are_paired_and_model_arguments_cannot_change_guard(self):
        for mib, inodes in [(None, 16), (4, None), (True, 64), (4, True), (0, 64), (4, 15), (513, 64)]:
            with self.subTest(mib=mib, inodes=inodes), self.assertRaises(ExecutorError):
                workspace_limits(mib, inodes)
        with tempfile.TemporaryDirectory() as root:
            argv = ["sh", "-c", "echo model-command", "--workspace-mib", "9999"]
            result = command("/docker", "sha256:" + "a" * 64, root, argv,
                             "hrns-exec-" + "b" * 32, 501, 20, 64, 2,
                             workspace_mib=4, workspace_inodes=64)
            self.assertEqual(result[result.index(WORKSPACE_GUARD) + 1:],
                             ["hrns-workspace-guard", "4194304", "64", *argv])


@unittest.skipUnless(os.environ.get("HRNS_DOCKER_TEST_IMAGE"), "explicit Docker test image required")
class LiveWorkspaceQuotaTests(unittest.TestCase):
    def run_tool(self, script, mount=None, mib=4, inodes=64, nested=False):
        with tempfile.TemporaryDirectory(prefix="hrns-quota-", dir="/tmp") as root:
            def mounted_command(*args, **kwargs):
                result = command(*args, **kwargs)
                if mount is not None:
                    # This fixture provisions the bounded filesystem inside the
                    # daemon. Production keeps the original workspace bind mount.
                    index = result.index("--mount")
                    result[index:index+2] = ["--tmpfs", mount]
                if nested:
                    index = result.index("--entrypoint")
                    result[index:index] = ["--tmpfs", "/workspace/nested:rw,size=8m,mode=1777"]
                return result
            with patch("executor.command", side_effect=mounted_command):
                result = execute(os.environ.get("HRNS_DOCKER_TEST_BINARY", "/usr/local/bin/docker"),
                                 os.environ["HRNS_DOCKER_TEST_IMAGE"], root, ["sh", "-c", script],
                                 uid=os.getuid() or 65532, gid=os.getgid() or 65532,
                                 memory=64, wall=3, workspace_mib=mib, workspace_inodes=inodes)
            self.assertTrue(result["cleanup_confirmed"], result)
            self.assertFalse((Path(root) / "must-not-run").exists())
            return result

    def mount(self, size="4m", inodes=64):
        return (f"/workspace:rw,nosuid,nodev,size={size},nr_inodes={inodes},"
                f"mode=0700,uid={os.getuid() or 65532},gid={os.getgid() or 65532}")

    def test_plain_bind_or_overlarge_capacity_or_inode_count_refuses_command(self):
        for mount in [None, self.mount(size="8m"), self.mount(inodes=128)]:
            with self.subTest(mount=mount):
                result = self.run_tool("touch /workspace/must-not-run; echo UNSAFE", mount)
                self.assertEqual(result.get("exit_code"), 125, result)
                self.assertNotIn("UNSAFE", result.get("stdout", ""))
                self.assertIn("workspace quota unavailable", result.get("stderr", ""))

    def test_kernel_enforces_aggregate_bytes_across_files(self):
        script = ("dd if=/dev/zero of=first bs=1048576 count=3 2>/dev/null || exit 91; "
                  "error=$(dd if=/dev/zero of=second bs=1048576 count=3 2>&1) && exit 92; "
                  "printf '%s' \"$error\" | grep -q 'No space left on device' || exit 93; "
                  "echo BYTE_QUOTA_OK")
        result = self.run_tool(script, self.mount())
        self.assertEqual(result.get("exit_code"), 0, result)
        self.assertIn("BYTE_QUOTA_OK", result.get("stdout", ""))

    def test_nested_mount_cannot_bypass_the_workspace_capacity(self):
        result = self.run_tool("echo UNSAFE > /workspace/nested/result", self.mount(), nested=True)
        self.assertEqual(result.get("exit_code"), 125, result)
        self.assertIn("workspace quota unavailable", result.get("stderr", ""))

    def test_kernel_enforces_empty_file_inode_limit(self):
        script = ("i=0; while [ $i -lt 256 ]; do "
                  "touch file-$i 2>/dev/null || break; i=$((i+1)); done; "
                  "[ $i -gt 0 ] && [ $i -lt 64 ] || exit 94; echo INODE_QUOTA_OK")
        result = self.run_tool(script, self.mount())
        self.assertEqual(result.get("exit_code"), 0, result)
        self.assertIn("INODE_QUOTA_OK", result.get("stdout", ""))


if __name__ == "__main__":
    unittest.main()
