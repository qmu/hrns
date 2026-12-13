"""Native fan/child routing through one parent-owned synthetic Unix ledger."""
import json,os,socketserver,struct,subprocess,tempfile,threading,unittest,shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
BIN=os.environ.get('HRNS_BIN',str(ROOT/'target/debug/hrns'))
class Broker(socketserver.ThreadingUnixStreamServer):
    daemon_threads=True
    def __init__(self,path,cap):
        self.cap=cap;self.accepted=[];self.refused=0;self.lock=threading.Lock()
        super().__init__(str(path),Handler)
class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        size=struct.unpack('>I',self.rfile.read(4))[0]
        if size>1024*1024:return
        request=json.loads(self.rfile.read(size))
        with self.server.lock:
            remaining=max(0,self.server.cap-len(self.server.accepted))
            if request.get('hrns_control')=='budget_status':
                result=dict(hrns_control='budget_status',requests_remaining=remaining,
                    token_threshold_remaining=100000 if remaining else 0,estimated_total_tokens=False)
            elif remaining:
                self.server.accepted.append(request)
                result=dict(id='fixture',status='completed',output=[dict(type='message',id='m',role='assistant',status='completed',
                    content=[dict(type='output_text',text='Fixture completed.',annotations=[])])],
                    usage=dict(input_tokens=20,output_tokens=5,total_tokens=25))
            else:
                self.server.refused+=1
                result=dict(error=dict(kind='budget',message='shared fixture budget spent',retryable=False))
        data=json.dumps(result).encode();self.wfile.write(struct.pack('>I',len(data))+data)
