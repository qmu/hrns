"""Actual CLI/TUI: bounded operational observations in opt-in completion review."""
import hashlib,json,os,socketserver,struct,subprocess,tempfile,threading,unittest
from pathlib import Path
from test_native_terminal import BIN,ROOT,Terminal


class OperationalReview(unittest.TestCase):
    def exercise(self,mode,tui=False):
        with tempfile.TemporaryDirectory(prefix='hrns-operational-review-',dir='/tmp') as tmp:
            base=Path(tmp);root=base/'workspace';root.mkdir();home=base/'home';home.mkdir()
            (root/'artifact.txt').write_text('correct artifact\n'+('x'*2000 if mode=='clipped' else ''))
            parent=base/'parent.lua';parent.write_text('-- hrns-plugin: adds\nhrns.evidence_review={requirements="Observe artifact.txt using read before completing; correct files alone do not prove a read.",paths={"artifact.txt"},observe_tools={"read","memory_get"}}\n')
            if mode=='pending':
                parent.write_text(parent.read_text()+'''hrns.on('before_finish',function(state)
 if state.evidence_finish_review and state.evidence_finish_review.observations then
 state.evidence_finish_review.observations.pending.orphan='read' end
end)
''')
            read=('read',dict(path='artifact.txt' if mode!='failed' else 'missing.txt'))
            finish=('plan',dict(finish='Every requested operation was verified.',finish_status='completed'))
            steps=[read,finish]
            if mode=='missing':steps=[finish,finish]
            if mode=='failed':steps=[read,finish,finish]
            if mode in ('duplicate','resume'):steps=[read,finish,read,finish]
            if mode=='configuration':steps=[read,finish,finish]
            if mode=='overflow':steps=[('read',dict(path=f'missing-{i}.txt')) for i in range(17)]+[finish]
            requests=[];reviews=[];errors=[];responses=[]
            class Handler(socketserver.BaseRequestHandler):
                def handle(self):
                    def exact(n):
                        data=b''
                        while len(data)<n:
                            part=self.request.recv(n-len(data))
                            if not part:raise EOFError()
                            data+=part
                        return data
                    try:
                        size=struct.unpack('!I',exact(4))[0];assert size<=1048576
                        body=json.loads(exact(size))
                        if body.get('hrns_control')=='budget_status':
                            response=dict(hrns_control='budget_status',requests_remaining=64-len(requests),token_threshold_remaining=200000,estimated_total_tokens=False)
                        else:
                            requests.append(body);index=len(requests)
                            if body.get('tools'):
                                name,args=steps.pop(0)
                                output=[dict(type='function_call',id=f'fc{index}',call_id=f'call{index}',namespace='hrns',name=name,arguments=json.dumps(args),status='completed')]
                            else:
                                evidence=json.loads(body['input'][1]['content'].split('\n\nEvidence:\n',1)[1].rsplit('\n\nOptions:\n',1)[0]);reviews.append(evidence)
                                text='revise' if mode in ('missing','failed','duplicate') else 'accept'
                                output=[dict(type='message',id=f'm{index}',role='assistant',status='completed',content=[dict(type='output_text',text=text,annotations=[])])]
                            response=dict(id=f'resp{index}',model='local-operational-review',status='completed',output=output,usage=dict(input_tokens=20,output_tokens=5,total_tokens=25));responses.append(response)
                        raw=json.dumps(response).encode();self.request.sendall(struct.pack('!I',len(raw))+raw)
                    except Exception as error:errors.append(type(error).__name__)
            server=socketserver.ThreadingUnixStreamServer(str(base/'model.sock'),Handler);server.daemon_threads=True
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            config=base/'config.json';config.write_text(json.dumps(dict(broker_socket=str(base/'model.sock'),model='local-operational-review',max_requests=64,max_total_tokens=200000,max_turns=64)))
            plugins=['--plugin',str(parent),'--plugin',str(ROOT/'recipes/evidence_finish_gate.lua')]
            try:
                if tui:
                    terminal=Terminal(root,None,('--config',str(config),*plugins),home=home,path='/usr/bin:/bin')
                    try:
                        terminal.wait('| C:');start=len(terminal.data);terminal.send('Observe the artifact and finish.\r');terminal.wait('終了 0',start=start,seconds=25);terminal.send('/quit\r');self.assertEqual(terminal.finish(),0)
                        events=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
                        raw_stdout='\n'.join(json.dumps(dict(event=e)) for e in events)
                    finally:terminal.close()
                else:
                    result=subprocess.run([str(BIN.resolve()),'--preset','full','--root',str(root),'--config',str(config),*plugins,'--json','-p','Observe the artifact and finish.'],capture_output=True,env=dict(HOME=str(home),PATH='/usr/bin:/bin',TMPDIR=tmp),timeout=30)
                    self.assertEqual(result.returncode,0,result.stderr.decode());raw_stdout=result.stdout.decode()
                    if mode in ('resume','configuration'):
                        if mode=='configuration':parent.write_text(parent.read_text().replace('observe_tools={"read","memory_get"}','observe_tools={"memory_get"}'))
                        result=subprocess.run([str(BIN.resolve()),'--preset','full','--root',str(root),'--config',str(config),*plugins,'--json','--continue','-p','Observe the artifact and finish.'],capture_output=True,env=dict(HOME=str(home),PATH='/usr/bin:/bin',TMPDIR=tmp),timeout=30)
                        self.assertEqual(result.returncode,0,result.stderr.decode());raw_stdout+=result.stdout.decode()
                    events=[json.loads(line).get('event',{}) for line in raw_stdout.splitlines()]
                self.assertEqual(errors,[])
                self.assertEqual([e['status'] for e in events if e.get('type')=='done'][-1],'completed' if mode in ('present','clipped','resume') else 'partial')
                self.assertEqual(len(reviews),0 if mode in ('pending','overflow') else 1)
                if reviews:
                    evidence=reviews[0];observation=evidence['observations'];self.assertTrue(observation['complete']);self.assertEqual(observation['tools'],['memory_get','read'])
                    self.assertNotIn('Every requested operation was verified.',json.dumps(evidence))
                    receipts=observation['receipts'];self.assertEqual(len(receipts),0 if mode=='missing' else 1)
                    if receipts:
                        receipt=receipts[0];self.assertEqual(receipt['tool'],'read');self.assertIs(receipt['is_error'],mode=='failed');self.assertFalse(receipt['deferred'])
                        ends=[e for e in events if e.get('type')=='tool_end' and e.get('name')=='read'];original=ends[0]
                        self.assertEqual(receipt['result_sha256'],hashlib.sha256(original['result'].encode()).hexdigest())
                        self.assertEqual(receipt['arguments_sha256'],hashlib.sha256(original['arguments'].encode()).hexdigest())
                        self.assertLessEqual(len(receipt['result_excerpt'].encode()),512);self.assertIs(receipt['result_clipped'],mode=='clipped')
                    self.assertEqual(observation['scope'],'selected_root_tool_end_receipts_not_independent_correctness')
                if mode in ('duplicate','resume'):self.assertIn('cached_assessment',[e.get('reason') for e in events if e.get('type')=='finish_review'])
                if mode in ('pending','overflow'):self.assertIn('operational_observations_incomplete',[e.get('reason') for e in events if e.get('type')=='finish_review'])
            finally:
                if os.environ.get('HRNS_OPERATIONAL_REVIEW_RECORDS'):
                    out=Path(os.environ['HRNS_OPERATIONAL_REVIEW_RECORDS'])/(mode+'-tui' if tui else mode);out.mkdir(parents=True,exist_ok=True)
                    for name,value in [('requests',requests),('responses',responses),('reviews',reviews),('fixture-errors',errors)]:
                        (out/(name+'.json')).write_text(json.dumps(value,indent=2)+'\n')
                    (out/'parent.lua').write_bytes(parent.read_bytes());(out/'config.json').write_bytes(config.read_bytes())
                    if 'raw_stdout' in locals():(out/'stdout').write_text(raw_stdout)
                    if (root/'.hrns/main.json').exists():(out/'state.json').write_bytes((root/'.hrns/main.json').read_bytes())
                server.shutdown();server.server_close();thread.join(3);self.assertFalse(thread.is_alive())

    def test_present_clipped_and_missing_operation(self):
        for mode in ('present','clipped','missing','failed','duplicate','pending','overflow','resume','configuration'):
            with self.subTest(mode=mode):self.exercise(mode)

    def test_ordinary_full_tui_observations(self):self.exercise('present',tui=True)
