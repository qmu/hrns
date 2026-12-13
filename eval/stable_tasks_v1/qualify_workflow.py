"""Actual common controller, native parent and Linux Full; supplied references only."""
import argparse
import hashlib
import json
from pathlib import Path
from frame_task_v1.qualify_combined import SyntheticParent,Upstream
from frame_task_v1.qualify_live import prepare,ROOT
from frame_task_v1.live import execute_cell,write
from frame_task_v1.frontends import create
from frame_task_v1.wire import claude_stream
from test_frontend_memory import FakeWorkspace
from .tasks import task


def reference(name):
    source=(Path(__file__).parent/(name.replace('-','_')+'.rs')).read_text()
    assertions=('assert_eq!(run("\\\"a,b\\\",雪"),"3:612c62;3:e99baa");assert_eq!(run("a\\\"b"),"ERR");'
        if name=='csv-record' else 'assert_eq!(run("P 0 a 1 x\\nG 1 a"),"MISS");assert_eq!(run("G 2 a\\nG 1 a"),"ERR");')
    return source+'\n#[cfg(test)] mod workflow_regression {use super::run;#[test] fn boundaries(){'+assertions+'}}\n'


class StableUpstream(Upstream):
    def do_POST(self):
        try:
            size=int(self.headers['Content-Length']);assert 0<size<=1048576
            body=json.loads(self.rfile.read(size))
            with self.server.lock:
                self.server.requests.append(body);n=len(self.server.requests);name=self.server.task_name
                assert self.path.split('?',1)[0]=='/v1/messages'
                assert self.headers['x-api-key']=='synthetic-portable-fixture-key'
                assert body['model']=='claude-sonnet-4-6' and body['max_tokens']==4096
                assert body['thinking']=={'type':'disabled'} and body['output_config']=={'effort':'high'}
                steps=[('read',{'path':'README.md'}),('write',{'path':'src/lib.rs','content':reference(name)}),
                    ('exec',{'argv':['cargo','test','--offline']}),('plan',{'finish':'Implemented and verified the specified boundaries.','finish_status':'completed'})]
                assert 1<=n<=len(steps)
                results=[b for m in body['messages'] if isinstance(m.get('content'),list) for b in m['content'] if b.get('type')=='tool_result']
                prior=['stable-'+str(i) for i in range(1,n)]
                if self.server.arm=='stable':prior += ['aux-'+str(i) for i in range(1,min(n,3))]
                assert sorted(b['tool_use_id'] for b in results)==sorted(prior)
                assert not any(b.get('is_error') for b in results)
                tool,args=steps[n-1]
                contents=[dict(type='tool_use',id='stable-'+str(n),name=tool,input=args)]
                if self.server.arm=='stable' and n==1:
                    contents.append(dict(type='tool_use',id='aux-1',name='tool_lookup',input={'name':'source_receipt'}))
                if self.server.arm=='stable' and n==2:
                    contents.insert(0,dict(type='tool_use',id='aux-2',name='tool_call',input={'name':'source_receipt','arguments':{'path':'src/lib.rs'}}))
                raw=claude_stream(body['model'],contents,cached=True)
                self.server.responses.append(raw.decode())
            status=200
        except Exception as error:
            self.server.failures.append(type(error).__name__);status=400;raw=b'{"error":"stable workflow control refused"}'
        self.send_response(status);self.send_header('Content-Type','text/event-stream' if status==200 else 'application/json')
        self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)


class StableParent(SyntheticParent):
    def __init__(self,plan,client,output):
        super().__init__(plan,client,output)
        self.upstream.RequestHandlerClass=StableUpstream
        self.upstream.task_name=plan['task_name'];self.upstream.arm=plan['qualification_arm']


def run(output,artifact):
    output.mkdir();rows=[]
    for name,arm in [('csv-record','baseline'),('csv-record','stable'),('ttl-cache','stable'),('ttl-cache','baseline')]:
        directory=output/(name+'-'+arm)
        plan=prepare(directory,task_name=name,artifact=artifact)
        plan['qualification_arm']=arm
        plugins=[] if arm=='baseline' else [str(ROOT/'recipes/coding_stable_tools.lua')]
        plan['runtime_plan']['coding_plugins']=plugins
        for path in plugins:plan['runtimes'][path]=hashlib.sha256(Path(path).read_bytes()).hexdigest()
        render=directory/'arm-render';render.mkdir()
        frontend=create(plan['runtime_plan'],'hrns',FakeWorkspace(),render,0,capture_only=True,task_name=name)
        frontend.candidate_args('QUALIFICATION_RENDER_CAPABILITY')
        plan['frontend_bundles']['hrns']=json.loads((render/'effective-frame-frontend.json').read_text())
        write(directory/'qualification-plan.json',plan)
        result=execute_cell(plan,'hrns',directory/'workflow',parent_factory=StableParent)
        row=dict(task=name,arm=arm,status=result['status'],grade=result.get('grade'),checks=result.get('final_source_test_counts'),assessment=result.get('assessment'),cleanup=result.get('cleanup_confirmed'),budget=result.get('budget'))
        rows.append(row);write(output/'result.json',dict(qualified=False,rows=rows,external_model_calls=0))
        print(name,arm,result['status'],flush=True)
        if result['status']!='accepted':return False
    qualified=all(r['grade']['matching_cases']==len(task(r['task'])['cases']) and r['checks']==[2] for r in rows)
    write(output/'result.json',dict(qualified=qualified,rows=rows,external_model_calls=0,supplied_reference_not_model_quality=True))
    return qualified


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);p.add_argument('--artifact',type=Path,required=True);a=p.parse_args();raise SystemExit(not run(a.output,a.artifact))
