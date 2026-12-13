"""Offline actual-worker integration; provider and executor are never invoked."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
from unittest.mock import Mock

from eval.legacy_artifact_reader import ArtifactReader
from worker_transport import pump


class WorkerArtifactTests(unittest.TestCase):
    def exercise(self, binary, preset):
        with tempfile.TemporaryDirectory() as directory:
            parent = Path(directory)
            root = parent/'workspace';root.mkdir()
            store = parent/'artifacts';store.mkdir(mode=0o700)
            content = 'Parent-only 日本'
            identity = hashlib.sha256(content.encode()).hexdigest()
            file = store/identity;file.write_bytes(content.encode());file.chmod(0o400)
            config = parent/'config.json';config.write_text('{"artifact_stdio":true,"tool_output_bytes":256}')
            plugin = Path(__file__).resolve().parents[2]/'lua/parent_artifacts.lua'
            processes = []
            memory = []
            handoff = 'Parent selected artifact '+identity
            with ArtifactReader(store,[identity],max_pages=1) as reader:
                for sequence in (1,2):
                    guard = parent/f'guard-{sequence}.lua'
                    guard.write_text('''local seen=false
hrns.on("tool_end", function(event)
 if event.name ~= "artifact_read" then return end
 seen=true
 assert(event.is_error == EXPECT_ERROR)
 assert(event.result:find(EXPECT_TEXT,1,true))
 assert(#event.result<=256)
end)
hrns.on("before_request", function(request)
 local input=hrns.decode(request.messages[2].content)
 assert(#input.parent_memory==MEMORY_COUNT)
 if MEMORY_COUNT==1 then assert(input.parent_memory[1]==HANDOFF) end
end)
hrns.on("before_finish", function() assert(seen) end)
'''.replace('EXPECT_ERROR','false' if sequence==1 else 'true')
 .replace('EXPECT_TEXT',json.dumps(content if sequence==1 else 'parent artifact unavailable',ensure_ascii=False))
 .replace('MEMORY_COUNT',str(sequence-1)).replace('HANDOFF',json.dumps(handoff)))
                    task = dict(version=1,id='artifact-test',invocation_id=f'child-{sequence}',
                                objective='Read only the parent-granted reference and report limits.',
                                memory=memory,capabilities=dict(write=False,exec=False))
                    task_path=parent/f'task-{sequence}.json';task_path.write_text(json.dumps(task))
                    def call(name,args):
                        return dict(role='assistant',tool_calls=[dict(id=name,type='function',
                                    function=dict(name=name,arguments=json.dumps(args)))])
                    fixture=parent/f'fixture-{sequence}.json'
                    fixture.write_text(json.dumps([call('artifact_read',dict(id=identity,limit=64)),
                        call('finish',dict(status='partial',reason_code='offline_fixture',
                                          summary='Offline artifact observation.',handoff=handoff,changed_paths=[]))]))
                    command=[binary,'--root',str(root),'--config',str(config),'--task',str(task_path),
                             '--fixture',str(fixture),'--preset',preset,'--plugin',str(guard),'-p']
                    if preset=='minimum':command+=['--plugin',str(plugin)]
                    process=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                                             stderr=subprocess.PIPE,env={'PATH':os.defpath})
                    processes.append(process.pid)
                    complete,execute=Mock(),Mock()
                    try:
                        stats=pump(process,complete,time.monotonic()+5,
                                   expected_task=('artifact-test',f'child-{sequence}'),
                                   execute=execute,read_artifact=reader.reply)
                        self.assertEqual(stats['exit_code'],0,stats)
                        self.assertEqual(stats['artifact_requests'],1)
                        self.assertEqual(stats['requests'],0)
                        self.assertEqual(stats['executor_requests'],0)
                        self.assertEqual(stats['task_result']['status'],'partial')
                        self.assertEqual(stats['task_result']['effects'],[])
                        self.assertEqual(stats['task_result']['usage']['requests'],2)
                        memory = [stats['task_result']['handoff']]
                        complete.assert_not_called();execute.assert_not_called()
                    finally:
                        if process.poll() is None:process.kill()
                        process.communicate(timeout=3)
            self.assertEqual(len(set(processes)),2)
            self.assertEqual(list(root.iterdir()),[])
            self.assertEqual(file.read_text(),content)

    def continue_pages(self, binary, preset):
        with tempfile.TemporaryDirectory() as directory:
            parent=Path(directory);root=parent/'workspace';root.mkdir()
            store=parent/'artifacts';store.mkdir(mode=0o700)
            raw=('日'*50+'END').encode()
            identity=hashlib.sha256(raw).hexdigest()
            source=store/identity;source.write_bytes(raw);source.chmod(0o400)
            config=parent/'config.json';config.write_text('{"artifact_stdio":true,"tool_output_bytes":256}')
            plugin=Path(__file__).resolve().parents[2]/'lua/parent_artifacts.lua'
            memory=[];reconstructed=bytearray();processes=[]
            with ArtifactReader(store,[identity],max_pages=3,max_bytes=len(raw)) as reader:
                for sequence in range(3):
                    offset=0 if not memory else json.loads(memory[0])['next_offset']
                    expected=raw[offset:offset+64].decode('utf-8',errors='ignore')
                    next_offset=offset+len(expected.encode())
                    handoff=json.dumps(dict(id=identity,next_offset=next_offset))
                    guard=parent/f'guard-{sequence}.lua'
                    guard.write_text('''local seen=false
hrns.on("tool_end", function(event)
 if event.name~="artifact_read" then return end
 assert(not event.is_error and #event.result<=256)
 assert(event.result:match("next_offset=(%d+)")=="NEXT")
 assert(event.result:match("^[^\\n]*\\n(.*)$")==EXPECTED)
 seen=true
end)
hrns.on("before_request", function(request)
 local input=hrns.decode(request.messages[2].content)
 assert(hrns.encode(input.parent_memory)==MEMORY)
end)
hrns.on("before_finish", function() assert(seen) end)
'''.replace('NEXT',str(next_offset)).replace('EXPECTED',json.dumps(expected,ensure_ascii=False))
 .replace('MEMORY',json.dumps(json.dumps(memory,separators=(',',':'),ensure_ascii=False),ensure_ascii=False)))
                    task=parent/f'task-{sequence}.json'
                    task.write_text(json.dumps(dict(version=1,id='continuation',invocation_id=f'child-{sequence}',
                        objective='Continue the selected artifact at the inherited offset.',memory=memory,
                        capabilities=dict(write=False,exec=False))))
                    def call(name,args):
                        return dict(role='assistant',tool_calls=[dict(id=name,type='function',
                            function=dict(name=name,arguments=json.dumps(args)))])
                    status='completed' if next_offset==len(raw) else 'partial'
                    fixture=parent/f'fixture-{sequence}.json'
                    fixture.write_text(json.dumps([call('artifact_read',dict(id=identity,offset=offset,limit=64)),
                        call('finish',dict(status=status,reason_code='offline_fixture',summary='Observed artifact page.',
                                           handoff=handoff,changed_paths=[]))]))
                    command=[binary,'--root',str(root),'--task',str(task),'--config',str(config),
                             '--fixture',str(fixture),'--preset',preset,'--plugin',str(guard),'-p']
                    if preset=='minimum':command+=['--plugin',str(plugin)]
                    process=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                                             stderr=subprocess.PIPE,env={'PATH':os.defpath})
                    processes.append(process.pid)
                    complete,execute=Mock(),Mock();pages=[]
                    def reply(request):
                        page=reader.read(request);pages.append(page);return page
                    try:
                        stats=pump(process,complete,time.monotonic()+5,
                                   expected_task=('continuation',f'child-{sequence}'),read_artifact=reply,execute=execute)
                        self.assertEqual(stats['exit_code'],0,stats)
                        self.assertEqual(stats['artifact_requests'],1)
                        self.assertEqual(stats['task_result']['status'],status)
                        self.assertEqual(stats['task_result']['effects'],[])
                        memory=[stats['task_result']['handoff']]
                        self.assertEqual(json.loads(memory[0]),dict(id=identity,next_offset=pages[0]['next_offset']))
                        reconstructed.extend(pages[0]['content'].encode())
                        complete.assert_not_called();execute.assert_not_called()
                    finally:
                        if process.poll() is None:process.kill()
                        process.communicate(timeout=3)
                self.assertEqual(reader.pages_remaining,0)
                self.assertEqual(reader.bytes_remaining,0)
            self.assertEqual(bytes(reconstructed),raw)
            self.assertEqual(len(set(processes)),3)
            self.assertEqual(list(root.iterdir()),[])
            self.assertEqual(source.read_bytes(),raw)

    @unittest.skipUnless(os.environ.get('HRNS_TEST_BINARY') or os.environ.get('HRNS_MINIMUM_TEST_BINARY'),
                         'explicit Rust binary required')
    def test_successful_pages_continue_from_actual_handoff_across_fresh_children(self):
        profiles=[]
        if os.environ.get('HRNS_TEST_BINARY'):
            profiles += [(os.environ['HRNS_TEST_BINARY'],p) for p in ('standard','minimum')]
        if os.environ.get('HRNS_MINIMUM_TEST_BINARY'):
            profiles.append((os.environ['HRNS_MINIMUM_TEST_BINARY'],'minimum'))
        for binary,preset in profiles:
            with self.subTest(binary=binary,preset=preset):self.continue_pages(binary,preset)

    def rejected_exchange(self, binary, arguments, page=None, *, enabled=True, expect_request=True):
        with tempfile.TemporaryDirectory() as directory:
            parent=Path(directory);root=parent/'workspace';root.mkdir()
            config=parent/'config.json'
            config.write_text(json.dumps(dict(artifact_stdio=enabled,tool_output_bytes=256)))
            task=parent/'task.json'
            task.write_text(json.dumps(dict(version=1,id='rejected',invocation_id='one',
                objective='Report unavailable artifact data honestly.',capabilities=dict(write=False,exec=False))))
            fixture=parent/'fixture.json'
            def call(name,args):
                return dict(role='assistant',tool_calls=[dict(id=name,type='function',
                    function=dict(name=name,arguments=json.dumps(args)))])
            fixture.write_text(json.dumps([call('artifact_read',arguments),call('finish',dict(
                status='partial',reason_code='invalid_artifact',summary='No accepted artifact content.',
                handoff='Parent data was unavailable or invalid.',changed_paths=[]))]))
            guard=parent/'guard.lua'
            guard.write_text('''local seen=false
hrns.on("tool_end", function(event)
 if event.name~="artifact_read" then return end
 assert(event.is_error)
 assert(not event.result:find("UNTRUSTED_CONTENT",1,true))
 assert(#event.result<=256)
 seen=true
end)
hrns.on("before_finish", function() assert(seen) end)
''')
            plugin=Path(__file__).resolve().parents[2]/'lua/parent_artifacts.lua'
            process=subprocess.Popen([binary,'--root',str(root),'--config',str(config),'--task',str(task),
                '--fixture',str(fixture),'--preset','minimum','--plugin',str(plugin),
                '--plugin',str(guard),'-p'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,env={'PATH':os.defpath})
            complete,execute=Mock(),Mock()
            callback=Mock(return_value=page)
            try:
                stats=pump(process,complete,time.monotonic()+5,expected_task=('rejected','one'),
                           execute=execute,read_artifact=callback)
                self.assertEqual(stats['exit_code'],0,stats)
                self.assertEqual(stats['artifact_requests'],int(expect_request))
                self.assertEqual(stats['task_result']['status'],'partial')
                self.assertEqual(stats['task_result']['effects'],[])
                complete.assert_not_called();execute.assert_not_called()
                if expect_request:callback.assert_called_once_with(arguments)
                else:callback.assert_not_called()
            finally:
                if process.poll() is None:process.kill()
                process.communicate(timeout=3)
            self.assertEqual(list(root.iterdir()),[])

    @unittest.skipUnless(os.environ.get('HRNS_TEST_BINARY') or os.environ.get('HRNS_MINIMUM_TEST_BINARY'),
                         'explicit Rust binary required')
    def test_invalid_parent_pages_are_tool_errors_without_content_or_fallback(self):
        binary=os.environ.get('HRNS_TEST_BINARY') or os.environ['HRNS_MINIMUM_TEST_BINARY']
        identity='a'*64
        arguments=dict(id=identity,offset=0,limit=64)
        text='UNTRUSTED_CONTENT'
        valid=dict(id=identity,offset=0,next_offset=len(text),total_bytes=len(text),content=text,eof=True)
        variants=[None,{'error':text},dict(valid,id='b'*64),dict(valid,offset=1),
                  dict(valid,eof=False),dict(valid,next_offset=0),dict(valid,extra=True),
                  dict(valid,content=text*10,next_offset=len(text)*10,total_bytes=len(text)*10)]
        for index,page in enumerate(variants):
            with self.subTest(index=index):self.rejected_exchange(binary,arguments,page)

    @unittest.skipUnless(os.environ.get('HRNS_TEST_BINARY') or os.environ.get('HRNS_MINIMUM_TEST_BINARY'),
                         'explicit Rust binary required')
    def test_bad_requests_and_disabled_service_never_reach_parent(self):
        binary=os.environ.get('HRNS_TEST_BINARY') or os.environ['HRNS_MINIMUM_TEST_BINARY']
        valid=dict(id='a'*64,offset=0,limit=64)
        variants=[dict(valid,id='../private'),dict(valid,offset=8*1024*1024+1),
                  dict(valid,offset=True),dict(valid,limit=3),dict(valid,limit=4097)]
        for index,args in enumerate(variants):
            with self.subTest(index=index):self.rejected_exchange(binary,args,expect_request=False)
        self.rejected_exchange(binary,valid,enabled=False,expect_request=False)

    @unittest.skipUnless(os.environ.get('HRNS_TEST_BINARY') or os.environ.get('HRNS_MINIMUM_TEST_BINARY'),
                         'explicit Rust binary required')
    def test_artifact_service_requires_explicit_child_task_before_any_rpc(self):
        binaries={os.environ[key] for key in ('HRNS_TEST_BINARY','HRNS_MINIMUM_TEST_BINARY') if os.environ.get(key)}
        for binary in binaries:
            with self.subTest(binary=binary), tempfile.TemporaryDirectory() as directory:
                root=Path(directory);config=root/'config.json';config.write_text('{"artifact_stdio":true}')
                result=subprocess.run([binary,'--root',str(root),'--config',str(config),'-p','No child task.'],
                    stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                    env={'PATH':os.defpath},timeout=3)
                self.assertNotEqual(result.returncode,0)
                self.assertIn(b'artifact_stdio requires --task',result.stderr)
                self.assertEqual(result.stdout,b'')

    @unittest.skipUnless(os.environ.get('HRNS_TEST_BINARY'),'explicit Standard Rust binary required')
    def test_standard_and_minimum_preset_share_parent_grant_across_restarts(self):
        for preset in ('standard','minimum'):
            with self.subTest(preset=preset):self.exercise(os.environ['HRNS_TEST_BINARY'],preset)

    @unittest.skipUnless(os.environ.get('HRNS_MINIMUM_TEST_BINARY'),'explicit Minimum Rust binary required')
    def test_minimum_build_loads_identical_public_lua_extension(self):
        self.exercise(os.environ['HRNS_MINIMUM_TEST_BINARY'],'minimum')
