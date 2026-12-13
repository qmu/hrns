"""Independent ordinary-Full PTY grade for unchecked source edit outcome."""
import os
import unittest

def main():
    binary = os.environ.get('HRNS_SELFHOST_BIN')
    if not binary:
        raise SystemExit('HRNS_SELFHOST_BIN is required')
    os.environ['HRNS_TUI_BIN'] = binary
    from test_native_terminal import NativeTerminalTests
    cases = ('test_source_edit_without_successful_check_stays_partial_in_tui',)
    suite = unittest.TestSuite(NativeTerminalTests(name) for name in cases)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    raise SystemExit(0 if result.wasSuccessful() else 1)


if __name__ == '__main__':
    main()
