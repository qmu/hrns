import hashlib,json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import receipt_archive
from receipt_archive import capture,read_segment,encode
from log_review import evidence

def seed(root,count,padding=0):
    root.mkdir()
    for sequence in range(1,count+1):
        value=dict(kind='native_executor_command_v1',sequence=sequence,stage='native_result_observed',request={'argv':['fixture',str(sequence)]},policy={},result={'exit_code':0,'stdout':'x'*padding})
        (root/f'command-{sequence:06}.json').write_bytes(encode(value))
class Archive(unittest.TestCase):
    def test_1000_rows_preserve_every_byte_identity_and_old_reader_stays_bounded(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);seed(root/'source',1000,8192)
            with self.assertRaises(ValueError):evidence(root/'source')
            result=capture(root/'source',root/'archive');seen=[]
            for number in range(1,result['segments']+1):
                page=read_segment(root/'archive',result['manifest_sha256'],number)
                self.assertLessEqual(page['page_count'],128);self.assertLessEqual(page['page_bytes'],8*1024*1024)
                for row in page['rows']:
                    sequence=row['receipt']['sequence'];raw=(root/'source'/f'command-{sequence:06}.json').read_bytes()
                    self.assertEqual(row['id'],hashlib.sha256(raw).hexdigest());seen.append(sequence)
            self.assertEqual(seen,list(range(1,1001)))
            self.assertEqual(result['segments'],8)
    def test_source_limits_gaps_and_incomplete_results_never_seal(self):
        for variant in ['1001','gap','incomplete','duplicate']:
            with self.subTest(variant=variant),tempfile.TemporaryDirectory() as t:
                root=Path(t);seed(root/'source',1001 if variant=='1001' else 2)
                row=root/'source/command-000002.json'
                if variant=='gap':row.rename(root/'source/command-000003.json')
                if variant=='incomplete':row.write_text(row.read_text().replace('native_result_observed','attempt_recorded'))
                if variant=='duplicate':row.write_text(row.read_text().replace('"sequence":2','"sequence":2,"sequence":2'))
                with self.assertRaises(ValueError):capture(root/'source',root/'archive')
                self.assertFalse((root/'archive/manifest.json').exists())
    def test_rows_and_seal_tampering_are_rejected(self):
        for mode in ['row','manifest','extra','missing']:
            with self.subTest(mode=mode),tempfile.TemporaryDirectory() as t:
                root=Path(t);seed(root/'source',2);result=capture(root/'source',root/'archive')
                row=root/'archive/segment-0001/command-000001.json'
                if mode=='row':row.write_text(row.read_text().replace('"exit_code":0','"exit_code":1'))
                if mode=='manifest':(root/'archive/manifest.json').write_text('{}')
                if mode=='extra':(root/'archive/segment-0001/extra').write_text('x')
                if mode=='missing':row.unlink()
                with self.assertRaises(ValueError):read_segment(root/'archive',result['manifest_sha256'],1)
    def test_links_fifo_and_existing_output_are_refused(self):
        for mode in ['symlink','hardlink','fifo']:
            with self.subTest(mode=mode),tempfile.TemporaryDirectory() as t:
                root=Path(t);seed(root/'source',1);row=root/'source/command-000001.json';row.rename(root/'original')
                if mode=='symlink':row.symlink_to(root/'original')
                if mode=='hardlink':os.link(root/'original',row)
                if mode=='fifo':os.mkfifo(row)
                with self.assertRaises((ValueError,OSError)):capture(root/'source',root/'archive')
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);seed(root/'source',1);result=capture(root/'source',root/'archive')
            with self.assertRaises(ValueError):capture(root/'source',root/'archive')
            self.assertEqual(read_segment(root/'archive',result['manifest_sha256'],1)['page_count'],1)
    def test_page_split_uses_bytes_as_well_as_count(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);seed(root/'source',9,1024*1024)
            result=capture(root/'source',root/'archive')
            self.assertEqual(result['segments'],2)
            self.assertEqual(read_segment(root/'archive',result['manifest_sha256'],1)['page_count'],7)
            self.assertEqual(read_segment(root/'archive',result['manifest_sha256'],2)['page_count'],2)
    def test_total_and_row_byte_limits_fail_without_a_seal(self):
        for count,padding in [(65,1024*1024),(1,2*1024*1024)]:
            with self.subTest(count=count,padding=padding),tempfile.TemporaryDirectory() as t:
                root=Path(t);seed(root/'source',count,padding)
                with self.assertRaises(ValueError):capture(root/'source',root/'archive')
                self.assertFalse((root/'archive/manifest.json').exists())
    def test_source_change_append_and_directory_replacement_never_seal(self):
        for mode in ['change','append','replace']:
            with self.subTest(mode=mode),tempfile.TemporaryDirectory() as t:
                root=Path(t);seed(root/'source',2);original=receipt_archive.read_file;changed=False
                def mutate(fd,name,limit):
                    nonlocal changed
                    raw=original(fd,name,limit)
                    if name=='command-000002.json' and not changed:
                        changed=True
                        if mode=='change':
                            row=root/'source/command-000001.json';row.write_text(row.read_text().replace('"exit_code":0','"exit_code":1'))
                        elif mode=='append':
                            appended=(root/'source/command-000002.json').read_text().replace('"sequence":2','"sequence":3')
                            (root/'source/command-000003.json').write_text(appended)
                        else:
                            (root/'source').rename(root/'original');seed(root/'source',2)
                    return raw
                expected={'change':'source receipt changed before seal','append':'source collection changed','replace':'source directory changed'}[mode]
                with patch('receipt_archive.read_file',side_effect=mutate),self.assertRaisesRegex(ValueError,expected):capture(root/'source',root/'archive')
                self.assertFalse((root/'archive/manifest.json').exists())
    def test_forged_bounds_and_nonfinite_data_are_rejected(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);seed(root/'source',1);result=capture(root/'source',root/'archive')
            manifest=root/'archive/manifest.json';value=json.loads(manifest.read_bytes());value['count']=True
            raw=encode(value);manifest.write_bytes(raw)
            with self.assertRaises(ValueError):read_segment(root/'archive',hashlib.sha256(raw).hexdigest(),1)
        for text in ['NaN','Infinity','1e999']:
            with self.subTest(text=text),tempfile.TemporaryDirectory() as t:
                root=Path(t);seed(root/'source',1);row=root/'source/command-000001.json'
                row.write_text(row.read_text().replace('"exit_code":0','"exit_code":'+text))
                with self.assertRaises(ValueError):capture(root/'source',root/'archive')
                self.assertFalse((root/'archive/manifest.json').exists())
if __name__=='__main__':unittest.main()
