import json
import unittest
from probe_linux_pi import PiFixture, pi_events

class PiContract(unittest.TestCase):
    def initial(self):
        return dict(model='fixture',stream=True,tools=[dict(type='function',name=n) for n in ['read','write','bash']])

    def test_wrong_duplicate_and_missing_receipts_refused(self):
        for returned in [[],[dict(type='function_call_output',call_id='wrong',output='PUBLIC')],
                         [dict(type='function_call_output',call_id='pi_1',output='wrong')],
                         [dict(type='function_call_output',call_id='pi_1',output='PUBLIC')]*2]:
            with PiFixture('fixture','PUBLIC') as fixture:
                self.assertEqual(fixture.reply('/v1/responses',self.initial())[0],200)
                self.assertEqual(fixture.reply('/v1/responses',dict(self.initial(),input=returned))[0],400)
                self.assertEqual(fixture.verified_receipts,0)

    def test_final_text_alone_cannot_replace_native_completion_and_tool_success(self):
        rows=[dict(type='message_end',message=dict(role='assistant',stopReason='stop',content=[dict(type='text',text='OK')])),dict(type='agent_end')]
        encode=lambda: '\n'.join(json.dumps(e) for e in rows)
        self.assertFalse(pi_events(encode())['all_tools_succeeded'])
        rows[:0]=[dict(type='tool_execution_end',isError=False)]*3
        self.assertTrue(pi_events(encode())['all_tools_succeeded'])
        rows[0]=dict(type='tool_execution_end',isError=True)
        self.assertFalse(pi_events(encode())['all_tools_succeeded'])
        rows.pop()
        self.assertFalse(pi_events(encode())['turn_completed'])
