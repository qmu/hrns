"""Versioned v3 vocabulary on scope v2: process/notify descriptors and per-descriptor races."""
import os
import unittest

from test_source_read_scope_v2 import SourceReadScopeV2Tests

V3 = os.environ.get("HRNS_SOURCE_READ_VOCABULARY") == "process_notify_v3"


@unittest.skipUnless(V3, "explicit v3 vocabulary tracer required")
class SourceReadVocabularyV3Tests(SourceReadScopeV2Tests):
    REFUSED_MODES = (SourceReadScopeV2Tests.REFUSED_MODES - {"ambiguous", "killed-pending-read"}) | {"rebind-pending-read"}

    def observe(self, mode, **kwargs):
        result = super().observe(mode, **kwargs)
        if result.get("child_started", True) and "preflight_rejected" not in result:
            self.assertEqual(result.get("vocabulary"), "process_notify_v3", result)
        return result

    # Opening and closing a different descriptor cannot rebind the pending
    # pipe read; v2 refused this conservatively, v3 measures it.
    def test_concurrent_descriptor_changes_make_observation_inconclusive(self):
        result = self.observe("ambiguous")
        self.assertTrue(result["complete"], result)
        self.assertEqual(result["child_exit_code"], 0, result)
        self.assertEqual(result["source_read_upper_bound_bytes"], 0, result)

    # Killed while blocked reading a pipe: no source contents could be admitted.
    def test_death_before_syscall_return_is_not_complete_observation(self):
        result = self.observe("killed-pending-read")
        self.assertTrue(result["complete"], result)
        self.assertEqual(result["child_exit_code"], 0, result)
        self.assertEqual(result["source_read_upper_bound_bytes"], 2, result)

    def test_rebinding_a_pending_read_descriptor_is_inconclusive(self):
        result = self.observe("rebind-pending-read")
        self.assertFalse(result["complete"], result)

    def test_process_and_notify_descriptors_transfer_no_source_bytes(self):
        result = self.observe("process-notify")
        self.assertTrue(result["complete"], result)
        self.assertEqual(result["child_exit_code"], 0, result)
        self.assertEqual(result["source_read_upper_bound_bytes"], 2, result)


del SourceReadScopeV2Tests

if __name__ == "__main__":
    unittest.main()
