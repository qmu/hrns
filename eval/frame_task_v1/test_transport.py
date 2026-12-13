import json
from pathlib import Path
import shutil
import subprocess
import unittest

ROOT=Path(__file__).resolve().parents[2]


class LoopbackTimeout(unittest.TestCase):
    def test_actual_wrapper_initialization_selects_bounded_timeouts_before_io(self):
        # Execute its actual initialization in a VM before fs.mkdirSync; no host /home,
        # sockets or child process is created. The HTTP/socket call sites use this variable.
        script=r'''const fs=require('fs'),vm=require('vm');const data=JSON.parse(fs.readFileSync(0,'utf8'));
const source=fs.readFileSync(data.path,'utf8');const prefix=source.slice(0,source.indexOf('fs.mkdirSync'));
try {const result=vm.runInNewContext(prefix+'\nJSON.stringify({timeout:inferenceTimeoutMs})',
 {require,process:{env:data.env,exit:code=>{throw new Error('EXIT:'+code)}}});console.log(result);}
catch(error){console.log(JSON.stringify({error:error.message}));}'''
        node=shutil.which('node');self.assertIsNotNone(node)
        for env,expected in [({},120000),({'HRNS_EVAL_INFERENCE_TIMEOUT_MS':'190000'},190000),
                             ({'HRNS_EVAL_INFERENCE_TIMEOUT_MS':'999'},None),({'HRNS_EVAL_INFERENCE_TIMEOUT_MS':'600001'},None),
                             ({'HRNS_EVAL_INFERENCE_TIMEOUT_MS':'not-a-number'},None)]:
            result=subprocess.run([node,'-e',script],input=json.dumps(dict(path=str(ROOT/'eval/fixtures/hrns_loopback_fixture.cjs'),env=env)),text=True,capture_output=True,timeout=5)
            self.assertEqual(result.returncode,0,result.stderr);value=json.loads(result.stdout)
            if expected is None:self.assertEqual(value,dict(error='EXIT:125'))
            else:self.assertEqual(value,dict(timeout=expected))
