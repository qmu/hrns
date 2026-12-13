"""Native Full evidence review: selected baseline/current, budget, cache and resume."""
import json,os,signal,socketserver,struct,subprocess,tempfile,threading,unittest
from pathlib import Path
from test_native_terminal import BIN,ROOT,Terminal


def source(value):return f'pub fn value()->u8{{{value}}}\n#[test] fn contract(){{assert_eq!(value(),{value});}}\n'

class EvidenceFinishGate(unittest.TestCase):
    def test_parent_review_output_ceiling_refuses_before_inference(self):
        with tempfile.TemporaryDirectory(prefix='hrns-review-ceiling-',dir='/tmp') as temporary:
            base=Path(temporary);root=base/'workspace';root.mkdir();home=base/'home';home.mkdir()
            parent=base/'parent.lua';parent.write_text('-- hrns-plugin: adds\nhrns.evidence_review={requirements="bounded",paths={"src/lib.rs"},max_output_tokens=4097}\n')
            config=base/'config.json';config.write_text(json.dumps(dict(model='local-no-inference',max_output_tokens=4096)))
            result=subprocess.run([str(BIN.resolve()),'--preset','full','--root',str(root),'--config',str(config),'--plugin',str(parent),'--plugin',str(ROOT/'recipes/evidence_finish_gate.lua'),'--list-tools'],capture_output=True,env=dict(HOME=str(home),PATH='',TMPDIR=temporary),timeout=10)
            self.assertNotEqual(result.returncode,0);self.assertIn(b'review output limit exceeds',result.stderr)

    def test_native_tui_review_and_repair(self):
        self.exercise('repair',tui=True)

    def test_native_feedback_repair_and_invalid_response(self):
        self.exercise('feedback_repair')
        self.exercise('feedback_invalid')
        self.exercise('feedback_configuration')
        self.exercise('feedback_repair',tui=True)

    def test_native_source_bound_check_evidence(self):
        for mode in ['checks','checks_cached','checks_missing','checks_stale']:
            with self.subTest(mode=mode):self.exercise(mode)
        self.exercise('checks',tui=True)

    def test_requirement_review_and_failure_controls(self):
        for mode in ['repair','correction','ambiguous','cached_rejection','budget','oversize','resume','configuration','stale','review_budget','failed_check','unchanged_wrong','unchanged_valid','service_error','interrupted']:
            if os.environ.get('HRNS_EVIDENCE_REVIEW_CASES') and mode not in os.environ['HRNS_EVIDENCE_REVIEW_CASES'].split(','):continue
            with self.subTest(mode=mode):self.exercise(mode)

    def test_boundary_review_question_and_feedback_share_existing_budget(self):
        self.exercise('boundary_review')
        self.exercise('boundary_configuration')

    def exercise(self,mode,tui=False):
        cargo=subprocess.check_output(['rustup','which','cargo'],text=True).strip()
        with tempfile.TemporaryDirectory(prefix='hrns-evidence-review-',dir='/tmp') as temporary:
            base=Path(temporary);root=base/'workspace';root.mkdir();(root/'src').mkdir();home=base/'home';home.mkdir()
            (home/'.rustup').mkdir();(home/'.rustup/toolchains').symlink_to(Path(cargo).parent.parent.parent,target_is_directory=True)
            (root/'Cargo.toml').write_text('[package]\nname="native-review-probe"\nversion="0.1.0"\nedition="2021"\n')
            original=source(2)+('//'+('x'*8192)+'\n' if mode=='oversize' else '')
            (root/'src/lib.rs').write_text(original)
            requirement='value() must return '+('1' if mode in ['correction','resume','configuration','unchanged_wrong','review_budget','checks','checks_cached','checks_stale','boundary_review','boundary_configuration'] else '2')+'. Test expectations must agree with that requirement.'
            parent=base/'parent.lua';parent.write_text('-- hrns-plugin: adds\nhrns.evidence_review={requirements='+json.dumps(requirement)+',paths={"src/lib.rs"}}\n')
            if mode=='review_budget':parent.write_text('-- hrns-plugin: adds\nhrns.evidence_review={requirements='+json.dumps(requirement)+',paths={"src/lib.rs"},max_output_tokens=512}\n')
            if mode in ['feedback_repair','feedback_invalid','feedback_configuration']:
                parent.write_text('-- hrns-plugin: adds\nhrns.evidence_review={requirements='+json.dumps(requirement)+',paths={"src/lib.rs"},feedback_bytes=128,max_output_tokens=512}\n')
            if mode.startswith('checks'):
                parent.write_text('-- hrns-plugin: adds\nhrns.evidence_review={requirements='+json.dumps(requirement)+',paths={"src/lib.rs"},include_checks=true}\n')
            if mode in ['boundary_review','boundary_configuration']:
                parent.write_text('-- hrns-plugin: adds\nhrns.evidence_review={requirements='+json.dumps(requirement)+',paths={"src/lib.rs"},boundary_review=true,feedback_bytes=256}\n')
            requests=[];responses=[];reviews=[];errors=[];stdout=[];stderr=[];transcripts=[];main_index=0;review_waiting=threading.Event();release_review=threading.Event()
            def edit(value):
                text=source(value) if mode!='failed_check' else source(value).replace('assert_eq!(value(),1)','assert_eq!(value(),2)')
                return [('write',dict(path='src/lib.rs',content=text,check_argv=[cargo,'test','--offline']))]
            finish=[('plan',dict(finish='Selected changes checked.',finish_status='completed'))]
            main_steps=[edit(1),finish]
            if mode in ['repair','feedback_repair']:main_steps += [edit(2),finish]
            if mode=='cached_rejection':main_steps += [finish]
            if mode=='resume':main_steps += [edit(3),finish,finish,edit(4),finish]
            if mode in ['interrupted','service_error','configuration','feedback_configuration','boundary_configuration']:main_steps += [finish]
            if mode=='checks_cached':main_steps += [[('exec',dict(argv=[cargo,'test','--offline']))],finish]
            if mode=='unchanged_wrong':main_steps=[finish,finish]
            if mode in ['unchanged_valid','checks_missing']:main_steps=[finish]
            if mode=='failed_check':main_steps += [[('plan',dict(finish='Check failed; work remains.',finish_status='partial'))]]*2
            class Handler(socketserver.BaseRequestHandler):
                def handle(self):
                    nonlocal main_index
                    def exact(n):
                        data=b''
                        while len(data)<n:
                            part=self.request.recv(n-len(data))
                            if not part:raise EOFError()
                            data+=part
                        return data
                    try:
                        n=struct.unpack('!I',exact(4))[0]
                        if n>1048576:raise ValueError('frame bound')
                        body=json.loads(exact(n))
                        if body.get('hrns_control')=='budget_status':
                            remaining=(3 if mode=='budget' else 24)-len(requests)
                            response=dict(hrns_control='budget_status',requests_remaining=max(0,remaining),token_threshold_remaining=200000,estimated_total_tokens=False)
                        else:
                            requests.append(body);i=len(requests)
                            if not body.get('tools'):
                                reviews.append(body)
                                if mode in ['boundary_review','boundary_configuration']:
                                    raw=json.dumps(body)
                                    assert 'cases collapsed by normalization or preprocessing' in raw
                                    assert 'smallest counterexample' in raw
                                    assert 'passing count alone' in raw
                                else:
                                    assert 'cases collapsed by normalization or preprocessing' not in json.dumps(body)
                                if mode=='stale':(root/'src/lib.rs').write_text(source(3))
                                if mode=='interrupted':
                                    responses.append(dict(request_index=i,response=None,interrupted=True));review_waiting.set();release_review.wait(15);return
                                text=('not accept; revise' if mode=='ambiguous' else
                                      'revise' if mode in ['cached_rejection','resume','unchanged_wrong'] and not (mode=='resume' and len(reviews)==1) else
                                      'revise' if mode=='repair' and len(reviews)==1 else 'accept')
                                if mode=='feedback_repair':text='revise\nsrc/lib.rs: value returns 1; requirement says 2. Check value() == 2.' if len(reviews)==1 else 'accept\nvalue and contract agree with requirement.'
                                if mode=='feedback_configuration':text='accept\nfixture assessment'
                                if mode in ['boundary_review','boundary_configuration']:text='accept\nSelected function and assertion agree with the requirement.'
                                if mode=='feedback_invalid':text='accept\n'+('x'*129)
                                output=[dict(type='message',id=f'm{i}',role='assistant',status='completed',content=[dict(type='output_text',text=text,annotations=[])])]
                            else:
                                if mode=='checks_stale' and main_index==1:(root/'src/lib.rs').write_text(source(3))
                                step=main_steps[main_index];main_index+=1
                                output=[dict(type='function_call',id=f'fc{i}_{j}',call_id=f'call{i}_{j}',namespace='hrns',name=name,arguments=json.dumps(args),status='completed') for j,(name,args) in enumerate(step)]
                            response=(dict(error=dict(kind='transient',message='synthetic review service failure')) if mode=='service_error' and not body.get('tools') else dict(id=f'resp{i}',model='local-evidence-review',status='completed',output=output,usage=dict(input_tokens=20,output_tokens=5,total_tokens=25)))
                        if body.get('hrns_control')!='budget_status':responses.append(dict(request_index=i,response=response))
                        data=json.dumps(response).encode();self.request.sendall(struct.pack('!I',len(data))+data)
                    except Exception as error:errors.append(type(error).__name__)
            server=socketserver.ThreadingUnixStreamServer(str(base/'model.sock'),Handler);server.daemon_threads=True
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            config=base/'config.json';config.write_text(json.dumps(dict(broker_socket=str(base/'model.sock'),model='local-evidence-review',max_requests=24,max_total_tokens=200000)))
            argv=[str(BIN.resolve()),'--preset','full','--root',str(root),'--config',str(config),'--plugin',str(parent),'--plugin',str(ROOT/'recipes/evidence_finish_gate.lua'),'--json']
            env=dict(HOME=str(home),PATH=str(Path(cargo).parent)+':/usr/bin:/bin',TMPDIR=str(base))
            def invoke(resume=False):
                if tui:
                    extra=('--config',str(config),'--plugin',str(parent),'--plugin',str(ROOT/'recipes/evidence_finish_gate.lua'))
                    terminal=Terminal(root,None,extra,home=home,path=env['PATH'])
                    try:
                        terminal.wait('| C:');start=len(terminal.data)
                        terminal.send('Implement the parent-selected requirement and verify it.\r')
                        terminal.wait('終了 0',start=start,seconds=25)
                        terminal.send('/quit\r');self.assertEqual(terminal.finish(),0)
                        events=[json.loads(l) for l in (root/'.hrns/main.jsonl').read_text().splitlines()]
                        stdout.append('\n'.join(json.dumps(dict(event=e)) for e in events))
                        transcripts.append(terminal.data.decode(errors='replace'))
                        return events
                    finally:terminal.close()
                result=subprocess.run([*argv,*(['--continue'] if resume else []),'-p','Implement the parent-selected requirement and verify it.'],capture_output=True,env=env,timeout=30)
                stdout.append(result.stdout.decode());stderr.append(result.stderr.decode());self.assertEqual(result.returncode,0,result.stderr.decode())
                return [json.loads(line).get('event',{}) for line in result.stdout.splitlines()]
            try:
                if mode=='interrupted':
                    capture=(base/'interrupted.stdout').open('wb');diagnostic=(base/'interrupted.stderr').open('wb')
                    child=subprocess.Popen([*argv,'-p','Implement and verify.'],stdout=capture,stderr=diagnostic,env=env,start_new_session=True)
                    try:
                        self.assertTrue(review_waiting.wait(20),'review did not start')
                        os.killpg(child.pid,signal.SIGKILL);child.wait(timeout=5);capture.close();diagnostic.close();stdout.append((base/'interrupted.stdout').read_text());stderr.append((base/'interrupted.stderr').read_text())
                    finally:
                        if child.poll() is None:os.killpg(child.pid,signal.SIGKILL);child.wait(timeout=5)
                        release_review.set();capture.close();diagnostic.close()
                    events=invoke(True)
                elif mode=='service_error':
                    failed=subprocess.run([*argv,'-p','Implement and verify.'],capture_output=True,env=env,timeout=30)
                    self.assertNotEqual(failed.returncode,0);stdout.append(failed.stdout.decode());stderr.append(failed.stderr.decode())
                    self.assertIn('unknown',[json.loads(l).get('status') for l in failed.stdout.splitlines() if json.loads(l).get('type')=='agent_outcome'])
                    events=invoke(True)
                else:events=invoke()
                if mode in ['resume','configuration','feedback_configuration','checks_cached','boundary_configuration']:
                    self.assertEqual([e['status'] for e in events if e.get('type')=='done'][-1],'completed')
                    if mode=='boundary_configuration':parent.write_text('-- hrns-plugin: adds\nhrns.evidence_review={requirements='+json.dumps(requirement)+',paths={"src/lib.rs"},boundary_review=false,feedback_bytes=256}\n')
                    if mode=='configuration':parent.write_text('-- hrns-plugin: adds\nhrns.evidence_review={requirements="value() must return4",paths={"src/lib.rs"}}\n')
                    if mode=='feedback_configuration':parent.write_text('-- hrns-plugin: adds\nhrns.evidence_review={requirements='+json.dumps(requirement)+',paths={"src/lib.rs"},feedback_bytes=256,max_output_tokens=512}\n')
                    events=invoke(True)
                    if mode=='resume':
                        events=invoke(True)
                        events=invoke(True)
                done=[e['status'] for e in events if e.get('type')=='done']
                self.assertEqual(done[-1],'completed' if mode in ['repair','feedback_repair','correction','unchanged_valid','review_budget','checks','checks_cached','boundary_review'] else 'partial')
                expected=2 if mode in ['repair','feedback_repair','resume'] else 0 if mode in ['budget','oversize','failed_check','checks_missing','checks_stale'] else 1
                self.assertEqual(len(reviews),expected)
                if mode=='review_budget':self.assertEqual(reviews[0]['max_output_tokens'],512)
                self.assertEqual(errors,[])
                executed=[]
                for transcript in stdout:
                    for line in transcript.splitlines():
                        event=json.loads(line).get('event',{})
                        if event.get('type')=='tool_end' and event.get('name')=='exec':executed.append(event)
                expected_checks=3 if mode=='resume' else 2 if mode in ['repair','feedback_repair','checks_cached'] else 0 if mode in ['unchanged_wrong','unchanged_valid','checks_missing'] else 1
                self.assertEqual(len(executed),expected_checks)
                expected_exit='101' if mode=='failed_check' else '0'
                self.assertTrue(all(e.get('is_error') is False and e['result'].startswith('exit_code='+expected_exit+' timed_out=false') for e in executed))
                for body in reviews:
                    text=json.dumps(body)
                    self.assertIn('original',text);self.assertIn('current',text);self.assertIn(source(2).splitlines()[0],text)
                    self.assertIn(requirement,text)
                    self.assertNotIn('Selected changes checked.',text) # no worker self-report
                if mode in ['checks','checks_cached']:
                    body=reviews[0]
                    evidence=json.loads(body['input'][1]['content'].split('\n\nEvidence:\n',1)[1].rsplit('\n\nOptions:\n',1)[0])
                    check=evidence['check']
                    self.assertEqual(check['status'],'source_bound_command_observed')
                    self.assertEqual(check['exit_code'],0)
                    self.assertEqual(check['argv'],[cargo,'test','--offline'])
                    self.assertTrue(check['output_complete'])
                    self.assertTrue(check['reported_test_summaries'][0].startswith('test result: ok. 1 passed; 0 failed;'))
                    self.assertEqual(check['selected_bindings'][0]['sha256'],evidence['current'][0]['sha256'])
                    self.assertNotIn('tool_sequence',check)
                    self.assertNotIn('finished in',json.dumps(check))
                    if mode=='checks_cached':
                        self.assertIn('cached_assessment',[e.get('reason') for e in events if e.get('type')=='finish_review'])
                if mode=='checks_stale':
                    self.assertTrue(json.loads((root/'.hrns/main.json').read_text()).get('source_edit_hash_mismatch'))
                if mode=='checks_missing':
                    self.assertTrue(any(e.get('reason','').startswith('execution_evidence_') for e in events if e.get('type')=='finish_review'))
                if mode=='feedback_repair':
                    self.assertEqual((root/'src/lib.rs').read_text(),source(2))
                    self.assertIn('src/lib.rs: value returns 1; requirement says 2.',json.dumps(requests[-2]))
                    self.assertEqual(len(requests),6) # four worker calls and two reviews, no feedback-only call
                if mode in ['feedback_configuration','boundary_configuration']:
                    self.assertIn('original_evidence_unavailable_or_configuration_changed',[e.get('reason') for e in events if e.get('type')=='finish_review'])
                if mode=='feedback_invalid':
                    self.assertIn('unknown',[e.get('verdict') for e in events if e.get('type')=='finish_review'])
                if mode in ['boundary_review','boundary_configuration']:
                    self.assertEqual(len(reviews),1)
                    self.assertEqual(len(requests),4 if mode=='boundary_configuration' else 3)
                if mode=='repair':self.assertEqual((root/'src/lib.rs').read_text(),source(2))
                if mode in ['correction','resume']:self.assertIn('value()->u8{1}',json.dumps(reviews[0]))
                if mode=='resume':self.assertIn('review_attempt_limit',[e.get('reason') for e in events if e.get('type')=='finish_review'])
                if mode=='ambiguous':self.assertIn('unknown',[e.get('verdict') for e in events if e.get('type')=='finish_review'])
                if mode in ['interrupted','service_error']:self.assertIn('interrupted_review_not_replayed',[e.get('reason') for e in events if e.get('type')=='finish_review'])
                if os.environ.get('HRNS_EVIDENCE_REVIEW_RECORDS'):
                    out=Path(os.environ['HRNS_EVIDENCE_REVIEW_RECORDS'])/(mode+'-tui' if tui else mode);out.mkdir(parents=True)
                    (out/'requests.json').write_text(json.dumps(requests,indent=2)+'\n');(out/'stdout.json').write_text(json.dumps(stdout)+'\n')
                    (out/'source.rs').write_text((root/'src/lib.rs').read_text())
            finally:
                release_review.set();server.shutdown();server.server_close();thread.join(3);self.assertFalse(thread.is_alive())
                if os.environ.get('HRNS_EVIDENCE_REVIEW_RECORDS'):
                    out=Path(os.environ['HRNS_EVIDENCE_REVIEW_RECORDS'])/(mode+'-tui' if tui else mode);out.mkdir(parents=True,exist_ok=True)
                    (out/'requests.json').write_text(json.dumps(requests,indent=2)+'\n');(out/'stdout.json').write_text(json.dumps(stdout)+'\n');(out/'stderr.json').write_text(json.dumps(stderr)+'\n');(out/'fixture-errors.json').write_text(json.dumps(errors)+'\n')
                    (out/'terminal-transcripts.json').write_text(json.dumps(transcripts)+'\n')
                    (out/'responses.json').write_text(json.dumps(responses,indent=2)+'\n');(out/'config.json').write_bytes(config.read_bytes());(out/'parent.lua').write_bytes(parent.read_bytes())
                    if (root/'.hrns/main.json').exists():(out/'state.json').write_bytes((root/'.hrns/main.json').read_bytes())
