"""Independent actual PTY check for Ctrl+P/N composer history navigation."""
import argparse
import json
from pathlib import Path
import tempfile

from test_native_terminal import Terminal


def grade(binary):
    with tempfile.TemporaryDirectory(prefix='hrns-ctrl-pn-grade-', dir='/tmp') as tmp:
        root = Path(tmp) / 'workspace'; root.mkdir()
        fixture = Path(tmp) / 'fixture.json'
        fixture.write_text(json.dumps([
            {'role': 'assistant', 'content': 'FIRST_DONE'},
            {'role': 'assistant', 'content': 'SECOND_DONE'},
            {'role': 'assistant', 'content': 'THIRD_DONE'},
        ]))
        terminal = Terminal(root, fixture, binary=binary)
        try:
            terminal.wait('hrns Full')
            terminal.send('history α😊\r')
            terminal.wait('FIRST_DONE', seconds=12)
            terminal.wait('終了 0', seconds=8)
            terminal.send('\x10\r')
            terminal.wait('SECOND_DONE', seconds=12)
            terminal.wait('終了 0', seconds=8)
            # Ctrl+P recalls the sent prompt; Ctrl+N restores the unsent draft.
            terminal.send('draft β\x10\x0e\r')
            terminal.wait('THIRD_DONE', seconds=12)
            terminal.wait('終了 0', seconds=8)
            terminal.send('/quit\r')
            exited = terminal.finish()
            events = [json.loads(line) for line in (root / '.hrns/main.jsonl').read_text().splitlines()]
            prompts = [event['text'] for event in events if event.get('type') == 'user']
            restored = json.loads(terminal.restored.read_text()) is True
            return {'pass': exited == 0 and prompts == ['history α😊', 'history α😊', 'draft β'] and restored,
                    'terminal_exit': exited, 'prompts': prompts, 'terminal_restored': restored}
        finally:
            terminal.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', required=True, type=Path)
    args = parser.parse_args()
    result = grade(args.binary)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(0 if result['pass'] else 1)
