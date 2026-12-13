"""Current Docker Desktop control for the frozen six-step fixture.

The historical control independently queries uploaded DuckDB bytes through a
read-only host bind. Docker Desktop on this host stalls that verifier mount.
This separate control keeps every assertion and fixture unchanged, replacing
only that verifier's file transport with bounded stdin into a private tmpfs.
Python is an evaluation driver, never a hrns runtime dependency.
"""
import os
from pathlib import Path
import subprocess
import unittest
from unittest import mock

import test_native_six_step as original


@unittest.skipUnless(original.IMAGE, "set HRNS_NATIVE_PIPELINE_IMAGE")
class NativeSixStepMountlessVerifierTests(unittest.TestCase):
    def test_frozen_six_step_with_mountless_remote_database_verifier(self):
        real_run = subprocess.run
        intercepted = []

        def run(command, *args, **kwargs):
            if not (isinstance(command, list) and len(command) > 10
                    and command[:3] == [original.DOCKER, "run", "--rm"]
                    and "--mount" in command):
                return real_run(command, *args, **kwargs)
            mount = command[command.index("--mount") + 1]
            self.assertTrue(mount.startswith("type=bind,src="), mount)
            source = Path(mount.removeprefix("type=bind,src=").split(",dst=", 1)[0])
            self.assertEqual(source.name, "remote.duckdb")
            payload = source.read_bytes()
            self.assertTrue(0 < len(payload) <= 16 * 1024 * 1024)
            self.assertEqual(command[-2], "-c")
            self.assertEqual(command[-1].count("/remote.duckdb"), 1)
            query = command[-1].replace("/remote.duckdb", "/tmp/remote.duckdb")
            container = None
            try:
                created = real_run([original.DOCKER, "create", "--read-only", "--network=none",
                    "--cap-drop=ALL", "--security-opt=no-new-privileges",
                    "--user", f"{os.getuid()}:{os.getgid()}",
                    "--tmpfs", "/tmp:rw,exec,nosuid,nodev,size=32m,mode=1777",
                    "--env", "HOME=/tmp", "--env", "TMPDIR=/tmp",
                    "--entrypoint", "/bin/busybox", original.IMAGE, "sleep", "30"],
                    capture_output=True, timeout=15)
                self.assertEqual(created.returncode, 0, created.stderr.decode())
                container = created.stdout.decode().strip()
                self.assertEqual(len(container), 64)
                started = real_run([original.DOCKER, "start", container],
                                   capture_output=True, timeout=15)
                self.assertEqual(started.returncode, 0, started.stderr.decode())
                copied = real_run([original.DOCKER, "exec", "-i", container,
                    "/bin/busybox", "sh", "-c", "cat > /tmp/remote.duckdb"],
                    input=payload, capture_output=True, timeout=15)
                self.assertEqual(copied.returncode, 0, copied.stderr.decode())
                intercepted.append(source.name)
                return real_run([original.DOCKER, "exec", container, "python", "-c", query],
                                capture_output=True, timeout=30)
            finally:
                if container is not None:
                    removed = real_run([original.DOCKER, "rm", "--force", container],
                                       capture_output=True, timeout=15)
                    self.assertEqual(removed.returncode, 0, removed.stderr.decode())

        with mock.patch.object(subprocess, "run", side_effect=run):
            original.NativeSixStepTests(
                "test_portal_pdfs_json_csv_duckdb_and_remote_bytes"
            ).test_portal_pdfs_json_csv_duckdb_and_remote_bytes()
        self.assertEqual(intercepted, ["remote.duckdb"])


if __name__ == "__main__":
    unittest.main()
