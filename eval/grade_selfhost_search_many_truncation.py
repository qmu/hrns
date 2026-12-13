"""Independent actual Full TUI grade for search_many truncation causes."""
import argparse
import json
from pathlib import Path
import tempfile

from test_native_terminal import Terminal
from test_native_web import call


def grade(binary):
    with tempfile.TemporaryDirectory(prefix='hrns-search-many-grade-', dir='/tmp') as tmp:
        base = Path(tmp)
        root = base / 'workspace'; root.mkdir()
        large = root / 'large'; large.mkdir()
        for index in range(2100):
            (large / f'{index:04}.txt').write_text('')
        hits = root / 'hits'; hits.mkdir()
        (hits / 'one.txt').write_text('needle\nneedle\nneedle\nunique\n')
        fixture = base / 'fixture.json'
        fixture.write_text(json.dumps([call('search_many', {'queries':[
            {'query':'absent','path':'large'},
            {'query':'needle','path':'hits','max_matches':2},
            {'query':'unique','path':'hits'}]}),
            {'role':'assistant','content':'Searched all scopes.'}]))
        terminal = Terminal(root, fixture, binary=binary)
        try:
            terminal.wait('hrns Full')
            terminal.send('Search the three scopes.\r')
            terminal.wait('Searched all scopes.', seconds=20)
            events = [json.loads(line) for line in (root / '.hrns/main.jsonl').read_text().splitlines()]
            raw = next(row['result'] for row in events if row.get('type') == 'tool_end'
                       and row.get('name') == 'search_many')
            rows = json.loads(raw)
            terminal.send('/quit\r')
            terminal_ok = terminal.finish() == 0 and json.loads(terminal.restored.read_text()) is True
        finally:
            terminal.close()
        large_row, capped_row, clean_row = rows
        checks = {
            'terminal_restored': terminal_ok,
            'bounded_output': len(raw.encode()) <= 16 * 1024,
            'listing_cap_is_distinct': large_row.get('matches') == []
                and large_row.get('truncated') is True
                and large_row.get('listing_truncated') is True,
            'match_cap_is_distinct': len(capped_row.get('matches', [])) == 2
                and capped_row.get('truncated') is True
                and capped_row.get('listing_truncated') is False,
            'clean_query_is_complete': len(clean_row.get('matches', [])) == 1
                and clean_row.get('truncated') is False
                and clean_row.get('listing_truncated') is False,
            'independent_query_rows': [row.get('query') for row in rows]
                == ['absent','needle','unique'],
        }
        return {'pass':all(checks.values()),'checks':checks,'result_bytes':len(raw.encode()),
                'rows':rows}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', required=True, type=Path)
    result = grade(parser.parse_args().binary)
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result['pass'] else 1)
