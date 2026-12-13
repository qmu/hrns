"""Independent actual PTY check for Full's local file viewer line jump."""
import argparse
import json
from pathlib import Path
import tempfile

from test_native_terminal import Terminal


def grade(binary):
    with tempfile.TemporaryDirectory(prefix='hrns-open-line-grade-', dir='/tmp') as tmp:
        root = Path(tmp) / 'workspace'; root.mkdir()
        (root / 'src').mkdir()
        source = root / 'src' / 'sample.rs'
        source.write_text(''.join(f'// line {line:03d} {"X" * 32}\n' for line in range(1, 201)) +
                          'fn tail_marker() {}\n')
        outside = Path(tmp) / 'outside.txt'; outside.write_text('outside_secret_marker')
        (root / 'src' / 'escape.rs').symlink_to(outside)
        terminal = Terminal(root, None, binary=binary)
        try:
            terminal.wait('hrns Full')
            start = len(terminal.data)
            terminal.send('/open src/sample.rs:150\r')
            terminal.wait('// line 150', start=start, seconds=12)
            visible = '// line 150'.encode() in terminal.data[start:]
            start = len(terminal.data)
            terminal.send('\x1b')
            terminal.wait('MESSAGE', start=start)
            start = len(terminal.data)
            terminal.send('/open src/escape.rs:1\r')
            terminal.wait('ファイルを開けませんでした', start=start)
            terminal.send('/quit\r')
            exited = terminal.finish()
            restored = json.loads(terminal.restored.read_text()) is True
            journal = root / '.hrns' / 'main.jsonl'
            local = not journal.exists() or not any(json.loads(line).get('type') == 'user'
                for line in journal.read_text().splitlines())
            return {'pass': visible and exited == 0 and restored and local and
                    b'outside_secret_marker' not in terminal.data,
                    'line_visible': visible, 'terminal_exit': exited,
                    'terminal_restored': restored, 'no_model_prompt': local}
        finally:
            terminal.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', required=True, type=Path)
    args = parser.parse_args()
    result = grade(args.binary)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(0 if result['pass'] else 1)
