"""Independent actual Full PTY grade for reverse literal source search with F."""
import argparse
import json
from pathlib import Path
import tempfile

from test_native_terminal import Terminal


def grade(binary):
    with tempfile.TemporaryDirectory(prefix='hrns-reverse-find-grade-', dir='/tmp') as tmp:
        root = Path(tmp) / 'workspace'
        root.mkdir()
        (root / 'source.rs').write_text(''.join(
            f'// line {line:03d} {"reverse_needle" if line in (20, 180) else "other"}\n'
            for line in range(1, 221)))
        terminal = Terminal(root, None, binary=binary)
        try:
            terminal.wait('hrns Full')
            start = len(terminal.data)
            terminal.send('/open source.rs\r')
            terminal.wait('1  // line 001', start=start)
            failed = None
            for command, expected in [
                ('freverse_needle\r', '20  // line 020 reverse_needle'),
                ('freverse_needle\r', '180  // line 180 reverse_needle'),
                ('Freverse_needle\r', '20  // line 020 reverse_needle'),
                ('Freverse_needle\r', '180  // line 180 reverse_needle'),
            ]:
                start = len(terminal.data)
                terminal.send(command)
                try:
                    terminal.wait(expected, start=start, seconds=8)
                except AssertionError:
                    failed = {'failed_command': command.strip(), 'expected': expected}
                    break
            back = len(terminal.data)
            terminal.send('\x1b')
            terminal.wait('MESSAGE', start=back)
            terminal.send('/quit\r')
            exited = terminal.finish()
            restored = json.loads(terminal.restored.read_text()) is True
            events = root / '.hrns/main.jsonl'
            no_model = not events.exists() or not any(
                json.loads(line).get('type') == 'user' for line in events.read_text().splitlines())
            return {'pass': failed is None and exited == 0 and restored and no_model,
                    'reverse_search_and_wrap': failed is None, 'terminal_exit': exited,
                    'terminal_restored': restored, 'no_model_turn': no_model, **(failed or {})}
        finally:
            terminal.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', required=True, type=Path)
    args = parser.parse_args()
    result = grade(args.binary)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(0 if result['pass'] else 1)
