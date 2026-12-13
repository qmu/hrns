import gzip,tempfile,unittest
from pathlib import Path
from .records import read_json


class EvidenceRecords(unittest.TestCase):
    def test_plain_compressed_fallback_and_expansion_refusal(self):
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp)/'record.json';raw=b'{"number":42}';p.write_bytes(raw)
            self.assertEqual(read_json(p),{'number':42})
            zipped=Path(str(p)+'.gz');zipped.write_bytes(gzip.compress(raw,mtime=0));p.unlink()
            self.assertEqual(read_json(p),{'number':42});self.assertEqual(read_json(zipped),{'number':42})
            with self.assertRaisesRegex(ValueError,'expansion bound'):read_json(zipped,limit=4)
            with self.assertRaises(FileNotFoundError):read_json(Path(temp)/'missing.json')
