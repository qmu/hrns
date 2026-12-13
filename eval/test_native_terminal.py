"""Stable test IDs and shared PTY imports for existing regression runs."""
import unittest

if __package__:
    from .native_tui import workers, connections, input, jobs, display
    from .native_tui.driver import BIN, ROOT, Terminal, require_full_binary, stop_test_daemon
else:
    from native_tui import workers, connections, input, jobs, display
    from native_tui.driver import BIN, ROOT, Terminal, require_full_binary, stop_test_daemon


class NativeTerminalTests(workers.WorkersTests, connections.ConnectionsTests, input.InputTests, jobs.JobsTests, display.DisplayTests):
    pass


if __name__ == "__main__":
    unittest.main()
