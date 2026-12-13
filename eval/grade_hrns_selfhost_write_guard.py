"""Independent fixed-response check for an optional Full write content guard."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile


def schema(binary, preset):
    with tempfile.TemporaryDirectory(prefix='hrns-write-schema-', dir='/tmp') as tmp:
        output = subprocess.check_output([str(binary), '--root', tmp, '--preset', preset,
            '--list-tools'], text=True, timeout=20, env={'HOME':tmp, 'PATH':''})
    return next(tool['function']['parameters'] for tool in json.loads(output)
                if tool['function']['name'] == 'write')


def invoke(binary, arguments, original=None):
    with tempfile.TemporaryDirectory(prefix='hrns-write-guard-grade-', dir='/tmp') as tmp:
        root = Path(tmp) / 'workspace'; root.mkdir()
        target = root / 'a.txt'
        if original is not None: target.write_text(original)
        fixture = Path(tmp) / 'fixture.json'
        fixture.write_text(json.dumps([{'choices':[{'message':{'role':'assistant',
            'tool_calls':[{'id':'guarded-write','type':'function',
                'function':{'name':'write','arguments':json.dumps(arguments)}}]},
            'finish_reason':'tool_calls'}], 'usage':{'total_tokens':7}},
            {'role':'assistant','content':'Done.'}]))
        run = subprocess.run([str(binary), '--root', str(root), '--preset', 'full',
            '--fixture', str(fixture), '-p', 'Apply the guarded write.'],
            capture_output=True, text=True, timeout=30,
            env={'HOME':tmp, 'PATH':'', 'TMPDIR':tmp})
        state = json.loads((root / '.hrns/main.json').read_text())
        rows = [row['content'] for row in state['messages'] if row['role'] == 'tool']
        try: result = json.loads(rows[0])
        except (IndexError, ValueError): result = {'error':'missing tool result'}
        return {'exit':run.returncode, 'content':target.read_text() if target.exists() else None,
                'result':result}


def grade(binary):
    original = 'before\n'
    good = hashlib.sha256(original.encode()).hexdigest()
    valid = invoke(binary, {'path':'a.txt','content':'after\n','expected_sha256':good}, original)
    mismatch = invoke(binary, {'path':'a.txt','content':'after\n',
        'expected_sha256':'0' * 64}, original)
    missing = invoke(binary, {'path':'a.txt','content':'after\n','expected_sha256':good})
    malformed = invoke(binary, {'path':'a.txt','content':'after\n',
        'expected_sha256':'XYZ'}, original)
    ordinary = invoke(binary, {'path':'a.txt','content':'created\n'})
    full, standard = schema(binary,'full'), schema(binary,'standard')
    checks = {
        'full_schema_only': 'expected_sha256' in full['properties'] and
            'expected_sha256' not in standard['properties'],
        'matching_guard_writes': valid['exit'] == 0 and valid['content'] == 'after\n'
            and 'error' not in valid['result'],
        'mismatch_keeps_original': mismatch['exit'] == 0 and mismatch['content'] == original
            and bool(mismatch['result'].get('error'))
            and 'unknown argument' not in mismatch['result']['error'],
        'missing_guarded_file_stays_missing': missing['exit'] == 0 and missing['content'] is None
            and bool(missing['result'].get('error'))
            and 'unknown argument' not in missing['result']['error'],
        'malformed_guard_rejected': malformed['exit'] == 0 and malformed['content'] == original
            and bool(malformed['result'].get('error'))
            and 'unknown argument' not in malformed['result']['error'],
        'unguarded_create_still_works': ordinary['exit'] == 0 and ordinary['content'] == 'created\n'
            and 'error' not in ordinary['result'],
    }
    return {'pass':all(checks.values()), 'checks':checks,
            'results':{'valid':valid,'mismatch':mismatch,'missing':missing,
                       'malformed':malformed,'ordinary':ordinary}}


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary',required=True,type=Path)
    result=grade(parser.parse_args().binary)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    raise SystemExit(0 if result['pass'] else 1)
