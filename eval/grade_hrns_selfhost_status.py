"""Independent actual PTY check for a local Full /status command."""
import argparse
import json
from pathlib import Path
import re
import tempfile

from test_native_terminal import Terminal


def grade(binary):
    with tempfile.TemporaryDirectory(prefix='hrns-status-grade-', dir='/tmp') as tmp:
        root = Path(tmp) / 'workspace'; root.mkdir()
        fixture = Path(tmp) / 'fixture.json'
        fixture.write_text(json.dumps([{'role': 'assistant', 'content': 'STATUS_FIXTURE_DONE'}]))
        terminal = Terminal(root, fixture, binary=binary)
        try:
            terminal.wait('hrns Full')
            terminal.send('Say the fixture marker.\r')
            terminal.wait('STATUS_FIXTURE_DONE', seconds=12)
            terminal.wait('終了 0', seconds=8)
            before = [json.loads(line) for line in (root / '.hrns/main.jsonl').read_text().splitlines()]
            assistant = next(event for event in reversed(before) if event.get('type') == 'assistant')
            terminal.send('/status\r')
            visible = True
            try:
                terminal.wait('実行状況', seconds=3)
            except AssertionError:
                visible = False
            clean = re.sub(rb'\x1b\[[0-9;?]*[A-Za-z]', b'', terminal.data).decode('utf-8', 'replace')
            tail = clean[clean.rfind('実行状況'):][:220] if visible else ''
            events = [json.loads(line) for line in (root / '.hrns/main.jsonl').read_text().splitlines()]
            terminal.send('/quit\r')
            exited = terminal.finish()
            restored = json.loads(terminal.restored.read_text()) is True
            local = len(events) == len(before) and sum(e.get('type') == 'run_start' for e in events) == 1
            present = (visible and 'main' in tail and 'exec' in tail
                and str(assistant['requests']) in tail and str(assistant['tokens']) in tail)
            return {'pass': exited == 0 and restored and local and present,
                    'terminal_exit': exited, 'terminal_restored': restored,
                    'local_command': local, 'status_fields_visible': present,
                    'requests': assistant['requests'], 'tokens': assistant['tokens']}
        finally:
            terminal.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', required=True, type=Path)
    args = parser.parse_args()
    result = grade(args.binary)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(0 if result['pass'] else 1)
