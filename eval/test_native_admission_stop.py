"""Actual Full CLI stop reasons, synthetic Unix broker only; no provider/auth access."""
import json,os,socket,struct,subprocess,tempfile,threading,unittest
from pathlib import Path

BIN=Path(__file__).resolve().parents[1]/'target/debug/hrns'


def exact(stream,size):
    data=b''
    while len(data)<size:
        chunk=stream.recv(size-len(data))
        if not chunk:raise ValueError('incomplete frame')
        data+=chunk
    return data


class AdmissionStop(unittest.TestCase):
    def exercise(self,mode,reason,models):
        with tempfile.TemporaryDirectory(prefix='hrns-stop-',dir='/tmp') as temporary:
            base=Path(temporary);root=base/'workspace';root.mkdir(mode=0o700);home=base/'home';home.mkdir(mode=0o700);endpoint=base/'parent.sock'
            listener=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM);listener.bind(str(endpoint));listener.listen(8);listener.settimeout(.1)
            stop=threading.Event();seen=[];errors=[];halted=mode=='halted'
            def serve():
                nonlocal halted
                while not stop.is_set():
                    try:stream,_=listener.accept()
                    except socket.timeout:continue
                    try:
                        with stream:
                            stream.settimeout(2);size=struct.unpack('>I',exact(stream,4))[0]
                            if size>1024*1024:raise ValueError('frame bound')
                            body=json.loads(exact(stream,size));seen.append(body)
                            if body=={'hrns_control':'budget_status'}:
                                value=dict(hrns_control='budget_status',requests_remaining=0 if mode=='quota' else 6,
                                           token_threshold_remaining=150000,estimated_total_tokens=halted,halted=halted)
                            else:
                                if mode=='halt-after-refusal':halted=True
                                value={'error':{'kind':'budget','message':'PRIVATE-DENIAL-TEXT','retryable':False}}
                            payload=json.dumps(value).encode();stream.sendall(struct.pack('>I',len(payload))+payload)
                    except Exception as error:errors.append(type(error).__name__)
            thread=threading.Thread(target=serve,daemon=True);thread.start()
            config=base/'config.json';config.write_text(json.dumps(dict(model='fixture',broker_socket=str(endpoint),max_requests=8,max_total_tokens=200000,max_output_tokens=4096,max_retries=0)))
            command=[str(BIN),'--root',str(root),'--preset','full','--config',str(config),'--session','stop-test','--json']
            try:
                results=[subprocess.run(command+['-p','Do the task.'],capture_output=True,timeout=20,env=dict(PATH='/usr/bin:/bin',HOME=str(home)))]
                if mode=='halted':
                    results.append(subprocess.run(command+['--continue'],capture_output=True,timeout=20,env=dict(PATH='/usr/bin:/bin',HOME=str(home))))
            finally:stop.set();thread.join(3);listener.close()
            self.assertFalse(thread.is_alive());self.assertEqual(errors,[])
            self.assertEqual(sum(x.get('hrns_control')!='budget_status' for x in seen),models,[(r.stdout,r.stderr) for r in results])
            for result in results:
                self.assertNotEqual(result.returncode,0)
                rows=[json.loads(line) for line in result.stdout.splitlines()]
                done=[x['event'] for x in rows if x.get('event',{}).get('type')=='done']
                outcome=[x for x in rows if x.get('type')=='agent_outcome']
                self.assertEqual(len(done),1,(result.stdout,result.stderr));self.assertEqual(done[0]['status'],'partial')
                self.assertEqual(done[0]['reason_code'],reason)
                self.assertEqual(outcome[0]['reason'],reason)
                self.assertNotIn(b'PRIVATE-DENIAL-TEXT',result.stdout+result.stderr)
                if reason!='quota_exhausted':self.assertNotIn(b'budget exhausted',result.stderr)
            state=json.loads((root/'.hrns/stop-test.json').read_text())
            self.assertEqual(state['last_outcome']['status'],'partial')
            if os.environ.get('HRNS_ADMISSION_STOP_RECORDS'):
                record=Path(os.environ['HRNS_ADMISSION_STOP_RECORDS'])/mode;record.mkdir(parents=True)
                (record/'config.json').write_bytes(config.read_bytes())
                (record/'state.json').write_bytes((root/'.hrns/stop-test.json').read_bytes())
                (record/'requests.json').write_text(json.dumps(seen,indent=2)+'\n')
                for index,result in enumerate(results):
                    (record/f'run-{index}.stdout').write_bytes(result.stdout)
                    (record/f'run-{index}.stderr').write_bytes(result.stderr)
                (record/'result.json').write_text(json.dumps(dict(reason=reason,cli_runs=len(results),
                    model_requests=models,exit_codes=[r.returncode for r in results],provider_calls=0),indent=2)+'\n')

    def test_halted_with_positive_remaining_quota_never_dispatches(self):self.exercise('halted','admission_halted',0)
    def test_actual_quota_exhaustion_is_distinct(self):self.exercise('quota','quota_exhausted',0)
    def test_unclassified_refusal_is_not_labeled_exhaustion(self):self.exercise('refused','admission_refused',1)
    def test_refusal_refreshes_parent_halt_state(self):self.exercise('halt-after-refusal','admission_halted',1)


if __name__=='__main__':unittest.main()
