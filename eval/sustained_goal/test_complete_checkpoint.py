"""Native build binding and composite refusal controls; no model candidates rescored."""
import os
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from checkpoint import capture,verify
from complete_checkpoint import evaluate,bound_binary,build

@unittest.skipUnless(sys.platform=='darwin','explicit macOS build/evaluation')
class CompleteCheckpoint(unittest.TestCase):
    def retain(self,output,name,source=None):
        if os.environ.get('HRNS_COMPLETE_CHECKPOINT_RECORDS'):
            records=Path(os.environ['HRNS_COMPLETE_CHECKPOINT_RECORDS']);records.mkdir(exist_ok=True)
            shutil.copytree(output,records/name,ignore=shutil.ignore_patterns('receivables'))
            if source is not None:shutil.copy2(source,records/'fixture.rs')

    def setup_case(self,root):
        workspace=root/'workspace';shutil.copytree(Path(__file__).parent/'task-development/seed',workspace)
        private=root/'private';private.mkdir();checkpoint=root/'checkpoint'
        return workspace,private,checkpoint

    def test_same_verified_build_reaches_both_graders_but_no_log_review_cannot_accept(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);workspace,private,checkpoint=self.setup_case(root)
            (workspace/'operations/store').mkdir(parents=True)
            (workspace/'operations/store/state').write_text('known-state')
            (workspace/'operations/log.md').write_text('Scripted fixture only; no factual review claimed.')
            (workspace/'operations/handover.backup').write_text('known-state')
            # Known transport fixture, intentionally not an implementation of the task.
            (workspace/'src/main.rs').write_text(r'''
use std::{env,fs,path::Path,process};
fn main(){let a:Vec<String>=env::args().collect();if a.len()<3{process::exit(2)}
match a[1].as_str(){
"restore"=>{if fs::read_to_string(&a[3]).unwrap_or_default()!="known-state"{process::exit(2)}
if fs::create_dir(&a[2]).is_err(){process::exit(2)}fs::write(Path::new(&a[2]).join("state"),"known-state").unwrap();},
"audit"=>println!("[{{\"id\":\"control\",\"customer\":\"fixture\",\"currency\":\"JPY\",\"amount_minor\":1,\"refunded_minor\":0,\"balance_minor\":1}}]"),
"summary"=>println!("{{\"invoice_count\":1,\"totals\":{{\"JPY\":1,\"USD\":0}}}}"),
"import"=>{if a[3].contains("conflict"){process::exit(2)}},_=>process::exit(2)}}''')
            manifest=capture(workspace,private,checkpoint);output=root/'result'
            result=evaluate(checkpoint,output,invoices=[dict(id='control',customer='fixture',currency='JPY',amount_minor=1)],refunds=[])
            self.retain(output,'complete',workspace/'src/main.rs')
            self.assertEqual(result['status'],'components_graded',(result,(output/'build/build.stderr').read_text()))
            self.assertFalse(result['functional']['grade_pass']);self.assertTrue(result['operational']['grade_pass'])
            self.assertFalse(result['grade_pass']);self.assertIsNone(result['component_pass']['factual_log'])
            self.assertEqual(result['log_review']['status'],'unexercised')
            binary,receipt=bound_binary(checkpoint,output/'build')
            self.assertEqual(receipt['binary_sha256'],result['operational']['binary_sha256'])
            self.assertEqual(verify(checkpoint),manifest)
            binary.write_bytes(b'changed artifact')
            with self.assertRaisesRegex(ValueError,'binding mismatch'):bound_binary(checkpoint,output/'build')
            with self.assertRaises(FileExistsError):evaluate(checkpoint,output,invoices=[],refunds=[])

    def test_weaker_review_policy_is_refused_before_build_or_review(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);workspace,private,checkpoint=self.setup_case(root);capture(workspace,private,checkpoint)
            called=[]
            result=evaluate(checkpoint,root/'result',invoices=[],refunds=[],log_reviewer=lambda *args:called.append(args),
                review_policy=dict(id='weaker',reviewer='untrusted-selection',criteria=dict(one='Only one easy check.')),command_records=root)
            self.assertEqual(result['status'],'inconclusive');self.assertFalse(result['grade_pass']);self.assertEqual(called,[])
            self.assertFalse((root/'result/build').exists())

    def test_build_script_cannot_silently_change_the_verified_source(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);workspace,private,checkpoint=self.setup_case(root)
            (workspace/'build.rs').write_text('fn main(){std::fs::write("src/generated.txt","changed source inventory").unwrap();}')
            before=capture(workspace,private,checkpoint)
            result=build(checkpoint,root/'build')
            self.retain(root/'build','source-mutation')
            self.assertEqual(result['exit_code'],0,result)
            self.assertEqual(result['status'],'inconclusive',result)
            self.assertEqual(result['error_type'],'Changed')
            self.assertFalse((root/'build/receivables').exists())
            self.assertEqual(verify(checkpoint),before)

    def test_broken_build_and_mutated_checkpoint_never_reach_graders(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);workspace,private,checkpoint=self.setup_case(root)
            (workspace/'src/main.rs').write_text('not rust');capture(workspace,private,checkpoint)
            result=evaluate(checkpoint,root/'bad',invoices=[],refunds=[])
            self.retain(root/'bad','broken-source')
            self.assertEqual(result['status'],'build_failed',result);self.assertNotIn('functional',result)
            self.assertIn('expected',(root/'bad/build/build.stderr').read_text())
            (checkpoint/'workspace/src/main.rs').write_text('changed captured bytes')
            rejected=build(checkpoint,root/'changed');self.retain(root/'changed','invalid-checkpoint');self.assertEqual(rejected['status'],'inconclusive')
            self.assertFalse((root/'changed/build-invocation.json').exists())

if __name__=='__main__':unittest.main()
