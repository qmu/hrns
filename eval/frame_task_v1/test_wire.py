import unittest
from .wire import blocks, WRITES


def body(receipts):
    return dict(messages=[dict(content=[dict(type='tool_result', tool_use_id=k, content=v) for k, v in receipts.items()])])


class FrameWire(unittest.TestCase):
    def receipts(self):
        return dict(call1='Repair this repository', **{f'call{i+2}': path for i, path in enumerate(WRITES)})

    def command(self, **updates):
        result=dict(exit_code=0, cleanup_confirmed=True, timed_out=False, truncated=False,
                    stdout='test result: ok. 4 passed; 0 failed;\ntest result: ok. 1 passed; 0 failed;\n')
        result.update(updates)
        return dict(request=dict(argv=['cargo', 'test', '--offline']), result=result)

    def test_four_generations_have_unique_tools_and_three_actual_source_writes(self):
        self.assertEqual(blocks(1,body({}),'codex',[])[0]['input']['path'],'README.md')
        writes=blocks(2,body(dict(call1='Repair this repository')),'codex',[])
        self.assertEqual([b['input']['path'] for b in writes],WRITES)
        self.assertEqual([b['id'] for b in writes],['call2','call3','call4'])
        self.assertEqual(blocks(3,body(self.receipts()),'pi',[])[0]['name'],'bash')
        receipts=dict(self.receipts(),call5=self.command()['result']['stdout'])
        self.assertEqual(blocks(4,body(receipts),'hrns',[self.command()])[0]['name'],'plan')

    def test_missing_duplicate_failed_and_wrong_write_receipts_refuse(self):
        receipts=self.receipts()
        for key in receipts:
            invalid=dict(receipts);invalid.pop(key)
            with self.assertRaises(ValueError):blocks(3,body(invalid),'codex',[])
        invalid=body(receipts);invalid['messages'][0]['content'].append(invalid['messages'][0]['content'][0])
        with self.assertRaises(ValueError):blocks(3,invalid,'codex',[])
        invalid=body(receipts);invalid['messages'][0]['content'][1]['is_error']=True
        with self.assertRaises(ValueError):blocks(3,invalid,'codex',[])
        receipts['call2']='written somewhere else'
        with self.assertRaises(ValueError):blocks(3,body(receipts),'codex',[])

    def test_final_requires_successful_foreground_test_receipt(self):
        receipts=dict(self.receipts(),call5=self.command()['result']['stdout'])
        for bad in [[],[self.command(exit_code=1)],[self.command(cleanup_confirmed=False)],
                    [self.command(timed_out=True)],[self.command(truncated=True)],
                    [self.command(stdout='test result: ok. 4 passed; 0 failed;\n')]]:
            with self.assertRaises(ValueError):blocks(4,body(receipts),'codex',bad)
        receipts['call5']='claimed five tests passed'
        with self.assertRaises(ValueError):blocks(4,body(receipts),'codex',[self.command()])

class ClaudeFrameWire(unittest.TestCase):
    def test_text_blocks_and_streaming_three_tool_uses(self):
        import json
        from .wire import claude_stream, receipt_text
        self.assertEqual(receipt_text([dict(type='text',text='one'),dict(type='text',text='two')]),'one\ntwo')
        writes=blocks(2,body(dict(call1=[dict(type='text',text='Repair this repository')])),'claude',[])
        wire=claude_stream('fixture-model',writes).decode()
        rows=[json.loads(line[6:]) for line in wire.splitlines() if line.startswith('data: ')]
        starts=[row for row in rows if row['type']=='content_block_start']
        deltas=[row for row in rows if row['type']=='content_block_delta']
        self.assertEqual([row['index'] for row in starts],[0,1,2])
        self.assertEqual([row['content_block']['id'] for row in starts],['call2','call3','call4'])
        self.assertEqual([json.loads(row['delta']['partial_json'])['path'] for row in deltas],WRITES)
        self.assertEqual(rows[-2]['delta']['stop_reason'],'tool_use')

    def test_receipt_projection_rejects_opaque_and_missing_text(self):
        from .wire import receipt_text
        for value in [None,{},[],[dict(type='image',text='claim')],[dict(type='text')]]:
            with self.assertRaises(ValueError):receipt_text(value)

    def test_plain_native_user_message_is_not_a_tool_receipt(self):
        request=body(dict(call1=[dict(type='text',text='Repair this repository')]))
        request['messages'].insert(0,dict(role='user',content='Inspect and repair the repository.'))
        self.assertEqual(len(blocks(2,request,'claude',[])),3)
        request['messages'][0]['content']=None
        with self.assertRaises(ValueError):blocks(2,request,'claude',[])
