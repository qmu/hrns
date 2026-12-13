"""Independent actual Full PTY grade for repeating f to find the next source match."""
import argparse
import json
from pathlib import Path
import tempfile

from test_native_terminal import Terminal


def grade(binary):
    with tempfile.TemporaryDirectory(prefix='hrns-file-find-next-grade-', dir='/tmp') as tmp:
        root = Path(tmp) / 'workspace'
        root.mkdir()
        source = root / 'source.rs'
        source.write_text(''.join(
            f'// line {line:03d} {"repeat_needle" if line in (20, 180) else "other"}\n'
            for line in range(1, 221)))
        terminal = Terminal(root, None, binary=binary)
        try:
            terminal.wait('hrns Full')
            start = len(terminal.data)
            terminal.send('/open source.rs\r')
            terminal.wait('1  // line 001', start=start, seconds=8)
            start = len(terminal.data)
            terminal.send('frepeat_needle\r')
            terminal.wait('20  // line 020 repeat_needle', start=start, seconds=8)
            start = len(terminal.data)
            terminal.send('frepeat_needle\r')
            try:
                terminal.wait('180  // line 180 repeat_needle', start=start, seconds=8)
                next_match = True
            except AssertionError:
                next_match = False
            back = len(terminal.data)
            terminal.send('\x1b')
            terminal.wait('MESSAGE', start=back, seconds=8)
            terminal.send('/quit\r')
            exited = terminal.finish()
            restored = json.loads(terminal.restored.read_text()) is True
            events = root / '.hrns/main.jsonl'
            no_model = not events.exists() or not any(
                json.loads(line).get('type') == 'user' for line in events.read_text().splitlines())
            return {'pass': next_match and exited == 0 and restored and no_model,
                    'second_find_reached_next_match': next_match,
                    'terminal_exit': exited, 'terminal_restored': restored,
                    'no_model_turn': no_model}
        finally:
            terminal.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', required=True, type=Path)
    args = parser.parse_args()
    result = grade(args.binary)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(0 if result['pass'] else 1)
