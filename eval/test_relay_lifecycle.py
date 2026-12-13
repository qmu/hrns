import json,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from frontend_memory import NativeFrontend

class RelayLifecycle(unittest.TestCase):
    def run_close(self,state,*,owner='owned',failure=False):
        temporary=tempfile.TemporaryDirectory();self.addCleanup(temporary.cleanup)
        root=Path(temporary.name);calls=[]
        class Docker:
            def run(self,args,**kwargs):
                calls.append(args)
                if args[0]=='inspect':
                    if failure:raise OSError('PRIVATE_SENTINEL')
                    return json.dumps(dict(owner=owner,state=state,memory=67108864)).encode()
                return b''
        native=NativeFrontend.__new__(NativeFrontend);native.owner='owned';native.relay='hrns-native-relay-fixture';native.directory=root;native.docker=Docker();native.observer=SimpleNamespace(close=lambda:None)
        native.created=[('network','owned-network'),('container',native.relay)]
        self.assertTrue(native.close());self.assertEqual(native.created,[])
        receipt=json.loads((root/'relay-pre-cleanup.json').read_text())
        self.assertNotIn('PRIVATE_SENTINEL',json.dumps(receipt))
        self.assertEqual([c[0] for c in calls],['inspect']+(['logs'] if receipt['measured'] else [])+['rm','network'])
        return receipt
    def state(self,**changes):
        return dict(Status='running',Running=True,OOMKilled=False,Dead=False,ExitCode=0,Error='',**changes)
    def test_running_state_saved_before_removal_without_private_metadata(self):
        receipt=self.run_close(self.state())
        self.assertTrue(receipt['measured']);self.assertTrue(receipt['running']);self.assertFalse(receipt['oom_killed']);self.assertEqual(receipt['memory_limit_bytes'],67108864)
        self.assertEqual(set(receipt),{'kind','measured','name','status','running','oom_killed','dead','exit_code','daemon_error_present','memory_limit_bytes'})
    def test_oom_exit_is_not_lost_when_container_is_removed(self):
        state=self.state();state.update(Status='exited',Running=False,OOMKilled=True,ExitCode=137,Error='PRIVATE_SENTINEL')
        receipt=self.run_close(state);self.assertTrue(receipt['oom_killed']);self.assertEqual(receipt['exit_code'],137);self.assertTrue(receipt['daemon_error_present'])
    def test_inspection_failure_stays_unknown_and_does_not_skip_cleanup(self):
        receipt=self.run_close({},failure=True);self.assertFalse(receipt['measured']);self.assertEqual(receipt['error_type'],'OSError');self.assertNotIn('oom_killed',receipt)
    def test_wrong_owner_or_invalid_state_never_becomes_a_measurement(self):
        for state,owner in [(self.state(),'other'),({'Status':'running'},'owned'),(dict(self.state(),ExitCode=True),'owned'),(dict(self.state(),Status='PRIVATE_SENTINEL'),'owned')]:
            with self.subTest(owner=owner,state_keys=list(state)):
                receipt=self.run_close(state,owner=owner);self.assertFalse(receipt['measured']);self.assertNotIn('running',receipt)
if __name__=='__main__':unittest.main()
