"""Finite actual Linux relay controls. Scripted responses only, never vendor auth."""
import argparse,copy,json,socket
from pathlib import Path
from unittest.mock import patch
import run_coding_comparison_v1 as common
from probe_missing_harnesses import Handler

class InjectedReset(Exception):pass
class FaultHandler(Handler):
    def do_POST(self):
        try:super().do_POST()
        except InjectedReset:
            self.close_connection=True
            try:self.connection.shutdown(socket.SHUT_RDWR)
            except OSError:pass
            self.connection.close()

class FixedReads:
    instances=[]
    reads=10
    def __init__(self,arm,name,model):
        assert arm=='hrns';self.model=model;self.calls=[];self.instances.append(self)
    def complete(self,body):
        self.calls.append(body);i=len(self.calls);assert i<=self.reads+1,'finite fixture exhausted'
        name,args=('read',dict(path='README.md',start_line=i,end_line=i)) if i<=self.reads else ('plan',dict(finish='RELAY_CONTROL_DONE',finish_status='completed'))
        return dict(id=f'fixture_{i}',model=self.model,status='completed',output=[dict(type='function_call',id=f'fc{i}',call_id=f'call{i}',namespace='hrns',name=name,arguments=json.dumps(args),status='completed')],usage=dict(input_tokens=1,output_tokens=1,total_tokens=2))

def run(output,*,reads=10,plan_path=None):
    if type(reads) is not int or not 5<=reads<=40:raise ValueError('bounded read count required')
    FixedReads.reads=reads
    output.mkdir(mode=0o700)
    original=json.loads((plan_path or common.ROOT/'eval/evidence/native-selected-v2-registration-20261117/plan.json').read_text())
    plan=copy.deepcopy(original)
    for key in ('expected_frontend_bundles','parent_connection','native_parent_policies','grading_transport'):plan.pop(key,None)
    plan.update(wall=60,bind_tested_source=False,prompt='Transport fixture only. Read the supplied README, then report completion. No source edits or commands.')
    (output/'control-plan.json').write_text(json.dumps(dict(modes=['normal','reset-after-five','malformed-after-five'],max_successful_fixture_responses=3*(reads+1),external_model_requests=0,scripted=True,uses_vendor_auth=False,scope='actual Linux CLI/Unix/HTTP relay path; no Rust upstream broker or original-failure timing reproduction'),indent=2)+'\n')
    rows=[];base=common.Bridge
    for mode in ['normal','reset-after-five','malformed-after-five']:
        directory=output/mode;directory.mkdir()
        class ProbeBridge(base):
            def __init__(self,*args):
                super().__init__(*args);self.RequestHandlerClass=FaultHandler
            def reply(self,path,body):
                if path=='/native-responses' and len(FixedReads.instances[-1].calls)>=5 and mode!='normal':
                    if mode=='reset-after-five':raise InjectedReset()
                    return 200,b'NOT_JSON_SYNTHETIC'
                return super().reply(path,body)
        with patch.object(common,'Bridge',ProbeBridge):
            result=common.cell(plan,directory/'cell',directory/'wallet.sqlite','relay-control','hrns',True,
                run_id='relay-'+mode,script_factory=FixedReads,seed_factory=lambda _: {'README.md':'SYNTHETIC_RELAY_READ\n'*64},
                grader=lambda *_args:dict(accepted=True,measured=True,synthetic_transport_verdict=True,functional_task_graded=False,scope='supplied control verdict; not functional task grading'),minimum_tests=0)
        events=[]
        for line in (directory/'cell/candidate.stderr').read_text().splitlines():
            try:v=json.loads(line)
            except ValueError:continue
            if v.get('type')=='relay_failure':events.append(v)
        clean=all(result.get(k) is True for k in ['drained','bridge_stopped','candidate_cleanup_confirmed','workspace_cleanup_confirmed'])
        if mode=='normal':passed=result['native_completed'] and result['submitted_requests']==reads+1 and result['usage_upper']['tokens']==2*(reads+1) and not events
        else:
            reason='request_error' if mode=='reset-after-five' else 'reply_json_decode'
            passed=(result['status']=='inconclusive' and result['native_outcome_unknown'] and result['submitted_requests']==5 and result['usage_upper']['tokens']==10 and events and all(e['reason']==reason for e in events))
            if mode=='reset-after-five':passed=passed and all(e.get('error_code')=='ECONNRESET' and type(e.get('reused_socket')) is bool for e in events)
        passed=bool(passed and clean and result['unresolved']==0)
        row=dict(mode=mode,passed=passed,status=result['status'],fixture_responses=result['submitted_requests'],synthetic_tokens=result['usage_upper']['tokens'],unresolved=result['unresolved'],cleanup_confirmed=clean,diagnostics=events)
        rows.append(row);(output/'result.json').write_text(json.dumps(dict(rows=rows,external_model_requests=0,qualified=len(rows)==3 and all(r['passed'] for r in rows),original_failure_reproduced=False),indent=2)+'\n')
        print(json.dumps(row),flush=True)
        if not passed:return False
    return True
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);p.add_argument('--reads',type=int,default=10);p.add_argument('--plan',type=Path);a=p.parse_args();raise SystemExit(not run(a.output.resolve(),reads=a.reads,plan_path=a.plan))
