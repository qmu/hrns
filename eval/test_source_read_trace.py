"""Explicit evaluation-only observer probes; no model calls or worker changes."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
import uuid

from container_worker import Docker
from executor import seccomp_profile


@unittest.skipUnless(all(os.environ.get(name) for name in (
    "HRNS_SOURCE_READ_TRACER", "HRNS_SOURCE_READ_PROBE", "HRNS_CONTAINER_HELPER_IMAGE")),
    "explicit ARM64 tracer/probe and pinned helper image required")
class SourceReadTraceTests(unittest.TestCase):
    REFUSED_MODES = frozenset(("async-aio-setup", "async-aio-fault", "async-aio-submit", "async-ring-enter", "fork-generated-exec", "generated-unlinked-bind-read", "generated-unlinked-bind-mmap", "generated-unlinked-zero-read", "generated-deep-bind-read", "generated-static-exec", "generated-bind-static-exec", "generated-direct-static-exec", "unknown-ioctl-error", "unknown-error", "unknown-number", "generated-source-chain", "generated-bad-count", "generated-bad-offset", "generated-bad-interp", "generated-source-interp", "generated-source-shebang", "wide-proc-memory-read", "sendfile-fault", "bad-source-read", "proc-memory-read", "proc-memory-write", "proc-task-memory-read", "killed-pending-read", "file-exec-path", "alias-exec-path", "vm-child-exec", "vm-parent-exec", "vfork-live-peer", "vfork-kernel-tid", "shared-exec-path", "shared-readonly-exec-path", "unsupported", "exec-source", "failed-exec-source", "unknown-success", "ambiguous", "mapping-growth", "untraced-clone"))

    def observe(self, mode, *, node=False, initial_tree=None, inventory_rejected=False, refused_stage=None):
        docker = Docker()
        image = os.environ["HRNS_CONTAINER_HELPER_IMAGE"]
        docker.inspect(image)
        with tempfile.TemporaryDirectory(prefix="hrns-read-trace-", dir="/tmp") as directory:
            directory = Path(directory).resolve()
            workspace = directory / "source"
            workspace.mkdir(mode=0o777)
            workspace.chmod(0o777)
            (workspace / "input.txt").write_text("abcdefghij")
            (workspace / "input.txt").chmod(0o644)
            if initial_tree in ('depth64','depth65'):
                nested=workspace
                for _ in range(int(initial_tree[5:])):
                    nested=nested/'d';nested.mkdir(mode=0o755)
            elif initial_tree=='entries4096':
                for i in range(4095): (workspace/f'empty-{i:04}').touch(mode=0o644)
            elif initial_tree=='directories4096':
                for i in range(4096): (workspace/f'dir-{i:04}').mkdir(mode=0o755)
            if mode in ("generated-source-interp", "generated-source-shebang", "generated-source-chain"):
                (workspace / "input.txt").chmod(0o755)
            if mode == "exec-source":
                (workspace / "run.sh").write_text("#!/bin/sh\nprintf 'source script executed'\n")
                (workspace / "run.sh").chmod(0o755)
            name = "hrns-read-probe-" + uuid.uuid4().hex
            owner = uuid.uuid4().hex + uuid.uuid4().hex
            mounts = [(Path(os.environ["HRNS_SOURCE_READ_TRACER"]).resolve(strict=True), "/observer"),
                      (Path(os.environ["HRNS_SOURCE_READ_PROBE"]).resolve(strict=True), "/probe")]
            args = ["create", "--name", name, "--label", "io.hrns.executor.owner=" + owner,
                    "--pull=never", "--network=none", "--read-only", "--user=0:0", "--cap-drop=ALL",
                    "--cap-add=SETUID", "--cap-add=SETGID", "--cap-add=SYS_PTRACE", "--cap-add=DAC_READ_SEARCH",
                    "--security-opt", "no-new-privileges:true", "--security-opt", "seccomp=" + str(seccomp_profile()),
                    "--memory=64m", "--memory-swap=64m", "--pids-limit=32", "--cpus=1",
                    "--ulimit", "core=0:0", "--workdir=/workspace", "--log-driver=none",
                    "--tmpfs", "/tmp:rw,nosuid,nodev,noexec,size=4m,mode=1777",
                    "--tmpfs", "/build:rw,nosuid,nodev,exec,size=4m,mode=1777",
                    "--mount", f"type=bind,src={workspace},dst=/workspace",
                    "--mount", f"type=bind,src={workspace},dst=/alias,readonly", "--entrypoint=/observer"]
            for source, destination in mounts:
                args += ["--mount", f"type=bind,src={source},dst={destination},readonly"]
            if node:
                program = ["node", "-e", "const fs=require('fs');fs.readFileSync('/workspace/input.txt');fs.readFileSync('/workspace/input.txt');console.log('forged report')"]
            else:
                program = ["/probe", mode]
            docker.run(args + [image, *program])
            try:
                result = subprocess.run([docker.program, "start", "--attach", name],
                    capture_output=True, env=docker.environment, timeout=20)
                if inventory_rejected:
                    self.assertEqual(result.returncode,125,(result.stdout,result.stderr))
                    self.assertEqual(result.stdout,b'',result.stdout)
                    self.assertTrue(result.stderr.startswith(b'observer inventory:'),result.stderr)
                    return dict(preflight_rejected=True,complete=False,child_started=False,
                                exit_code=result.returncode,diagnostic=result.stderr.decode())
                observed = json.loads(result.stdout)
                resources = observed.get('observer_resources', {})
                self.assertIs(resources.get('complete'), True, observed)
                for key in ('peak_rss_bytes', 'cpu_us', 'elapsed_us'):
                    self.assertIs(type(resources.get(key)), int, observed)
                    self.assertGreaterEqual(resources[key], 0, observed)
                self.assertGreater(resources['peak_rss_bytes'], 0, observed)
                if refused_stage:
                    self.assertIn(b"op=1 " if refused_stage=="entry" else b"op=2 ",result.stderr,(result.stderr,observed))
                self.assertEqual(result.returncode, 125 if mode in self.REFUSED_MODES else 0, (result.stderr, observed))
                return observed
            finally:
                metadata = json.loads(docker.run(["inspect", name]))[0]
                self.assertEqual(metadata["Config"]["Labels"]["io.hrns.executor.owner"], owner)
                docker.run(["rm", "--force", name])

    def test_anonymous_mremap_is_supported_and_file_growth_stays_refused(self):
        result = self.observe("anonymous-mremap")
        self.assertTrue(result["complete"], result)
        self.assertEqual(result["source_read_upper_bound_bytes"], 3)
        self.assertFalse(self.observe("mapping-growth")["complete"])

    def test_repeated_scalar_positional_and_vectored_reads_are_counted(self):
        result = self.observe("repeat")
        self.assertTrue(result["complete"], result)
        self.assertEqual(result["child_exit_code"], 0)
        self.assertEqual(result["source_read_upper_bound_bytes"], 14)
        self.assertEqual(result["read_operations"], 4)

    def test_initial_inventory_depth_boundary_preserves_normal_reads(self):
        result=self.observe('repeat',initial_tree='depth64')
        self.assertTrue(result['complete'],result)
        self.assertEqual(result['source_read_upper_bound_bytes'],14)

    def test_initial_inventory_entry_boundary_preserves_normal_reads(self):
        result=self.observe('repeat',initial_tree='entries4096')
        self.assertTrue(result['complete'],result)
        self.assertEqual(result['source_read_upper_bound_bytes'],14)

    def test_initial_inventory_depth_overflow_stops_before_child_start(self):
        self.observe('repeat',initial_tree='depth65',inventory_rejected=True)

    def test_initial_inventory_counts_empty_directories_toward_entry_bound(self):
        self.observe('repeat',initial_tree='directories4096',inventory_rejected=True)

    def test_mapping_is_conservatively_charged(self):
        result = self.observe("mmap")
        self.assertTrue(result["complete"], result)
        self.assertEqual(result["source_read_upper_bound_bytes"], 4096)
        self.assertEqual(result["file_mappings"], 1)

    def test_generated_current_source_read_through_bind_alias_is_counted(self):
        result = self.observe('generated-bind-read')
        self.assertTrue(result['complete'], result)
        self.assertEqual(result['child_exit_code'], 0)
        self.assertEqual(result['source_read_upper_bound_bytes'], 7)

    def test_generated_current_source_mapping_through_bind_alias_is_counted(self):
        result = self.observe('generated-bind-mmap')
        self.assertTrue(result['complete'], result)
        self.assertEqual(result['child_exit_code'], 0)
        self.assertEqual(result['source_read_upper_bound_bytes'], 4096)

    def test_generated_current_source_hardlink_through_bind_alias_is_counted(self):
        result = self.observe('generated-hardlink-read')
        self.assertTrue(result['complete'], result)
        self.assertEqual(result['child_exit_code'], 0)
        self.assertEqual(result['source_read_upper_bound_bytes'], 7)

    def test_generated_unlinked_source_alias_reads_refuse_unqualified_measurement(self):
        for mode in ('generated-unlinked-bind-read','generated-unlinked-zero-read'):
            with self.subTest(mode=mode):
                result=self.observe(mode)
                self.assertFalse(result['complete'],result)
                self.assertEqual(result['child_exit_code'],-1,result)
                self.assertEqual(result['failure'],'unsupported_or_incomplete_trace',result)

    def test_generated_unlinked_source_alias_mapping_refuses_unqualified_measurement(self):
        result=self.observe('generated-unlinked-bind-mmap')
        self.assertFalse(result['complete'],result)
        self.assertEqual(result['child_exit_code'],-1,result)
        self.assertEqual(result['failure'],'unsupported_or_incomplete_trace',result)

    def test_generated_source_alias_walk_depth_limit_invalidates_measurement(self):
        result = self.observe('generated-deep-bind-read')
        self.assertFalse(result['complete'], result)

    def test_forked_reader_is_not_omitted(self):
        result = self.observe("fork")
        self.assertTrue(result["complete"], result)
        self.assertEqual(result["child_exit_code"], 0)
        self.assertEqual(result["source_read_upper_bound_bytes"], 7)

    def test_renamed_initial_inode_remains_observable(self):
        result = self.observe("rename")
        self.assertTrue(result["complete"], result)
        self.assertEqual(result["child_exit_code"], 0)
        self.assertEqual(result["source_read_upper_bound_bytes"], 7)

    def test_unsupported_transfer_is_not_a_measured_zero(self):
        result = self.observe("unsupported")
        self.assertFalse(result["complete"], result)

    def test_real_node_reads_are_observed_with_private_report_output(self):
        result = self.observe("node", node=True)
        self.assertTrue(result["complete"], result)
        self.assertEqual(result["child_exit_code"], 0)
        self.assertEqual(result["source_read_upper_bound_bytes"], 20)

    def test_kernel_execution_of_source_is_not_silently_omitted(self):
        result = self.observe("exec-source")
        self.assertFalse(result["complete"], result)

    def test_concurrent_descriptor_changes_make_observation_inconclusive(self):
        result = self.observe("ambiguous")
        self.assertFalse(result["complete"], result)

    def test_available_byte_query_does_not_read_or_hide_source_data(self):
        result = self.observe("ioctl-query")
        self.assertTrue(result["complete"], result)
        self.assertEqual(result["source_read_upper_bound_bytes"],2)

    def test_mapping_growth_cannot_escape_the_original_extent_charge(self):
        result = self.observe("mapping-growth")
        self.assertFalse(result["complete"], result)
        self.assertEqual(result["source_read_upper_bound_bytes"],4096)

    def test_private_fork_descriptor_changes_do_not_invalidate_another_reader(self):
        result = self.observe("private-descriptors")
        self.assertTrue(result["complete"], result)
        self.assertEqual(result["child_exit_code"],0)
        self.assertEqual(result["source_read_upper_bound_bytes"],2)

    def test_untraced_child_flag_is_rejected_before_child_code(self):
        result = self.observe("untraced-clone")
        self.assertFalse(result["complete"], result)

    def test_successful_unreviewed_syscall_is_not_silently_accepted(self):
        result = self.observe("unknown-success")
        self.assertFalse(result["complete"], result)

    def test_source_execution_attempt_is_incomplete_even_if_exec_would_fail(self):
        result = self.observe("failed-exec-source")
        self.assertFalse(result["complete"], result)

    def test_shared_exec_path_memory_is_rejected_before_kernel_lookup(self):
        for mode in ("shared-exec-path", "shared-readonly-exec-path"):
            with self.subTest(mode=mode):
                result = self.observe(mode)
                self.assertFalse(result["complete"], result)

    def test_private_exec_path_memory_still_allows_normal_execution(self):
        result = self.observe("private-exec-path")
        self.assertTrue(result["complete"], result)
        self.assertEqual(result["child_exit_code"], 0)

    def test_exec_requires_exclusive_vm_even_when_path_mapping_is_private(self):
        for mode in ("vm-child-exec", "vm-parent-exec", "vfork-live-peer", "vfork-kernel-tid"):
            with self.subTest(mode=mode):
                result = self.observe(mode)
                self.assertFalse(result["complete"], result)

    def test_unstopped_private_peer_requires_immutable_executable_metadata(self):
        result=self.observe('fork-generated-exec')
        self.assertFalse(result['complete'],result)
        self.assertEqual(result['failure'],'unsupported_or_incomplete_trace',result)

    def test_kernel_suspended_vfork_parent_and_private_fork_allow_exec(self):
        for mode in ("vfork-exec", "fork-exec"):
            with self.subTest(mode=mode):
                result = self.observe(mode)
                self.assertTrue(result["complete"], result)
                self.assertEqual(result["child_exit_code"], 0)
                self.assertEqual(result["source_read_upper_bound_bytes"], 2)

    def test_successful_vfork_exec_splits_address_space_before_parent_exec(self):
        result = self.observe("vfork-exec-split")
        self.assertTrue(result["complete"], result)
        self.assertEqual(result["child_exit_code"], 0)

    def test_private_file_backing_requires_frozen_mount_not_readonly_alias(self):
        for mode in ("file-exec-path", "alias-exec-path"):
            with self.subTest(mode=mode):
                result = self.observe(mode)
                self.assertFalse(result["complete"], result)

    def test_proc_memory_fds_cannot_hide_reads_or_pathname_mutations(self):
        for mode in ("proc-memory-read", "proc-memory-write", "proc-task-memory-read"):
            with self.subTest(mode=mode):
                result = self.observe(mode)
                self.assertFalse(result["complete"], result)

    def test_death_before_syscall_return_is_not_complete_observation(self):
        result = self.observe("killed-pending-read")
        self.assertFalse(result["complete"], result)

    def test_normal_file_named_mem_is_counted_instead_of_rejected(self):
        result = self.observe("ordinary-mem-file")
        self.assertTrue(result["complete"], result)
        self.assertEqual(result["child_exit_code"], 0)
        self.assertEqual(result["source_read_upper_bound_bytes"], 1)

    def test_helper_death_during_metadata_wait_does_not_hide_file_contents(self):
        result = self.observe("killed-pending-wait")
        self.assertTrue(result["complete"], result)
        self.assertEqual(result["child_exit_code"], 0)
        self.assertEqual(result["source_read_upper_bound_bytes"], 2)

    def test_failed_transfer_cannot_be_treated_as_zero_source_admission(self):
        for mode in ("sendfile-fault", "bad-source-read"):
            with self.subTest(mode=mode):
                result = self.observe(mode)
                self.assertFalse(result["complete"], result)

    def test_successful_sendfile_counts_source_bytes_once(self):
        result = self.observe("sendfile-good")
        self.assertTrue(result["complete"], result)
        self.assertEqual(result["child_exit_code"], 0)
        self.assertEqual(result["source_read_upper_bound_bytes"], 4)

    def test_invalid_non_source_descriptor_error_remains_usable(self):
        result = self.observe("bad-nonsource-read")
        self.assertTrue(result["complete"], result)
        self.assertEqual(result["child_exit_code"], 0)
        self.assertEqual(result["source_read_upper_bound_bytes"], 0)

    def test_wide_fd_registers_are_decoded_as_kernel_descriptor_integers(self):
        for mode in ("wide-fd-read", "wide-fd-pread", "wide-fd-readv", "wide-fd-sendfile", "wide-fd-mmap"):
            with self.subTest(mode=mode):
                result = self.observe(mode)
                self.assertTrue(result["complete"], result)
                self.assertEqual(result["child_exit_code"], 0)
                self.assertEqual(result["source_read_upper_bound_bytes"], 4096 if mode=="wide-fd-mmap" else 4)

    def test_wide_proc_memory_descriptor_cannot_bypass_profile_rejection(self):
        result = self.observe("wide-proc-memory-read")
        self.assertFalse(result["complete"], result)

    def test_kernel_selected_source_interpreter_is_not_omitted(self):
        for mode in ("generated-source-interp", "generated-source-shebang"):
            with self.subTest(mode=mode):
                result = self.observe(mode)
                self.assertFalse(result["complete"], result)

    def test_generated_workspace_exec_refuses_direct_symlink_and_bind_aliases(self):
        # No alias may report complete zero admission for workspace code while
        # the direct spelling is unsupported. Kernel-exec accounting stays open.
        for mode in ("generated-direct-static-exec", "generated-static-exec", "generated-bind-static-exec"):
            with self.subTest(mode=mode):
                result = self.observe(mode)
                self.assertFalse(result["complete"], result)
                self.assertIsNotNone(result["failure"])

    def test_generated_static_and_dynamic_executables_and_script_remain_usable(self):
        for mode in ("generated-build-static-exec", "generated-dynamic-exec", "generated-script-exec"):
            with self.subTest(mode=mode):
                result = self.observe(mode)
                self.assertTrue(result["complete"], result)
                self.assertEqual(result["child_exit_code"], 0)

    def test_recursive_script_interpreter_source_is_not_omitted(self):
        result = self.observe("generated-source-chain")
        self.assertFalse(result["complete"], result)
        result = self.observe("generated-script-chain")
        self.assertTrue(result["complete"], result)
        self.assertEqual(result["child_exit_code"], 0)

    def test_malformed_elf_counts_offsets_and_interpreter_extents_fail_closed(self):
        for mode in ("generated-bad-count", "generated-bad-offset", "generated-bad-interp"):
            with self.subTest(mode=mode):
                result = self.observe(mode)
                self.assertFalse(result["complete"], result)

    def test_unreviewed_calls_are_incomplete_even_when_kernel_would_return_error(self):
        for mode in ("unknown-error", "unknown-number"):
            with self.subTest(mode=mode):
                result = self.observe(mode)
                self.assertFalse(result["complete"], result)

    def test_async_aio_context_creation_is_not_qualified(self):
        result=self.observe('async-aio-setup',refused_stage='exit')
        self.assertFalse(result['complete'],result)

    def test_known_async_setup_denials_preserve_counted_scalar_fallback(self):
        for mode in ('async-aio-invalid','async-ring-setup','async-ring-invalid'):
            with self.subTest(mode=mode):
                result=self.observe(mode)
                self.assertTrue(result['complete'],result)
                self.assertEqual(result['child_exit_code'],0,result)
                self.assertEqual(result['source_read_upper_bound_bytes'],4,result)

    def test_unreviewed_async_setup_error_does_not_qualify(self):
        result=self.observe('async-aio-fault',refused_stage='exit')
        self.assertFalse(result['complete'],result)

    def test_async_submission_interfaces_are_also_refused_at_entry(self):
        for mode in ('async-aio-submit','async-ring-enter'):
            with self.subTest(mode=mode):
                result=self.observe(mode,refused_stage='entry')
                self.assertFalse(result['complete'],result)

    def test_unreviewed_ioctl_error_is_not_assumed_effect_free(self):
        result = self.observe("unknown-ioctl-error")
        self.assertFalse(result["complete"], result)

    def test_known_ioctl_query_decodes_kernel_command_width(self):
        result = self.observe("wide-ioctl-query")
        self.assertTrue(result["complete"], result)
        self.assertEqual(result["child_exit_code"], 0)
        self.assertEqual(result["source_read_upper_bound_bytes"], 0)

    def test_unsupported_tmpfs_reflink_probe_can_fall_back_to_counted_copy(self):
        result = self.observe("unsupported-clone-fallback")
        self.assertTrue(result["complete"], result)
        self.assertEqual(result["child_exit_code"], 0)
        self.assertEqual(result["source_read_upper_bound_bytes"], 4)
