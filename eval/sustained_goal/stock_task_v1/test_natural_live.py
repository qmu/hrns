"""Natural pilot admission and monotonic readiness gates; no inference."""
import json,tempfile,unittest
from pathlib import Path
from unittest.mock import Mock,patch
from . import natural_live as n

class NaturalPilot(unittest.TestCase):
 def test_original_deadline_is_not_extended(self):
  self.assertEqual(n.remaining(100,clock=lambda:2499),1)
  for now in [2500,2501]:
   with self.assertRaises(TimeoutError):n.remaining(100,clock=lambda:now)

 def test_data_and_envelope_changes_are_not_registered(self):
  for value in [None,'original','cobalt-jade-v1','../ember-moss-v1']:
   with self.assertRaises(ValueError):n.event_directory({'event_variant':value})
  self.assertEqual(n.event_directory({'event_variant':'ember-moss-v1'}).name,'ember-moss-v1')
  with self.assertRaisesRegex(ValueError,'envelope'):
   n.validate(Path('unused'),dict(event_variant='ember-moss-v1',kind='native_stock_pilot_v1'),pushed=False)

 def test_multiple_quanta_accepted_without_changing_readiness_window(self):
  with tempfile.TemporaryDirectory() as tmp:
   candidate=Mock();out=Path(tmp)
   for stage,rev in [(0,4),(1,7),(2,12)]:
    row=dict(kind='terminal' if stage==2 else 'settled_waiting',known_usage=True,
     job=dict(status='returned' if stage==2 else 'queued',goal_progress=dict(status='claimed_completed' if stage==2 else 'waiting',revision=rev)))
    candidate.wait_checkpoint.return_value=row
    with patch.object(n,'remaining',return_value=501):
     self.assertEqual(n.ready(candidate,out,stage,rev-3,0),row)
    candidate.wait_checkpoint.assert_called_with(501,minimum_revision=rev-2)
    self.assertEqual(json.loads((out/f'checkpoint-{stage}-readiness.json').read_text()),row)

 def test_terminal_unknown_or_stale_state_is_saved_but_rejected(self):
  with tempfile.TemporaryDirectory() as tmp:
   out=Path(tmp);candidate=Mock()
   good=dict(kind='terminal',known_usage=True,job=dict(status='returned',goal_progress=dict(status='claimed_completed',revision=9)))
   variants=[]
   for key,value in [('known_usage',False),('kind','settled_waiting')]:
    row=json.loads(json.dumps(good));row[key]=value;variants.append(row)
   for key,value in [('revision',8),('revision',True),('status','active')]:
    row=json.loads(json.dumps(good));row['job']['goal_progress'][key]=value;variants.append(row)
   row=json.loads(json.dumps(good));row['job']['status']='unknown';variants.append(row)
   for row in variants:
    candidate.wait_checkpoint.return_value=row
    with patch.object(n,'remaining',return_value=500),self.assertRaises(RuntimeError):n.ready(candidate,out,2,8,0)
    self.assertEqual(json.loads((out/'checkpoint-2-readiness.json').read_text()),row)
   candidate.start.assert_not_called();candidate.stop.assert_not_called()
