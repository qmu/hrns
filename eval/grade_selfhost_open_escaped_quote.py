"""Independent actual Full PTY grade for opening a quoted filename containing a quote."""
import argparse
import json
from pathlib import Path
import tempfile

from test_native_terminal import Terminal


def grade(binary):
    with tempfile.TemporaryDirectory(prefix='hrns-open-escaped-quote-grade-', dir='/tmp') as tmp:
        root = Path(tmp) / 'workspace'
        root.mkdir()
        (root / 'a"b.rs').write_text(''.join(f'line_{line:03d}\n' for line in range(1, 31)))
        terminal = Terminal(root, None, binary=binary)
        try:
            terminal.wait('hrns Full')
            start = len(terminal.data)
            terminal.send('/open "a\\"b.rs":20\r')
            try:
                terminal.wait('20  line_020', start=start, seconds=8)
                opened = True
            except AssertionError:
                opened = False
            back = len(terminal.data)
            terminal.send('\x1b')
            terminal.wait('MESSAGE', start=back, seconds=8)
            terminal.send('/quit\r')
            exited = terminal.finish()
            restored = json.loads(terminal.restored.read_text()) is True
            events = root / '.hrns/main.jsonl'
            no_model = not events.exists() or not any(
                json.loads(line).get('type') == 'user' for line in events.read_text().splitlines())
            return {'pass': opened and exited == 0 and restored and no_model,
                    'escaped_quote_path_opened': opened, 'terminal_exit': exited,
                    'terminal_restored': restored, 'no_model_turn': no_model}
        finally:
            terminal.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', required=True, type=Path)
    args = parser.parse_args()
    result = grade(args.binary)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(0 if result['pass'] else 1)
