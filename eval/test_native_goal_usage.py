"""Actual native queue loads reject malformed cumulative fan usage, without inference."""
import json,os,subprocess,time,unittest
from pathlib import Path
import test_native_daemon as native

class GoalUsage(unittest.TestCase):
 setUp=native.NativeDaemonTests.setUp
 stop_all=native.NativeDaemonTests.stop_all
 enqueue=native.NativeDaemonTests.enqueue
 state=native.NativeDaemonTests.state
 def test_persisted_cumulative_fan_usage_is_validated_before_queue_observation(self):
  limits=dict(max_iterations=3,max_requests=4,token_threshold=100,iteration_seconds=60,deadline=int(time.time())+600)
  self.assertEqual(self.enqueue('usage-goal','Keep the original goal.',goal=limits).returncode,0)
  path=self.queue/'.hrns/queue.record';original=self.state()
  original['jobs'][0]['goal_progress']['usage']=dict(scope='worker_process_and_fan',requests=2,tokens=40,decision_calls=0,decision_tokens=0,unaccounted_requests=0,terminal_token_overshoot=0,estimated=False,usage_complete=True,fan_requests=1,fan_tokens=20,fan_usage_uncertain=False)
  rows=[]
  variants=[('valid',None,None),('valid_uncertain',None,None),('fan_requests_over_total','fan_requests',3),('fan_tokens_over_total','fan_tokens',41),('missing_fan_requests','fan_requests',None),('negative_fan_tokens','fan_tokens',-1),('missing_uncertainty','fan_usage_uncertain',None),('contradictory_uncertainty','fan_usage_uncertain',True)]
  for name,key,value in variants:
   state=json.loads(json.dumps(original))
   if key:
    usage=state['jobs'][0]['goal_progress']['usage']
    if value is None:del usage[key]
    else:usage[key]=value
   if name=='valid_uncertain':state['jobs'][0]['goal_progress']['usage'].update(estimated=True,usage_complete=False,fan_usage_uncertain=True)
   path.write_text(json.dumps(state));before=path.read_bytes()
   result=subprocess.run([str(native.BIN),'queue',str(self.queue),'status'],capture_output=True,env=self.env,timeout=10)
   rows.append(dict(case=name,exit_code=result.returncode,stdout=result.stdout.decode(),stderr=result.stderr.decode(),record_unchanged=path.read_bytes()==before,input=state))
  if os.environ.get('HRNS_GOAL_USAGE_EVIDENCE'):
   out=Path(os.environ['HRNS_GOAL_USAGE_EVIDENCE']);out.mkdir(parents=True,exist_ok=False);(out/'result.json').write_text(json.dumps(dict(cases=rows,external_model_requests=0),indent=2)+'\n')
  for row in rows:
   with self.subTest(case=row['case']):
    self.assertEqual(row['exit_code']==0,row['case'] in ['valid','valid_uncertain'],row)
    self.assertTrue(row['record_unchanged'])
  path.write_text(json.dumps(original))
if __name__=='__main__':unittest.main()
