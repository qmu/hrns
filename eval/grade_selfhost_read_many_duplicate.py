"""Independent actual Full TUI grade for duplicate read_many ranges."""
import argparse
import json
from pathlib import Path
import tempfile

from test_native_terminal import Terminal
from test_native_web import call


def grade(binary):
    with tempfile.TemporaryDirectory(prefix='hrns-read-many-duplicate-grade-', dir='/tmp') as tmp:
        base = Path(tmp)
        root = base / 'workspace'; root.mkdir()
        (root / 'src').mkdir()
        (root / 'src/first.rs').write_text(''.join(
            f'fn first_{line}() {{}}\n' for line in range(1, 401)))
        (root / 'src/second.rs').write_text('fn second() {}\n')
        fixture = base / 'fixture.json'
        fixture.write_text(json.dumps([call('read_many', {'ranges': [
            {'path':'src/first.rs','start_line':100,'end_line':120},
            {'path':'src/first.rs','start_line':100,'end_line':120},
            {'path':'src/second.rs','start_line':1,'end_line':1}]}),
            {'role':'assistant','content':'Read ranges.'}]))
        terminal = Terminal(root, fixture, binary=binary)
        try:
            terminal.wait('hrns Full')
            terminal.send('Read the same source range twice and another file.\r')
            terminal.wait('Read ranges.', seconds=20)
            events = [json.loads(line) for line in (root / '.hrns/main.jsonl').read_text().splitlines()]
            raw = next(row['result'] for row in events if row.get('type') == 'tool_end'
                       and row.get('name') == 'read_many')
            rows = json.loads(raw)
            terminal.send('/quit\r')
            restored = terminal.finish() == 0 and json.loads(terminal.restored.read_text()) is True
        finally:
            terminal.close()
        first, duplicate, other = rows
        checks = {
            'terminal_restored': restored,
            'bounded_output': len(raw.encode()) <= 16 * 1024,
            'first_range_read': first.get('path') == 'src/first.rs'
                and '100: fn first_100()' in first.get('content','')
                and '120: fn first_120()' in first.get('content',''),
            'duplicate_reports_coverage': duplicate.get('path') == 'src/first.rs'
                and duplicate.get('content') == ''
                and duplicate.get('already_read_through',0) >= 120,
            'other_range_independent': other.get('path') == 'src/second.rs'
                and '1: fn second()' in other.get('content',''),
        }
        return {'pass':all(checks.values()),'checks':checks,'result_bytes':len(raw.encode())}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', required=True, type=Path)
    result = grade(parser.parse_args().binary)
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result['pass'] else 1)
