import json,tempfile,unittest
from pathlib import Path
from fan_operation_profile import RecordBuffer

class Buffer(unittest.TestCase):
    def test_exact_bytes_and_refusal_after_seal(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'event.json';value={'multibyte':'日本語','nested':[1,True]};b=RecordBuffer()
            b.add(p,value);self.assertFalse(p.exists());r=b.flush(0)
            self.assertTrue(r['accepted']);self.assertEqual(p.read_bytes(),(json.dumps(value,indent=2)+'\n').encode())
            with self.assertRaises(ValueError):b.add(Path(tmp)/'later',{})
            self.assertFalse(b.flush(0)['accepted'])
    def test_overflow_retains_prior_record_and_cannot_pass_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'first';b=RecordBuffer(limit=10);b.add(p,{})
            with self.assertRaises(ValueError):b.add(Path(tmp)/'too-big',{'x':'x'*20})
            r=b.flush(0);self.assertFalse(r['accepted']);self.assertEqual(p.read_bytes(),b'{}\n')
    def test_active_duplicate_and_existing_export_fail_closed(self):
        for variant in ('active','duplicate','existing'):
            with tempfile.TemporaryDirectory() as tmp:
                p=Path(tmp)/'event';b=RecordBuffer();b.add(p,{})
                if variant=='duplicate':
                    with self.assertRaises(ValueError):b.add(p,{'changed':True})
                if variant=='existing':p.write_text('retained')
                self.assertFalse(b.flush(1 if variant=='active' else 0)['accepted'])
                if variant=='existing':self.assertEqual(p.read_text(),'retained')
if __name__=='__main__':unittest.main()
