"""Independent actual Full TUI grade for opening Git diff paths with spaces and tabs."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from test_native_terminal import Terminal


def case(binary, filename):
    git = shutil.which('git')
    if git is None:
        raise RuntimeError('Git is required for this frozen grade')
    with tempfile.TemporaryDirectory(prefix='hrns-diff-special-path-', dir='/tmp') as tmp:
        root = Path(tmp) / 'workspace'
        root.mkdir()
        (root / 'src').mkdir()
        source = root / 'src' / filename
        before = 'old\n' + ''.join(f'line_{line}\n' for line in range(2, 30)) + 'old_tail\n'
        after = 'new\n' + ''.join(f'line_{line}\n' for line in range(2, 30)) + 'special_path_tail\n'
        subprocess.run([git, 'init', '-q', str(root)], check=True)
        source.write_text(before)
        subprocess.run([git, '-C', str(root), 'add', '--', '.'], check=True)
        subprocess.run([git, '-C', str(root), '-c', 'user.name=hrns-grade',
                        '-c', 'user.email=hrns-grade@invalid', 'commit', '-qm', 'Initial'],
                       check=True)
        source.write_text(after)
        terminal = Terminal(root, None, binary=binary, path=str(Path(git).parent))
        opened = False
        restored = False
        try:
            terminal.wait('hrns Full')
            terminal.send('/diff\r')
            terminal.wait('Enter 変更箇所を開く')
            terminal.wait('diff --git')
            terminal.send('nn')
            mark = len(terminal.data)
            terminal.send('\r')
            try:
                terminal.wait('30  special_path_tail', start=mark, seconds=3)
                opened = True
            except AssertionError:
                pass
            terminal.send('\x1b\x1b')
            terminal.wait('MESSAGE')
            terminal.send('/quit\r')
            restored = terminal.finish() == 0 and json.loads(terminal.restored.read_text()) is True
        finally:
            terminal.close()
        return {'opened_line_30': opened, 'terminal_restored': restored}


def grade(binary):
    checks = {
        'space_path': case(binary, 'space name.rs'),
        'tab_path': case(binary, 'tab\tname.rs'),
    }
    return {'pass': all(all(row.values()) for row in checks.values()), 'checks': checks}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', required=True, type=Path)
    result = grade(parser.parse_args().binary)
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result['pass'] else 1)
