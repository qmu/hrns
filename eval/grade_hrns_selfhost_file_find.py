"""Independent actual PTY check for Full's local source-viewer find action."""
import argparse
import json
from pathlib import Path
import tempfile

from test_native_terminal import Terminal


def grade(binary):
    with tempfile.TemporaryDirectory(prefix='hrns-file-find-grade-', dir='/tmp') as tmp:
        root = Path(tmp) / 'workspace'; root.mkdir()
        (root / 'src').mkdir()
        source = root / 'src' / 'sample.rs'
        source.write_text(''.join(f'// line {line:03d} {"X" * 32}\n' for line in range(1, 241))
                          .replace('// line 181 ', '// line 181 literal_needle_marker '))
        outside = Path(tmp) / 'outside.txt'; outside.write_text('outside_secret_marker')
        (root / 'src' / 'escape.rs').symlink_to(outside)
        terminal = Terminal(root, None, binary=binary)
        try:
            terminal.wait('hrns Full')
            mark = len(terminal.data)
            terminal.send('/open src/sample.rs\r')
            terminal.wait('// line 001', start=mark, seconds=12)
            mark = len(terminal.data)
            terminal.send('f')
            terminal.send('literal_needle_marker\r')
            terminal.wait('181  // line 181 literal_needle_marker', start=mark, seconds=12)
            found = b'181  // line 181 literal_needle_marker' in terminal.data[mark:]
            mark = len(terminal.data)
            terminal.send('\x1b')
            terminal.wait('MESSAGE', start=mark)
            mark = len(terminal.data)
            terminal.send('/open src/escape.rs\r')
            terminal.wait('ファイルを開けませんでした', start=mark)
            terminal.send('/quit\r')
            exited = terminal.finish()
            restored = json.loads(terminal.restored.read_text()) is True
            journal = root / '.hrns' / 'main.jsonl'
            local = not journal.exists() or not any(json.loads(line).get('type') == 'user'
                for line in journal.read_text().splitlines())
            return {'pass': found and exited == 0 and restored and local and
                    b'outside_secret_marker' not in terminal.data,
                    'found_later_line': found, 'terminal_exit': exited,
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
