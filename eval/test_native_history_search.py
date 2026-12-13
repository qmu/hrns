"""Offline ordinary-Full TUI source search through the actual Lua tool binding."""
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from test_native_terminal import Terminal,BIN


@unittest.skipUnless(os.environ.get('HRNS_HISTORY_SEARCH_NATIVE')=='1','explicit native Full qualification')
class NativeHistorySearch(unittest.TestCase):
    def test_bounded_source_search_and_unchanged_original(self):
        with tempfile.TemporaryDirectory(prefix='hrns-history-search-') as d:
            work=Path(d);root=work/'workspace';root.mkdir()
            source='earlier detail '*1800+'雪-ORIGINAL-CONSTRAINT tail'
            identifier=hashlib.sha256(source.encode()).hexdigest()
            plugin=work/'parent.lua';plugin.write_text('-- hrns-plugin: adds\nhost.history_save([==['+source+']==])\n')
            config=work/'config.json';config.write_text(json.dumps(dict(recoverable_compaction=True,context_bytes=65536,tool_output_bytes=2048)))
            fixture=work/'fixture.json';fixture.write_text(json.dumps([
                dict(role='assistant',tool_calls=[dict(id='search',type='function',function=dict(name='history_read',arguments=json.dumps(dict(id=identifier,query='雪-ORIGINAL-CONSTRAINT'))))]),
                dict(role='assistant',content='Source lookup complete.')]))
            terminal=Terminal(root,fixture,['--preset','full','--config',str(config),'--plugin',str(plugin),'--no-exec'],binary=BIN)
            try:
                terminal.wait('| C:');terminal.send('Find the retained original constraint.\r')
                terminal.wait('Source lookup complete.');terminal.wait('終了 0')
                events=[json.loads(s) for s in (root/'.hrns/main.jsonl').read_text().splitlines()]
                found=json.loads(next(e['result'] for e in events if e.get('type')=='tool_end' and e.get('call_id')=='search'))
                self.assertTrue(found['match_found']);self.assertTrue(found['sha256_verified'])
                self.assertEqual(found['content'],'雪-ORIGINAL-CONSTRAINT tail')
                self.assertEqual(found['byte_offset'],len(('earlier detail '*1800).encode()))
                self.assertLess(len(json.dumps(found).encode()),2048)
                original=next((root/'.hrns').glob(f'recall-*-{identifier}.txt'))
                self.assertEqual(original.read_text(),source)
                terminal.send('/quit\r');self.assertEqual(terminal.finish(),0)
                self.assertTrue(json.loads(terminal.restored.read_text()))
                records=os.environ.get('HRNS_HISTORY_SEARCH_RECORDS')
                if records:
                    out=Path(records);out.mkdir(exist_ok=False)
                    (out/'events.json').write_text(json.dumps(events,indent=2)+'\n')
                    (out/'result.json').write_text(json.dumps(dict(status='passed',source_bytes=len(source.encode()),result=found,binary_sha256=hashlib.sha256(BIN.read_bytes()).hexdigest()),indent=2)+'\n')
                    (out/'terminal.raw').write_bytes(terminal.data)
                    for path in [plugin,config,fixture]: (out/path.name).write_bytes(path.read_bytes())
                    (out/'original.txt').write_bytes(original.read_bytes())
                    (out/'session.json').write_bytes((root/'.hrns/main.json').read_bytes())
            finally:terminal.close()

    def test_real_compaction_then_process_restart_recovers_omitted_original(self):
        with tempfile.TemporaryDirectory(prefix='hrns-history-resume-') as d:
            work=Path(d);root=work/'workspace';root.mkdir()
            config=work/'config.json';config.write_text(json.dumps(dict(recoverable_compaction=True,context_bytes=65536,tool_output_bytes=2048)))
            fixture=work/'fixture.json'
            needle='雪-KEEP-ORIGINAL-REQUIREMENT'
            original='Earlier observation '+('historical detail '*1700)+needle
            fixture.write_text(json.dumps([dict(role='assistant',content=original)]))
            args=['--preset','full','--config',str(config),'--no-exec']
            first=Terminal(root,fixture,args,binary=BIN)
            try:
                first.wait('| C:');first.send('Record the earlier observation for this goal.\r')
                first.wait(needle);first.wait('終了 0')
                fixture.write_text(json.dumps([dict(role='assistant',content='Earlier observations summarized; original details omitted.')]))
                mark=len(first.data);first.send('/compact\r')
                first.wait('セッションを圧縮しました',start=mark);first.wait('終了 0',start=mark)
                state=json.loads((root/'.hrns/main.json').read_text())
                self.assertNotIn(needle,json.dumps(state['messages'],ensure_ascii=False))
                node_id=state['history_roots'][0]
                node=json.loads(next((root/'.hrns').glob(f'*-{node_id}.node.json')).read_text())
                source_id=node['source'];source=next((root/'.hrns').glob(f'recall-*-{source_id}.txt'))
                saved=source.read_bytes();self.assertIn(needle.encode(),saved)
                self.assertEqual(hashlib.sha256(saved).hexdigest(),source_id)
                first.send('/quit\r');self.assertEqual(first.finish(),0)
                self.assertTrue(json.loads(first.restored.read_text()))
                first_raw=first.data
            finally:first.close()
            def call(name,arguments,identifier):
                return dict(role='assistant',tool_calls=[dict(id=identifier,type='function',function=dict(name=name,arguments=json.dumps(arguments)))])
            fixture.write_text(json.dumps([
                call('history_map',{},'map-after-restart'),
                call('history_read',dict(id=source_id,query=needle),'search-after-restart'),
                dict(role='assistant',content='Original lookup after restart complete.')]))
            second=Terminal(root,fixture,args,binary=BIN)
            try:
                second.wait('| C:');second.send('Locate the retained earlier observation.\r')
                second.wait('Original lookup after restart complete.');second.wait('終了 0')
                events=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
                results={e.get('call_id'):json.loads(e['result']) for e in events if e.get('type')=='tool_end' and e.get('call_id') in ['map-after-restart','search-after-restart']}
                self.assertTrue(any(row['source']==source_id for row in results['map-after-restart']['nodes']))
                found=results['search-after-restart'];self.assertTrue(found['match_found']);self.assertTrue(found['sha256_verified'])
                offset=saved.index(needle.encode());self.assertEqual(found['byte_offset'],offset)
                self.assertEqual(found['content'].encode(),saved[offset:found['next_byte_offset']])
                self.assertLess(len(json.dumps(found).encode()),2048)
                self.assertEqual(source.read_bytes(),saved)
                second.send('/quit\r');self.assertEqual(second.finish(),0)
                self.assertTrue(json.loads(second.restored.read_text()))
                records=os.environ.get('HRNS_HISTORY_SEARCH_RECORDS')
                if records:
                    out=Path(records+'-compaction-resume');out.mkdir(exist_ok=False)
                    (out/'events.json').write_text(json.dumps(events,indent=2)+'\n')
                    (out/'original.txt').write_bytes(saved)
                    (out/'compacted-state.json').write_text(json.dumps(state,indent=2)+'\n')
                    (out/'config.json').write_bytes(config.read_bytes())
                    (out/'fixture.json').write_bytes(fixture.read_bytes())
                    (out/'first-terminal.raw').write_bytes(first_raw)
                    (out/'second-terminal.raw').write_bytes(second.data)
                    (out/'result.json').write_text(json.dumps(dict(status='passed',source_bytes=len(saved),matched_offset=offset,result=found,original_omitted_from_active_messages=True,source_found_in_map=True,binary_sha256=hashlib.sha256(BIN.read_bytes()).hexdigest()),indent=2)+'\n')
            finally:second.close()


    def test_tree_search_after_compaction_and_restart_needs_no_source_id(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tree-search-',dir='/tmp') as d:
            work=Path(d);root=work/'workspace';root.mkdir();fixture=work/'fixture.json'
            config=work/'config.json';config.write_text(json.dumps(dict(recoverable_compaction=True,context_bytes=65536,tool_output_bytes=4096)))
            needle='雪-UNKNOWN-SOURCE-ID';original='retained observation '*1200+needle
            fixture.write_text(json.dumps([dict(role='assistant',content=original)]))
            args=['--preset','full','--config',str(config),'--no-exec']
            first=Terminal(root,fixture,args,binary=BIN)
            try:
                first.wait('| C:');first.send('Record this observation.\r');first.wait(needle);first.wait('終了 0')
                fixture.write_text(json.dumps([dict(role='assistant',content='Earlier details omitted from this summary.')]))
                mark=len(first.data);first.send('/compact\r');first.wait('セッションを圧縮しました',start=mark);first.wait('終了 0',start=mark)
                state=json.loads((root/'.hrns/main.json').read_text())
                self.assertNotIn(needle,json.dumps(state['messages'],ensure_ascii=False))
                first.send('exit\r');self.assertEqual(first.finish(),0)
            finally:first.close()
            originals={p.name:p.read_bytes() for p in (root/'.hrns').glob('recall-*.txt')}
            fixture.write_text(json.dumps([
                dict(role='assistant',tool_calls=[dict(id='tree-search',type='function',function=dict(name='history_search',arguments=json.dumps(dict(query=needle))))]),
                dict(role='assistant',content='Retained original found without a source ID.')]))
            second=Terminal(root,fixture,args,binary=BIN)
            try:
                second.wait('| C:');second.send('Find the earlier observation in retained history.\r')
                second.wait('Retained original found without a source ID.');second.wait('終了 0')
                events=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
                event=next(e for e in events if e.get('type')=='tool_end' and e.get('call_id')=='tree-search')
                found=json.loads(event['result']);self.assertTrue(found['eof']);self.assertTrue(found['historical_data'])
                self.assertEqual(len(found['matches']),1);page=found['matches'][0]['source_page']
                self.assertTrue(page['sha256_verified']);self.assertTrue(page['match_found'])
                saved=next(data for name,data in originals.items() if page['id'] in name)
                self.assertEqual(hashlib.sha256(saved).hexdigest(),page['id'])
                self.assertEqual(page['content'].encode(),saved[page['byte_offset']:page['next_byte_offset']])
                self.assertTrue(page['content'].startswith(needle));self.assertLessEqual(len(event['result'].encode()),4096)
                self.assertEqual({p.name:p.read_bytes() for p in (root/'.hrns').glob('recall-*.txt')},originals)
                second.send('exit\r');self.assertEqual(second.finish(),0)
                self.assertTrue(json.loads(second.restored.read_text()))
                records=os.environ.get('HRNS_TREE_SEARCH_RECORDS')
                if records:
                    out=Path(records);out.mkdir(exist_ok=False)
                    for name,data in originals.items():(out/name).write_bytes(data)
                    (out/'events.json').write_text(json.dumps(events,indent=2)+'\n')
                    (out/'result.json').write_text(json.dumps(dict(passed=True,original_omitted=True,source_id_supplied=False,found=found,binary_sha256=hashlib.sha256(BIN.read_bytes()).hexdigest()),indent=2)+'\n')
                    (out/'terminal.raw').write_bytes(second.data)
                    for p in [config,fixture]:(out/p.name).write_bytes(p.read_bytes())
            finally:second.close()

    def test_human_source_search_after_compaction_and_restart_is_read_only(self):
        with tempfile.TemporaryDirectory(prefix='hrns-human-history-search-') as d:
            work=Path(d);root=work/'workspace';root.mkdir()
            config=work/'config.json';config.write_text(json.dumps(dict(recoverable_compaction=True,context_bytes=65536)))
            fixture=work/'fixture.json';needle='雪  HIDDEN-DETAIL'
            fixture.write_text(json.dumps([dict(role='assistant',content='historical detail '*1700+needle)]))
            args=['--preset','full','--config',str(config),'--no-exec']
            first=Terminal(root,fixture,args,binary=BIN)
            try:
                first.wait('| C:');first.send('Remember the observation.\r');first.wait(needle);first.wait('終了 0')
                fixture.write_text(json.dumps([dict(role='assistant',content='Old details summarized.')]))
                mark=len(first.data);first.send('/compact\r');first.wait('セッションを圧縮しました',start=mark);first.wait('終了 0',start=mark)
                state=json.loads((root/'.hrns/main.json').read_text())
                self.assertNotIn(needle,json.dumps(state['messages'],ensure_ascii=False))
                node=json.loads(next((root/'.hrns').glob('*-'+state['history_roots'][0]+'.node.json')).read_text())
                source_id=node['source'];source=next((root/'.hrns').glob('recall-*-'+source_id+'.txt'));saved=source.read_bytes()
                first.send('/quit\r');self.assertEqual(first.finish(),0);self.assertTrue(json.loads(first.restored.read_text()))
            finally:first.close()
            fixture.write_text(json.dumps([dict(role='assistant',content='This response must remain unused.')]))
            second=Terminal(root,fixture,args,binary=BIN)
            try:
                second.wait('| C:')
                tracked=[root/'.hrns/main.json',root/'.hrns/main.jsonl',source]
                before={str(p):p.read_bytes() for p in tracked}
                mark=len(second.data);second.send('/memory search '+source_id+' 0 '+needle+'\r')
                second.wait('原文検索',start=mark);second.wait(needle,start=mark)
                second.wait('SHA-256検証済み',start=mark)
                self.assertEqual(source.read_bytes(),saved)
                self.assertEqual({str(p):p.read_bytes() for p in tracked},before)
                mark=len(second.data);second.send('\x1b');second.wait('| C:',start=mark)
                mark=len(second.data);second.send('/memory search '+source_id+' 0 NOT-PRESENT\r')
                second.wait('一致なし',start=mark)
                self.assertEqual({str(p):p.read_bytes() for p in tracked},before)
                mark=len(second.data);second.send('\x1b');second.wait('| C:',start=mark)
                second.send('/quit\r');self.assertEqual(second.finish(),0);self.assertTrue(json.loads(second.restored.read_text()))
                records=os.environ.get('HRNS_HISTORY_SEARCH_RECORDS')
                if records:
                    out=Path(records+'-human');out.mkdir(exist_ok=False)
                    (out/'first-terminal.raw').write_bytes(first.data);(out/'second-terminal.raw').write_bytes(second.data)
                    (out/'original.txt').write_bytes(saved)
                    (out/'compacted-state.json').write_text(json.dumps(state,indent=2)+'\n')
                    (out/'result.json').write_text(json.dumps(dict(status='passed',model_calls_during_search=0,source_bytes=len(saved),matched_offset=saved.index(needle.encode()),source_sha256=source_id,state_and_events_unchanged=True,terminal_restored=True,binary_sha256=hashlib.sha256(BIN.read_bytes()).hexdigest()),indent=2)+'\n')
            finally:second.close()


if __name__=='__main__':unittest.main()
