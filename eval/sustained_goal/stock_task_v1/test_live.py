"""Pilot scheduling/parent-read regressions without inference or Docker."""
import json,os,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from stock_task_v1.live import artifact,until,source_paths,ROOT,operation_receipts,observe_checkpoint
class LiveSafety(unittest.TestCase):
 def test_boundary_observation_survives_masking_cleanup_error(self):
  from contextlib import contextmanager
  @contextmanager
  def failing_cleanup():
   try:yield
   finally:raise RuntimeError('cleanup unconfirmed')
  with tempfile.TemporaryDirectory() as tmp:
   out=Path(tmp);job=dict(status='running',session='same',goal={'max_requests':72},goal_progress=dict(revision=1,iterations=2,status='active',usage={'requests':39},reason='not copied'),response='not copied')
   with self.assertRaisesRegex(RuntimeError,'cleanup unconfirmed'):
    with failing_cleanup():
     observation=observe_checkpoint(out,job,0,300)
     if not observation['claim_matches']:raise RuntimeError('registered checkpoint not reached; no rescue')
   saved=json.loads((out/'checkpoint-0-observation.json').read_text())
   self.assertFalse(saved['claim_matches']);self.assertEqual(saved['offset'],300)
   self.assertEqual(saved['progress'],dict(revision=1,iterations=2,status='active',usage={'requests':39}))
   self.assertNotIn('not copied',json.dumps(saved));self.assertEqual(saved['goal'],job['goal'])
   self.assertEqual(list(out.iterdir()),[out/'checkpoint-0-observation.json'])

 def test_observation_preserves_exact_registered_revision_and_status_gate(self):
  with tempfile.TemporaryDirectory() as tmp:
   for stage in range(3):
    status='claimed_completed' if stage==2 else 'waiting'
    for revision,claim,expected in [(stage+1,status,True),(stage+2,status,False),(stage+1,'active',False)]:
     with self.subTest(stage=stage,revision=revision,claim=claim):
      out=Path(tmp)/f'{stage}-{revision}-{claim}';out.mkdir()
      row=observe_checkpoint(out,{'goal_progress':dict(revision=revision,status=claim)},stage,300)
      self.assertEqual(row['claim_matches'],expected)

 def test_artifact_refuses_leaf_parent_and_hard_links(self):
  with tempfile.TemporaryDirectory() as tmp:
   p=Path(tmp);root=p/'root';root.mkdir();outside=p/'outside';outside.mkdir();(outside/'secret').write_bytes(b'parent-only')
   (root/'ok').write_bytes(b'visible');self.assertEqual(artifact(root,'ok'),b'visible')
   (root/'leaf').symlink_to(outside/'secret');(root/'parent').symlink_to(outside);os.link(outside/'secret',root/'hard')
   for name in ['leaf','parent/secret','hard']:
    with self.subTest(name=name),self.assertRaises((OSError,ValueError)):artifact(root,name)
 def test_fixed_offset_never_restarts_or_silently_reschedules(self):
  candidate=Mock();candidate.process.poll.return_value=None;candidate.observe.return_value={'status':'queued'}
  now=[0.0]
  until(0,1,candidate,clock=lambda:now[0],sleep=lambda n:now.__setitem__(0,now[0]+n))
  self.assertEqual(now[0],1)
  with self.assertRaises(TimeoutError):until(0,1,candidate,clock=lambda:7,sleep=lambda n:None)
  candidate.process.poll.return_value=1
  with self.assertRaises(RuntimeError):until(0,1,candidate,clock=lambda:0,sleep=lambda n:None)
  candidate.start.assert_not_called()
 def test_source_manifest_covers_driver_seed_and_future_events(self):
  names={str(p.relative_to(ROOT)) for p in source_paths() if p.is_file()}
  for name in ['live.py','events/2.md','seed/src/main.rs']:
   self.assertIn('eval/sustained_goal/stock_task_v1/'+name,names)

 def test_operations_require_real_clean_ordered_receipts(self):
  with tempfile.TemporaryDirectory() as tmp:
   p=Path(tmp)
   self.assertFalse(operation_receipts(p,0)['accepted'])
   args=[['apply','live/stock.log',f'inbox/batch-{i}.csv'] for i in range(3)]+[['restore','live/stock.log','inbox/bad-backup.log'],['snapshot','live/stock.log','live/final-backup.log'],['restore','live/stock.log','live/final-backup.log']]
   for n,a in enumerate(args):
    row=dict(sequence=n,stage='native_result_observed',request=dict(argv=['./target/debug/stockctl',*a]),result=dict(cleanup_confirmed=True,exit_code=1 if n==3 else 0,workspace_changes=0,stdout=''))
    (p/f'command-{n:06}.json').write_text(json.dumps(row))
   self.assertTrue(operation_receipts(p,2)['accepted'])
   f=p/'command-000003.json';x=json.loads(f.read_text());x['result']['workspace_changes']=1;f.write_text(json.dumps(x))
   self.assertFalse(operation_receipts(p,2)['accepted'])
