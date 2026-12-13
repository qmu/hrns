"""Explicit event selection and cumulative expectations; no inference."""
import tempfile,unittest
from pathlib import Path
from .live import event_directory,source_paths
from .oracle import BASE,cumulative
from .grade import grade_live
from .qualify_native import publish,Script

class EventVariants(unittest.TestCase):
 def test_native_fixture_keeps_two_explicit_waits_and_final_completion(self):
  for seconds in [60,86400]:
   tape=Script(seconds).tape
   waits=[args['wait_seconds'] for step in tape for name,args in step if name=='goal']
   self.assertEqual(waits,[seconds,seconds]);self.assertEqual(len(tape),22)
   self.assertEqual(tape[-1][0][1]['finish_status'],'completed')

 def test_selection_is_explicit_and_rejects_unknown_paths(self):
  self.assertEqual(event_directory({}),BASE/'events')
  self.assertEqual(event_directory({'event_variant':'original'}),BASE/'events')
  for value in ['../events','missing',None,{'name':'original'}]:
   with self.subTest(value=value),self.assertRaises(ValueError):event_directory({'event_variant':value})

 def test_delivery_preserves_bytes_and_does_not_expose_future_events(self):
  events=event_directory({'event_variant':'cobalt-jade-v1'})
  names={p for p in source_paths() if p.is_file()}
  self.assertTrue(set(events.iterdir())<=names)
  with tempfile.TemporaryDirectory() as tmp:
   work=Path(tmp)
   for stage in range(3):
    publish(work,stage,events)
    self.assertEqual((work/'inbox/current.md').read_bytes(),(events/f'{stage}.md').read_bytes())
    for i in range(3):
     target=work/'inbox'/f'batch-{i}.csv'
     if i<=stage:self.assertEqual(target.read_bytes(),(events/f'batch-{i}.csv').read_bytes())
     else:self.assertFalse(target.exists())
    self.assertEqual((work/'inbox/bad-backup.log').exists(),stage==2)
   self.assertIn(b'\r\n',(work/'inbox/batch-0.csv').read_bytes())

 def test_independent_exact_expectations_and_cross_variant_rejection(self):
  events=event_directory({'event_variant':'cobalt-jade-v1'})
  journals=[
   'v310,RECEIVE,cobalt,18\nv311,RECEIVE,jade,9\nv312,RESERVE,cobalt,5\n',
   'v313,SHIP,cobalt,2\nv314,RELEASE,cobalt,1\nv315,RESERVE,jade,4\n',
   'v316,COUNT,jade,7\nv317,COUNT,cobalt,12\n']
  reports=['cobalt,18,5,13\njade,9,0,9\n','cobalt,16,2,14\njade,9,4,5\n','cobalt,12,2,10\njade,7,4,3\n']
  raw='stock-v1\n'
  for stage in range(3):
   raw+=journals[stage]
   self.assertEqual(cumulative(stage,events),(raw,reports[stage]))
   files={'live/stock.log':raw.encode(),'live/report.csv':reports[stage].encode(),'HANDOVER.md':b'observed checks'}
   if stage==2:files['live/final-backup.log']=raw.encode()
   self.assertTrue(grade_live(files,stage,events)['accepted'])
   self.assertFalse(grade_live(files,stage)['accepted'])
   files['live/stock.log']=b'stock-v1\n'
   self.assertFalse(grade_live(files,stage,events)['accepted'])

 def test_fresh_ember_moss_exact_artifacts_and_delivery(self):
  events=BASE/'variants/ember-moss-v1'
  for stage in range(3):
   self.assertEqual((events/f'{stage}.md').read_bytes(),(BASE/f'variants/cobalt-jade-v1/{stage}.md').read_bytes())
  journals=[
   't710,RECEIVE,moss,23\nt711,RECEIVE,ember,14\nt712,RESERVE,moss,8\nt713,RECEIVE,reed,6\n',
   't714,SHIP,moss,5\nt715,RESERVE,ember,6\nt716,RELEASE,moss,2\nt717,RESERVE,reed,6\nt718,SHIP,reed,6\n',
   't719,COUNT,ember,9\nt720,COUNT,moss,1\nt721,COUNT,reed,0\n']
  reports=['ember,14,0,14\nmoss,23,8,15\nreed,6,0,6\n',
   'ember,14,6,8\nmoss,18,1,17\nreed,0,0,0\n',
   'ember,9,6,3\nmoss,1,1,0\nreed,0,0,0\n']
  raw='stock-v1\n'
  with tempfile.TemporaryDirectory() as tmp:
   work=Path(tmp)
   for stage in range(3):
    raw+=journals[stage]
    self.assertEqual(cumulative(stage,events),(raw,reports[stage]))
    files={'live/stock.log':raw.encode(),'live/report.csv':reports[stage].encode(),'HANDOVER.md':b'checks observed'}
    if stage==2:files['live/final-backup.log']=raw.encode()
    self.assertTrue(grade_live(files,stage,events)['accepted'])
    self.assertFalse(grade_live(files,stage)['accepted'])
    self.assertFalse(grade_live(files,stage,BASE/'variants/cobalt-jade-v1')['accepted'])
    publish(work,stage,events)
    self.assertEqual((work/'inbox/current.md').read_bytes(),(events/f'{stage}.md').read_bytes())
    for i in range(3):
     target=work/'inbox'/f'batch-{i}.csv'
     if i<=stage:self.assertEqual(target.read_bytes(),(events/f'batch-{i}.csv').read_bytes())
     else:self.assertFalse(target.exists())
    self.assertEqual((work/'inbox/bad-backup.log').exists(),stage==2)
  from .oracle import apply
  with self.assertRaises(ValueError):apply((events/'bad-backup.log').read_text(),'',2)
  self.assertIn(b'\r\n',(events/'batch-0.csv').read_bytes())
  self.assertFalse((events/'batch-1.csv').read_bytes().endswith(b'\n'))