class SharedBroker(unittest.TestCase):
    def run_case(self,source,jobs=None,cap=2,missing=False,via_tool=False,bad_config_fifo=False):
        with tempfile.TemporaryDirectory(prefix='hrns-fb-',dir='/tmp') as temp:
            scratch=Path(temp);root=scratch/'root';root.mkdir();home=scratch/'home';home.mkdir()
            for i in range(8):(root/f'child{i}').mkdir()
            path=scratch/'broker.sock';server=Broker(path,cap);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            socket_path=scratch/'missing.sock' if missing else path
            config=scratch/'agent.json';config.write_text(json.dumps({'model':'should-be-overridden','broker_stdio':True,'api_key':'SYNTHETIC_PARENT_KEY','api_key_file':'/not-a-credential-file','broker_socket':str(scratch/'wrong.sock'),'max_requests':2,'max_total_tokens':10000}))
            if bad_config_fifo:config.unlink();os.mkfifo(config)
            env=dict(PATH=os.defpath,HOME=str(home),TMPDIR=str(home),XDG_CONFIG_HOME=str(home),XDG_DATA_HOME=str(home),XDG_STATE_HOME=str(home),XDG_CACHE_HOME=str(home))
            if via_tool:
                parent_config=scratch/'parent.json';parent_config.write_text(json.dumps({'model':'shared-fixture','broker_socket':str(socket_path),'max_requests':20,'max_total_tokens':100000}))
                fixture=scratch/'fixture.json';fixture.write_text(json.dumps([{'role':'assistant','content':None,'tool_calls':[{'id':'fan','type':'function','function':{'name':'fan','arguments':json.dumps({'worker':source,'width':2,'max_jobs':2,'allow_agents':True})}}]},{'role':'assistant','content':'Fixture parent ended.'}]))
                argv=[BIN,'--root',str(root),'--preset','full','--config',str(parent_config),'--fixture',str(fixture),'--allow-exec','--json','-p','Run the fixture fan.']
            else:
                worker=scratch/'worker.lua';worker.write_text(source)
                argv=[BIN,'fan','--worker',str(worker),'--root',str(root),'--out',str(scratch/'run'),'--nodes','local:8','--model','shared-fixture','--allow-agents','--agent-config',str(config),'--broker-socket',str(socket_path),'--max-model-calls','20','--max-tokens','100000','--deadline','15','--retries','0']
                if jobs is not None:
                    jobfile=scratch/'jobs.jsonl';jobfile.write_text(''.join(json.dumps(j)+'\n' for j in jobs));argv+=['--jobs',str(jobfile)]
            try:
                done=subprocess.run(argv,capture_output=True,text=True,timeout=25,env=env)
                if os.environ.get('HRNS_FAN_BROKER_EVIDENCE'):
                    evidence=Path(os.environ['HRNS_FAN_BROKER_EVIDENCE'])/self._testMethodName
                    evidence.mkdir(parents=True,exist_ok=False)
                    (evidence/'stdout').write_text(done.stdout);(evidence/'stderr').write_text(done.stderr)
                    (evidence/'broker.json').write_text(json.dumps({'cap':cap,'accepted':server.accepted,'refused':server.refused},indent=2)+'\n')
                    if (scratch/'run').exists():shutil.copytree(scratch/'run',evidence/'run')
                if via_tool:
                    # Child reports are not a trusted aggregate receipt. The
                    # parent must retain uncertainty instead of using its next fixture.
                    self.assertNotEqual(done.returncode,0)
                    self.assertIn('fan usage incomplete; original grant retained; later inference stopped',done.stderr)
                    events=[json.loads(line) for line in done.stdout.splitlines()]
                    self.assertTrue(any(row.get('type')=='agent_outcome' and row.get('status')=='unknown' for row in events))
                else:self.assertEqual(done.returncode,0,done.stderr)
                requests=list(server.accepted)
                if not via_tool:
                    records=[json.loads(line) for line in (scratch/'run/results.jsonl').read_text().splitlines()]
                    self.assertTrue(all(row['ok'] for row in records),records)
                for request in requests:
                    self.assertEqual(request['model'],'shared-fixture')
                    self.assertNotIn('SYNTHETIC_PARENT_KEY',json.dumps(request))
                if not via_tool:self.assertEqual(list((scratch/'run').glob('agents/*.config.json')),[])
                return requests,server.refused
            finally:server.shutdown();server.server_close();thread.join()
    def test_direct_and_child_calls_share_one_ledger(self):
        source="""return {run=function()
 local first=model.complete({prompt='first'})
 local child=agent.run({dir='child0',objective='Reply once without tools.',timeout_s=10})
 local ok,third=pcall(model.complete,{prompt='third'})
 return {first=first,child=child,third_ok=ok}
end}"""
        requests,refused=self.run_case(source)
        self.assertEqual(len(requests),2)
        self.assertNotIn('tools',requests[0]);self.assertTrue(any('Reply once without tools.' in str(item.get('content','')) for item in requests[1]['input']))
        self.assertEqual(refused,1)
    def test_concurrent_children_cannot_exceed_shared_admission(self):
        source="return {run=function(job) return agent.run({dir=job.dir,objective='Reply once without tools.',timeout_s=10}) end}"
        requests,_=self.run_case(source,[{'dir':f'child{i}'} for i in range(6)])
        self.assertEqual(len(requests),2)
        self.assertTrue(all(any('Reply once without tools.' in str(item.get('content','')) for item in request['input']) for request in requests))
    def test_missing_broker_never_falls_back_to_signin_or_other_route(self):
        source="return {run=function() local ok=pcall(model.complete,{prompt='first'}); local child=agent.run({dir='child0',objective='Reply without tools.',timeout_s=5}); return {direct_ok=ok,child=child} end}"
        requests,_=self.run_case(source,missing=True)
        self.assertEqual(requests,[])
    def test_fifo_agent_config_is_rejected_without_model_request(self):
        source="return {run=function() local ok,result=pcall(agent.run,{dir='child0',objective='Reply once.',timeout_s=5}); assert(not ok and result:find('expected a regular file',1,true)); return {rejected=true} end}"
        requests,_=self.run_case(source,bad_config_fifo=True)
        self.assertEqual(requests,[])
    def test_full_fan_tool_forwards_broker_then_retains_unsettled_usage(self):
        source="return {run=function() return agent.run({dir='child0',objective='Reply once without tools.',timeout_s=10}) end}"
        requests,_=self.run_case(source,via_tool=True)
        self.assertEqual(len(requests),1);self.assertTrue(any('Reply once without tools.' in str(item.get('content','')) for item in requests[0]['input']))
if __name__=='__main__':unittest.main()
