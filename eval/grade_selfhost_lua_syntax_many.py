"""Independent actual Full TUI grade for bounded multi-file bundled Lua syntax checks."""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile

from test_native_terminal import Terminal
from test_native_web import call


def grade(binary):
    with tempfile.TemporaryDirectory(prefix='hrns-lua-syntax-many-grade-', dir='/tmp') as tmp:
        base=Path(tmp); root=base/'workspace'; root.mkdir()
        source={'one.lua':'return 1\n','two.lua':'local n = 2\nreturn n\n'}
        for name, content in source.items(): (root/name).write_text(content)
        (root/'bad.lua').write_text('local =\n')
        fixture=base/'fixture.json'
        fixture.write_text(json.dumps([
            call('lua_syntax_many',{'paths':['one.lua','two.lua']}),
            call('lua_syntax_many',{'paths':['one.lua','bad.lua','two.lua']}),
            {'role':'assistant','content':'Bundled Lua syntax results recorded.'}]))
        terminal=Terminal(root,fixture,binary=binary)
        try:
            terminal.wait('hrns Full')
            terminal.send('Check both Lua files with one bundled tool call.\r')
            terminal.wait('Bundled Lua syntax results recorded.',seconds=20)
            events=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
            tools=[row for row in events if row.get('type')=='tool_end'
                   and row.get('name')=='lua_syntax_many']
            terminal.send('/quit\r')
            restored=terminal.finish()==0 and json.loads(terminal.restored.read_text()) is True
        finally:
            terminal.close()
        rows=[]; mixed=[]
        if len(tools)==2 and all(row.get('is_error') is False for row in tools):
            try:
                rows=json.loads(tools[0]['result'])
                mixed=json.loads(tools[1]['result'])
            except (TypeError,ValueError): pass
        by_path={row.get('path'):row for row in rows if isinstance(row,dict)} if isinstance(rows,list) else {}
        mixed_by_path={row.get('path'):row for row in mixed if isinstance(row,dict)} if isinstance(mixed,list) else {}
        checks={
            'terminal_restored':restored,
            'two_tool_results':len(tools)==2 and all(row.get('is_error') is False for row in tools),
            'two_ordered_rows':isinstance(rows,list) and [row.get('path') for row in rows
                if isinstance(row,dict)]==['one.lua','two.lua'],
            'valid_bound_hashes':all(by_path.get(name,{}).get('syntax')=='valid' and
                by_path[name].get('sha256')==hashlib.sha256(content.encode()).hexdigest()
                for name,content in source.items()),
            'invalid_file_isolated':isinstance(mixed,list) and
                [row.get('path') for row in mixed if isinstance(row,dict)]==
                ['one.lua','bad.lua','two.lua'] and
                isinstance(mixed_by_path.get('bad.lua',{}).get('error'),str) and
                all(mixed_by_path.get(name,{}).get('sha256')==
                    hashlib.sha256(content.encode()).hexdigest()
                    for name,content in source.items()),
        }
        return {'pass':all(checks.values()),'checks':checks}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary',required=True,type=Path)
    result=grade(parser.parse_args().binary)
    print(json.dumps(result,indent=2))
    raise SystemExit(0 if result['pass'] else 1)
