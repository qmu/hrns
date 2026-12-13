import copy,hashlib,json,unittest
from pathlib import Path
from history_recall_receipt import verified

class Recall(unittest.TestCase):
    def bundle(self,tool):
        raw='prefix 雪-EXACT-QUOTE suffix'.encode();start=raw.index('雪'.encode());source=hashlib.sha256(raw).hexdigest()
        page=dict(id=source,byte_offset=start,next_byte_offset=len(raw),stored_bytes=len(raw),content=raw[start:].decode(),eof=True,sha256_verified=True,match_found=True)
        args=dict(query='雪-EXACT-QUOTE');value=page
        if tool=='history_read':args['id']=source
        else:value=dict(matches=[dict(node='a'*64,source_page=page)],historical_data=True,nodes_scanned=1,total_nodes=1,next_offset=1,eof=True,generation='b'*64)
        events=[dict(type='compaction'),dict(type='tool_start',name=tool,call_id='one'),dict(type='tool_end',name=tool,call_id='one',arguments=json.dumps(args),result=json.dumps(value),is_error=False)]
        return raw,events,args,value,page
    def test_both_tools_need_same_original_bytes_and_observed_quote(self):
        for tool in ['history_read','history_search']:
            raw,events,_,_,_=self.bundle(tool)
            self.assertTrue(verified(events,raw,'雪-EXACT-QUOTE',after_index=0)['verified'])
            self.assertFalse(verified(events,raw,'invented quote',after_index=0)['verified'])
    def test_forged_or_incomplete_receipts_never_verify(self):
        mutations=[lambda p:p.update(content='invented'),lambda p:p.update(sha256_verified=False),
            lambda p:p.update(id='0'*64),lambda p:p.update(stored_bytes=True),lambda p:p.update(byte_offset=True),
            lambda p:p.update(next_byte_offset=p['next_byte_offset']-1),lambda p:p.update(eof=False),
            lambda p:p.update(match_found=False)]
        for tool in ['history_read','history_search']:
            for mutation in mutations:
                raw,events,args,value,page=self.bundle(tool);mutation(page)
                events[-1]['result']=json.dumps(value)
                with self.subTest(tool=tool,mutation=mutation):self.assertFalse(verified(events,raw,'雪-EXACT-QUOTE',after_index=0)['verified'])
    def test_query_offset_summary_kind_and_transition_are_bound(self):
        for tool in ['history_read','history_search']:
            for change in ['offset','query','error','unpaired','before','duplicate']:
                raw,events,args,value,_=self.bundle(tool)
                if change=='offset':args['offset']=1 if tool=='history_search' else len(raw)
                if change=='query':args['query']='absent'
                events[-1]['arguments']=json.dumps(args)
                if change=='error':events[-1]['is_error']=True
                if change=='unpaired':events.pop(1)
                if change=='before':events[0],events[1]=events[1],events[0]
                if change=='duplicate':events.append(copy.deepcopy(events[-1]))
                with self.subTest(tool=tool,change=change):self.assertFalse(verified(events,raw,'雪-EXACT-QUOTE',after_index=0 if change!='before' else 1)['verified'])
        raw,events,args,_,_=self.bundle('history_read');args['kind']='summary';events[-1]['arguments']=json.dumps(args)
        self.assertFalse(verified(events,raw,'雪-EXACT-QUOTE',after_index=0)['verified'])
    def test_utf8_interior_offset_cannot_invent_a_valid_native_search(self):
        raw,events,args,value,_=self.bundle('history_read')
        args.update(offset=raw.index('雪'.encode())+1,query='EXACT-QUOTE')
        start=raw.index(b'EXACT-QUOTE')
        value.update(byte_offset=start,content=raw[start:].decode())
        events[-1].update(arguments=json.dumps(args),result=json.dumps(value))
        self.assertFalse(verified(events,raw,'EXACT-QUOTE',after_index=0)['verified'])
    def test_closed_real_failure_still_has_no_verified_recall(self):
        root=Path(__file__).parent/'evidence/native-memory-summary-budget-run-20261115'
        events=[json.loads(line)['event'] for line in (root/'phase-2.stdout').read_text().splitlines()]
        transition=next(i for i,e in enumerate(events) if e.get('type')=='compaction')
        quote=json.loads((root/'answer.json').read_text())['quote']['text']
        result=verified(events,(root/'source.json').read_bytes(),quote,after_index=transition)
        self.assertFalse(result['verified'])

    def test_native_captured_tree_page_is_verified_without_regrading_old_task(self):
        root=Path(__file__).parent/'evidence/history-tree-search-20261116/installed-native'
        events=json.loads((root/'events.json').read_text());raw=next(root.glob('recall-*.txt')).read_bytes()
        transition=next(i for i,e in enumerate(events) if e.get('type')=='compaction')
        result=verified(events,raw,'雪-UNKNOWN-SOURCE-ID',after_index=transition)
        self.assertTrue(result['verified']);self.assertEqual(result['tool'],'history_search')
        self.assertEqual(result['byte_offset'],25484)
if __name__=='__main__':unittest.main()
