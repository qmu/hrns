"""Versioned scope v2: only initial source inodes are charged; generated objects are not."""
import os
import unittest

from test_source_read_trace import SourceReadTraceTests

V2 = os.environ.get("HRNS_SOURCE_READ_SCOPE") == "initial_source_inodes_v2"


@unittest.skipUnless(V2, "explicit scope v2 tracer required")
class SourceReadScopeV2Tests(SourceReadTraceTests):
    REFUSED_MODES = SourceReadTraceTests.REFUSED_MODES - {
        "generated-deep-bind-read", "generated-static-exec", "generated-bind-static-exec", "generated-direct-static-exec"}

    def charged(self, mode, expected):
        result = self.observe(mode)
        self.assertEqual(result.get("scope"), "initial_source_inodes_v2", result)
        self.assertTrue(result["complete"], result)
        self.assertEqual(result["child_exit_code"], 0, result)
        self.assertEqual(result["source_read_upper_bound_bytes"], expected, result)

    # Generated-object reads are outside the v2 charge.
    def test_generated_current_source_read_through_bind_alias_is_counted(self):
        self.charged("generated-bind-read", 0)

    def test_generated_current_source_mapping_through_bind_alias_is_counted(self):
        self.charged("generated-bind-mmap", 0)

    def test_generated_current_source_hardlink_through_bind_alias_is_counted(self):
        self.charged("generated-hardlink-read", 0)

    def test_generated_source_alias_walk_depth_limit_invalidates_measurement(self):
        self.charged("generated-deep-bind-read", 0)

    def test_normal_file_named_mem_is_counted_instead_of_rejected(self):
        self.charged("ordinary-mem-file", 0)

    def test_generated_workspace_exec_refuses_direct_symlink_and_bind_aliases(self):
        for mode in ("generated-direct-static-exec", "generated-static-exec", "generated-bind-static-exec"):
            with self.subTest(mode=mode):
                self.charged(mode, 0)

    # Initial source identity must still be charged or refused.
    def test_v2_hardlink_to_initial_source_is_charged(self):
        self.charged("v2-source-hardlink-read", 10)

    def test_v2_copy_charges_source_once_not_generated_copy(self):
        self.charged("v2-source-copy-then-read", 10)

    def test_v2_kernel_copy_from_source_is_charged(self):
        self.charged("v2-source-copy-file-range", 10)


del SourceReadTraceTests

if __name__ == "__main__":
    unittest.main()
