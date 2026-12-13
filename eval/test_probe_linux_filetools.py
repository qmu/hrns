import json
import unittest
import tempfile
from pathlib import Path
from probe_linux_filetools import ToolFixture, hrns_events, delegated_command

class NativeContracts(unittest.TestCase):
    def test_hrns_command_status_and_real_done_required(self):
        rows=[dict(event=dict(type='tool_end',name=n,is_error=False,result='exit_code=0 timed_out=false truncated=false')) for n in ['read','write','exec']]
        rows.append(dict(event=dict(type='done',status='answered',text='SYNTHETIC_TRANSPORT_OK')))
        self.assertEqual(hrns_events(rows),dict(native_tool_success=True,native_final_event=True))
        rows[2]['event']['result']='exit_code=1 timed_out=false truncated=false'
        self.assertFalse(hrns_events(rows)['native_tool_success'])
        rows.pop()
        self.assertFalse(hrns_events(rows)['native_final_event'])

    def test_command_route_requires_parent_authority(self):
        with ToolFixture('hrns','fixture','PUBLIC') as fixture:
            self.assertEqual(fixture.reply('/exec',dict(argv=['true'],timeout_secs=1,output_limit=1))[0],400)
            self.assertEqual(fixture.commands,[])

    def test_receipt_call_identity_and_source_marker_required(self):
        for receipts in [[],[dict(role='tool',tool_call_id='wrong',content='PUBLIC')],
                         [dict(role='tool',tool_call_id='fixture_1',content='wrong')],
                         [dict(role='tool',tool_call_id='fixture_1',content='PUBLIC')]*2]:
            with ToolFixture('hrns','fixture','PUBLIC') as fixture:
                initial=dict(model='fixture')
                self.assertEqual(fixture.reply('/v1/chat/completions',initial)[0],200)
                self.assertEqual(fixture.reply('/v1/chat/completions',dict(initial,messages=receipts))[0],400)


class DelegationBounds(unittest.TestCase):
    def test_parent_pins_image_limits_and_count_without_forwarding_stream(self):
        class Backend:
            helper_image='helper'
            def tool(self,body,image,**kwargs):
                self.body,self.image=body,image
                return dict(stdout='ok',stderr='',exit_code=0,timed_out=False,truncated=False,cleanup_confirmed=True)
        with tempfile.TemporaryDirectory() as directory, ToolFixture('hrns','fixture','PUBLIC') as fixture:
            fixture.backend=Backend();fixture.records=Path(directory);fixture.command_image='pinned'
            body=dict(argv=['true'],timeout_secs=5,output_limit=128,stream=True)
            for _ in range(4):self.assertEqual(delegated_command(fixture,body)[0],200)
            self.assertEqual(fixture.backend.image,'pinned')
            self.assertNotIn('stream',fixture.backend.body)
            self.assertEqual(delegated_command(fixture,body)[0],400)
            self.assertEqual(len(list(Path(directory).glob('*-result.json'))),4)

    def test_unknown_fields_and_excessive_deadline_do_not_dispatch(self):
        with tempfile.TemporaryDirectory() as directory, ToolFixture('hrns','fixture','PUBLIC') as fixture:
            fixture.backend=object();fixture.records=Path(directory)
            body=dict(argv=['true'],timeout_secs=6,output_limit=128)
            self.assertEqual(delegated_command(fixture,body)[0],400)
            with self.assertRaises(ValueError):delegated_command(fixture,dict(body,timeout_secs=5,env={'SECRET':'x'}))
            self.assertEqual(fixture.commands,[])
