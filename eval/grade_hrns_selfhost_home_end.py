"""Independent actual PTY check for logical-line Home/End in Full composer."""
import argparse
import json
from pathlib import Path
import tempfile

from test_native_terminal import Terminal


def grade(binary):
    with tempfile.TemporaryDirectory(prefix='hrns-home-end-grade-', dir='/tmp') as tmp:
        root = Path(tmp) / 'workspace'; root.mkdir()
        fixture = Path(tmp) / 'fixture.json'
        fixture.write_text(json.dumps([{'role': 'assistant', 'content': 'HOME_END_DONE'}]))
        terminal = Terminal(root, fixture, binary=binary)
        try:
            terminal.wait('hrns Full')
            terminal.send('\x1b[200~first\n漢字😊mid\nlast\x1b[201~')
            terminal.send('\x1b[A')  # Up from last to the middle line.
            terminal.send('\x1b[H')  # Home of the middle line.
            terminal.send('〈')
            terminal.send('\x1b[F')  # End of the middle line.
            terminal.send('〉')
            terminal.send('\r')
            terminal.wait('HOME_END_DONE', seconds=12)
            terminal.wait('終了 0', seconds=8)
            terminal.send('/quit\r')
            exited = terminal.finish()
            events = [json.loads(line) for line in (root / '.hrns/main.jsonl').read_text().splitlines()]
            prompts = [event['text'] for event in events if event.get('type') == 'user']
            restored = json.loads(terminal.restored.read_text()) is True
            return {'pass': exited == 0 and prompts == ['first\n〈漢字😊mid〉\nlast'] and restored,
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
