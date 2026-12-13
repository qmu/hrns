"""Real Rust recorder + preflight denial, no Docker daemon or model requests."""
import contextlib,hashlib,json,os,shlex,shutil,socket,struct,sys,tempfile,threading,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'eval/sustained_goal')]
from native_executor import native_executor
from receipt_observation import observe,read_observed_segment
BIN=Path(os.environ.get('HRNS_BIN',ROOT/'target/debug/hrns'))
IMAGE='sha256:'+'a'*64

def exact(connection,size):
    data=b''
    while len(data)<size:
        chunk=connection.recv(size-len(data))
        if not chunk:raise RuntimeError('incomplete native frame')
        data+=chunk
    return data
class NativeReceiptObservation(unittest.TestCase):
    def test_profile_is_explicit_and_defaults_stay_at_128(self):
        with tempfile.TemporaryDirectory(dir='/tmp') as t:
            root=Path(t);workspace=root/'workspace';workspace.mkdir()
            for profile,limit in [('bounded_v1',129),('extended_v1',1001),('extended_v1',None),('other',1)]:
                with self.subTest(profile=profile,limit=limit),self.assertRaises(ValueError):
                    with native_executor(BIN,'/usr/bin/true',IMAGE,workspace,root/'exec.sock',root/'server',record_limit=limit,recording_profile=profile):pass
                self.assertFalse((root/'server').exists())
    def test_real_native_129_denials_are_preserved_after_guard_release(self):
        with tempfile.TemporaryDirectory(prefix='hrns-native-archive-',dir='/tmp') as t:
            root=Path(t).resolve();workspace=root/'workspace';workspace.mkdir(mode=0o700)
            os.mkfifo(workspace/'forbidden-input')
            marker=root/'backend-called';backend=root/'docker-standin'
            backend.write_text('#!/bin/sh\nprintf unexpected > '+shlex.quote(str(marker))+'\nexit 99\n');backend.chmod(0o700)
            lock=threading.Lock();requests=[];result=None
            @contextlib.contextmanager
            def guard():
                # The only registered sender below takes this same parent lock.
                # No candidate or unregistered writer exists in this fixture.
                with lock:yield
            try:
                with native_executor(BIN,backend,IMAGE,workspace,root/'exec.sock',root/'server',wall=2,memory_mib=128,quota_mib=1,quota_inodes=1000,record_limit=129,recording_profile='extended_v1') as executor:
                    for number in range(1,130):
                        request=dict(argv=['/bin/true'],timeout_secs=2,output_limit=1024);raw=json.dumps(request).encode()
                        with lock,socket.socket(socket.AF_UNIX) as connection:
                            connection.settimeout(10);connection.connect(str(root/'exec.sock'));connection.sendall(struct.pack('>I',len(raw))+raw)
                            length=struct.unpack('>I',exact(connection,4))[0];self.assertTrue(0<length<=1024*1024)
                            response=json.loads(exact(connection,length))
                        self.assertIn('error',response);requests.append(dict(sequence=number,request=request,response=response))
                    self.assertFalse(marker.exists(),'backend must not run after invalid-workspace preflight')
                    executor.require_quiescent()
                    result=observe(executor,root/'observation',observation_guard=guard,guard_id='exclusive-fixture-sender-v1',scope_id='native-preflight-denials')
                    rows=[]
                    for number in range(1,result['segments']+1):rows+=read_observed_segment(root/'observation',result['observation_sha256'],number)['rows']
                    self.assertEqual([r['receipt']['sequence'] for r in rows],list(range(1,130)))
                    self.assertTrue(all('error' in r['receipt']['result'] for r in rows))
                    self.assertEqual(result['count'],129);self.assertEqual(result['segments'],2)
                cleanup=json.loads((root/'server/cleanup.json').read_text());self.assertTrue(cleanup['cleanup_confirmed'])
                self.assertFalse((root/'exec.sock').exists())
            finally:
                if os.environ.get('HRNS_NATIVE_RECEIPT_EVIDENCE'):
                    output=Path(os.environ['HRNS_NATIVE_RECEIPT_EVIDENCE']);output.mkdir(parents=True,exist_ok=False)
                    for name in ['server','observation']:
                        if (root/name).exists():shutil.copytree(root/name,output/name)
                    shutil.copy2(backend,output/'docker-standin')
                    (output/'requests.json').write_text(json.dumps(requests,indent=2)+'\n')
                    (output/'result.json').write_text(json.dumps(dict(binary_sha256=hashlib.sha256(BIN.read_bytes()).hexdigest(),native_requests=len(requests),backend_invoked=marker.exists(),real_model_requests=0,real_docker_commands=0,workload_commands_executed=0,observation=result),indent=2)+'\n')
if __name__=='__main__':unittest.main()
