import os
from pathlib import Path
import tempfile
import unittest
import json
import shlex
from unittest.mock import patch

from executor import command, execute, ExecutorError, seccomp_profile

IMAGE = "sha256:" + "a" * 64
NAME = "hrns-exec-" + "b" * 32


class ExecutorPolicyTests(unittest.TestCase):
    def test_private_volume_cannot_be_selected_by_option_injection_or_arbitrary_name(self):
        with tempfile.TemporaryDirectory() as root:
            base=("/usr/local/bin/docker",IMAGE,root,["true"],NAME,501,20,64,2)
            volume="hrns-workspace-"+"c"*32
            result=command(*base,workspace_volume=volume)
            self.assertIn("type=volume,src="+volume+",dst=/workspace,volume-nocopy",result)
            self.assertNotIn("type=bind,src="+str(Path(root).resolve())+",dst=/workspace",result)
            for unsafe in ("other-volume",volume+",readonly",True):
                with self.assertRaises(ExecutorError):command(*base,workspace_volume=unsafe)

    def test_compiler_scratch_is_explicit_bounded_and_requires_readonly_submission(self):
        with tempfile.TemporaryDirectory() as root:
            base = ("/usr/local/bin/docker", IMAGE, root, ["true"], NAME, 501, 20, 64, 2)
            default = command(*base)
            self.assertFalse(any(value.startswith("/build:") for value in default))
            explicit = command(*base, workspace_read_only=True, build_mib=32)
            self.assertIn("/build:rw,nosuid,nodev,exec,size=32m,mode=1777", explicit)
            self.assertIn("type=bind,src=" + str(Path(root).resolve()) + ",dst=/workspace,readonly", explicit)
            for size in (True, 0, 65, "32"):
                with self.assertRaises(ExecutorError):
                    command(*base, workspace_read_only=True, build_mib=size)
            with self.assertRaises(ExecutorError):
                command(*base, build_mib=32)

    def test_parent_deadline_keeps_later_independent_container_fallback(self):
        with tempfile.TemporaryDirectory() as root:
            base = ("/usr/local/bin/docker", IMAGE, root, ["true"], NAME, 501, 20, 64, 2)
            args = command(*base, parent_deadline=True)
            self.assertEqual(args[args.index(IMAGE)+1:], ["timeout", "-s", "KILL", "7", "true"])
            with self.assertRaises(ExecutorError):
                command(*base, parent_deadline=1)

    def test_fixed_boundary_and_no_option_injection(self):
        with tempfile.TemporaryDirectory() as root:
            argv = ["sh", "-c", "printf ok", "--privileged"]
            result = command("/usr/local/bin/docker", IMAGE, root, argv, NAME, 501, 20, 64, 2)
            boundary = result.index(IMAGE)
            self.assertEqual(result[boundary+1:], ["timeout", "-s", "KILL", "2", *argv])
            self.assertIn("none", result[:boundary])
            self.assertIn("--read-only", result[:boundary])
            self.assertIn("--init", result[:boundary])
            self.assertIn("no-new-privileges:true", result[:boundary])
            self.assertIn("seccomp=" + str(seccomp_profile()), result[:boundary])
            self.assertNotIn("--privileged", result[:boundary])
            self.assertIn("64m", result[:boundary])
            environment = [result[i+1] for i, value in enumerate(result[:boundary]) if value == "--env"]
            for key in ("HTTP_PROXY", "HTTPS_PROXY", "FTP_PROXY", "NO_PROXY", "ALL_PROXY"):
                self.assertIn(key + "=", environment)
                self.assertIn(key.lower() + "=", environment)

    def test_invalid_images_commands_and_identities_are_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            for image, argv, uid, memory in [
                ("alpine:latest", ["true"], 501, 64),
                ("--privileged", ["true"], 501, 64),
                (IMAGE, [], 501, 64), (IMAGE, "sh", 501, 64),
                (IMAGE, ["\x00"], 501, 64), (IMAGE, ["true"], 0, 64),
                (IMAGE, ["true"], True, 64), (IMAGE, ["true"], 501, 1024),
            ]:
                with self.subTest(image=image, argv=argv), self.assertRaises(ExecutorError):
                    command("/usr/local/bin/docker", image, root, argv, NAME, uid, 20, memory, 2)
        with self.assertRaises(ExecutorError):
            command("/usr/local/bin/docker", IMAGE, Path(__file__).resolve().parent,
                    ["true"], NAME, 501, 20, 64, 2)


