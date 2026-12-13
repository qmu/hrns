"""Independent actual Full TUI grade for hash-bound read_many source rows."""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile

from test_native_terminal import Terminal
from test_native_web import call


def grade(binary):
    with tempfile.TemporaryDirectory(prefix='hrns-read-many-receipt-grade-', dir='/tmp') as tmp:
        base=Path(tmp); root=base/'workspace'; root.mkdir()
        original='fn original() {}\n'
        changed='fn changed() {}\n'
        digest=hashlib.sha256(original.encode()).hexdigest()
        (root/'example.rs').write_text(original)
        fixture=base/'fixture.json'
        fixture.write_text(json.dumps([
            call('read_many',{'ranges':[{'path':'example.rs','start_line':1,'end_line':1}]}),
            call('write',{'path':'example.rs','content':changed}),
            call('edit',{'path':'example.rs','old':'original','new':'replayed',
                         'expected_sha256':digest}),
            {'role':'assistant','content':'Read receipt and stale guard recorded.'}]))
        terminal=Terminal(root,fixture,binary=binary)
        try:
            terminal.wait('hrns Full')
            terminal.send('Read the source, then reject a stale guarded edit.\r')
            terminal.wait('Read receipt and stale guard recorded.',seconds=20)
            events=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
            tools=[row for row in events if row.get('type')=='tool_end'
                   and row.get('name') in ('read_many','write','edit')]
            terminal.send('/quit\r')
            restored=terminal.finish()==0 and json.loads(terminal.restored.read_text()) is True
        finally:
            terminal.close()
        rows=json.loads(tools[0]['result']) if len(tools)==3 and not tools[0].get('is_error') else []
        receipt=rows[0] if len(rows)==1 else {}
        checks={
            'terminal_restored':restored,
            'three_tool_results':len(tools)==3,
            'read_content':original.rstrip('\n') in receipt.get('content',''),
            'read_sha256':receipt.get('sha256')==digest,
            'stale_edit_rejected':len(tools)==3 and tools[1].get('is_error') is False
                and tools[2].get('is_error') is True,
            'changed_file_preserved':(root/'example.rs').read_text()==changed,
        }
        return {'pass':all(checks.values()),'checks':checks}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary',required=True,type=Path)
    result=grade(parser.parse_args().binary)
    print(json.dumps(result,indent=2))
    raise SystemExit(0 if result['pass'] else 1)
