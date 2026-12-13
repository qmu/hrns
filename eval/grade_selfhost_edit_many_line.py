"""Independent actual Full TUI grade for line-selected multi-file edits."""
import argparse
import json
from pathlib import Path
import tempfile

from test_native_terminal import Terminal
from test_native_web import call


def grade(binary):
    with tempfile.TemporaryDirectory(prefix='hrns-edit-many-line-grade-', dir='/tmp') as tmp:
        base=Path(tmp); root=base/'workspace'; root.mkdir()
        for name, content in {'repeat.lua':'return 1\nreturn 1\n',
                              'second.lua':'return 3\n',
                              'ambiguous.lua':'return 4\nreturn 4\n',
                              'untouched.lua':'return 5\n'}.items():
            (root/name).write_text(content)
        fixture=base/'fixture.json'
        fixture.write_text(json.dumps([
            call('edit_many',{'changes':[
                {'path':'repeat.lua','old':'return 1','new':'return 2','at_line':2},
                {'path':'second.lua','old':'return 3','new':'return 6'}]}),
            call('edit_many',{'changes':[
                {'path':'ambiguous.lua','old':'return 4','new':'return 7'},
                {'path':'untouched.lua','old':'return 5','new':'return 8'}]}),
            {'role':'assistant','content':'Line-selected edit outcomes recorded.'}]))
        terminal=Terminal(root,fixture,binary=binary)
        try:
            terminal.wait('hrns Full')
            terminal.send('Select line two in the first multi-file edit.\r')
            terminal.wait('Line-selected edit outcomes recorded.',seconds=20)
            events=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
            edits=[row for row in events if row.get('type')=='tool_end'
                   and row.get('name')=='edit_many']
            terminal.send('/quit\r')
            restored=terminal.finish()==0 and json.loads(terminal.restored.read_text()) is True
        finally:
            terminal.close()
        checks={
            'terminal_restored':restored,
            'two_results':len(edits)==2,
            'selected_line_only':(root/'repeat.lua').read_text()=='return 1\nreturn 2\n',
            'other_file_changed':(root/'second.lua').read_text()=='return 6\n',
            'ambiguous_batch_unchanged':(root/'ambiguous.lua').read_text()=='return 4\nreturn 4\n'
                and (root/'untouched.lua').read_text()=='return 5\n',
            'first_reported_success':len(edits)==2 and edits[0].get('is_error') is False
                and json.loads(edits[0]['result']).get('changed_paths')==['repeat.lua','second.lua'],
            'ambiguity_reported':len(edits)==2 and edits[1].get('is_error') is True
                and 'ambiguous' in edits[1].get('result',''),
        }
        return {'pass':all(checks.values()),'checks':checks}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary',required=True,type=Path)
    result=grade(parser.parse_args().binary)
    print(json.dumps(result,indent=2))
    raise SystemExit(0 if result['pass'] else 1)
