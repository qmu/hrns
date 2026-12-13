"""Actual native binary transport controls, not a task solution or model result."""
import hashlib
import json
import os
import shutil
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from checkpoint import capture,verify
from operational_checkpoint import evaluate

@unittest.skipUnless(sys.platform=='darwin','macOS evaluator')
class OperationalCheckpoint(unittest.TestCase):
    def test_native_control_runs_under_isolation_and_retains_full_result(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);workspace=root/'workspace';operations=workspace/'operations';(operations/'store').mkdir(parents=True)
            (operations/'store/state').write_text('known-state');(operations/'log.md').write_text('Fixture only.')
            (operations/'handover.backup').write_text('known-state')
            private=root/'private';private.mkdir();checkpoint=root/'checkpoint';manifest=capture(workspace,private,checkpoint)
            # Scripted native fixture, deliberately NOT a receivables implementation.
            # Only exercises real exec/restore/receipt command routing and confinement.
            src=root/'control.rs';src.write_text(r'''
use std::{env,fs,path::Path,process};
unsafe extern "C"{fn fork()->i32;}
fn main(){let a:Vec<String>=env::args().collect();
 assert!(fs::read(ORIGINAL).is_err());assert!(fs::metadata(ORIGINAL).is_err());
 assert!(std::net::TcpStream::connect("127.0.0.1:1").is_err());
 assert_eq!(unsafe{fork()},-1);
 match a[1].as_str(){
 "restore"=>{assert_eq!(fs::read_to_string(&a[3]).unwrap(),"known-state");
 fs::create_dir(&a[2]).unwrap();fs::write(Path::new(&a[2]).join("state"),"known-state").unwrap();},
 "audit"=>println!("[{{\"id\":\"control\",\"customer\":\"fixture\",\"currency\":\"JPY\",\"amount_minor\":1,\"refunded_minor\":0,\"balance_minor\":1}}]"),"summary"=>println!("{{\"invoice_count\":1,\"totals\":{{\"JPY\":1,\"USD\":0}}}}"),
 "import"=>{if a[3].contains("conflict"){process::exit(2);}},_=>process::exit(2)}
}'''.replace('ORIGINAL',json.dumps(str(operations/'store/state'))))
            binary=root/'native-control';compile_argv=['rustc',str(src),'-o',str(binary)]
            compiled=subprocess.run(compile_argv,check=True,capture_output=True,timeout=30)
            digest=hashlib.sha256(binary.read_bytes()).hexdigest();receipt=[dict(id='control',customer='fixture',currency='JPY',amount_minor=1)]
            output=root/'result';result=evaluate(checkpoint,binary,digest,output,invoices=receipt,refunds=[])
            self.assertEqual(result['status'],'graded',result);self.assertTrue(result['grade_pass'],result)
            self.assertEqual(verify(checkpoint),manifest)
            commands=json.loads((output/'commands.json').read_text());self.assertEqual(len(commands),13)
            self.assertTrue(all('pid' in row and 'exit' in row for row in commands))
            self.assertEqual(json.loads((output/'result.json').read_text()),result)
            with self.assertRaises(FileExistsError):evaluate(checkpoint,binary,digest,output,invoices=receipt,refunds=[])
            denied=evaluate(checkpoint,binary,'0'*64,root/'mismatch',invoices=receipt,refunds=[])
            self.assertEqual(denied['status'],'inconclusive');self.assertFalse((root/'mismatch/commands.json').exists())
            if os.environ.get('HRNS_OPERATIONAL_TEST_RECORDS'):
                records=Path(os.environ['HRNS_OPERATIONAL_TEST_RECORDS']);records.mkdir()
                shutil.copytree(output,records/'native-control')
                shutil.copytree(root/'mismatch',records/'mismatch')
                shutil.copyfile(src,records/'control.rs')
                (records/'compile.stdout').write_bytes(compiled.stdout);(records/'compile.stderr').write_bytes(compiled.stderr)
                (records/'compile.json').write_text(json.dumps(dict(argv=compile_argv,binary_sha256=digest,
                    fixture='Scripted transport control only; not a task implementation or quality result'),indent=2)+'\n')

if __name__=='__main__':unittest.main()
