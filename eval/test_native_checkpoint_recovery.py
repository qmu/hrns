"""Actual SIGKILL/resume after a durable tool result, in both session formats."""
import hashlib,http.server,json,os,signal,subprocess,tempfile,threading,unittest
from pathlib import Path
def call(name,args):
    return dict(role='assistant',tool_calls=[dict(id=name,type='function',function=dict(name=name,arguments=json.dumps(args)))])
ROOT=Path(__file__).resolve().parents[1]
BIN=Path(os.environ.get('HRNS_CHECKPOINT_BIN',ROOT/'target/release/hrns'))

class CheckpointRecovery(unittest.TestCase):
    def scenario(self,slots):
        with tempfile.TemporaryDirectory(prefix='hrns-slot-recovery-',dir='/tmp') as temporary:
            base=Path(temporary);root=base/'work';root.mkdir();home=base/'home';home.mkdir()
            requests=[];blocked=threading.Event();release=threading.Event()
            class Handler(http.server.BaseHTTPRequestHandler):
                def log_message(self,*args):pass
                def do_POST(self):
                    body=json.loads(self.rfile.read(int(self.headers['Content-Length'])));requests.append(body);i=len(requests)
                    if i==1:response=call('write',dict(path='marker.txt',content='once\n'))
                    elif i==2:
                        blocked.set();release.wait(15);response=dict(role='assistant',content='Never accepted: producer was killed.')
                    elif i==3:response=call('plan',dict(finish='Recovered durable result without replay.',finish_status='completed'))
                    else:self.send_error(400);return
                    data=json.dumps(dict(choices=[dict(message=response,finish_reason='tool_calls' if 'tool_calls' in response else 'stop')],usage=dict(prompt_tokens=10,completion_tokens=10,total_tokens=20))).encode()
                    try:
                        self.send_response(200);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
                    except (BrokenPipeError,ConnectionResetError):pass
            server=http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            config=base/'config.json';config.write_text(json.dumps(dict(model='fixture',base_url=f'http://127.0.0.1:{server.server_port}/v1',max_requests=5,max_retries=0,max_output_tokens=512)))
            args=[str(BIN),'--preset','full','--root',str(root),'--config',str(config)]
            if slots:args+=['--checkpoint-slots']
            env=dict(PATH='',HOME=str(home),TMPDIR=str(base));objective='Write marker.txt once and preserve the verified effect through restart.'
            process=None
            try:
                process=subprocess.Popen([*args,'-p',objective],env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
                self.assertTrue(blocked.wait(12),'follow-up request not reached')
                marker=root/'marker.txt';self.assertEqual(marker.read_bytes(),b'once\n');before=marker.stat()
                process.kill();stdout,stderr=process.communicate(timeout=5);self.assertEqual(process.returncode,-signal.SIGKILL)
                checkpoint=(root/'.hrns/main.json').read_bytes();self.assertEqual(checkpoint.startswith(b'HRNSCP02'),slots)
                release.set()
                resumed=subprocess.run([*args,'--continue','-p'],env=env,stdin=subprocess.DEVNULL,capture_output=True,timeout=12)
                self.assertEqual(resumed.returncode,0,resumed.stderr.decode());self.assertIn(b'Recovered durable result without replay.',resumed.stdout)
                self.assertEqual(marker.read_bytes(),b'once\n');after=marker.stat()
                self.assertEqual((before.st_dev,before.st_ino,before.st_mtime_ns,before.st_ctime_ns),(after.st_dev,after.st_ino,after.st_mtime_ns,after.st_ctime_ns))
                self.assertEqual(len(requests),3)
                self.assertTrue(any(m.get('role')=='user' and m.get('content')==objective for m in requests[2]['messages']))
                events=[json.loads(l) for l in (root/'.hrns/main.jsonl').read_text().splitlines()]
                writes=[e for e in events if e.get('type')=='tool_end' and e.get('name')=='write'];self.assertEqual(len(writes),1)
                self.assertFalse(writes[0]['is_error']);self.assertEqual([e['status'] for e in events if e.get('type')=='done'],['completed'])
                evidence=os.environ.get('HRNS_CHECKPOINT_EVIDENCE')
                if evidence:
                    out=Path(evidence)/('slots' if slots else 'json');out.mkdir(parents=True,exist_ok=False)
                    for name,data in [('killed.stdout',stdout),('killed.stderr',stderr),('resumed.stdout',resumed.stdout),('resumed.stderr',resumed.stderr),('checkpoint-before-resume.bin',checkpoint),('journal.jsonl',(root/'.hrns/main.jsonl').read_bytes())]:(out/name).write_bytes(data)
                    (out/'requests.json').write_text(json.dumps(requests,indent=2)+'\n')
                    (out/'result.json').write_text(json.dumps(dict(passed=True,slots=slots,killed_exit=process.returncode,resumed_exit=resumed.returncode,requests=3,tool_effects=1,marker_inode_unchanged=True,original_objective_preserved=True,paid_requests=0,binary_sha256=hashlib.sha256(BIN.read_bytes()).hexdigest()),indent=2)+'\n')
            finally:
                if process:
                    if process.poll() is None:process.kill()
                    killed_out,killed_err=process.communicate(timeout=5)
                    evidence=os.environ.get('HRNS_CHECKPOINT_EVIDENCE')
                    if evidence:
                        failed=Path(evidence)/('slots' if slots else 'json')
                        if not failed.exists():
                            failed.mkdir(parents=True,exist_ok=False)
                            (failed/'failed.stdout').write_bytes(killed_out);(failed/'failed.stderr').write_bytes(killed_err)
                            (failed/'requests.json').write_text(json.dumps(requests,indent=2)+'\n')
                release.set();server.shutdown();server.server_close();thread.join(3)
    def test_atomic_json_recovers_durable_result_after_sigkill(self):self.scenario(False)
    def test_two_slots_recovers_durable_result_after_sigkill(self):self.scenario(True)
