"""Independent offline PTY check for Full composer Ctrl+U/K line editing."""
import argparse
import json
from pathlib import Path
import tempfile

from test_native_terminal import Terminal


def grade(binary):
    with tempfile.TemporaryDirectory(prefix='hrns-composer-grade-', dir='/tmp') as tmp:
        root = Path(tmp) / 'workspace'; root.mkdir()
        fixture = Path(tmp) / 'fixture.json'
        fixture.write_text(json.dumps([{'role':'assistant','content':'FIXTURE_DONE'}]))
        terminal = Terminal(root, fixture, binary=binary)
        try:
            terminal.wait('hrns Full')
            terminal.send('\x1b[200~first\n漢字😊mid終端\x1b[201~')
            terminal.send('\x1b[D\x1b[D')
            terminal.send('\x15\x15')  # Delete to logical line start, then no-op there.
            terminal.send('新')
            terminal.send('\x0b\x0b')  # Delete to logical line end, then no-op there.
            terminal.send('\x1b[200~\nlast\x1b[201~\r')
            terminal.wait('FIXTURE_DONE', seconds=12)
            terminal.wait('終了 0', seconds=8)
            terminal.send('/quit\r')
            exited = terminal.finish()
            events = [json.loads(line) for line in (root / '.hrns/main.jsonl').read_text().splitlines()]
            prompts = [event['text'] for event in events if event.get('type') == 'user']
            return {'pass': exited == 0 and prompts == ['first\n新\nlast']
                    and json.loads(terminal.restored.read_text()) is True,
                    'terminal_exit': exited, 'prompts': prompts,
                    'terminal_restored': json.loads(terminal.restored.read_text()) is True}
        finally:
            terminal.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', required=True, type=Path)
    args = parser.parse_args()
    result = grade(args.binary)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(0 if result['pass'] else 1)
