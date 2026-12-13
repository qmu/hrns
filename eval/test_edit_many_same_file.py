"""Native Standard/Full same-file batching, original offsets and no partial preflight writes."""
import hashlib,json,subprocess,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];BIN=ROOT/'target/debug/hrns'

def call(args,name='edit_many'):return dict(role='assistant',tool_calls=[dict(id=name,type='function',function=dict(name=name,arguments=json.dumps(args)))])

class SameFileBatch(unittest.TestCase):
    def run_case(self,preset,changes,initial,unverified=False):
        with tempfile.TemporaryDirectory(prefix='hrns-edit-group-',dir='/tmp') as tmp:
            root=Path(tmp)/'root';root.mkdir()
            for name,text in initial.items():
                path=root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(text)
            fixture=Path(tmp)/'fixture.json'
            final=[call(dict(finish='Batch applied; source not compiled in this control.',finish_status='partial'),'plan')]*2 if unverified else [dict(role='assistant',content='Finished.')]
            fixture.write_text(json.dumps([call(dict(changes=changes)),*final]))
            done=subprocess.run([str(BIN),'--preset',preset,'--root',str(root),'--fixture',str(fixture),'-p','Apply the batch.'],capture_output=True,text=True,timeout=15)
            self.assertEqual(done.returncode,0,done.stderr)
            events=[json.loads(l) for l in (root/'.hrns/main.jsonl').read_text().splitlines()]
            result=next(e for e in events if e.get('type')=='tool_end' and e.get('name')=='edit_many')
            if unverified:self.assertEqual([e['status'] for e in events if e.get('type')=='done'],['partial'])
            return result,{name:(root/name).read_text() for name in initial}
    def test_repeated_path_uses_original_lines_and_reports_each_file_once(self):
        for preset in ['standard','full']:
            with self.subTest(preset=preset):
                original='a\nb\nx\nx\n';digest=hashlib.sha256(original.encode()).hexdigest()
                result,files=self.run_case(preset,[dict(path='a.txt',old='a',new='a\nADDED',expected_sha256=digest),dict(path='b.txt',old='other',new='OTHER'),dict(path='a.txt',old='x',new='z',at_line=4)],{'a.txt':original,'b.txt':'other'})
                self.assertFalse(result['is_error']);value=json.loads(result['result'])
                self.assertEqual(value['changed_paths'],['a.txt','b.txt']);self.assertEqual(value['files'],2)
                self.assertEqual(files,{'a.txt':'a\nADDED\nb\nx\nz\n','b.txt':'OTHER'})
    def test_all_preflight_failures_leave_every_file_unchanged(self):
        original={'a.txt':'alpha beta\n','b.txt':'other'}
        cases=[([dict(path='a.txt',old='alpha',new='alpha beta'),dict(path='a.txt',old=' beta',new='')],'combined replacements equal original'),
               ([dict(path='a.txt',old='alpha beta',new='first'),dict(path='a.txt',old='beta',new='second')],'overlap'),
               ([dict(path='a.txt',old='alpha',new='absent'),dict(path='a.txt',old='absent',new='next')],'old text not found'),
               ([dict(path='a.txt',old='alpha',new='ALPHA'),dict(path='a.txt',old='beta',new='BETA',expected_sha256='0'*64)],'expected_sha256 mismatch')]
        for preset in ['standard','full']:
            for changes,error in cases:
                with self.subTest(preset=preset,error=error):
                    result,files=self.run_case(preset,[dict(path='b.txt',old='other',new='OTHER'),*changes],original)
                    self.assertTrue(result['is_error']);self.assertIn(error,result['result']);self.assertEqual(files,original)

    def test_original_failed_lru_batch_replays_without_model_or_compile_claim(self):
        frozen=ROOT/'eval/evidence/debug-lru-comparison-20261113/run-1/1-hrns'
        for line in (frozen/'candidate.stdout').read_text().splitlines():
            event=json.loads(line).get('event',{})
            if event.get('type')=='tool_end' and event.get('name')=='edit_many' and event.get('is_error'):
                changes=json.loads(event['arguments'])['changes'];break
        initial={str(p.relative_to(frozen/'seed')):p.read_text() for p in (frozen/'seed').rglob('*') if p.is_file()}
        expected=dict(initial)
        for path in {c['path'] for c in changes}:
            original=initial[path];ranges=[]
            for c in changes:
                if c['path']!=path:continue
                at=original.index(c['old']);self.assertEqual(original.count(c['old']),1)
                ranges.append((at,at+len(c['old']),c['new']))
            for start,end,new in sorted(ranges,reverse=True):expected[path]=expected[path][:start]+new+expected[path][end:]
        result,files=self.run_case('full',changes,initial,True)
        self.assertFalse(result['is_error']);self.assertEqual(files,expected)
        self.assertEqual(json.loads(result['result'])['files'],3)
