"""Independent actual Full PTY grade for opening a colon-bearing source path."""
import argparse
import json
from pathlib import Path
import tempfile

from test_native_terminal import Terminal


def grade(binary):
    with tempfile.TemporaryDirectory(prefix='hrns-open-colon-grade-', dir='/tmp') as tmp:
        root = Path(tmp) / 'workspace'
        (root / 'src').mkdir(parents=True)
        source = root / 'src' / 'a:b.rs'
        source.write_text(''.join(f'// colon line {line:03d}\n' for line in range(1, 60)))
        terminal = Terminal(root, None, binary=binary)
        try:
            terminal.wait('hrns Full')
            start = len(terminal.data)
            terminal.send('/open src/a:b.rs\r')
            try:
                terminal.wait('ファイル src/a:b.rs', start=start, seconds=8)
                plain = b'// colon line 001' in terminal.data[start:]
            except AssertionError:
                plain = False
            if plain:
                back_start = len(terminal.data)
                terminal.send('\x1b')
                terminal.wait('MESSAGE', start=back_start, seconds=8)
            start = len(terminal.data)
            terminal.send('/open src/a:b.rs:30\r')
            try:
                terminal.wait('// colon line 030', start=start, seconds=8)
                numbered = True
            except AssertionError:
                numbered = False
            if numbered:
                back_start = len(terminal.data)
                terminal.send('\x1b')
                terminal.wait('MESSAGE', start=back_start, seconds=8)
            terminal.send('/quit\r')
            exit_code = terminal.finish()
            restored = json.loads(terminal.restored.read_text()) is True
            events = root / '.hrns' / 'main.jsonl'
            no_model_turn = not events.exists() or not any(
                json.loads(line).get('type') == 'user' for line in events.read_text().splitlines())
            return {'pass': plain and numbered and exit_code == 0 and restored and no_model_turn,
                    'plain': plain, 'numbered': numbered, 'terminal_exit': exit_code,
                    'terminal_restored': restored, 'no_model_turn': no_model_turn}
        finally:
            terminal.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', required=True, type=Path)
    args = parser.parse_args()
    result = grade(args.binary)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(0 if result['pass'] else 1)
