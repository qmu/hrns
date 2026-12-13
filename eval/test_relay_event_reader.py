import json,tempfile,unittest
from pathlib import Path
from frontend_memory import NativeFrontend
class RelayEventReader(unittest.TestCase):
    def read(self,raw=None,error=False):
        with tempfile.TemporaryDirectory() as tmp:
            class Docker:
                def run(self,args):
                    if error:raise OSError('PRIVATE_SENTINEL')
                    return raw
            native=NativeFrontend.__new__(NativeFrontend);native.directory=Path(tmp);native.relay='owned-relay';native.docker=Docker();native.record_relay_events()
            text=(Path(tmp)/'relay-events.json').read_text();self.assertNotIn('PRIVATE_SENTINEL',text);return json.loads(text)
    def event(self):return dict(type='native_gateway_relay_failure',reason='upstream_eof_without_reply',buffer_bytes=40000,error_code=None)
    def test_unknown_lines_and_private_fields_are_not_persisted(self):
        event=self.event();raw='\n'.join(map(json.dumps,[event,dict(event,private='PRIVATE_SENTINEL'),42,dict(event,buffer_bytes=True)])).encode()
        r=self.read(raw);self.assertTrue(r['read_complete']);self.assertEqual(r['events'],[event]);self.assertEqual(r['unrecognized_lines'],3)
    def test_failed_or_oversized_read_remains_unknown(self):
        for raw,error in [(b'x'*65537,False),(None,True)]:
            r=self.read(raw,error);self.assertFalse(r['read_complete']);self.assertEqual(r['events'],[])
    def test_event_cap_is_marked_saturated(self):
        event=self.event();r=self.read(('\n'.join([json.dumps(event)]*64)).encode());self.assertEqual(len(r['events']),64);self.assertTrue(r['saturated'])
if __name__=='__main__':unittest.main()
