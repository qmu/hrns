"""Offline Full TUI to autostarted parent, repaired six-stage pipeline."""
from test_native_daemon_runtime_revision import NativeDaemonRuntimeRevisionTests


class NativeTuiSixStageTests(NativeDaemonRuntimeRevisionTests):
    tui_autostart = True
    mountless_database_verifier = True
