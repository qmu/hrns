"""Independent actual Full TUI grade for guarded single-file edit."""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile

from test_native_terminal import Terminal
from test_native_web import call


def grade(binary):
    with tempfile.TemporaryDirectory(prefix='hrns-edit-receipt-grade-', dir='/tmp') as tmp:
        base=Path(tmp)
        root=base/'workspace';root.mkdir()
        source=root/'module.lua'
        original='local value = "old"\nreturn value\n'
        source.write_text(original)
        receipt=hashlib.sha256(original.encode()).hexdigest()
        fixture=base/'fixture.json'
        fixture.write_text(json.dumps([
            call('edit',{'path':'module.lua','old':'"old"','new':'"new"',
                'expected_sha256':receipt}),
            call('edit',{'path':'module.lua','old':'"new"','new':'"bad"',
                'expected_sha256':receipt}),
            {'role':'assistant','content':'Checked both edits.'}]))
        terminal=Terminal(root,fixture,binary=binary)
        try:
            terminal.wait('hrns Full')
            terminal.send('Apply one guarded edit and reject a stale receipt.\r')
            terminal.wait('Checked both edits.',seconds=20)
            events=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
            edits=[row for row in events if row.get('type')=='tool_end' and row.get('name')=='edit']
            terminal.send('/quit\r')
            restored=terminal.finish()==0 and json.loads(terminal.restored.read_text()) is True
        finally:
            terminal.close()
        checks={
            'terminal_restored':restored,
            'both_results_visible':len(edits)==2,
            'first_edit_applied':source.read_text()=='local value = "new"\nreturn value\n',
            'first_receipt_accepted':len(edits)==2 and edits[0].get('is_error') is False,
            'stale_receipt_rejected':len(edits)==2 and edits[1].get('is_error') is True
                and 'expected_sha256' in edits[1].get('result',''),
        }
        return {'pass':all(checks.values()),'checks':checks}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary',required=True,type=Path)
    result=grade(parser.parse_args().binary)
    print(json.dumps(result,indent=2))
    raise SystemExit(0 if result['pass'] else 1)
