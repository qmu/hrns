import hashlib,os,subprocess,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from .rust_archive_count import measure
from .source_review import review

@unittest.skipUnless(os.environ.get('HRNS_RUST_COUNTER'),'explicit immutable counter required')
class ScopedArchives(unittest.TestCase):
 def test_counter_and_review_archive_selected_parents_and_keep_exact_hashes(self):
  with tempfile.TemporaryDirectory() as temp:
   repo=Path(temp)/'repo';(repo/'src').mkdir(parents=True)
   raw=b'// comment\nfn main() {}\n';(repo/'src/main.rs').write_bytes(raw)
   (repo/'unrelated').mkdir();(repo/'unrelated/large.txt').write_bytes(b'x'*1048576)
   subprocess.run(['git','init',str(repo)],capture_output=True,check=True)
   for args in [('add','.'),('-c','user.name=fixture','-c','user.email=fixture@example.invalid','commit','-qm','fixture')]:
    subprocess.run(['git','-C',str(repo),*args],capture_output=True,check=True)
   commit=subprocess.check_output(['git','-C',str(repo),'rev-parse','HEAD'],text=True).strip()
   row=dict(path='src/main.rs',category='runtime_candidate',sha256=hashlib.sha256(raw).hexdigest(),nonblank_lines=2)
   inventory=dict(commit=commit,files=[row]);seen=[];real=subprocess.Popen
   def observed(args,**kwargs):seen.append(args);return real(args,**kwargs)
   with patch('eval.source_footprint.rust_archive_count.subprocess.Popen',side_effect=observed):
    measured=measure(repo,inventory,Path(os.environ['HRNS_RUST_COUNTER']),Path(temp)/'cache')
    checked=review(repo,dict(commit=commit,files=[dict(row,status='counted',code=1)]))
   archive=[args for args in seen if 'archive' in args]
   self.assertEqual(len(archive),2)
   self.assertTrue(all(args[-2:]==['--','src'] for args in archive),archive)
   self.assertEqual(measured['files'][0]['sha256'],row['sha256'])
   self.assertEqual(measured['totals']['all_token_line_lower_bound'],1)
   self.assertEqual(checked['files'][0]['category'],'runtime_candidate')
   self.assertFalse(list((Path(temp)/'cache').iterdir()))
