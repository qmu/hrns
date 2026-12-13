"""Independent ordinary-Full PTY grade for native agent queue scheduling."""
import os
import unittest

from test_native_terminal import NativeTerminalTests


def main():
    if not os.environ.get('HRNS_SELFHOST_BIN'):
        raise SystemExit('HRNS_SELFHOST_BIN is required')
    cases = (
        'test_full_agent_queues_general_job_and_follows_up_in_original_tui',
        'test_queued_agent_followup_recovers_after_worker_spawn_failure',
    )
    suite = unittest.TestSuite(NativeTerminalTests(name) for name in cases)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    raise SystemExit(0 if result.wasSuccessful() else 1)


if __name__ == '__main__':
    main()
