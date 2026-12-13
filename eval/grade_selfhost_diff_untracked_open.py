"""Independent actual Full PTY grade for opening an untracked file from /diff."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile
import time

from test_native_terminal import Terminal


def grade(binary):
    with tempfile.TemporaryDirectory(prefix='hrns-diff-untracked-grade-', dir='/tmp') as tmp:
        root = Path(tmp) / 'workspace'; root.mkdir()
        subprocess.run(['git','init','-q'],cwd=root,check=True)
        tracked = root / 'tracked.rs'
        tracked.write_text(''.join(f'// tracked {line:03d}\n' for line in range(1, 46)))
        subprocess.run(['git','add','tracked.rs'],cwd=root,check=True)
        subprocess.run(['git','-c','user.name=hrns-grade','-c','user.email=grade@invalid',
            'commit','-qm','base'],cwd=root,check=True)
        tracked.write_text(tracked.read_text().replace('// tracked 020','// tracked changed 020'))
        fresh = root / 'new file.rs'
        fresh.write_text(''.join(f'// fresh source {line:03d}\n' for line in range(1, 46)))
        terminal = Terminal(root, None, binary=binary,
            path='/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin')
        try:
            terminal.wait('hrns Full')
            start = len(terminal.data)
            terminal.send('/diff\r')
            terminal.wait('変更レビュー',start=start,seconds=12)
            terminal.wait('Git 変更一覧:',start=start,seconds=12)
            terminal.send('n')
            time.sleep(.2)
            terminal.send('n')
            time.sleep(.2)
            start = len(terminal.data)
            terminal.send('\r')
            try:
                terminal.wait('ファイル new file.rs',start=start,seconds=8)
                opened = b'// fresh source 001' in terminal.data[start:]
            except AssertionError:
                opened = False
            back = len(terminal.data)
            terminal.send('\x1b')
            terminal.wait('変更レビュー',start=back,seconds=8)
            back = len(terminal.data)
            terminal.send('\x1b')
            terminal.wait('MESSAGE',start=back,seconds=8)
            terminal.send('/quit\r')
            exited = terminal.finish()
            restored = json.loads(terminal.restored.read_text()) is True
            events = root / '.hrns/main.jsonl'
            no_model = not events.exists() or not any(json.loads(line).get('type')=='user'
                for line in events.read_text().splitlines())
            return {'pass':opened and exited==0 and restored and no_model,
                'opened_untracked':opened,'terminal_exit':exited,
                'terminal_restored':restored,'no_model_turn':no_model}
        finally:
            terminal.close()


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary',required=True,type=Path)
    args=parser.parse_args()
    result=grade(args.binary)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    raise SystemExit(0 if result['pass'] else 1)