@unittest.skipUnless(os.environ.get("HRNS_DOCKER_TEST_IMAGE"), "explicit Docker test image required")
class LiveExecutorTests(unittest.TestCase):
    @unittest.skipUnless(Path("/var/run/docker.sock").exists(), "local default Docker socket required")
    def test_host_proxy_config_cannot_inject_credentials(self):
        with tempfile.TemporaryDirectory(prefix="hrns-proxy-", dir="/tmp") as directory:
            parent = Path(directory)
            config, root = parent / "client", parent / "workspace"
            config.mkdir(mode=0o700)
            root.mkdir(mode=0o700)
            (config / "config.json").write_text(json.dumps({"proxies": {"default": {
                "httpProxy": "http://user:SYNTHETIC_PROXY_CANARY@127.0.0.1:9"}}}))
            wrapper = parent / "docker-client"
            docker = os.environ.get("HRNS_DOCKER_TEST_BINARY", "/usr/local/bin/docker")
            wrapper.write_text("#!/bin/sh\nexec " + shlex.quote(docker) + " --config " + shlex.quote(str(config))
                               + ' --host unix:///var/run/docker.sock "$@"\n')
            wrapper.chmod(0o700)
            for protected in (False, True):
                def policy(*args, **kwargs):
                    result = command(*args, **kwargs)
                    if not protected:
                        for index in range(len(result)-2, -1, -1):
                            if result[index] == "--env" and result[index+1] in ("HTTP_PROXY=", "http_proxy="):
                                del result[index:index+2]
                    return result
                script = ('case "$HTTP_PROXY:$http_proxy" in *SYNTHETIC_PROXY_CANARY*) '
                          'printf CANARY_PRESENT;; *) printf CLEARED;; esac')
                with patch("executor.command", side_effect=policy):
                    result = execute(str(wrapper), os.environ["HRNS_DOCKER_TEST_IMAGE"], root,
                                     ["sh", "-c", script], uid=os.getuid() or 65532,
                                     gid=os.getgid() or 65532, memory=64, wall=2)
                self.assertTrue(result["cleanup_confirmed"], result)
                self.assertEqual(result.get("exit_code"), 0, result)
                self.assertEqual(result["stdout"], "CLEARED" if protected else "CANARY_PRESENT")

    def run_command(self, root, argv, **kwargs):
        return execute(os.environ.get("HRNS_DOCKER_TEST_BINARY", "/usr/local/bin/docker"),
                       os.environ["HRNS_DOCKER_TEST_IMAGE"], root, argv,
                       uid=os.getuid() or 65532, gid=os.getgid() or 65532,
                       memory=64, wall=2, **kwargs)

    def test_observed_boundary_and_cleanup(self):
        with tempfile.TemporaryDirectory(prefix="hrns-executor-", dir="/tmp") as root:
            state = Path(root) / ".hrns"
            state.mkdir(mode=0o700)
            (state / "secret").write_text("state-canary")
            script = ('grep -E "^(CapEff|NoNewPrivs|Seccomp):" /proc/self/status; '
                      'test ! -e /workspace/.hrns/secret && test ! -e /var/run/docker.sock && '
                      'test -z "$HRNS_API_KEY" && test "$(id -u)" != 0 && '
                      '! touch /rootfs-canary && printf isolated > /workspace/result && '
                      '! wget -T 1 -q -O /dev/null http://1.1.1.1')
            result = self.run_command(root, ["sh", "-c", script])
            self.assertEqual(result.get("exit_code"), 0, result)
            self.assertTrue(result["cleanup_confirmed"], result)
            self.assertIn("CapEff:\t0000000000000000", result["stdout"])
            self.assertIn("NoNewPrivs:\t1", result["stdout"])
            self.assertIn("Seccomp:\t2", result["stdout"])
            self.assertEqual((Path(root) / "result").read_text(), "isolated")

    def test_nonzero_exit_is_not_inferred_to_be_a_timeout(self):
        with tempfile.TemporaryDirectory(prefix="hrns-executor-", dir="/tmp") as root:
            result = self.run_command(root, ["sh", "-c", "exit 137"])
            self.assertEqual(result.get("exit_code"), 137, result)
            self.assertFalse(result["timed_out"], result)
            self.assertTrue(result["cleanup_confirmed"], result)

    def test_time_and_output_limits_cleanup_after_hostile_command(self):
        with tempfile.TemporaryDirectory(prefix="hrns-executor-", dir="/tmp") as root:
            result = self.run_command(root, ["sh", "-c", "yes output"], output_limit=1024)
            self.assertTrue(result["cleanup_confirmed"], result)
            self.assertIsNone(result.get("exit_code"), result)
            self.assertTrue(result["timed_out"], result)
            self.assertTrue(result["truncated"])
            self.assertLessEqual(len(result["stdout"].encode()), 1024)
            self.assertLess(result["wall_seconds"], 20)


if __name__ == "__main__":
    unittest.main()
