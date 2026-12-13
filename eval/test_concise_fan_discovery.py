import copy,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import concise_fan_discovery as d

class Discovery(unittest.TestCase):
    def test_artifact_grade_requires_exact_integer_totals_and_unchanged_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/'work';root.mkdir();record=Path(tmp)/'grade'
            for name,text in d.SEED.items():
                p=root/name;p.parent.mkdir(exist_ok=True);p.write_text(text)
            out=root/'totals.json';out.write_text(json.dumps(d.EXPECTED))
            self.assertTrue(d.grade('fan',root,record)['accepted'])
            for bad in [dict(d.EXPECTED,a=True),dict(d.EXPECTED,a=12.0),dict(d.EXPECTED,x=0),[12,-7,14]]:
                out.write_text(json.dumps(bad));self.assertFalse(d.grade('fan',root,record)['functional_accepted'])
            out.write_text(json.dumps(d.EXPECTED));(root/'inputs/a.txt').write_text('changed')
            result=d.grade('fan',root,record);self.assertTrue(result['functional_accepted']);self.assertFalse(result['accepted'])
    def test_help_order_and_worker_usage_are_required_separately_from_artifact(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            fan={'type':'tool_end','name':'fan','is_error':False,'arguments':'{}','result':json.dumps({'summary':{'model_calls':0,'requests':0}})}
            help={'type':'tool_end','name':'tool_help','is_error':False,'result':'fan.map(jobs)'}
            end={'type':'fan_end','ok':True}
            raw=dict(grade={'accepted':True},native_completed=True)
            usage=dict(known_tokens=100,known_micro_usd=165,unresolved_reserved_tokens=0)
            with patch.object(d,'uncertain',return_value=False),patch.object(d,'ledger_usage',return_value=usage):
                for events,status in [([help,fan,end],'accepted'),([fan,help,end],'rejected'),([fan,end],'rejected')]:
                    (root/'candidate.stdout').write_text(''.join(json.dumps({'event':e})+'\n' for e in events))
                    self.assertEqual(d.assess(raw,root,{},root/'wallet',scripted=True)['status'],status)
                bad=copy.deepcopy(fan);bad['result']=json.dumps({'summary':{'model_calls':1,'requests':1}})
                (root/'candidate.stdout').write_text(''.join(json.dumps({'event':e})+'\n' for e in [help,bad,end]))
                self.assertEqual(d.assess(raw,root,{},root/'wallet',scripted=True)['status'],'rejected')
                usage['unresolved_reserved_tokens']=1178000
                self.assertEqual(d.assess(raw,root,{},root/'wallet',scripted=True)['status'],'inconclusive')
    def test_registration_claim_prevents_retry_after_execution_crash(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);path=root/'plan.json';path.write_text('{}')
            with patch.object(d,'check',return_value={}),patch.object(d,'cell',side_effect=RuntimeError('crash')) as cell:
                with self.assertRaises(RuntimeError):d.run(path,root/'one')
                with self.assertRaises(FileExistsError):d.run(path,root/'two')
                self.assertEqual(cell.call_count,1)
                self.assertTrue((root/'fan-discovery-execution-claim.json').is_file())

    def test_user_task_does_not_explicitly_direct_help_discovery(self):
        self.assertNotIn('tool_help',d.PROMPT);self.assertNotIn('tool_help',d.SEED['README.md'])
        self.assertEqual(d.LIMIT['requests'],8)

if __name__=='__main__':unittest.main()
