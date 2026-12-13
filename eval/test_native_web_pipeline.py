"""Native pipeline editor persistence and authority controls (no inference)."""
import copy
import fcntl
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from test_native_web import BIN, Server, call, finish


# Core loads only compaction by default. A parent that runs queued pipeline work names the
# pipeline module, and the Web server that submits to it names the same selection so their
# policy identities match.
PIPELINE = ['--extensions', '+pipeline']


class PipelineEditorTests(unittest.TestCase):
    def test_web_resume_pins_report_and_rejects_change_before_parent_dispatch(self):
        with tempfile.TemporaryDirectory(prefix='hrns-pipeline-web-resume-') as directory:
            queue=Path(directory)/'queue'
            server=Server(directory,[],extra=[*PIPELINE,'--no-queue-autostart','--web-queue',str(queue)])
            try:
                report=server.root/'runs/failed/report.json'
                report.parent.mkdir(parents=True)
                report.write_text(json.dumps({'kind':'native_pipeline_v1','run':'runs/failed',
                    'status':'failed','steps':[{'id':'upload','status':'effect_unverified'}]}))
                preview=server.api('/api/pipeline/report?path=runs/failed/report.json')
                self.assertEqual(preview['status'],'failed')
                self.assertEqual(preview['steps'],1)
                self.assertEqual(server.request('/api/pipeline/resume',{
                    'id':'stale','report':'runs/failed/report.json','sha256':'0'*64})[0],409)
                queued=server.api('/api/pipeline/resume',{
                    'id':'resume','report':'runs/failed/report.json','sha256':preview['sha256']})
                self.assertTrue(queued['queued'],queued)
                saved=server.api('/api/queue/result?id=resume')
                self.assertEqual(saved['pipeline_resume'],'runs/failed/report.json')
                self.assertEqual(saved['input_bindings']['runs/failed/report.json']['sha256'],preview['sha256'])
                changed=json.loads(report.read_text());changed['note']='same identity, changed bytes'
                report.write_text(json.dumps(changed))
            finally:server.close()
            fixture=server.fixture;fixture.write_text('[]')
            run=subprocess.run([str(BIN),'--daemon',str(queue),'--root',str(server.root),*PIPELINE,
                '--fixture',str(fixture),'--daemon-wakes','1'],
                capture_output=True,timeout=30,env={'PATH':'','HOME':directory})
            self.assertEqual(run.returncode,0,run.stderr)
            result=json.loads(subprocess.check_output([str(BIN),'queue',str(queue),
                'result','resume'],env={'PATH':'','HOME':directory}))
            self.assertEqual(result['status'],'failed',result)
            self.assertIn('queued general input changed before execution',result['error'])
            self.assertFalse((server.root/'runs/failed/resume-1-before.json').exists())

    def test_save_and_queue_runs_hash_checked_snapshot_without_parent_model_turn(self):
        with tempfile.TemporaryDirectory(prefix='hrns-pipeline-typed-') as directory:
            queue = Path(directory) / 'queue'
            server = Server(directory, [], extra=[*PIPELINE,'--no-queue-autostart','--web-queue', str(queue)])
            try:
                (server.root / 'source.txt').write_text('queued input')
                (server.root / 'plugin.lua').write_text('-- queued plugin\n')
                spec = dict(id='typed', output_prefix='runs', steps=[dict(
                    id='one', objective='Create out.txt', preset='minimum', outputs=['out.txt'],
                    inputs=[{'from':'source.txt','to':'source.txt'}], plugins=['plugin.lua'])])
                saved = server.api('/api/pipeline', dict(path='pipeline.json', specification=spec, sha256=None))
                queued = server.api('/api/pipeline/queue', dict(
                    id='typed-job', path='pipeline.json', sha256=saved['sha256']))
                snapshot = queued['snapshot']
                result = server.api('/api/queue/result?id=typed-job')
                self.assertEqual(result['pipeline_start']['path'], snapshot)
                self.assertEqual(len(result['pipeline_start']['sha256']), 64)
                self.assertEqual(set(result['pipeline_start']['bindings']), {'source.txt','plugin.lua'})
            finally:
                server.close()
            fixture = server.fixture
            fixture.write_text(json.dumps([call('write', {'path':'out.txt', 'content':'typed child'}),
                                           finish(['out.txt'])]))
            run = subprocess.run([str(BIN), '--daemon', str(queue), '--root',str(server.root),*PIPELINE,
                                  '--fixture', str(fixture), '--daemon-wakes', '1'],
                                 capture_output=True, timeout=30,
                                 env={'PATH':'', 'HOME':directory})
            self.assertEqual(run.returncode, 0, run.stderr)
            result = json.loads(subprocess.check_output([str(BIN), 'queue', str(queue),
                'result', 'typed-job'], env={'PATH':'', 'HOME':directory}))
            self.assertEqual(result['status'], 'returned', result)
            self.assertEqual(result['pipeline_outcome'], 'completed', result)
            self.assertEqual(json.loads(result['response'])['kind'], 'native_pipeline_start_job_v1')
            report_path = result['pipeline_reports'][0]
            report = json.loads((server.root / report_path).read_text())
            self.assertEqual(report['specification']['path'], snapshot)
            self.assertEqual((server.root / report['run'] / 'one/output-1').read_text(), 'typed child')

    def test_save_and_queue_rejects_changed_input_or_plugin_before_dispatch(self):
        for changed in ('source.txt', 'plugin.lua'):
            with self.subTest(changed=changed), tempfile.TemporaryDirectory(prefix='hrns-pipeline-dependency-') as directory:
                queue = Path(directory) / 'queue'
                server = Server(directory, [], extra=[*PIPELINE,'--no-queue-autostart','--web-queue', str(queue)])
                try:
                    (server.root / 'source.txt').write_text('queued input')
                    (server.root / 'plugin.lua').write_text('-- queued plugin\n')
                    spec = dict(id='typed', output_prefix='runs', steps=[dict(
                        id='one', objective='Create out.txt', preset='minimum', outputs=['out.txt'],
                        inputs=[{'from':'source.txt','to':'source.txt'}], plugins=['plugin.lua'])])
                    saved = server.api('/api/pipeline', dict(path='pipeline.json', specification=spec, sha256=None))
                    server.api('/api/pipeline/queue', dict(id='dependency-job', path='pipeline.json', sha256=saved['sha256']))
                    original = (server.root / changed).read_bytes()
                    (server.root / changed).write_bytes(b'X' * len(original))
                finally:
                    server.close()
                fixture = server.fixture; fixture.write_text('[]')
                run = subprocess.run([str(BIN), '--daemon', str(queue), '--root',str(server.root),*PIPELINE,
                                      '--fixture', str(fixture), '--daemon-wakes', '1'],
                                     capture_output=True, timeout=30, env={'PATH':'', 'HOME':directory})
                self.assertEqual(run.returncode, 0, run.stderr)
                result = json.loads(subprocess.check_output([str(BIN), 'queue', str(queue),
                    'result', 'dependency-job'], env={'PATH':'', 'HOME':directory}))
                self.assertEqual(result['status'], 'failed', result)
                self.assertIn('queued pipeline dependency changed before execution', result['error'])
                self.assertFalse((server.root / 'runs').exists())

    def test_save_and_queue_rejects_changed_snapshot_before_dispatch(self):
        with tempfile.TemporaryDirectory(prefix='hrns-pipeline-typed-changed-') as directory:
            queue = Path(directory) / 'queue'
            server = Server(directory, [], extra=[*PIPELINE,'--no-queue-autostart','--web-queue', str(queue)])
            try:
                spec = dict(id='typed', output_prefix='runs', steps=[dict(
                    id='one', objective='Create out.txt', preset='minimum', outputs=['out.txt'])])
                saved = server.api('/api/pipeline', dict(path='pipeline.json', specification=spec, sha256=None))
                queued = server.api('/api/pipeline/queue', dict(
                    id='changed-job', path='pipeline.json', sha256=saved['sha256']))
                (server.root / queued['snapshot']).write_text('{}')
            finally:
                server.close()
            fixture = server.fixture; fixture.write_text('[]')
            run = subprocess.run([str(BIN), '--daemon', str(queue), '--root',str(server.root),*PIPELINE,
                                  '--fixture', str(fixture), '--daemon-wakes', '1'],
                                 capture_output=True, timeout=30,
                                 env={'PATH':'', 'HOME':directory})
            self.assertEqual(run.returncode, 0, run.stderr)
            result = json.loads(subprocess.check_output([str(BIN), 'queue', str(queue),
                'result', 'changed-job'], env={'PATH':'', 'HOME':directory}))
            self.assertEqual(result['status'], 'failed', result)
            self.assertIn('specification changed', result['error'])
            self.assertFalse((server.root / 'runs').exists())

    def test_save_reload_conflict_validation_and_workspace_lock(self):
        with tempfile.TemporaryDirectory(prefix='hrns-pipeline-editor-') as directory:
            server = Server(directory, [])
            try:
                spec = dict(id='demo', output_prefix='results/demo', steps=[
                    dict(id='first', objective='Produce result', outputs=['result.txt'], preset='minimum')])
                body = dict(path='pipelines/demo.json', specification=spec, sha256=None)
                saved = server.api('/api/pipeline', body)
                loaded = server.api('/api/pipeline?path=pipelines/demo.json')
                self.assertEqual(loaded['specification'], spec)
                self.assertIsNone(loaded['validation_error'])
                self.assertEqual(saved['sha256'], loaded['sha256'])
                self.assertEqual(server.request('/api/pipeline', body)[0], 409)
                body['sha256'] = loaded['sha256']
                original = (server.root/'pipelines/demo.json').read_bytes()
                bad = copy.deepcopy(body)
                bad['specification']['steps'][0]['model'] = 'outside-parent-grant'
                self.assertNotEqual(server.request('/api/pipeline', bad)[0], 200)
                self.assertEqual((server.root/'pipelines/demo.json').read_bytes(), original)
                fd = os.open(server.root, os.O_RDONLY)
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    self.assertEqual(server.request('/api/pipeline', body)[0], 409)
                finally:
                    os.close(fd)
                body['specification']['steps'][0]['objective'] = 'Updated objective'
                server.api('/api/pipeline', body)
                self.assertEqual(json.loads((server.root/'pipelines/demo.json').read_text()), body['specification'])
                self.assertEqual(len(server.api('/api/pipelines')['pipelines']), 1)
            finally:
                server.close()

    def test_validation_error_is_one_plain_sentence(self):
        with tempfile.TemporaryDirectory(prefix='hrns-pipeline-message-') as directory:
            server = Server(directory, [])
            try:
                spec = dict(id='demo', output_prefix='runs', steps=[
                    dict(id='one', objective='Emit', preset='minimum', outputs=['out.txt']),
                    dict(id='two', objective='Check', preset='minimum', depends_on=['one'])])
                (server.root/'pipeline.json').write_text(json.dumps(spec))
                listed = next(item for item in server.api('/api/pipelines')['pipelines']
                              if item['path'] == 'pipeline.json')
                self.assertEqual(listed['steps'], len(spec['steps']))
                expected = 'unsupported pipeline step field: depends_on (step two)'
                self.assertEqual(server.api('/api/pipeline?path=pipeline.json')['validation_error'], expected)
                code, body, _ = server.request('/api/pipeline', dict(
                    path='other.json', specification=spec, sha256=None))
                self.assertNotEqual(code, 200)
                self.assertEqual(body['error'], expected)
                self.assertFalse((server.root/'other.json').exists())
            finally:
                server.close()

    def test_read_only_and_confined_paths_do_not_change_files(self):
        spec = dict(id='demo', output_prefix='results/demo', steps=[
            dict(id='first', objective='Produce result', outputs=['result.txt'], preset='minimum')])
        with tempfile.TemporaryDirectory(prefix='hrns-pipeline-paths-') as directory:
            server = Server(directory, [])
            try:
                outside = server.directory/'outside.json'
                outside.write_text(json.dumps(spec))
                (server.root/'symlink.json').symlink_to(outside)
                os.link(outside, server.root/'hardlink.json')
                (server.root/'config.json').write_text('{"model":"private"}')
                for path in ['../outside.json', '/outside.json', '.hrns/secret.json', '.git/config.json', 'symlink.json', 'hardlink.json', 'config.json']:
                    with self.subTest(path=path):
                        code, _, _ = server.request('/api/pipeline', dict(path=path,specification=spec,sha256=None))
                        self.assertNotEqual(code,200)
                self.assertEqual(json.loads(outside.read_text()),spec)
                self.assertEqual((server.root/'config.json').read_text(),'{"model":"private"}')
            finally:
                server.close()
        with tempfile.TemporaryDirectory(prefix='hrns-pipeline-readonly-') as directory:
            server = Server(directory, [], extra=['--read-only'])
            try:
                (server.root/'pipeline.json').write_text(json.dumps(spec))
                loaded = server.api('/api/pipeline?path=pipeline.json')
                self.assertFalse(loaded['editable'])
                code, _, _ = server.request('/api/pipeline', dict(path='new.json',specification=spec,sha256=None))
                self.assertNotEqual(code,200)
                self.assertFalse((server.root/'new.json').exists())
            finally:
                server.close()

    def test_queue_capture_rejects_stale_or_reused_id(self):
        with tempfile.TemporaryDirectory(prefix='hrns-pipeline-queue-api-') as directory:
            from pathlib import Path
            server=Server(directory,[],extra=['--no-queue-autostart', '--web-queue',str(Path(directory)/'queue')])
            try:
                spec=dict(id='demo',output_prefix='runs',steps=[dict(id='one',objective='Original',preset='minimum',outputs=['out.txt'])])
                server.api('/api/pipeline',dict(path='pipeline.json',specification=spec,sha256=None))
                sha=server.api('/api/pipeline?path=pipeline.json')['sha256']
                body=dict(id='captured',path='pipeline.json',sha256='0'*64)
                self.assertEqual(server.request('/api/pipeline/queue',body)[0],409)
                self.assertFalse((server.root/'pipeline-jobs/captured.json').exists())
                body['sha256']=sha
                result=server.api('/api/pipeline/queue',body)
                self.assertEqual(result['id'],'captured')
                frozen=(server.root/result['snapshot']).read_bytes()
                self.assertEqual(json.loads(frozen),spec)
                self.assertNotEqual(server.request('/api/pipeline/queue',body)[0],200)
                self.assertEqual((server.root/result['snapshot']).read_bytes(),frozen)
                self.assertEqual(len(server.api('/api/queue')['jobs']),1)
            finally:server.close()

    def test_web_repair_rejects_unrecorded_source_before_snapshot(self):
        with tempfile.TemporaryDirectory(prefix='hrns-web-repair-source-') as directory:
            server=Server(directory,[],extra=['--no-queue-autostart','--web-queue',str(Path(directory)/'queue')])
            try:
                spec=dict(id='repair',output_prefix='runs',steps=[dict(
                    id='one',objective='Produce out.txt',preset='minimum',outputs=['out.txt'])])
                saved=server.api('/api/pipeline',dict(path='repair.json',specification=spec,sha256=None))
                code,result,_=server.request('/api/pipeline/queue',dict(
                    id='forged-repair',path='repair.json',sha256=saved['sha256'],repair_job='missing'))
                self.assertNotEqual(code,200,result)
                self.assertFalse((server.root/'pipeline-jobs/forged-repair.json').exists())
                self.assertEqual(server.api('/api/queue')['jobs'],[])
            finally:server.close()

    def test_web_repair_publishes_recorded_followup_and_daemon_runs_it(self):
        with tempfile.TemporaryDirectory(prefix='hrns-web-repair-chain-') as directory:
            queue=Path(directory)/'queue'
            server=Server(directory,[],extra=[*PIPELINE,'--no-queue-autostart','--web-queue',str(queue)])
            try:
                spec=dict(id='repaired',output_prefix='runs',steps=[dict(
                    id='one',objective='Produce out.txt',preset='minimum',outputs=['out.txt'])])
                saved=server.api('/api/pipeline',dict(path='repaired.json',specification=spec,sha256=None))
                plugin=server.root/'runs/failed/one/plugin-1.lua'
                plugin.parent.mkdir(parents=True,exist_ok=True)
                plugin.write_text('return 1')
                plugin_sha=hashlib.sha256(plugin.read_bytes()).hexdigest()
                for path,kind in [('runs/failed/report.json','native_pipeline_v1'),
                                  ('training/accepted/report.json','native_harness_training_v1')]:
                    report=server.root/path
                    report.parent.mkdir(parents=True,exist_ok=True)
                    body=dict(kind=kind,run=path.removesuffix('/report.json'))
                    if kind=='native_pipeline_v1':
                        body.update(stopped_at='one',steps=[dict(id='one',plugins=[dict(
                            source_snapshot='runs/failed/one/plugin-1.lua',sha256=plugin_sha)])])
                    report.write_text(json.dumps(body))
                record=queue/'.hrns/queue.record'
                state=json.loads(record.read_text())
                pipeline_sha=hashlib.sha256((server.root/'runs/failed/report.json').read_bytes()).hexdigest()
                harness_sha=hashlib.sha256((server.root/'training/accepted/report.json').read_bytes()).hexdigest()
                state['jobs'].append(dict(id='source',status='running',
                    repair_chain_outcome='plan_ready',prompt='Retained repair plan',
                    pipeline_intents=['runs/failed/report.json'],
                    pipeline_reports=['runs/failed/report.json'],
                    repair_plans=[dict(path='repaired.json',sha256=saved['sha256'],
                        pipeline_report='runs/failed/report.json',
                        pipeline_report_sha256=pipeline_sha,
                        harness_report='training/accepted/report.json',
                        harness_report_sha256=harness_sha)]))
                record.write_text(json.dumps(state))
                code,_,_=server.request('/api/pipeline/queue',dict(
                    id='premature-follow',path='repaired.json',sha256=saved['sha256'],repair_job='source'))
                self.assertEqual(code,409)
                self.assertFalse((server.root/'pipeline-jobs/premature-follow.json').exists())
                state['jobs'][0]['status']='returned'
                state['jobs'][0].pop('pipeline_intents')
                record.write_text(json.dumps(state))
                self.assertTrue(server.api('/api/queue/result?id=source')['repair_suffix_may_have_started'])
                code,_,_=server.request('/api/pipeline/queue',dict(
                    id='uncertain-follow',path='repaired.json',sha256=saved['sha256'],repair_job='source'))
                self.assertEqual(code,409)
                self.assertFalse((server.root/'pipeline-jobs/uncertain-follow.json').exists())
                state['jobs'][0]['pipeline_intents']=['runs/failed/report.json']
                record.write_text(json.dumps(state))
                self.assertFalse(server.api('/api/queue/result?id=source')['repair_suffix_may_have_started'])
                (server.root/'training/accepted/report.json').unlink()
                self.assertTrue(server.api('/api/queue/result?id=source')['repair_suffix_may_have_started'])
                code,_,_=server.request('/api/pipeline/queue',dict(
                    id='missing-report-follow',path='repaired.json',sha256=saved['sha256'],repair_job='source'))
                self.assertEqual(code,409)
                self.assertFalse((server.root/'pipeline-jobs/missing-report-follow.json').exists())
                (server.root/'training/accepted/report.json').write_text(json.dumps(dict(
                    kind='native_harness_training_v1',run='training/accepted')))
                state['jobs'][0]['pipeline_reports'].append('runs/possible-suffix/report.json')
                record.write_text(json.dumps(state))
                self.assertTrue(server.api('/api/queue/result?id=source')['repair_suffix_may_have_started'])
                code,_,_=server.request('/api/pipeline/queue',dict(
                    id='extra-report-follow',path='repaired.json',sha256=saved['sha256'],repair_job='source'))
                self.assertEqual(code,409)
                self.assertFalse((server.root/'pipeline-jobs/extra-report-follow.json').exists())
                state['jobs'][0]['pipeline_reports'].pop()
                record.write_text(json.dumps(state))
                plugin.write_text('return 2')
                code,_,_=server.request('/api/pipeline/queue',dict(
                    id='changed-plugin-follow',path='repaired.json',sha256=saved['sha256'],repair_job='source'))
                self.assertEqual(code,409)
                self.assertFalse((server.root/'pipeline-jobs/changed-plugin-follow.json').exists())
                plugin.write_text('return 1')
                queued=server.api('/api/pipeline/queue',dict(
                    id='web-follow',path='repaired.json',sha256=saved['sha256'],repair_job='source'))
                self.assertTrue(queued['queued'],queued)
                follow=server.api('/api/queue/result?id=web-follow')
                self.assertEqual(follow['repair_origin'],dict(
                    job='source',path='repaired.json',sha256=saved['sha256']))
                self.assertEqual(server.api('/api/queue/result?id=source')['repair_followups'][0]['id'],'web-follow')
                original=(server.root/'repaired.json').read_bytes()
                changed=dict(spec);changed['id']='changed'
                (server.root/'repaired.json').write_text(json.dumps(changed))
                code,_,_=server.request('/api/pipeline/queue',dict(
                    id='stale-follow',path='repaired.json',sha256=saved['sha256'],repair_job='source'))
                self.assertEqual(code,409)
                self.assertFalse((server.root/'pipeline-jobs/stale-follow.json').exists())
                (server.root/'repaired.json').write_bytes(original)
            finally:server.close()
            fixture=server.fixture
            fixture.write_text(json.dumps([call('write',{'path':'out.txt','content':'repaired'}),finish(['out.txt'])]))
            run=subprocess.run([str(BIN),'--daemon',str(queue),'--root',str(server.root),*PIPELINE,
                '--fixture',str(fixture),'--daemon-wakes','1'],capture_output=True,timeout=30,
                env={'PATH':'','HOME':directory})
            self.assertEqual(run.returncode,0,run.stderr)
            result=json.loads(subprocess.check_output([str(BIN),'queue',str(queue),'result','web-follow'],
                env={'PATH':'','HOME':directory}))
            self.assertEqual(result['status'],'returned',result)
            self.assertEqual(result['pipeline_outcome'],'completed',result)
            self.assertEqual(result['repair_origin']['job'],'source')

    def test_web_reconnects_to_bound_queue_during_claim_lock(self):
        from pathlib import Path
        with tempfile.TemporaryDirectory(prefix='hrns-queue-reconnect-') as directory:
            queue=Path(directory)/'queue'
            server=Server(directory,[],extra=['--no-queue-autostart', '--web-queue',str(queue)])
            server.close()
            with (queue/'.hrns/queue.lock').open('r+b') as lock:
                fcntl.flock(lock,fcntl.LOCK_EX | fcntl.LOCK_NB)
                server=Server(directory,[],extra=['--no-queue-autostart', '--web-queue',str(queue)])
                try:
                    self.assertTrue(server.api('/api/queue')['configured'])
                finally:server.close()
