"""Offline terminal tests for jobs."""
import hashlib
import http.server
import json
import os
from pathlib import Path
import re
import select
import shutil
import signal
import subprocess
import tempfile
import time
import threading
import unittest
from .driver import argv_command, BIN, Terminal, stop_test_daemon


class JobsTests(unittest.TestCase):
    def repair_chain_scenario(self, tamper=False, auto_submit=False):
        from test_native_web import call, finish
        with tempfile.TemporaryDirectory(prefix='hrns-tui-repair-chain-', dir='/tmp') as tmp:
            root=Path(tmp)/'workspace';root.mkdir()
            queue=Path(tmp)/'.hrns'/'queues'/hashlib.sha256(str(root.resolve()).encode()).hexdigest()
            retained=("hrns.tool{name='produce',description='Produce',parameters=hrns.object({},{}),"
                      "run=function() return 'failed' end}")
            corrected=("hrns.tool{name='produce',description='Produce',parameters=hrns.object({},{}),"
                       "run=function() host.write('out.txt','ok');return 'saved' end}")
            (root/'retained.lua').write_text(retained)
            pipeline={'id':'broken','output_prefix':'runs','steps':[
                {'id':'prepare','objective':'Write seed.txt then finish','preset':'minimum',
                 'outputs':['seed.txt']},
                {'id':'produce','objective':'Call produce then finish partial','preset':'minimum',
                 'after':['prepare'],'inputs':[{'step':'prepare','from':'seed.txt','to':'seed.txt'}],
                 'plugins':['retained.lua'],'outputs':['out.txt']}]}
            repair={'objective':'Repair produce','rounds':1,'revision_required':True,
                'output_prefix':'training','cases':[{'objective':'Use produce',
                'outputs':[{'path':'out.txt','expected':'ok'}]}]}
            (root/'pipeline.json').write_text(json.dumps(pipeline))
            (root/'repair.json').write_text(json.dumps(repair))
            fixture=Path(tmp)/'fixture.json'
            fixture.write_text(json.dumps([call('queue_repair_chain',{
                'pipeline_specification':'pipeline.json','repair_specification':'repair.json',
                'step':'produce','plan_specification':'repaired.json','id':'repaired',
                'output_prefix':'runs','job_id':'typed-repair'}),
                call('exec',argv_command(['/bin/sleep','2'])),
                {'role':'assistant','content':'Repair chain queued.'}]))
            t=Terminal(root,fixture, queue=True, extensions='+builder,+pipeline')
            daemon_pid=None
            try:
                t.wait('| C:');t.send('Queue the saved repair chain.\r')
                record=queue/'.hrns/queue.record'
                deadline=time.monotonic()+12
                while time.monotonic()<deadline:
                    job=next((row for row in json.loads(record.read_text())['jobs']
                              if row['id']=='typed-repair'),None)
                    if job:break
                    if select.select([t.master],[],[],.05)[0]:t.data+=os.read(t.master,65536)
                else:self.fail('typed repair chain was not queued')
                self.assertEqual(job['status'],'queued',job)
                self.assertEqual(job['repair_start']['path'],'repair-jobs/typed-repair.json')
                staged=Path(tmp)/'parent-fixture.json'
                staged.write_text(json.dumps([
                    call('write',{'path':'seed.txt','content':'seed'}),finish(),
                    call('produce',{}),call('finish',{'status':'partial','reason_code':'tool_failed',
                        'summary':'No output','handoff':'Inspect report','changed_paths':[]}),
                    {'role':'assistant','content':'```lua\n'+corrected+'\n```'},
                    call('produce',{}),finish()]))
                staged.replace(fixture)
                deadline=time.monotonic()+35
                while time.monotonic()<deadline:
                    job=next(row for row in json.loads(record.read_text())['jobs']
                             if row['id']=='typed-repair')
                    if job['status'] in ('returned','failed','unknown'):break
                    if select.select([t.master],[],[],.05)[0]:t.data+=os.read(t.master,65536)
                else:self.fail('typed repair chain did not finish')
                self.assertEqual(job['status'],'returned',job)
                self.assertEqual(job['repair_chain_outcome'],'plan_ready',job)
                daemon_pid=job['owner_pid']
                self.assertEqual(job['repair_effects_reason'],'stopped_image',job)
                self.assertEqual(len(job['pipeline_reports']),1)
                self.assertEqual(len(job['harness_reports']),1)
                self.assertEqual(len(job['repair_plans']),1)
                self.assertEqual(job['repair_plans'][0]['pipeline_report_sha256'],
                    hashlib.sha256((root/job['pipeline_reports'][0]).read_bytes()).hexdigest())
                self.assertEqual(job['repair_plans'][0]['harness_report_sha256'],
                    hashlib.sha256((root/job['harness_reports'][0]).read_bytes()).hexdigest())
                failed=json.loads((root/job['pipeline_reports'][0]).read_text())
                built=json.loads((root/job['harness_reports'][0]).read_text())
                planned=json.loads((root/'repaired.json').read_text())
                self.assertEqual(failed['status'],'partial')
                self.assertEqual(failed['steps'][0]['status'],'completed')
                self.assertTrue(built['accepted'])
                self.assertEqual(planned['steps'][0]['plugins'],[built['export_path']])
                self.assertEqual(planned['output_prefix'],'runs-repair')
                self.assertEqual(planned['steps'][0]['inputs'][0]['from'],
                    failed['steps'][0]['manifest']['seed.txt']['path'])
                self.assertFalse((root/'runs-repair').exists())
                if auto_submit:
                    staged.write_text(json.dumps([
                        call('queue_repaired_pipeline',{'source_job':'typed-repair'}),
                        call('exec',argv_command(['/bin/sleep','2'])),
                        {'role':'assistant','content':'Queued the verified repaired suffix.'}]))
                    staged.replace(fixture)
                    t.wait('修復計画あり',seconds=5)
                else:
                    t.wait('修復計画あり',seconds=5)
                    staged.write_text(json.dumps([{'role':'assistant','content':'Repair plan observed.'}]))
                    staged.replace(fixture)
                journal=root/'.hrns/main.jsonl'
                # The queue parent resumes the TUI in seconds alone; under a full suite's load it can take longer.
                deadline=time.monotonic()+30
                while time.monotonic()<deadline:
                    rows=[json.loads(line) for line in journal.read_text().splitlines()]
                    automatic=[row['text'] for row in rows if row.get('type')=='user'
                               and row.get('text','').startswith('Automatic hrns queue completion')]
                    if (sum(row.get('type')=='tui_queue_followup_start' for row in rows)==1
                        and len(automatic)==1
                        and (sum(row.get('type')=='tool_start' and row.get('name')=='exec'
                                 for row in rows)>=2 if auto_submit else
                             sum(row.get('type')=='done' for row in rows)>=2)):break
                    if select.select([t.master],[],[],.05)[0]:t.data+=os.read(t.master,65536)
                else:self.fail('TUI did not resume after typed repair')
                followup_prompt=automatic[-1]
                self.assertIn('stopped_step_receipt',followup_prompt)
                self.assertIn('repair_training_receipt',followup_prompt)
                self.assertIn('isolated_commands_only',followup_prompt)
                self.assertIn('"step":"produce"',followup_prompt)
                self.assertIn('"path":"'+failed['steps'][1]['plugins'][0]['source_snapshot']+'"',
                    followup_prompt)
                self.assertIn('"snapshot_matches_report":true',followup_prompt)
                if auto_submit:
                    deadline=time.monotonic()+8
                    while time.monotonic()<deadline:
                        rows=[json.loads(line) for line in journal.read_text().splitlines()]
                        if sum(row.get('type')=='tool_start' and row.get('name')=='exec'
                               for row in rows)>=2:break
                        if select.select([t.master],[],[],.05)[0]:t.data+=os.read(t.master,65536)
                    else:self.fail('automatic repaired continuation did not start')
                    staged.write_text(json.dumps([call('produce',{}),finish()]))
                    staged.replace(fixture)
                    deadline=time.monotonic()+25
                    while time.monotonic()<deadline:
                        jobs=json.loads(record.read_text())['jobs']
                        follow=next((row for row in jobs if row['id']!='typed-repair'),None)
                        if follow and follow['status'] in ('returned','failed','unknown'):break
                        if select.select([t.master],[],[],.05)[0]:t.data+=os.read(t.master,65536)
                    else:self.fail('automatic repaired suffix did not finish')
                    self.assertEqual(follow['status'],'returned',follow)
                    self.assertEqual(follow['pipeline_outcome'],'completed',follow)
                    suffix=json.loads((root/follow['pipeline_reports'][0]).read_text())
                    self.assertEqual(suffix['status'],'completed')
                    self.assertEqual((root/suffix['steps'][0]['manifest']['out.txt']['path']).read_text(),'ok')
                    staged.write_text(json.dumps([{'role':'assistant',
                        'content':'Verified repaired suffix completed.'}]))
                    staged.replace(fixture)
                    deadline=time.monotonic()+12
                    while time.monotonic()<deadline:
                        rows=[json.loads(line) for line in journal.read_text().splitlines()]
                        followed=[id for row in rows if row.get('type')=='tui_queue_followup_start'
                                  for id in row.get('ids',[])]
                        if follow['id'] in followed and sum(row.get('type')=='done' for row in rows)>=3:break
                        if select.select([t.master],[],[],.05)[0]:t.data+=os.read(t.master,65536)
                    else:self.fail('automatic repaired suffix final response missing')
                    self.assertEqual(followed.count(follow['id']),1)
                    self.assertEqual(sum(row.get('type')=='user' and
                        not row.get('text','').startswith('Automatic hrns queue completion')
                        for row in map(json.loads,journal.read_text().splitlines())),1)
                    t.send('/quit\r');self.assertEqual(t.finish(),0)
                    return
                foreground=[call('exec',argv_command(['/bin/sleep','2'])),
                    call('queue_repaired_pipeline',{'source_job':'typed-repair'})]
                if tamper:foreground.append(call('exec',argv_command(['/bin/sleep','2'])))
                foreground.append({'role':'assistant','content':'Queued the repaired suffix.'})
                staged.write_text(json.dumps(foreground))
                staged.replace(fixture)
                t.send('Run the saved repaired suffix.\r')
                deadline=time.monotonic()+8
                while time.monotonic()<deadline:
                    rows=[json.loads(line) for line in journal.read_text().splitlines()]
                    if sum(row.get('type')=='tool_start' and row.get('name')=='exec' for row in rows)>=2:break
                    if select.select([t.master],[],[],.05)[0]:t.data+=os.read(t.master,65536)
                else:self.fail('foreground repaired continuation did not start')
                staged.write_text(json.dumps([call('produce',{}),finish()]))
                staged.replace(fixture)
                if tamper:
                    deadline=time.monotonic()+8
                    while time.monotonic()<deadline:
                        rows=[json.loads(line) for line in journal.read_text().splitlines()]
                        if sum(row.get('type')=='tool_start' and row.get('name')=='exec'
                               for row in rows)>=3:break
                        if select.select([t.master],[],[],.05)[0]:t.data+=os.read(t.master,65536)
                    else:self.fail('foreground did not hold workspace after repair submission')
                    jobs=json.loads(record.read_text())['jobs']
                    follow=next((row for row in jobs if row['id']!='typed-repair'),None)
                    self.assertIsNotNone(follow,'repaired suffix was not queued')
                    self.assertEqual(follow['status'],'queued',follow)
                    saved=json.loads((root/job['pipeline_reports'][0]).read_text())
                    saved['changed']='same identity, different bytes'
                    (root/job['pipeline_reports'][0]).write_text(json.dumps(saved))
                deadline=time.monotonic()+20
                while time.monotonic()<deadline:
                    jobs=json.loads(record.read_text())['jobs']
                    follow=next((row for row in jobs if row['id']!='typed-repair'),None)
                    if follow and follow['status'] in ('returned','failed','unknown'):break
                    if select.select([t.master],[],[],.05)[0]:t.data+=os.read(t.master,65536)
                else:self.fail('repaired suffix did not finish')
                staged.write_text(json.dumps([{'role':'assistant','content':'Final repair result observed.'}]))
                staged.replace(fixture)
                if tamper:
                    self.assertEqual(follow['status'],'failed',follow)
                    self.assertIn('cannot confirm repair suffix unstarted',follow['error'])
                    self.assertEqual(follow.get('pipeline_reports',[]),[])
                    self.assertFalse((root/'runs-repair').exists())
                    deadline=time.monotonic()+12
                    while time.monotonic()<deadline:
                        rows=[json.loads(line) for line in journal.read_text().splitlines()]
                        followed=[id for row in rows if row.get('type')=='tui_queue_followup_start'
                                  for id in row.get('ids',[])]
                        if follow['id'] in followed and sum(row.get('type')=='done' for row in rows)>=3:break
                        if select.select([t.master],[],[],.05)[0]:t.data+=os.read(t.master,65536)
                    else:self.fail('TUI did not report the rejected repair')
                    self.assertEqual(followed.count(follow['id']),1)
                    t.send('/quit\r');self.assertEqual(t.finish(),0)
                    return
                self.assertEqual(follow['status'],'returned',follow)
                self.assertEqual(follow['pipeline_outcome'],'completed',follow)
                self.assertEqual(follow['repair_origin']['job'],'typed-repair')
                suffix=json.loads((root/follow['pipeline_reports'][0]).read_text())
                self.assertEqual([step['id'] for step in suffix['steps']],['produce'])
                self.assertEqual(suffix['status'],'completed')
                output_path=suffix['steps'][0]['manifest']['out.txt']['path']
                self.assertTrue(output_path.startswith('runs-repair/'))
                self.assertEqual((root/output_path).read_text(),'ok')
                deadline=time.monotonic()+12
                while time.monotonic()<deadline:
                    rows=[json.loads(line) for line in journal.read_text().splitlines()]
                    followed=[id for row in rows if row.get('type')=='tui_queue_followup_start'
                              for id in row.get('ids',[])]
                    if follow['id'] in followed and sum(row.get('type')=='done' for row in rows)>=3:break
                    if select.select([t.master],[],[],.05)[0]:t.data+=os.read(t.master,65536)
                else:self.fail('TUI did not resume after the repaired suffix')
                self.assertEqual(followed.count(follow['id']),1)
                t.send('/quit\r');self.assertEqual(t.finish(),0)
            finally:
                t.close()
                if daemon_pid is not None:
                    try:
                        command=subprocess.check_output(['ps','-p',str(daemon_pid),'-o','command='],
                            text=True,timeout=3).strip()
                        if str(queue) in command and '--daemon' in command:os.kill(daemon_pid,signal.SIGTERM)
                    except (OSError,subprocess.SubprocessError):pass
                    deadline=time.monotonic()+5
                    while time.monotonic()<deadline:
                        try:
                            command=subprocess.check_output(['ps','-p',str(daemon_pid),'-o','command='],
                                text=True,timeout=3).strip()
                        except (OSError,subprocess.SubprocessError):break
                        if str(queue) not in command or '--daemon' not in command:break
                        time.sleep(.05)

    def test_ordinary_tui_queues_typed_failed_repair_chain_without_foreground_replanning(self):
        self.repair_chain_scenario()

    def test_ordinary_tui_auto_continues_verified_repair_without_new_user_prompt(self):
        self.repair_chain_scenario(auto_submit=True)

    def test_queued_repair_refuses_changed_source_report_before_child(self):
        self.repair_chain_scenario(tamper=True)

    def test_running_tui_can_queue_job_without_interrupting_foreground(self):
        from test_native_web import call
        with tempfile.TemporaryDirectory(prefix='hrns-tui-running-queue-', dir='/tmp') as tmp:
            root=Path(tmp)/'workspace';root.mkdir()
            fixture=Path(tmp)/'fixture.json'
            fixture.write_text(json.dumps([
                call('exec',argv_command(['/bin/sleep','2'])),
                {'role':'assistant','content':'Foreground finished.'}]))
            t=Terminal(root,fixture, queue=True)
            try:
                t.wait('| C:')
                t.send('Work in foreground.\r')
                t.wait('▶ exec',seconds=12)
                mark=len(t.data)
                t.send('/queue --id while-busy Work in the background.\r')
                t.wait('ジョブ while-busy を投入しました',mark)
                t.wait('Foreground finished.',seconds=12)
                t.wait('終了 0',seconds=12)
                record=t.default_queue/'.hrns/queue.record'
                deadline=time.monotonic()+12
                while time.monotonic()<deadline:
                    state=json.loads(record.read_text())
                    job=next((row for row in state['jobs'] if row['id']=='while-busy'),None)
                    if job and job['status']=='returned':break
                    time.sleep(.05)
                else:self.fail('queued job did not return after foreground completion')
                self.assertIn('Foreground finished.',job['response'])
                rows=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
                self.assertFalse(any(row.get('type')=='tui_worker_exit' for row in rows))
                t.send('/quit\r');self.assertEqual(t.finish(),0)
            finally:t.close()

    def test_first_ordinary_agent_turn_can_queue_pipeline_on_named_queue(self):
        from test_native_web import call, finish
        with tempfile.TemporaryDirectory(prefix='hrns-tui-first-agent-queue-', dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'; root.mkdir()
            queue = Path(tmp) / '.hrns' / 'queues' / hashlib.sha256(str(root.resolve()).encode()).hexdigest()
            spec = {'id': 'first-turn', 'output_prefix': 'runs', 'steps': [{
                'id': 'one', 'objective': 'Create out.txt', 'preset': 'minimum', 'outputs': ['out.txt']}]}
            (root / 'pipeline.json').write_text(json.dumps(spec))
            fixture = Path(tmp) / 'fixture.json'
            fixture.write_text(json.dumps([call('queue_pipeline', {
                'specification': 'pipeline.json', 'id': 'first-agent-job'}),
                call('exec', argv_command(['/bin/sleep', '2'])),
                {'role': 'assistant', 'content': 'Queued from first turn.'}]))
            t = Terminal(root, fixture, extensions='+pipeline', queue=True)
            try:
                t.wait('| C:')
                t.send('Queue the saved pipeline.\r')
                record = queue / '.hrns/queue.record'
                deadline = time.monotonic() + 12
                while time.monotonic() < deadline:
                    jobs = [job for job in json.loads(record.read_text())['jobs']
                            if job['id'] == 'first-agent-job']
                    if jobs: break
                    if select.select([t.master], [], [], .05)[0]: t.data += os.read(t.master, 65536)
                else:
                    journal = root / '.hrns/main.jsonl'
                    self.fail('first ordinary agent turn did not enqueue the pipeline: ' +
                              (journal.read_text()[-2500:] if journal.exists() else 'no journal') +
                              '; screen: ' + re.sub(r'\x1b\[[0-9;?]*[A-Za-z]', '',
                                  t.data.decode(errors='replace'))[-1200:])
                self.assertEqual(jobs[0]['status'], 'queued', jobs[0])
                fixture.write_text(json.dumps([call('write', {'path': 'out.txt', 'content': 'first-turn child'}),
                                               finish(['out.txt'])]))
                t.wait('Queued from first turn.', seconds=12)
                deadline = time.monotonic() + 20
                while time.monotonic() < deadline:
                    job = next(job for job in json.loads(record.read_text())['jobs']
                               if job['id'] == 'first-agent-job')
                    if job['status'] in ('returned', 'failed', 'unknown'): break
                    if select.select([t.master], [], [], .05)[0]: t.data += os.read(t.master, 65536)
                else: self.fail('first-turn queued pipeline did not finish')
                self.assertEqual(job['status'], 'returned', job)
                self.assertEqual(job['pipeline_outcome'], 'completed', job)
                report = json.loads((root / job['pipeline_reports'][0]).read_text())
                self.assertEqual((root / report['run'] / 'one/output-1').read_text(), 'first-turn child')
                fixture.write_text(json.dumps([{'role': 'assistant', 'content': 'Reported queued result.'}]))
                t.wait('ジョブ first-agent-job: returned', seconds=12)
                t.send('/quit\r'); self.assertEqual(t.finish(), 0)
                self.assertTrue(json.loads(t.restored.read_text()))
            finally: t.close()

    def test_open_tui_recovers_queued_work_after_parent_crash(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-parent-recovery-', dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'; root.mkdir()
            queue = Path(tmp) / 'queue'
            fixture = Path(tmp) / 'fixture.json'
            fixture.write_text(json.dumps([{'role': 'assistant', 'content': 'NOT_DUE'}]))
            terminal = Terminal(root, fixture, ('--queue', str(queue)))
            successor = None
            try:
                terminal.wait('常時稼働親を起動し', seconds=15)
                job = Path(tmp) / 'future.json'
                job.write_text(json.dumps({'id': 'future-job', 'prompt': 'Wait for the due time.',
                    'not_before': int(time.time()) + 120}))
                submitted = subprocess.run([str(BIN), 'queue', str(queue), 'enqueue', str(job)],
                    capture_output=True, text=True, timeout=10)
                self.assertEqual(submitted.returncode, 0, submitted.stderr)
                status = json.loads(subprocess.check_output([str(BIN), 'queue', str(queue), 'status']))
                self.assertTrue(status['owner_active'])
                generation = status['owner_generation']
                processes = subprocess.check_output(['ps', '-axo', 'pid=,command='], text=True)
                owners = [int(line.strip().split(None, 1)[0]) for line in processes.splitlines()
                          if str(queue) in line and '--daemon' in line]
                self.assertEqual(len(owners), 1, owners)
                owner = owners[0]
                os.kill(owner, signal.SIGKILL)
                terminal.wait('保存済みジョブの親を復帰しています', seconds=30)
                terminal.wait('保存済みジョブの親を復帰しました', seconds=30)
                recovered = json.loads(subprocess.check_output([str(BIN), 'queue', str(queue), 'status']))
                self.assertTrue(recovered['owner_active'])
                self.assertGreater(recovered['owner_generation'], generation)
                self.assertEqual(recovered['jobs'][0]['status'], 'queued')
                processes = subprocess.check_output(['ps', '-axo', 'pid=,command='], text=True)
                matches = [int(line.strip().split(None, 1)[0]) for line in processes.splitlines()
                           if str(queue) in line and '--daemon' in line
                           and int(line.strip().split(None, 1)[0]) != owner]
                self.assertEqual(len(matches), 1, matches)
                successor = matches[0]
                terminal.send('/quit\r')
                self.assertEqual(terminal.finish(), 0)
                self.assertTrue(json.loads(terminal.restored.read_text()))
            finally:
                terminal.close()
                if successor:
                    stop_test_daemon(successor)

    def test_ordinary_tui_recovers_queued_default_job_on_reopen(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-default-reopen-', dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'; root.mkdir()
            queue = Path(tmp) / '.hrns' / 'queues' / hashlib.sha256(str(root.resolve()).encode()).hexdigest()
            fixture = Path(tmp) / 'fixture.json'
            fixture.write_text(json.dumps([{'role': 'assistant', 'content': 'Recovered queue completed.'}]))
            first = Terminal(root, fixture, queue=True)
            try:
                first.wait('| C:')
                first.send('/quit\r'); self.assertEqual(first.finish(), 0)
            finally: first.close()
            job = Path(tmp) / 'job.json'
            job.write_text(json.dumps({'id': 'reopen-job', 'prompt': 'Complete this job.'}))
            submitted = subprocess.run([str(BIN), 'queue', str(queue), 'enqueue', str(job)],
                capture_output=True, text=True, timeout=10)
            self.assertEqual(submitted.returncode, 0, submitted.stderr)
            second = Terminal(root, fixture, queue=True)
            daemon_pid = None
            try:
                second.wait('常時稼働親を起動し', seconds=15)
                record = queue / '.hrns/queue.record'
                deadline = time.monotonic() + 12
                while time.monotonic() < deadline:
                    jobs = [item for item in json.loads(record.read_text())['jobs']
                            if item['id'] == 'reopen-job']
                    if jobs and jobs[0]['status'] == 'returned': break
                    time.sleep(.05)
                else: self.fail('ordinary TUI did not recover the queued default job')
                daemon_pid = jobs[0]['owner_pid']
                self.assertIn('Recovered queue completed.', jobs[0]['response'])
                second.send('/quit\r'); self.assertEqual(second.finish(), 0)
            finally:
                second.close()
                if daemon_pid is not None:
                    try:
                        command = subprocess.check_output(['ps', '-p', str(daemon_pid), '-o', 'comm='],
                            text=True, timeout=3).strip()
                        if Path(command).name == 'hrns': os.kill(daemon_pid, signal.SIGTERM)
                    except (OSError, subprocess.SubprocessError): pass

    def test_ordinary_tui_keeps_chat_when_home_cannot_hold_external_queue(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-home-workspace-', dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'; root.mkdir()
            fixture = Path(tmp) / 'fixture.json'
            fixture.write_text(json.dumps([{'role':'assistant','content':'Chat remains available.'}]))
            t = Terminal(root, fixture, home=root)
            try:
                # M2a permits this HOME shape for corpd. The default queue is
                # unavailable here, but an ordinary foreground chat still works.
                t.wait('| C:')
                t.send('go\r')
                t.wait('Chat remains available.')
                self.assertFalse((root / '.hrns/queues').exists())
            finally: t.close()
            self.assertTrue(json.loads(t.restored.read_text()))

    def test_tui_queue_starts_native_parent_and_completes_job(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-autostart-', dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'; root.mkdir()
            queue = Path(tmp) / 'queue'
            fixture = Path(tmp) / 'fixture.json'
            fixture.write_text(json.dumps([{'role': 'assistant', 'content': 'Auto parent completed.'}]))
            t = Terminal(root, fixture, ('--queue', str(queue)))
            daemon_pid = None
            try:
                t.wait('常時稼働親を起動し')
                t.send('/queue --id auto-parent Run this queued task.\r')
                t.wait('ジョブ auto-parent を投入しました')
                record = queue / '.hrns/queue.record'
                deadline = time.monotonic() + 12
                while time.monotonic() < deadline:
                    state = json.loads(record.read_text())
                    jobs = [job for job in state['jobs'] if job['id'] == 'auto-parent']
                    if jobs and jobs[0]['status'] == 'returned': break
                    time.sleep(.05)
                else: self.fail('automatically started parent did not finish the job')
                daemon_pid = jobs[0]['owner_pid']
                self.assertIn('Auto parent completed.', jobs[0]['response'])
                t.send('/quit\r'); self.assertEqual(t.finish(), 0)
                self.assertTrue(json.loads(t.restored.read_text()))
                still_running = subprocess.check_output(['ps', '-p', str(daemon_pid), '-o', 'comm='],
                    text=True, timeout=3).strip()
                self.assertEqual(Path(still_running).name, 'hrns')
            finally:
                t.close()
                if daemon_pid is not None:
                    try:
                        command = subprocess.check_output(['ps', '-p', str(daemon_pid), '-o', 'comm='],
                            text=True, timeout=3).strip()
                        if Path(command).name == 'hrns': os.kill(daemon_pid, signal.SIGTERM)
                    except (OSError, subprocess.SubprocessError): pass

    def test_tui_pipeline_resume_queues_hash_pinned_report_without_replay(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-pipeline-resume-',dir='/tmp') as tmp:
            root=Path(tmp)/'workspace';root.mkdir()
            queue=Path(tmp)/'queue'
            report=root/'runs/example/report.json';report.parent.mkdir(parents=True)
            report.write_text(json.dumps({'kind':'native_pipeline_v1','run':'runs/example',
                'status':'failed','steps':[{'id':'upload','status':'effect_unverified'},
                                         {'id':'suffix','status':'pending'}]}))
            t=Terminal(root,None,('--queue',str(queue),'--no-queue-autostart'))
            try:
                t.wait('| C:')
                t.send('/pipeline --resume runs/example/report.json\r')
                t.wait('読み戻しと後続')
                record=json.loads((queue/'.hrns/queue.record').read_text())
                self.assertEqual(len(record['jobs']),1)
                job=record['jobs'][0]
                self.assertEqual(job['status'],'queued')
                self.assertEqual(job['pipeline_resume'],'runs/example/report.json')
                self.assertEqual(job['input_bindings']['runs/example/report.json']['sha256'],
                                 hashlib.sha256(report.read_bytes()).hexdigest())
                self.assertFalse((root/'runs/example/suffix').exists())
                t.send('/quit\r');self.assertEqual(t.finish(),0)
                self.assertTrue(json.loads(t.restored.read_text()))
            finally:t.close()

    def test_tui_report_resume_action_pins_displayed_bytes(self):
        self.check_tui_report_resume_action(False)

    def test_tui_native_unknown_report_resume_action_pins_displayed_bytes(self):
        self.check_tui_report_resume_action(True)

    def check_tui_report_resume_action(self, native):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-report-action-',dir='/tmp') as tmp:
            root=Path(tmp)/'workspace';root.mkdir()
            queue=Path(tmp)/'queue'
            report=root/'runs/example/report.json';report.parent.mkdir(parents=True)
            original={'kind':'native_pipeline_v1','id':'example','run':'runs/example',
                'status':'failed','steps':[{'id':'upload','status':'effect_unverified'},
                                           {'id':'suffix','status':'pending'}]}
            if native:
                original['status']='partial'
                original['action_journal_id']='a'*32
                original['steps'][0].update(status='unknown',invocation_id='b'*64)
                original['specification']=dict(document=dict(steps=[
                    dict(id='upload',native_effect=dict(kind='s3_create')),dict(id='suffix')]))
            report.write_text(json.dumps(original))
            t=Terminal(root,None,('--queue',str(queue),'--no-queue-autostart'))
            try:
                t.wait('| C:')
                t.send('/pipeline --report runs/example/report.json\r')
                t.wait('r reconcile and resume')
                displayed_sha=hashlib.sha256(report.read_bytes()).hexdigest()
                mark=len(t.data);t.send('r')
                t.wait('を投入しました',mark)
                record=json.loads((queue/'.hrns/queue.record').read_text())
                self.assertEqual(len(record['jobs']),1)
                job=record['jobs'][0]
                self.assertEqual(job['status'],'queued')
                self.assertEqual(job['pipeline_resume'],'runs/example/report.json')
                self.assertEqual(job['input_bindings']['runs/example/report.json']['sha256'],displayed_sha)
                self.assertFalse((root/'runs/example/suffix').exists())
                mark=len(t.data);t.send('\x1b');t.wait('| C:',mark)
                mark=len(t.data);t.send('/pipeline --report runs/example/report.json\r')
                t.wait('r reconcile and resume',mark)
                changed=dict(original);changed['note']='changed after display'
                report.write_text(json.dumps(changed))
                mark=len(t.data);t.send('r')
                t.wait('表示後にレポートが変わりました',mark)
                self.assertEqual(len(json.loads((queue/'.hrns/queue.record').read_text())['jobs']),1)
                mark=len(t.data);t.send('\x1b');t.wait('| C:',mark)
                t.send('/quit\r');self.assertEqual(t.finish(),0)
                self.assertTrue(json.loads(t.restored.read_text()))
            finally:t.close()

    def test_tui_pipeline_queues_validated_snapshot_and_runs_child(self):
        from test_native_web import call, finish
        with tempfile.TemporaryDirectory(prefix='hrns-tui-pipeline-', dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'; root.mkdir()
            queue = Path(tmp) / 'queue'
            spec = {'id':'tui-pipeline', 'output_prefix':'runs', 'steps':[{
                'id':'one', 'objective':'Create out.txt', 'preset':'minimum', 'outputs':['out.txt']}]}
            (root / 'pipeline.json').write_text(json.dumps(spec))
            fixture = Path(tmp) / 'child.json'
            fixture.write_text(json.dumps([call('write', {'path':'out.txt', 'content':'from TUI pipeline'}),
                                           finish(['out.txt'])]))
            t = Terminal(root, fixture, ('--queue', str(queue)), extensions='+pipeline')
            daemon_pid = None
            try:
                t.wait('常時稼働親を起動し')
                t.send('/pipeline --id tui-typed pipeline.json\r')
                t.wait('パイプライン tui-typed を投入しました')
                record = queue / '.hrns/queue.record'
                deadline = time.monotonic() + 30
                while time.monotonic() < deadline:
                    state = json.loads(record.read_text())
                    job = next((item for item in state['jobs'] if item['id'] == 'tui-typed'), None)
                    if job and job['status'] in ('returned', 'failed', 'unknown'): break
                    time.sleep(.05)
                else: self.fail('TUI pipeline job did not finish')
                daemon_pid = job['owner_pid']
                self.assertEqual(job['status'], 'returned', job)
                self.assertEqual(job['pipeline_outcome'], 'completed', job)
                snapshot = job['pipeline_start']['path']
                self.assertEqual(json.loads((root / snapshot).read_text()), spec)
                self.assertEqual(len(job['pipeline_start']['sha256']), 64)
                report = json.loads((root / job['pipeline_reports'][0]).read_text())
                self.assertEqual(report['specification']['path'], snapshot)
                self.assertEqual((root / report['run'] / 'one/output-1').read_text(), 'from TUI pipeline')
                t.send('/quit\r'); self.assertEqual(t.finish(), 0)
                self.assertTrue(json.loads(t.restored.read_text()))
            finally:
                t.close()
                if daemon_pid is not None:
                    stop_test_daemon(daemon_pid)

    def test_full_agent_queues_general_job_and_follows_up_in_original_tui(self):
        from test_native_web import call
        with tempfile.TemporaryDirectory(prefix='hrns-tui-agent-general-',dir='/tmp') as tmp:
            root=Path(tmp)/'workspace';root.mkdir()
            (root/'seed.txt').write_text('pinned input')
            fixture=Path(tmp)/'fixture.json'
            fixture.write_text(json.dumps([
                call('exec',argv_command(['/bin/sleep','2'])),
                call('queue_job',{'id':'general-task','prompt':'Write out.txt with queued general work, then report the result.','inputs':['seed.txt'],'delay_seconds':3}),
                {'role':'assistant','content':'Queued the general task.'}]))
            t=Terminal(root,fixture, extensions='+pipeline', queue=True)
            daemon_pid=None
            try:
                t.wait('| C:')
                t.send('Queue this task for the always-on parent.\r')
                journal=root/'.hrns/main.jsonl'
                deadline=time.monotonic()+10
                while time.monotonic()<deadline:
                    if journal.exists() and any(row.get('type')=='tool_start' and row.get('name')=='exec'
                        for row in map(json.loads,journal.read_text().splitlines())):break
                    if select.select([t.master],[],[],.05)[0]:t.data+=os.read(t.master,65536)
                else:self.fail('foreground task did not start its staging command')
                staged=Path(tmp)/'child-fixture.json'
                staged.write_text(json.dumps([
                    call('write',{'path':'out.txt','content':'queued general work'}),
                    {'role':'assistant','content':'Queued work completed.'}]))
                staged.replace(fixture)
                record=t.default_queue/'.hrns/queue.record'
                deadline=time.monotonic()+30
                while time.monotonic()<deadline:
                    if record.exists():
                        state=json.loads(record.read_text())
                        job=next((row for row in state['jobs'] if row['id']=='general-task'),None)
                        if job and job['status'] in ('returned','failed','unknown'):break
                    if select.select([t.master],[],[],.05)[0]:t.data+=os.read(t.master,65536)
                else:self.fail('general queue job did not finish')
                daemon_pid=job['owner_pid']
                self.assertEqual(job['status'],'returned',job)
                self.assertIsInstance(job['not_before'],int)
                self.assertGreaterEqual(job['not_before'],job['enqueued_at']+3)
                self.assertGreaterEqual(job['started_at'],job['not_before'])
                self.assertEqual(job['input_bindings']['seed.txt']['sha256'],hashlib.sha256(b'pinned input').hexdigest())
                self.assertEqual((root/'out.txt').read_text(),'queued general work')
                staged.write_text(json.dumps([{'role':'assistant','content':'Observed the queued result.'}]))
                staged.replace(fixture)
                t.wait('作業を自動再開します',seconds=12)
                deadline=time.monotonic()+12
                while time.monotonic()<deadline:
                    rows=[json.loads(line) for line in journal.read_text().splitlines()]
                    if (sum(row.get('type')=='queue_yield' for row in rows)==1 and
                        sum(row.get('type')=='done' for row in rows)>=1):break
                    if select.select([t.master],[],[],.05)[0]:t.data+=os.read(t.master,65536)
                else:self.fail('general job did not trigger an automatic follow-up')
                self.assertEqual(sum(row.get('type')=='tui_queue_followup_start' for row in rows),1)
                self.assertEqual([row.get('id') for row in rows if row.get('type')=='queue_yield'],['general-task'])
                self.assertIn('general-task',[id for row in rows if row.get('type')=='tui_queue_followup_start' for id in row['ids']])
                self.assertEqual(sum(row.get('type')=='tool_start' and row.get('name')=='queue_job' for row in rows),1)
                from native_agent_queue_watch import observe
                def drain_for_observer():
                    if select.select([t.master],[],[],.05)[0]:
                        t.data+=os.read(t.master,65536)
                observed=observe(record,journal,drain_for_observer,
                    lambda: t.process.poll() is None,settle_seconds=.1,wall_timeout=5)
                self.assertEqual([job['id'] for job in observed['jobs']],['general-task'])
                t.send('/quit\r');self.assertEqual(t.finish(),0)
                self.assertTrue(json.loads(t.restored.read_text()))
            finally:
                t.close()
                if daemon_pid is not None:
                    stop_test_daemon(daemon_pid)

    def test_full_agent_queues_pipeline_through_tui_worker_and_native_parent(self):
        from test_native_web import call, finish
        with tempfile.TemporaryDirectory(prefix='hrns-tui-agent-pipeline-', dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'; root.mkdir()
            queue = Path(tmp) / 'queue'
            spec = {'id':'agent-pipeline', 'output_prefix':'runs', 'steps':[{
                'id':'one', 'objective':'Create out.txt', 'preset':'minimum', 'outputs':['out.txt']}]}
            (root / 'pipeline.json').write_text(json.dumps(spec))
            fixture = Path(tmp) / 'fixture.json'
            fixture.write_text(json.dumps([
                call('queue_pipeline', {'specification':'pipeline.json','id':'agent-typed'}),
                call('exec', argv_command(['/bin/sleep','3'])),
                {'role':'assistant','content':'Queued the saved pipeline.'}]))
            t = Terminal(root, fixture, ('--queue', str(queue)), extensions='+pipeline')
            daemon_pid = None
            try:
                t.wait('常時稼働親を起動し')
                t.send('Queue the saved pipeline and report its job id.\r')
                record = queue / '.hrns/queue.record'
                deadline = time.monotonic() + 12
                while time.monotonic() < deadline:
                    state = json.loads(record.read_text())
                    job = next((item for item in state['jobs'] if item['id'] == 'agent-typed'), None)
                    if job: break
                    if select.select([t.master], [], [], .05)[0]: t.data += os.read(t.master, 65536)
                else: self.fail('Full worker did not queue the pipeline')
                self.assertEqual(job['status'], 'queued', job)
                held_until = time.monotonic() + 1.4
                while time.monotonic() < held_until:
                    if select.select([t.master], [], [], .05)[0]: t.data += os.read(t.master, 65536)
                state = json.loads(record.read_text())
                job = next(item for item in state['jobs'] if item['id'] == 'agent-typed')
                self.assertEqual(job['status'], 'queued', job)
                self.assertFalse(job.get('request_grant'), job)
                fixture.write_text(json.dumps([
                    call('write', {'path':'out.txt','content':'agent queued child'}),
                    finish(['out.txt'])]))
                deadline = time.monotonic() + 30
                while time.monotonic() < deadline:
                    state = json.loads(record.read_text())
                    job = next(item for item in state['jobs'] if item['id'] == 'agent-typed')
                    if job['status'] in ('returned','failed','unknown'): break
                    if select.select([t.master], [], [], .05)[0]: t.data += os.read(t.master, 65536)
                else: self.fail('agent queued pipeline did not finish')
                daemon_pid = job['owner_pid']
                self.assertEqual(job['status'], 'returned', job)
                self.assertEqual(job['pipeline_outcome'], 'completed', job)
                snapshot = job['pipeline_start']['path']
                self.assertEqual(json.loads((root / snapshot).read_text()), spec)
                report = json.loads((root / job['pipeline_reports'][0]).read_text())
                from native_agent_queue_watch import recorded_reports
                recorded = recorded_reports(root, [job], 'pipeline_reports')
                self.assertEqual([(row['job_id'], row['path']) for row in recorded],
                                 [('agent-typed', job['pipeline_reports'][0])])
                self.assertEqual((root / report['run'] / 'one/output-1').read_text(), 'agent queued child')
                fixture.write_text(json.dumps([
                    {'role':'assistant','content':'Completed from the queued result summary.'}]))
                t.wait('ジョブ agent-typed: returned · pipeline completed', seconds=5)
                t.wait('作業を自動再開します', seconds=5)
                events = root / '.hrns/main.jsonl'
                deadline = time.monotonic() + 12
                while time.monotonic() < deadline:
                    rows = [json.loads(line) for line in events.read_text().splitlines()]
                    if sum(row.get('type') == 'done' for row in rows) >= 2: break
                    if select.select([t.master], [], [], .05)[0]: t.data += os.read(t.master, 65536)
                else: self.fail('agent did not automatically resume from the queued job')
                followup = [row['text'] for row in rows if row.get('type') == 'user'][-1]
                self.assertIn('"id":"agent-typed"', followup)
                self.assertIn('"pipeline_outcome":"completed"', followup)
                self.assertIn(job['pipeline_reports'][0], followup)
                self.assertFalse(any(row.get('name') == 'queue_job_result' for row in rows))
                fixture.write_text(json.dumps([
                    call('queue_job_result', {'id':'agent-typed'}),
                    {'role':'assistant','content':'Inspected the full recorded job.'}]))
                t.send('Inspect the full recorded job.\r')
                deadline = time.monotonic() + 12
                while time.monotonic() < deadline:
                    rows = [json.loads(line) for line in events.read_text().splitlines()]
                    result = next((row for row in rows if row.get('type') == 'tool_end'
                        and row.get('name') == 'queue_job_result'), None)
                    if result and sum(row.get('type') == 'done' for row in rows) >= 3: break
                    if select.select([t.master], [], [], .05)[0]: t.data += os.read(t.master, 65536)
                else: self.fail('agent did not inspect the full recorded job')
                observed = json.loads(result['result'])
                self.assertEqual(observed['status'], 'returned', observed)
                self.assertEqual(observed['pipeline_outcome'], 'completed', observed)
                t.send('/quit\r'); self.assertEqual(t.finish(), 0)
                self.assertTrue(json.loads(t.restored.read_text()))
            finally:
                t.close()
                if daemon_pid is not None:
                    stop_test_daemon(daemon_pid)

    def test_ordinary_tui_queued_parent_trains_failed_pipeline_without_replay(self):
        from test_native_web import call, finish
        with tempfile.TemporaryDirectory(prefix='hrns-tui-repair-chain-',dir='/tmp') as tmp:
            root=Path(tmp)/'workspace';root.mkdir()
            (root/'retained.lua').write_text("hrns.tool{name='produce',description='Produce',"
                "parameters=hrns.object({},{}),run=function() return 'failed' end}")
            (root/'pipeline.json').write_text(json.dumps({'id':'broken','output_prefix':'runs','steps':[
                {'id':'produce','objective':'Call produce and finish partial.','preset':'minimum',
                 'plugins':['retained.lua'],'outputs':['out.txt']}]}))
            (root/'repair.json').write_text(json.dumps({'objective':'Repair produce.','rounds':1,
                'revision_required':True,'output_prefix':'training','cases':[
                    {'objective':'Use produce.','outputs':[{'path':'out.txt','expected':'ok'}]}]}))
            config=Path(tmp)/'config.json'
            config.write_text(json.dumps({'max_requests':12,'max_subagents':2}))
            fixture=Path(tmp)/'fixture.json'
            fixture.write_text(json.dumps([
                call('exec',argv_command(['/bin/sleep','2'])),
                call('queue_job',{'id':'repair-chain','prompt':'Run the saved pipeline and train a repair.',
                    'inputs':['pipeline.json','repair.json','retained.lua']}),
                {'role':'assistant','content':'Queued repair training.'}]))
            t=Terminal(root,fixture,('--config',str(config)), extensions='+builder,+pipeline', queue=True)
            daemon_pid=None
            try:
                t.wait('| C:')
                t.send('Queue the repair chain for the native parent.\r')
                journal=root/'.hrns/main.jsonl'
                deadline=time.monotonic()+10
                while time.monotonic()<deadline:
                    if journal.exists() and any(row.get('type')=='tool_start' and row.get('name')=='exec'
                        for row in map(json.loads,journal.read_text().splitlines())):break
                    if select.select([t.master],[],[],.05)[0]:t.data+=os.read(t.master,65536)
                else:self.fail('foreground turn did not start')
                replacement=("hrns.tool{name='produce',description='Produce',parameters=hrns.object({},{}),"
                    "run=function() host.write('out.txt','ok');return 'saved' end}")
                staged=Path(tmp)/'parent-fixture.json'
                staged.write_text(json.dumps([
                    call('run_pipeline_with_repair',{'pipeline_specification':'pipeline.json',
                        'repair_specification':'repair.json','step':'produce',
                        'plan_specification':'repaired.json','id':'repaired','output_prefix':'repaired-runs'}),
                    call('produce',{}),call('finish',{'status':'partial','reason_code':'tool_failed',
                        'summary':'No output.','handoff':'Inspect report.','changed_paths':[]}),
                    {'role':'assistant','content':'```lua\n'+replacement+'\n```'},
                    call('produce',{}),finish(),
                    {'role':'assistant','content':'Training accepted; the repaired plan awaits explicit execution.'}]))
                staged.replace(fixture)
                record=t.default_queue/'.hrns/queue.record'
                deadline=time.monotonic()+40
                while time.monotonic()<deadline:
                    if record.exists():
                        state=json.loads(record.read_text())
                        job=next((row for row in state['jobs'] if row['id']=='repair-chain'),None)
                        if job and job['status'] in ('returned','failed','unknown'):break
                    if select.select([t.master],[],[],.05)[0]:t.data+=os.read(t.master,65536)
                else:self.fail('queued repair chain did not finish')
                daemon_pid=job['owner_pid']
                self.assertEqual(job['status'],'returned',job)
                self.assertEqual(len(job.get('pipeline_reports',[])),1)
                self.assertEqual(len(job.get('harness_reports',[])),1)
                self.assertEqual(len(job.get('repair_plans',[])),1)
                self.assertEqual(job['repair_plans'][0]['path'],'repaired.json')
                self.assertEqual(job['repair_plans'][0]['pipeline_report'],job['pipeline_reports'][0])
                self.assertEqual(job['repair_plans'][0]['harness_report'],job['harness_reports'][0])
                pipeline=json.loads((root/job['pipeline_reports'][0]).read_text())
                builder=json.loads((root/job['harness_reports'][0]).read_text())
                self.assertEqual(pipeline['status'],'failed')
                self.assertTrue(builder['accepted'])
                self.assertEqual(builder['revision']['feedback'],job['pipeline_reports'][0])
                self.assertEqual(json.loads((root/'repaired.json').read_text())['steps'][0]['plugins'],
                                 [builder['export_path']])
                self.assertFalse((root/'repaired-runs').exists())
                t.wait('修復計画あり',seconds=5)
                staged.write_text(json.dumps([{'role':'assistant','content':'Observed the queued repair plan.'}]))
                staged.replace(fixture)
                t.wait('作業を自動再開します',seconds=12)
                deadline=time.monotonic()+12
                while time.monotonic()<deadline:
                    rows=[json.loads(line) for line in journal.read_text().splitlines()]
                    if (sum(row.get('type')=='tui_queue_followup_start' for row in rows)==1
                        and sum(row.get('type')=='done' for row in rows)>=1):break
                    if select.select([t.master],[],[],.05)[0]:t.data+=os.read(t.master,65536)
                else:self.fail('TUI did not resume after repair training')
                self.assertEqual(sum(row.get('type')=='tool_start' and row.get('name')=='queue_job'
                                     for row in rows),1)
                self.assertEqual(len(json.loads(record.read_text())['jobs']),1)
                followup=[row['text'] for row in rows if row.get('type')=='user'][-1]
                self.assertIn('repaired.json',followup)
                self.assertIn('requires_explicit_run',followup)
                t.send('/job repair-chain\r')
                t.wait('修復計画: 1件',seconds=5)
                t.wait('/pipeline --repair repair-chain',seconds=5)
                mark=len(t.data);t.send('\x1b');t.wait('| C:',mark)
                time.sleep(.15)
                plan_path=root/'repaired.json'
                original=plan_path.read_bytes()
                plan_path.write_bytes(original+b' ')
                t.send('/pipeline --repair repair-chain\r')
                t.wait('パイプラインを投入できませんでした',seconds=5)
                self.assertEqual(len(json.loads(record.read_text())['jobs']),1)
                plan_path.write_bytes(original)
                staged.write_text(json.dumps([
                    call('exec',argv_command(['/bin/sleep','2'])),
                    call('queue_repaired_pipeline',{'source_job':'repair-chain'}),
                    {'role':'assistant','content':'Queued the recorded repair plan.'}]))
                staged.replace(fixture)
                t.send('\x15Queue the recorded repair plan after checking the failed effect.\r')
                deadline=time.monotonic()+8
                while time.monotonic()<deadline:
                    rows=[json.loads(line) for line in journal.read_text().splitlines()]
                    if sum(row.get('type')=='tool_start' and row.get('name')=='exec' for row in rows)>=2:break
                    if select.select([t.master],[],[],.05)[0]:t.data+=os.read(t.master,65536)
                else:self.fail('foreground repair continuation did not start')
                # Since 4bf6c3d only a returned repair_start job with plan_ready may
                # submit a saved suffix. This ordinary queued job has no chain outcome,
                # so the recorded plan must be refused and no follow-up job created.
                deadline=time.monotonic()+10
                while time.monotonic()<deadline:
                    rows=[json.loads(line) for line in journal.read_text().splitlines()]
                    ended=[row for row in rows if row.get('type')=='tool_end' and row.get('name')=='queue_repaired_pipeline']
                    if ended:break
                    if select.select([t.master],[],[],.05)[0]:t.data+=os.read(t.master,65536)
                else:self.fail('repaired-plan submission was not attempted')
                self.assertTrue(ended[0].get('is_error'),ended[0])
                self.assertIn('no completed, unrun suffix plan',ended[0]['result'])
                self.assertEqual([row['id'] for row in json.loads(record.read_text())['jobs']],['repair-chain'])
                t.send('/quit\r');self.assertEqual(t.finish(),0)
                self.assertTrue(json.loads(t.restored.read_text()))
            finally:
                t.close()
                if daemon_pid is not None:
                    stop_test_daemon(daemon_pid)

    def test_first_ordinary_agent_turn_queues_harness_builder_and_receives_accepted_result(self):
        from test_native_web import call, finish
        with tempfile.TemporaryDirectory(prefix='hrns-tui-agent-builder-', dir='/tmp') as tmp:
            root=Path(tmp)/'workspace';root.mkdir()
            queue=Path(tmp)/'.hrns'/'queues'/hashlib.sha256(str(root.resolve()).encode()).hexdigest()
            spec={'objective':'Write an emit tool for the declared output.', 'rounds':1,
                'output_prefix':'training', 'cases':[{'objective':'Use emit and finish.',
                'outputs':[{'path':'out.txt','expected':'queued builder'}]}]}
            (root/'builder.json').write_text(json.dumps(spec))
            fixture=Path(tmp)/'fixture.json'
            fixture.write_text(json.dumps([call('queue_harness',{'specification':'builder.json','id':'builder-typed'}),
                call('exec',argv_command(['/bin/sleep','3'])),
                {'role':'assistant','content':'Queued the builder.'}]))
            t=Terminal(root,fixture, extensions='+builder,+pipeline', queue=True)
            daemon_pid=None
            try:
                t.wait('| C:')
                t.send('Queue the saved builder and report its job id.\r')
                record=queue/'.hrns/queue.record'
                deadline=time.monotonic()+12
                while time.monotonic()<deadline:
                    state=json.loads(record.read_text())
                    job=next((item for item in state['jobs'] if item['id']=='builder-typed'),None)
                    if job:break
                    if select.select([t.master],[],[],.05)[0]:t.data+=os.read(t.master,65536)
                else:self.fail('Full worker did not queue the builder')
                self.assertEqual(job['status'],'queued',job)
                snapshot=root/job['harness_start']['path']
                self.assertEqual(json.loads(snapshot.read_text()),spec)
                source="hrns.tool{name='emit',description='Emit',parameters=hrns.object({},{}),run=function() host.write('out.txt','queued builder');return 'saved' end}"
                fixture.write_text(json.dumps([{'role':'assistant','content':'```lua\n'+source+'\n```'},
                    call('emit',{}),finish(['out.txt'])]))
                deadline=time.monotonic()+30
                while time.monotonic()<deadline:
                    state=json.loads(record.read_text())
                    job=next(item for item in state['jobs'] if item['id']=='builder-typed')
                    if job['status'] in ('returned','failed','unknown'):break
                    if select.select([t.master],[],[],.05)[0]:t.data+=os.read(t.master,65536)
                else:self.fail('queued builder did not finish')
                daemon_pid=job['owner_pid']
                self.assertEqual(job['status'],'returned',job)
                self.assertEqual(job['harness_outcome'],'finished',job)
                self.assertIs(job['harness_accepted'],True)
                self.assertEqual(job['usage']['requests'],3)
                report=json.loads((root/job['harness_reports'][0]).read_text())
                self.assertEqual(report['status'],'finished')
                self.assertEqual(report['accepted'],True)
                self.assertEqual((root/report['export_path']).read_text().strip(),source)
                fixture.write_text(json.dumps([{'role':'assistant','content':'Builder accepted and recorded.'}]))
                t.wait_wrapped('ジョブ builder-typed: returned · harness finished · accepted',seconds=5)
                t.wait('作業を自動再開します',seconds=5)
                events=root/'.hrns/main.jsonl'
                deadline=time.monotonic()+12
                while time.monotonic()<deadline:
                    rows=[json.loads(line) for line in events.read_text().splitlines()]
                    if sum(row.get('type')=='done' for row in rows)>=2:break
                    if select.select([t.master],[],[],.05)[0]:t.data+=os.read(t.master,65536)
                else:self.fail('agent did not resume after the builder')
                followup=[row['text'] for row in rows if row.get('type')=='user'][-1]
                self.assertIn('"harness_accepted":true',followup)
                t.send('/quit\r');self.assertEqual(t.finish(),0)
                self.assertTrue(json.loads(t.restored.read_text()))
            finally:
                t.close()
                if daemon_pid is not None:
                    command=subprocess.run(['ps','-p',str(daemon_pid),'-o','command='],
                        capture_output=True,text=True).stdout
                    if '--daemon' in command and str(queue.resolve()) in command:
                        os.kill(daemon_pid,signal.SIGTERM)
                        for _ in range(100):
                            command=subprocess.run(['ps','-p',str(daemon_pid),'-o','command='],
                                capture_output=True,text=True).stdout
                            if '--daemon' not in command or str(queue.resolve()) not in command:break
                            time.sleep(.05)

    def test_queued_agent_followup_waits_for_its_original_session(self):
        from test_native_web import call, finish
        with tempfile.TemporaryDirectory(prefix='hrns-tui-session-queue-', dir='/tmp') as tmp:
            root=Path(tmp)/'workspace';root.mkdir()
            queue=Path(tmp)/'queue'
            spec={'id':'session-pipeline','output_prefix':'runs','steps':[{
                'id':'one','objective':'Create out.txt','preset':'minimum','outputs':['out.txt']}]}
            (root/'pipeline.json').write_text(json.dumps(spec))
            fixture=Path(tmp)/'fixture.json'
            fixture.write_text(json.dumps([call('queue_pipeline',{
                'specification':'pipeline.json','id':'session-job'}),
                {'role':'assistant','content':'Queued in main.'}]))
            t=Terminal(root,fixture,('--queue',str(queue)), extensions='+pipeline')
            daemon_pid=None;stopped=False
            try:
                t.wait('常時稼働親を起動し')
                record=queue/'.hrns/queue.record'
                deadline=time.monotonic()+5
                while time.monotonic()<deadline:
                    processes=subprocess.check_output(['ps','-axo','pid=,command='],text=True).splitlines()
                    owned=[line for line in processes if str(queue) in line and 'hrns' in line]
                    matches=[int(line.strip().split(None,1)[0]) for line in owned
                        if '--daemon' in line]
                    if len(matches)==1:break
                    time.sleep(.05)
                else:self.fail('owned queue daemon process not found')
                daemon_pid=matches[0]
                os.kill(daemon_pid,signal.SIGSTOP);stopped=True
                t.send('Queue the saved pipeline.\r')
                t.wait('Queued in main.',seconds=12)
                t.wait('終了 0',seconds=12)
                state=json.loads(record.read_text())
                job=next(row for row in state['jobs'] if row['id']=='session-job')
                self.assertEqual(job['status'],'queued',job)
                t.send('/session side\r');t.wait('セッション: side')
                fixture.write_text(json.dumps([call('write',{'path':'out.txt','content':'from main job'}),
                    finish(['out.txt'])]))
                os.kill(daemon_pid,signal.SIGCONT);stopped=False
                deadline=time.monotonic()+30
                while time.monotonic()<deadline:
                    state=json.loads(record.read_text())
                    job=next(row for row in state['jobs'] if row['id']=='session-job')
                    if job['status'] in ('returned','failed','unknown'):break
                    if select.select([t.master],[],[],.05)[0]:t.data+=os.read(t.master,65536)
                else:self.fail('queued job did not finish')
                self.assertEqual(job['pipeline_outcome'],'completed',job)
                t.wait('ジョブ session-job: returned · pipeline completed',seconds=5)
                t.wait('/session main',seconds=5)
                self.assertNotIn('作業を自動再開します',t.data.decode(errors='replace'))
                fixture.write_text(json.dumps([{'role':'assistant','content':'Resumed in main only.'}]))
                t.send('/session main\r');t.wait('作業を自動再開します',seconds=8)
                t.wait('Resumed in main only.',seconds=8)
                # The live response is visible before the final journal append.
                deadline=time.monotonic()+8
                while True:
                    events=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
                    if sum(row.get('type')=='done' for row in events)>=2 or time.monotonic()>=deadline:break
                    time.sleep(.05)
                self.assertEqual(sum(row.get('type')=='done' for row in events),2)
                self.assertIn('"id":"session-job"',[row['text'] for row in events
                    if row.get('type')=='user'][-1])
                self.assertFalse((root/'.hrns/side.jsonl').exists())
                t.send('/quit\r');self.assertEqual(t.finish(),0)
                self.assertTrue(json.loads(t.restored.read_text()))
            finally:
                if stopped and daemon_pid is not None:
                    try:os.kill(daemon_pid,signal.SIGCONT)
                    except OSError:pass
                t.close()
                if daemon_pid is not None:
                    stop_test_daemon(daemon_pid)

    def test_queued_agent_followup_survives_tui_restart_without_replay(self):
        self.check_queued_followup_restart(False)

    def test_resume_tool_receipt_recovers_missing_watch_once_after_tui_restart(self):
        self.check_queued_followup_restart(True)

    def check_queued_followup_restart(self, resume):
        from test_native_web import call, finish
        with tempfile.TemporaryDirectory(prefix='hrns-tui-restart-queue-',dir='/tmp') as tmp:
            root=Path(tmp)/'workspace';root.mkdir()
            queue=Path(tmp)/'queue'
            spec={'id':'restart-pipeline','output_prefix':'runs','steps':[{
                'id':'one','objective':'Create out.txt','preset':'minimum','outputs':['out.txt']}]}
            (root/'pipeline.json').write_text(json.dumps(spec))
            fixture=Path(tmp)/'fixture.json'
            tool='queue_pipeline_resume' if resume else 'queue_pipeline'
            arguments={'specification':'pipeline.json','id':'restart-job'}
            if resume:
                report=root/'runs/blocked/report.json';report.parent.mkdir(parents=True)
                report.write_text(json.dumps(dict(kind='native_pipeline_v1',run='runs/blocked',
                    status='failed',steps=[dict(id='one',status='failed')],
                    specification=dict(document=dict(steps=[dict(id='one')])))))
                arguments={'report':'runs/blocked/report.json','id':'restart-job'}
            fixture.write_text(json.dumps([call(tool,arguments),
                {'role':'assistant','content':'Queued before TUI restart.'}]))
            first=Terminal(root,fixture,('--queue',str(queue)), extensions='+pipeline')
            daemon_pid=None;stopped=False
            try:
                first.wait('常時稼働親を起動し')
                record=queue/'.hrns/queue.record'
                deadline=time.monotonic()+5
                while time.monotonic()<deadline:
                    processes=subprocess.check_output(['ps','-axo','pid=,command='],text=True).splitlines()
                    matches=[int(line.strip().split(None,1)[0]) for line in processes
                        if str(queue) in line and 'hrns' in line and '--daemon' in line]
                    if len(matches)==1:break
                    time.sleep(.05)
                else:self.fail('owned daemon process not found')
                daemon_pid=matches[0]
                os.kill(daemon_pid,signal.SIGSTOP);stopped=True
                first.send('Queue the saved pipeline.\r')
                first.wait('Queued before TUI restart.',seconds=12)
                first.wait('終了 0',seconds=12)
                events=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
                self.assertTrue(any(row.get('type')=='tui_queue_watch' and row.get('id')=='restart-job'
                    for row in events))
                first.send('/quit\r');self.assertEqual(first.finish(),0)
                self.assertTrue(json.loads(first.restored.read_text()))
                first.close();first=None
                # Model a missing separate watch while keeping the accepted
                # tool result durable. Restart must derive the watch from it.
                journal=root/'.hrns/main.jsonl'
                rows=[json.loads(line) for line in journal.read_text().splitlines()]
                self.assertTrue(any(row.get('type')=='tool_end' and row.get('name')==tool
                    for row in rows))
                journal.write_text(''.join(json.dumps(row)+'\n' for row in rows
                    if not (row.get('type')=='tui_queue_watch' and row.get('id')=='restart-job')))
                fixture.write_text(json.dumps([] if resume else [
                    call('write',{'path':'out.txt','content':'after restart'}),finish(['out.txt'])]))
                os.kill(daemon_pid,signal.SIGCONT);stopped=False
                deadline=time.monotonic()+30
                while time.monotonic()<deadline:
                    state=json.loads(record.read_text())
                    job=next(row for row in state['jobs'] if row['id']=='restart-job')
                    if job['status'] in ('returned','failed','unknown'):break
                    time.sleep(.05)
                else:self.fail('queued job did not finish while TUI was closed')
                self.assertEqual(job['pipeline_outcome'],'blocked' if resume else 'completed',job)
                # Model a spawned follow-up exiting before it records the
                # internal user prompt. Its result must remain recoverable.
                with (root/'.hrns/main.jsonl').open('a') as saved:
                    saved.write(json.dumps({'type':'tui_queue_followup_start',
                        'ids':['restart-job']})+'\n')
                    saved.write(json.dumps({'type':'tui_worker_exit','exit_code':1})+'\n')
                os.kill(daemon_pid,signal.SIGSTOP);stopped=True
                original=record.read_bytes()
                missing=json.loads(original);missing['jobs']=[]
                replacement=record.with_name('queue.record.test-replacement')
                replacement.write_text(json.dumps(missing));replacement.chmod(0o600)
                os.replace(replacement,record)
                fixture.write_text(json.dumps([{'role':'assistant','content':'Recovered result once.'}]))
                second=Terminal(root,fixture,('--queue',str(queue)), extensions='+pipeline')
                try:
                    second.wait('| C:')
                    second.wait('結果を取得できませんでした',seconds=8)
                    replacement.write_bytes(original);replacement.chmod(0o600)
                    os.replace(replacement,record)
                    os.kill(daemon_pid,signal.SIGCONT);stopped=False
                    second.wait('作業を自動再開します',seconds=12)
                    second.wait('Recovered result once.',seconds=12)
                    second.wait('終了 0',seconds=12)
                    events=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
                    self.assertEqual(sum(row.get('type')=='tui_queue_followup_start' for row in events),2)
                    self.assertEqual(sum(row.get('type')=='done' for row in events),2)
                    typed_starts=[row for row in events if row.get('type')=='tui_queue_followup_start'
                        and row.get('delivery_version')==1]
                    self.assertEqual(len(typed_starts),1)
                    received=[row for row in events if row.get('type')=='user'
                        and row.get('queue_followup_ids')==['restart-job']]
                    self.assertEqual(len(received),1)
                    snapshot=json.loads((root/'.hrns/main.json').read_text())
                    self.assertIn('restart-job',snapshot['queue_followup_received'])

                    second.send('/quit\r');self.assertEqual(second.finish(),0)
                    self.assertTrue(json.loads(second.restored.read_text()))
                finally:second.close()
                third=Terminal(root,fixture,('--queue',str(queue)), extensions='+pipeline')
                try:
                    third.wait('| C:')
                    until=time.monotonic()+1.5
                    while time.monotonic()<until:
                        if select.select([third.master],[],[],.05)[0]:third.data+=os.read(third.master,65536)
                    self.assertNotIn('作業を自動再開します',third.data.decode(errors='replace'))
                    third.send('/quit\r');self.assertEqual(third.finish(),0)
                finally:third.close()
            finally:
                if stopped and daemon_pid is not None:
                    try:os.kill(daemon_pid,signal.SIGCONT)
                    except OSError:pass
                if first is not None:first.close()
                if daemon_pid is not None:
                    stop_test_daemon(daemon_pid)

    def test_queued_agent_followup_recovers_after_worker_spawn_failure(self):
        from test_native_web import call
        with tempfile.TemporaryDirectory(prefix='hrns-tui-followup-spawn-',dir='/tmp') as tmp:
            root=Path(tmp)/'workspace';root.mkdir()
            queue=Path(tmp)/'queue'
            binary=Path(tmp)/'hrns';shutil.copy2(BIN,binary)
            policy=Path(tmp)/'delayed-parent.lua'
            policy.write_text('return function(snapshot)\n'
                '  local state=snapshot.policy_state or {}\n'
                '  if not state.release_at then\n'
                '    state.release_at=snapshot.now+12\n'
                '    return {state=state,delay_secs=1}\n'
                '  end\n'
                '  if snapshot.now < state.release_at then return {delay_secs=1} end\n'
                '  for _,job in ipairs(snapshot.jobs) do\n'
                "    if job.status=='queued' then return {job=job.id,delay_secs=1} end\n"
                '  end\n  return {delay_secs=1}\nend\n')
            fixture=Path(tmp)/'fixture.json'
            fixture.write_text(json.dumps([call('queue_job',{
                'id':'saved-result','prompt':'Complete queued work.'}),
                {'role':'assistant','content':'Queued the work.'}]))
            t=Terminal(root,fixture,('--queue',str(queue),'--daemon-policy',str(policy)),binary=binary, extensions='+pipeline')
            daemon_pid=None;tui_stopped=False
            try:
                t.wait('常時稼働親を起動し')
                deadline=time.monotonic()+5
                while time.monotonic()<deadline:
                    processes=subprocess.check_output(['ps','-axo','pid=,command='],text=True).splitlines()
                    matches=[int(line.strip().split(None,1)[0]) for line in processes
                        if str(queue.resolve()) in line and str(binary) in line and '--daemon' in line]
                    if len(matches)==1:break
                    time.sleep(.05)
                else:self.fail('owned daemon process not found')
                daemon_pid=matches[0]
                t.send('Queue work and continue after it finishes.\r')
                t.wait('常駐ジョブ待ち',seconds=12)
                record=queue/'.hrns/queue.record'
                journal=root/'.hrns/main.jsonl'
                events=[json.loads(line) for line in journal.read_text().splitlines()]
                self.assertTrue(any(row.get('type')=='tui_queue_watch' and row.get('id')=='saved-result'
                    for row in events))
                fixture.write_text(json.dumps([{'role':'assistant','content':'Observed saved result.'}]))
                processes=subprocess.check_output(['ps','-axo','pid=,ppid=,command='],text=True).splitlines()
                children=[int(parts[0]) for line in processes if len(parts:=line.strip().split(None,2))==3
                    and parts[1]==str(t.process.pid) and str(binary) in parts[2]]
                self.assertEqual(len(children),1,children)
                tui_pid=children[0]
                os.kill(tui_pid,signal.SIGSTOP);tui_stopped=True
                deadline=time.monotonic()+20
                while time.monotonic()<deadline:
                    state=json.loads(record.read_text())
                    job=next(row for row in state['jobs'] if row['id']=='saved-result')
                    if job['status'] in ('returned','failed','unknown'):break
                    time.sleep(.05)
                else:self.fail('saved job did not finish')
                self.assertEqual(job['status'],'returned',job)
                hidden=Path(tmp)/'hrns-hidden';binary.rename(hidden)
                os.kill(tui_pid,signal.SIGCONT);tui_stopped=False
                t.wait('結果を保持して再試行します',seconds=8)
                hidden.rename(binary)
                events=[json.loads(line) for line in journal.read_text().splitlines()]
                self.assertGreaterEqual(sum(row.get('type')=='tui_queue_followup_start_failed' for row in events),1)
                mark=t.wait('作業を自動再開します',seconds=12)
                t.wait('Observed saved result.',start=mark,seconds=12)
                t.wait('終了 0',start=mark,seconds=12)
                events=[json.loads(line) for line in journal.read_text().splitlines()]
                failures=sum(row.get('type')=='tui_queue_followup_start_failed' for row in events)
                self.assertGreaterEqual(failures,1)
                self.assertLessEqual(failures,2)
                self.assertEqual(sum(row.get('type')=='tui_queue_followup_start' for row in events),failures+1)
                self.assertEqual(sum(row.get('type')=='done' for row in events),1)
                t.send('/quit\r');self.assertEqual(t.finish(),0)
            finally:
                if tui_stopped:os.kill(tui_pid,signal.SIGCONT)
                t.close()
                if daemon_pid is not None:
                    stop_test_daemon(daemon_pid)

    def test_queued_harness_rejects_changed_snapshot_before_generation(self):
        from test_native_web import call
        with tempfile.TemporaryDirectory(prefix='hrns-tui-builder-tamper-',dir='/tmp') as tmp:
            root=Path(tmp)/'workspace';root.mkdir()
            queue=Path(tmp)/'queue'
            spec={'objective':'Generate a tool.','rounds':1,'output_prefix':'training',
                'cases':[{'objective':'Create out.txt','outputs':[{'path':'out.txt','expected':'ok'}]}]}
            (root/'builder.json').write_text(json.dumps(spec))
            fixture=Path(tmp)/'fixture.json'
            fixture.write_text(json.dumps([call('queue_harness',{'specification':'builder.json','id':'tampered-builder'}),
                call('exec',argv_command(['/bin/sleep','3'])),{'role':'assistant','content':'Queued.'}]))
            t=Terminal(root,fixture,('--queue',str(queue)), extensions='+builder,+pipeline')
            daemon_pid=None
            try:
                t.wait('常時稼働親を起動し')
                t.send('Queue the saved builder.\r')
                record=queue/'.hrns/queue.record'
                deadline=time.monotonic()+12
                while time.monotonic()<deadline:
                    state=json.loads(record.read_text())
                    job=next((item for item in state['jobs'] if item['id']=='tampered-builder'),None)
                    if job:break
                    if select.select([t.master],[],[],.05)[0]:t.data+=os.read(t.master,65536)
                else:self.fail('builder was not queued')
                self.assertEqual(job['status'],'queued',job)
                snapshot=root/job['harness_start']['path']
                changed=dict(spec,objective='Changed after queue submission')
                snapshot.write_text(json.dumps(changed))
                fixture.write_text(json.dumps([{'role':'assistant','content':'Snapshot changed; no replay.'}]))
                deadline=time.monotonic()+20
                while time.monotonic()<deadline:
                    state=json.loads(record.read_text())
                    job=next(item for item in state['jobs'] if item['id']=='tampered-builder')
                    if job['status'] in ('returned','failed','unknown'):break
                    if select.select([t.master],[],[],.05)[0]:t.data+=os.read(t.master,65536)
                else:self.fail('tampered builder did not settle')
                daemon_pid=job['owner_pid']
                self.assertEqual(job['status'],'failed',job)
                self.assertIn('queued harness specification changed',job['error'])
                self.assertFalse(job.get('harness_reports'))
                self.assertFalse((root/'training').exists())
                t.send('/quit\r');self.assertEqual(t.finish(),0)
            finally:
                t.close()
                if daemon_pid is not None:
                    stop_test_daemon(daemon_pid)

    def test_operator_harness_command_runs_typed_builder_without_foreground_model(self):
        from test_native_web import call, finish
        with tempfile.TemporaryDirectory(prefix='hrns-tui-human-builder-',dir='/tmp') as tmp:
            root=Path(tmp)/'workspace';root.mkdir()
            queue=Path(tmp)/'queue'
            spec={'objective':'Create an emit tool.','rounds':1,'output_prefix':'training',
                'cases':[{'objective':'Use emit and finish.','outputs':[{'path':'out.txt','expected':'operator builder'}]}]}
            (root/'builder.json').write_text(json.dumps(spec))
            source="hrns.tool{name='emit',description='Emit',parameters=hrns.object({},{}),run=function() host.write('out.txt','operator builder');return 'saved' end}"
            fixture=Path(tmp)/'fixture.json'
            fixture.write_text(json.dumps([{'role':'assistant','content':'```lua\n'+source+'\n```'},
                call('emit',{}),finish(['out.txt'])]))
            t=Terminal(root,fixture,('--queue',str(queue)), extensions='+builder,+pipeline')
            daemon_pid=None
            try:
                t.wait('常時稼働親を起動し')
                t.send('/harness --id human-builder builder.json\r')
                t.wait('ハーネス生成 human-builder を投入しました')
                record=queue/'.hrns/queue.record'
                deadline=time.monotonic()+20
                while time.monotonic()<deadline:
                    state=json.loads(record.read_text())
                    job=next((item for item in state['jobs'] if item['id']=='human-builder'),None)
                    if job and job['status'] in ('returned','failed','unknown'):break
                    if select.select([t.master],[],[],.05)[0]:t.data+=os.read(t.master,65536)
                else:self.fail('operator builder did not finish')
                daemon_pid=job['owner_pid']
                self.assertEqual(job['status'],'returned',job)
                self.assertIs(job['harness_accepted'],True)
                self.assertEqual(job['harness_outcome'],'finished')
                self.assertEqual(len(job['harness_reports']),1)
                t.wait_wrapped('ジョブ human-builder: returned · harness finished · accepted',seconds=5)
                self.assertFalse((root/'.hrns/main.jsonl').exists())
                t.send('/quit\r');self.assertEqual(t.finish(),0)
            finally:
                t.close()
                if daemon_pid is not None:
                    stop_test_daemon(daemon_pid)

    def test_operator_harness_command_deploys_accepted_lua_to_declared_pipeline(self):
        from test_native_web import call, finish
        with tempfile.TemporaryDirectory(prefix='hrns-tui-builder-deploy-',dir='/tmp') as tmp:
            root=Path(tmp)/'workspace';root.mkdir()
            queue=Path(tmp)/'queue'
            pipeline={'id':'deployed','output_prefix':'deployments','steps':[
                {'id':'produce','objective':'Use produce and finish.','preset':'minimum',
                 'plugins':[],'outputs':['out.txt']}]}
            spec={'objective':'Generate a reusable produce tool.','rounds':1,
                'output_prefix':'training','child_max_requests':2,
                'cases':[{'objective':'Use produce and finish.',
                    'outputs':[{'path':'out.txt','expected':'deployed ok'}]}],
                'deployment':{'specification':'pipeline.json','step':'produce'}}
            (root/'pipeline.json').write_text(json.dumps(pipeline))
            (root/'builder.json').write_text(json.dumps(spec))
            source="hrns.tool{name='produce',description='Produce',parameters=hrns.object({},{}),run=function() host.write('out.txt','deployed ok');return 'saved' end}"
            fixture=Path(tmp)/'fixture.json'
            fixture.write_text(json.dumps([{'role':'assistant','content':'```lua\n'+source+'\n```'},
                call('produce',{}),finish(['out.txt']),call('produce',{}),finish(['out.txt'])]))
            t=Terminal(root,fixture,('--queue',str(queue)), extensions='+builder,+pipeline')
            daemon_pid=None
            try:
                t.wait('常時稼働親を起動し')
                t.send('/harness --id deployed-builder builder.json\r')
                t.wait('ハーネス生成 deployed-builder を投入しました')
                record=queue/'.hrns/queue.record'
                deadline=time.monotonic()+25
                while time.monotonic()<deadline:
                    state=json.loads(record.read_text())
                    job=next((item for item in state['jobs'] if item['id']=='deployed-builder'),None)
                    if job and job['status'] in ('returned','failed','unknown'):break
                    if select.select([t.master],[],[],.05)[0]:t.data+=os.read(t.master,65536)
                else:self.fail('declared deployment did not finish')
                daemon_pid=job['owner_pid']
                self.assertEqual(job['status'],'returned',job)
                self.assertIs(job['harness_accepted'],True)
                self.assertEqual(job['harness_deployment_outcome'],'completed')
                builder=json.loads((root/job['harness_reports'][0]).read_text())
                self.assertEqual(builder['deployment']['status'],'completed')
                self.assertEqual(job['harness_deployment_report'],builder['deployment']['pipeline_report'])
                pipeline=json.loads((root/builder['deployment']['pipeline_report']).read_text())
                self.assertEqual(pipeline['status'],'completed')
                self.assertEqual((root/pipeline['run']/'produce'/'output-1').read_text(),'deployed ok')
                self.assertEqual(pipeline['steps'][0]['deployment']['plugins'][0]['sha256'],
                    hashlib.sha256((root/builder['export_path']).read_bytes()).hexdigest())
                t.wait('ジョブ deployed-builder: returned',seconds=5)
                t.send('/quit\r');self.assertEqual(t.finish(),0)
            finally:
                t.close()
                if daemon_pid is not None:
                    stop_test_daemon(daemon_pid)

    def test_first_ordinary_agent_turn_generates_and_deploys_lua(self):
        from test_native_web import call, finish
        with tempfile.TemporaryDirectory(prefix='hrns-tui-agent-builder-deploy-',dir='/tmp') as tmp:
            root=Path(tmp)/'workspace';root.mkdir()
            queue=Path(tmp)/'.hrns'/'queues'/hashlib.sha256(str(root.resolve()).encode()).hexdigest()
            pipeline={'id':'deployed','output_prefix':'deployments','steps':[
                {'id':'produce','objective':'Use produce and finish.','preset':'minimum',
                 'plugins':[],'outputs':['out.txt']}]}
            spec={'objective':'Generate a reusable produce tool.','rounds':1,
                'output_prefix':'training','child_max_requests':2,
                'cases':[{'objective':'Use produce and finish.',
                    'outputs':[{'path':'out.txt','expected':'deployed ok'}]}],
                'deployment':{'specification':'pipeline.json','step':'produce'}}
            (root/'pipeline.json').write_text(json.dumps(pipeline))
            (root/'builder.json').write_text(json.dumps(spec))
            source="hrns.tool{name='produce',description='Produce',parameters=hrns.object({},{}),run=function() host.write('out.txt','deployed ok');return 'saved' end}"
            fixture=Path(tmp)/'fixture.json'
            fixture.write_text(json.dumps([call('queue_harness',{'specification':'builder.json','id':'agent-builder-deploy'}),
                call('exec',argv_command(['/bin/sleep','3'])),
                {'role':'assistant','content':'Queued builder deployment.'}]))
            t=Terminal(root,fixture, extensions='+builder,+pipeline', queue=True)
            daemon_pid=None
            try:
                t.wait('| C:')
                t.send('Queue the saved builder and deploy its accepted tool.\r')
                record=queue/'.hrns/queue.record'
                deadline=time.monotonic()+12
                while time.monotonic()<deadline:
                    if record.exists():
                        state=json.loads(record.read_text())
                        job=next((item for item in state['jobs'] if item['id']=='agent-builder-deploy'),None)
                        if job:break
                    if select.select([t.master],[],[],.05)[0]:t.data+=os.read(t.master,65536)
                else:self.fail('ordinary Full turn did not queue builder deployment')
                self.assertEqual(json.loads((root/job['harness_start']['path']).read_text()),spec)
                fixture.write_text(json.dumps([{'role':'assistant','content':'```lua\n'+source+'\n```'},
                    call('produce',{}),finish(['out.txt']),call('produce',{}),finish(['out.txt'])]))
                deadline=time.monotonic()+35
                while time.monotonic()<deadline:
                    state=json.loads(record.read_text())
                    job=next(item for item in state['jobs'] if item['id']=='agent-builder-deploy')
                    if job['status'] in ('returned','failed','unknown'):break
                    if select.select([t.master],[],[],.05)[0]:t.data+=os.read(t.master,65536)
                else:self.fail('builder deployment did not finish')
                daemon_pid=job['owner_pid']
                self.assertEqual(job['status'],'returned',job)
                self.assertIs(job['harness_accepted'],True)
                self.assertEqual(job['harness_deployment_outcome'],'completed')
                builder=json.loads((root/job['harness_reports'][0]).read_text())
                self.assertEqual(builder['deployment']['status'],'completed')
                self.assertEqual(job['harness_deployment_report'],builder['deployment']['pipeline_report'])
                deployed=json.loads((root/job['harness_deployment_report']).read_text())
                self.assertEqual(deployed['status'],'completed')
                self.assertEqual((root/deployed['run']/'produce'/'output-1').read_text(),'deployed ok')
                self.assertEqual(deployed['steps'][0]['deployment']['plugins'][0]['sha256'],
                    hashlib.sha256((root/builder['export_path']).read_bytes()).hexdigest())
                fixture.write_text(json.dumps([{'role':'assistant','content':'Accepted and deployed; report recorded.'}]))
                events=root/'.hrns/main.jsonl'
                deadline=time.monotonic()+12
                while time.monotonic()<deadline:
                    rows=[json.loads(line) for line in events.read_text().splitlines()]
                    if sum(row.get('type')=='done' for row in rows)>=2:break
                    if select.select([t.master],[],[],.05)[0]:t.data+=os.read(t.master,65536)
                else:self.fail(f'ordinary Full turn did not resume after deployment: {[(r.get("type"),r.get("text","")[:80]) for r in rows]}')
                self.assertEqual(sum(row.get('type')=='tui_queue_followup_start' for row in rows),1)
                t.send('/quit\r');self.assertEqual(t.finish(),0)
                self.assertTrue(json.loads(t.restored.read_text()))
            finally:
                t.close()
                if daemon_pid is not None:
                    stop_test_daemon(daemon_pid)

    def test_tui_queue_parent_keeps_selected_candidate_policy(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-candidate-policy-', dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'; root.mkdir()
            queue = Path(tmp) / 'queue'
            fixture = Path(tmp) / 'fixture.json'
            fixture.write_text(json.dumps([{'role': 'assistant', 'content': 'Policy was skipped.'}]))
            validator = Path(tmp) / 'validator.json'
            validator.write_text(json.dumps(['/bin/true']))
            t = Terminal(root, fixture, ('--queue', str(queue),
                '--candidate-validator', str(validator), '--live-plugin', 'policy.lua'))
            daemon_pid = None
            try:
                t.wait('常時稼働親を起動し')
                t.send('/queue --id policy-check Check the selected policy.\r')
                t.wait('ジョブ policy-check を投入しました')
                record = queue / '.hrns/queue.record'
                deadline = time.monotonic() + 12
                while time.monotonic() < deadline:
                    job = next((job for job in json.loads(record.read_text())['jobs']
                        if job['id'] == 'policy-check'), None)
                    if job and job['status'] in ('returned', 'failed'): break
                    time.sleep(.05)
                else: self.fail('automatically started parent did not finish policy job')
                daemon_pid = job['owner_pid']
                self.assertEqual(job['status'], 'failed', job)
                self.assertNotIn('Policy was skipped.', str(job))
                t.wait('ジョブ policy-check: failed', seconds=5)
                mark = len(t.data)
                t.send('/jobs\r'); t.wait('policy-check  ·  failed', mark)
                mark = len(t.data)
                t.send('\r'); t.wait('状態: failed', mark)
                self.assertIn(job['error'][:24].encode(), t.data[mark:])
                mark = len(t.data)
                t.send('\x1b'); t.wait('常時稼働ジョブ', mark)
                mark = len(t.data)
                t.send('\x1b'); t.wait('| C:', mark)
                command = subprocess.check_output(['ps', '-p', str(daemon_pid), '-o', 'command='],
                    text=True, timeout=3)
                self.assertIn('--candidate-validator ' + str(validator), command)
                self.assertIn('--live-plugin policy.lua', command)
                t.send('/quit\r'); self.assertEqual(t.finish(), 0)
            finally:
                t.close()
                if daemon_pid is not None:
                    stop_test_daemon(daemon_pid)

    def test_tui_queue_autostart_runs_selected_lua_checkin_policy(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-checkin-policy-',dir='/tmp') as tmp:
            root=Path(tmp)/'workspace';root.mkdir()
            queue=Path(tmp)/'queue'
            policy=Path(tmp)/'checkin.lua'
            policy.write_text("return function(s) if s.policy_state and s.policy_state.done then return {delay_secs=5} end "
                "return {enqueue={id='checkin-1',prompt='Inspect the workspace once',not_before=s.now},"
                "job='checkin-1',state={done=true},delay_secs=1} end")
            fixture=Path(tmp)/'fixture.json'
            fixture.write_text(json.dumps([{'role':'assistant','content':'Check-in completed.'}]))
            t=Terminal(root,fixture,('--queue',str(queue),'--daemon-policy',str(policy)))
            daemon_pid=None
            try:
                t.wait('常時稼働親を起動し')
                record=queue/'.hrns/queue.record'
                deadline=time.monotonic()+12
                while time.monotonic()<deadline:
                    state=json.loads(record.read_text())
                    job=next((item for item in state['jobs'] if item['id']=='checkin-1'),None)
                    if job and job['status']=='returned':break
                    time.sleep(.05)
                else:self.fail('Lua policy check-in did not return')
                daemon_pid=job['owner_pid']
                self.assertIn('Check-in completed.',job['response'])
                self.assertEqual(state['policy_state'],{'done':True})
                command=subprocess.check_output(['ps','-p',str(daemon_pid),'-o','command='],text=True,timeout=3)
                self.assertIn('--daemon-policy '+str(policy),command)
                mark=len(t.data)
                t.send('/jobs\r');t.wait('checkin-1  ·  returned',mark)
                t.send('\x1b');t.wait('| C:',len(t.data))
                t.send('/quit\r');self.assertEqual(t.finish(),0)
                self.assertTrue(json.loads(t.restored.read_text()))
            finally:
                t.close()
                if daemon_pid is not None:
                    stop_test_daemon(daemon_pid)

    def test_tui_rejects_existing_queue_parent_with_different_policy(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-queue-identity-', dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'; root.mkdir()
            queue = Path(tmp) / 'queue'
            first = Path(tmp) / 'first.json'; first.write_text(json.dumps([{'role':'assistant','content':'first'}]))
            second = Path(tmp) / 'second.json'; second.write_text(json.dumps([{'role':'assistant','content':'second'}]))
            daemon = subprocess.Popen([str(BIN), '--daemon', str(queue), '--root', str(root),
                '--fixture', str(first)], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                env={'PATH':'', 'HOME':tmp})
            t = None
            try:
                record = queue / '.hrns/queue.record'
                deadline = time.monotonic() + 8
                while time.monotonic() < deadline:
                    if daemon.poll() is not None: self.fail('first parent exited before ready')
                    if record.exists() and json.loads(record.read_text())['recovery']['status'] == 'ready': break
                    time.sleep(.05)
                else: self.fail('first parent did not become ready')
                t = Terminal(root, second, ('--queue', str(queue)))
                t.wait('既存の親は設定が異なります')
                t.send('/queue --id wrong-parent Do not run here.\r')
                t.wait('ジョブキューを起動できませんでした')
                self.assertEqual(json.loads(record.read_text())['jobs'], [])
                t.send('\x7f' * 100 + '/quit\r'); self.assertEqual(t.finish(), 0)
                t.close()
                t = Terminal(root, second, ('--queue', str(queue), '--no-queue-autostart'))
                t.wait('| C:')
                t.send('/queue --id external-mismatch Do not run here.\r')
                t.wait('ジョブキューを確認できませんでした')
                self.assertEqual(json.loads(record.read_text())['jobs'], [])
                t.send('\x7f' * 100 + '/quit\r'); self.assertEqual(t.finish(), 0)
            finally:
                if t is not None: t.close()
                daemon.terminate(); daemon.communicate(timeout=8)

    def test_external_queue_accepts_jobs_before_its_parent_starts(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-external-unready-', dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'; root.mkdir()
            queue = Path(tmp) / 'queue'
            (root / 'pipeline.json').write_text(json.dumps({'id':'ready-check',
                'output_prefix':'runs', 'steps':[{'id':'one','objective':'Create out.txt',
                    'preset':'minimum','outputs':['out.txt']}] }))
            t = Terminal(root, None, ('--queue', str(queue), '--no-queue-autostart'))
            try:
                t.wait('| C:')
                t.send('/queue --id no-parent Do not run yet.\r')
                t.wait('ジョブ no-parent を投入しました')
                t.send('/pipeline --id no-pipeline pipeline.json\r')
                t.wait('パイプライン no-pipeline を投入しました')
                record = json.loads((queue / '.hrns/queue.record').read_text())
                self.assertEqual([job['status'] for job in record['jobs']], ['queued', 'queued'])
                self.assertTrue((root / 'pipeline-jobs/no-pipeline.json').exists())
                t.send('/quit\r')
                self.assertEqual(t.finish(), 0)
                self.assertTrue(json.loads(t.restored.read_text()))
            finally:
                t.close()

    def test_tui_can_schedule_a_queue_job_without_starting_a_parent(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-scheduled-queue-', dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'; root.mkdir()
            queue = Path(tmp) / 'queue'
            t = Terminal(root, None, ('--queue', str(queue), '--no-queue-autostart'))
            try:
                t.wait('| C:')
                t.send('/queue --id scheduled --in 10m Inspect source later.\r')
                t.wait('ジョブ scheduled を予約しました')
                record = json.loads((queue / '.hrns/queue.record').read_text())
                self.assertEqual(len(record['jobs']),1)
                job=record['jobs'][0]
                self.assertEqual(job['id'],'scheduled')
                self.assertEqual(job['status'],'queued')
                self.assertEqual(job['prompt'],'Inspect source later.')
                self.assertGreater(job['not_before'],time.time()+540)
                self.assertLess(job['not_before'],time.time()+660)
                t.send('/jobs\r')
                t.wait('予約（約10分後）')
                t.send('\x1b'); t.wait('| C:',len(t.data))
                t.send('/quit\r')
                self.assertEqual(t.finish(),0)
                self.assertTrue(json.loads(t.restored.read_text()))
            finally:
                t.close()

    def test_tui_scheduled_job_runs_when_due_under_native_parent(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-scheduled-parent-', dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'; root.mkdir()
            queue = Path(tmp) / 'queue'
            fixture = Path(tmp) / 'fixture.json'
            fixture.write_text(json.dumps([{'role':'assistant','content':'Scheduled work completed.'}]))
            t = Terminal(root, fixture, ('--queue', str(queue)))
            daemon_pid = None
            try:
                t.wait('常時稼働親を起動し')
                t.send('/queue --in 3s --id due-job Run after the delay.\r')
                t.wait('ジョブ due-job を予約しました')
                record = queue / '.hrns/queue.record'
                job = next(job for job in json.loads(record.read_text())['jobs']
                           if job['id']=='due-job')
                self.assertEqual(job['status'],'queued')
                deadline=time.monotonic()+15
                while time.monotonic()<deadline:
                    job=next(job for job in json.loads(record.read_text())['jobs']
                             if job['id']=='due-job')
                    if job['status']=='returned':break
                    time.sleep(.05)
                else:self.fail('scheduled native parent job did not finish')
                daemon_pid=job['owner_pid']
                self.assertIn('Scheduled work completed.',job['response'])
                t.send('/quit\r');self.assertEqual(t.finish(),0)
            finally:
                t.close()
                if daemon_pid is not None:
                    try:
                        command=subprocess.check_output(['ps','-p',str(daemon_pid),'-o','comm='],
                            text=True,timeout=3).strip()
                        if Path(command).name=='hrns':os.kill(daemon_pid,signal.SIGTERM)
                    except (ProcessLookupError,subprocess.CalledProcessError):pass

    def test_tui_queue_submits_and_reads_always_on_parent_result(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-queue-', dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'; root.mkdir()
            queue = Path(tmp) / 'queue'
            fixture = Path(tmp) / 'fixture.json'
            fixture.write_text(json.dumps([{'role': 'assistant', 'content': 'Queued task completed.'}]))
            t = Terminal(root, fixture, ('--queue', str(queue), '--no-queue-autostart', '--model', 'fixture'))
            daemon = None
            try:
                t.wait('| C:')
                t.send('/queue --id review-task Inspect the project later.\r')
                t.wait('ジョブ review-task を投入しました')
                t.send('/jobs\r'); t.wait('常時稼働ジョブ')
                t.wait('モデル呼び出し予算: 記録なし')
                t.wait('累積トークン枠: 記録なし')
                t.wait('queued')
                mark = len(t.data)
                t.send('\r'); t.wait('状態: queued', mark)
                daemon = subprocess.Popen([str(BIN), '--daemon', str(queue), '--root', str(root), '--model', 'fixture',
                    '--fixture', str(fixture)], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                    env={'PATH': '', 'HOME': tmp})
                record = queue / '.hrns/queue.record'
                deadline = time.monotonic() + 12
                while time.monotonic() < deadline:
                    state = json.loads(record.read_text())
                    if state['jobs'][0]['status'] == 'returned': break
                    time.sleep(.05)
                else: self.fail(f'daemon did not finish queued task: status={state["jobs"][0]["status"]} '
                    f'exit={daemon.poll()} record={str(state["jobs"][0])[:900]}')
                mark = len(t.data)
                t.wait('状態: returned', mark)
                t.wait('Queued task completed.', mark)
                mark = len(t.data)
                t.send('\x1b'); t.wait('常時稼働ジョブ', mark)
                t.wait('モデル呼び出し 使用・予約', mark)
                t.wait('トークン閾値 使用・予約', mark)
                t.wait('実行済み 1 件', mark)
                mark = len(t.data)
                t.send('\x1b'); t.wait('| C:', mark)
                time.sleep(.15)
                t.send('/quit\r'); self.assertEqual(t.finish(), 0)
            finally:
                t.close()
                if daemon is not None:
                    daemon.terminate()
                    daemon.communicate(timeout=8)

    def test_tui_explains_job_waiting_for_original_parent_policy(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-queue-policy-wait-', dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'; root.mkdir()
            queue = Path(tmp) / 'queue'
            first = Path(tmp) / 'first.json'; first.write_text(json.dumps([{'role':'assistant','content':'first'}]))
            second = Path(tmp) / 'second.json'; second.write_text(json.dumps([{'role':'assistant','content':'second'}]))
            t = Terminal(root, first, ('--queue', str(queue), '--no-queue-autostart', '--model', 'fixture'))
            daemon = None
            try:
                t.wait('| C:')
                t.send('/queue --id policy-wait Keep this for the matching parent.\r')
                t.wait('ジョブ policy-wait を投入しました')
                t.send('/jobs\r'); t.wait('policy-wait  ·  queued')
                daemon = subprocess.Popen([str(BIN), '--daemon', str(queue), '--root', str(root), '--model', 'fixture',
                    '--fixture', str(second)], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                    env={'PATH': '', 'HOME': tmp})
                mark = len(t.data)
                t.wait('実行親の設定待ち', mark)
                mark = len(t.data)
                t.send('\r'); t.wait('このジョブは投入時の親設定に結び付いています', mark)
                self.assertEqual(json.loads((queue / '.hrns/queue.record').read_text())['jobs'][0]['status'],
                    'queued')
                mark = len(t.data)
                t.send('\x1b'); t.wait('常時稼働ジョブ', mark)
                mark = len(t.data)
                t.send('\x1b'); t.wait('| C:', mark)
                t.send('/quit\r'); self.assertEqual(t.finish(), 0)
            finally:
                t.close()
                if daemon is not None:
                    daemon.terminate(); daemon.communicate(timeout=8)

    def test_tui_model_switch_binds_queued_job_to_selected_parent(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-model-queue-', dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'; root.mkdir()
            queue = Path(tmp) / 'queue'
            fixture = Path(tmp) / 'fixture.json'
            fixture.write_text(json.dumps([{'role':'assistant','content':'Selected parent completed.'}]))
            config = Path(tmp) / 'config.json'
            config.write_text(json.dumps({'model':'base-model','elastic':{'models':['alternate-model']}}))
            t = Terminal(root, fixture, ('--config',str(config),'--queue',str(queue),
                '--no-queue-autostart'))
            daemon = None
            try:
                t.wait('| C:')
                t.send('/model alternate-model:low\r'); t.wait('モデルを alternate-model に切り替えました')
                t.send('/queue --id selected-model Use the selected parent.\r')
                t.wait('ジョブ selected-model を投入しました')
                daemon = subprocess.Popen([str(BIN),'--daemon',str(queue),'--root',str(root),
                    '--config',str(config),'--model','alternate-model','--effort','low','--fixture',str(fixture)],
                    stdout=subprocess.PIPE,stderr=subprocess.PIPE,env={'PATH':'','HOME':tmp})
                record = queue / '.hrns/queue.record'
                deadline = time.monotonic() + 10
                while time.monotonic() < deadline:
                    state = json.loads(record.read_text())
                    if state['jobs'][0]['status'] == 'returned': break
                    if daemon.poll() is not None: self.fail('selected parent exited early')
                    time.sleep(.05)
                else: self.fail('selected parent did not claim queued job')
                self.assertEqual(state['jobs'][0]['response'], 'Selected parent completed.')
                t.send('/quit\r'); self.assertEqual(t.finish(),0)
            finally:
                t.close()
                if daemon is not None:
                    daemon.terminate(); daemon.communicate(timeout=8)

    def test_tui_cancels_queued_job_from_jobs_view(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-queue-cancel-', dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'; root.mkdir()
            queue = Path(tmp) / 'queue'
            t = Terminal(root, None, ('--queue', str(queue), '--no-queue-autostart'))
            try:
                t.wait('| C:')
                t.send('/queue --id cancel-me Do this later.\r')
                t.wait('ジョブ cancel-me を投入しました')
                mark = len(t.data)
                t.send('/jobs\r'); t.wait('常時稼働ジョブ', mark)
                mark = len(t.data)
                t.send('c'); t.wait('cancelled', mark)
                record = json.loads((queue / '.hrns/queue.record').read_text())
                job = next(job for job in record['jobs'] if job['id'] == 'cancel-me')
                self.assertEqual(job['status'], 'cancelled')
                self.assertIsNotNone(job['ended_at'])
                mark = len(t.data)
                t.send('\x1b'); t.wait('| C:', mark)
                t.send('/quit\r'); self.assertEqual(t.finish(), 0)
            finally: t.close()

    def test_tui_requests_running_job_stop_without_claiming_undo(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-running-stop-', dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'; root.mkdir()
            queue = Path(tmp) / 'queue'
            fixture = Path(tmp) / 'slow.json'
            fixture.write_text(json.dumps([{'role': 'assistant', 'tool_calls': [{
                'id': 'slow-command', 'type': 'function', 'function': {'name': 'exec',
                    'arguments': json.dumps(argv_command(['/bin/sh', '-c',
                        'printf started > started; /bin/sleep 8; printf finished > finished']))}}]},
                {'role': 'assistant', 'content': 'Command returned.'}]))
            t = Terminal(root, fixture, ('--queue', str(queue), '--no-queue-autostart', '--model', 'fixture'))
            daemon = None
            try:
                t.wait('| C:')
                t.send('/queue --id stop-running Run the long command.\r')
                t.wait('ジョブ stop-running を投入しました')
                daemon = subprocess.Popen([str(BIN), '--daemon', str(queue), '--root', str(root), '--model', 'fixture',
                    '--fixture', str(fixture), '--daemon-wakes', '1'],
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                    env={'PATH': '', 'HOME': tmp})
                deadline = time.monotonic() + 8
                while not (root / 'started').exists() and time.monotonic() < deadline:
                    if daemon.poll() is not None: self.fail('daemon exited before command')
                    time.sleep(.03)
                self.assertTrue((root / 'started').exists())
                mark = len(t.data)
                t.send('/jobs\r'); t.wait('常時稼働ジョブ', mark)
                mark = len(t.data)
                t.send('c'); t.wait('stopping', mark)
                mark = len(t.data)
                deadline = time.monotonic() + 12
                record = queue / '.hrns/queue.record'
                while time.monotonic() < deadline:
                    job = json.loads(record.read_text())['jobs'][0]
                    if job['status'] != 'running': break
                    time.sleep(.05)
                self.assertEqual(job['status'], 'cancelled', job)
                self.assertTrue(job['effects_may_have_occurred'])
                self.assertFalse((root / 'finished').exists())
                t.wait('cancelled', mark)
                mark = len(t.data)
                t.send('\x1b'); t.wait('| C:', mark)
                t.send('/quit\r'); self.assertEqual(t.finish(), 0)
            finally:
                t.close()
                if daemon is not None:
                    if daemon.poll() is None: daemon.terminate()
                    daemon.communicate(timeout=10)

    def test_tool_history_and_jobs_open_while_worker_runs(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-live-views-', dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'; root.mkdir()
            queue = Path(tmp) / 'queue'
            fixture = Path(tmp) / 'fixture.json'
            fixture.write_text(json.dumps([{'role': 'assistant', 'tool_calls': [
                {'id': 'slow-command', 'type': 'function', 'function': {'name': 'exec',
                    'arguments': json.dumps(argv_command(['/bin/sh', '-c',
                        'printf started > started; /bin/sleep 4; printf finished > finished']))}}]},
                {'role': 'assistant', 'content': 'Both commands finished.'}]))
            t = Terminal(root, fixture, ('--queue', str(queue), '--no-queue-autostart'))
            try:
                t.wait('| C:')
                mark = len(t.data)
                t.send('Run second command.\r')
                t.wait('▶ exec', mark)
                deadline = time.monotonic() + 5
                while not (root / 'started').exists() and time.monotonic() < deadline: time.sleep(.02)
                self.assertTrue((root / 'started').exists(), (root / '.hrns/main.jsonl').read_text())
                mark = len(t.data)
                t.send('/tools\r'); t.wait('ツール履歴', mark)
                self.assertFalse((root / 'finished').exists())
                mark = len(t.data)
                t.send('\x1b'); t.wait('| C:', mark)
                mark = len(t.data)
                t.send('/jobs\r'); t.wait('常時稼働ジョブ', mark)
                self.assertFalse((root / 'finished').exists())
                t.send('\x1b'); t.wait('Both commands finished.', seconds=10)
                self.assertEqual((root / 'finished').read_text(), 'finished')
                t.send('/quit\r'); self.assertEqual(t.finish(), 0)
            finally: t.close()

    def test_pipeline_step_status_is_visible(self):
        with tempfile.TemporaryDirectory(prefix="hrns-tui-pipeline-") as tmp:
            root = Path(tmp) / "workspace"
            root.mkdir()
            (root / "pipeline.json").write_text(json.dumps({"id":"test", "output_prefix":"runs",
                "steps":[{"id":"one", "objective":"Finish", "limits":{"max_requests":1}}]}))
            def call(name, args):
                return {"role":"assistant", "tool_calls":[{"id":name,"type":"function",
                    "function":{"name":name,"arguments":json.dumps(args)}}]}
            fixture = Path(tmp) / "fixture.json"
            fixture.write_text(json.dumps([
                call("run_pipeline", {"specification":"pipeline.json"}),
                call("finish", {"status":"completed","reason_code":"done","summary":"done","handoff":"done","changed_paths":[]}),
                {"role":"assistant", "content":"done"}]))
            t = Terminal(root, fixture, ("run pipeline",), extensions='+builder,+pipeline')
            try:
                t.wait("工程 one: running")
                t.wait("工程 one: completed")
                t.wait("終了 0")
                t.send("/quit\r")
                self.assertEqual(t.finish(), 0)
                self.assertTrue(json.loads(t.restored.read_text()))
                report = json.loads((root / "runs/test-main-1/report.json").read_text())
                self.assertEqual(report["status"], "completed")
            finally:
                t.close()

    def test_generated_harness_progress_is_visible(self):
        with tempfile.TemporaryDirectory(prefix="hrns-tui-builder-") as tmp:
            root = Path(tmp) / "workspace"
            root.mkdir()
            (root / "spec.json").write_text(json.dumps({"objective":"Make output", "rounds":1,
                "output_prefix":"training", "child_max_requests":2,
                "cases":[{"objective":"Call produce then finish", "outputs":[{"path":"out.txt","expected":"ok"}]}]}))
            def call(name, args):
                return {"role":"assistant", "tool_calls":[{"id":name,"type":"function",
                    "function":{"name":name,"arguments":json.dumps(args)}}]}
            source = "hrns.tool{name='produce',description='Write',parameters=hrns.object({},{}),run=function() host.write('out.txt','ok');return 'saved' end}"
            fixture = Path(tmp) / "fixture.json"
            fixture.write_text(json.dumps([
                call("build_harness", {"specification":"spec.json"}),
                {"role":"assistant", "content":"```lua\n"+source+"\n```"},
                call("produce", {}),
                call("finish", {"status":"completed","reason_code":"done","summary":"saved","handoff":"saved","changed_paths":["out.txt"]}),
                {"role":"assistant", "content":"done"}]))
            t = Terminal(root, fixture, ("build",), extensions='+builder,+pipeline')
            try:
                t.wait("Lua候補 1: 生成中")
                t.wait("Lua候補 1: 子で検証中")
                t.wait("training · Lua候補 1: 合格 (1/1)")
                t.wait("終了 0")
                t.send("/quit\r")
                self.assertEqual(t.finish(), 0)
                self.assertTrue(json.loads(t.restored.read_text()))
            finally:
                t.close()

    def test_ordinary_tui_builds_two_plugins_then_queues_dependent_pipeline(self):
        from test_native_web import call, finish
        with tempfile.TemporaryDirectory(prefix='hrns-tui-two-builders-',dir='/tmp') as tmp:
            root=Path(tmp)/'workspace';root.mkdir()
            (root/'seed-a.txt').write_text('A')
            specs=[
                {'objective':'Create produce_a to write A to a.txt.','rounds':1,
                 'output_prefix':'training-a','child_max_requests':2,
                 'cases':[{'objective':'Use produce_a and finish.',
                           'outputs':[{'path':'a.txt','expected':'A'}]}]},
                {'objective':'Create produce_b to read a.txt and write A-B to b.txt.','rounds':1,
                 'output_prefix':'training-b','child_max_requests':2,
                 'cases':[{'objective':'Use produce_b and finish.',
                           'inputs':[{'from':'seed-a.txt','to':'a.txt'}],
                           'outputs':[{'path':'b.txt','expected':'A-B'}]}]},
            ]
            for i,spec in enumerate(specs,1):
                (root/f'builder-{i}.json').write_text(json.dumps(spec))
            pipeline={'id':'two-generated','output_prefix':'runs','steps':[
                {'id':'one','objective':'Use produce_a and finish.','preset':'minimum',
                 'plugins':['training-a/main-1/best.lua'],
                 'memory':['Parent selected: produce the first artifact.'],'outputs':['a.txt']},
                {'id':'two','after':['one'],'objective':'Use produce_b and finish.','preset':'minimum',
                 'model':'gpt-6.1-luna','memory':['Parent selected: consume the declared first artifact.'],
                 'plugins':['training-b/main-2/best.lua'],
                 'inputs':[{'step':'one','from':'a.txt','to':'a.txt'}],'outputs':['b.txt']}]}
            (root/'pipeline.json').write_text(json.dumps(pipeline))
            source_a="hrns.tool{name='produce_a',description='Produce A',parameters=hrns.object({},{}),run=function() host.write('a.txt','A');return 'saved' end}"
            source_b="hrns.tool{name='produce_b',description='Produce B',parameters=hrns.object({},{}),run=function() host.write('b.txt',host.read('a.txt')..'-B');return 'saved' end}"
            fixture=Path(tmp)/'fixture.json'
            fixture.write_text(json.dumps([
                call('build_harness',{'specification':'builder-1.json'}),
                {'role':'assistant','content':'```lua\n'+source_a+'\n```'},call('produce_a',{}),finish(['a.txt']),
                call('build_harness',{'specification':'builder-2.json'}),
                {'role':'assistant','content':'```lua\n'+source_b+'\n```'},call('produce_b',{}),finish(['b.txt']),
                call('queue_pipeline',{'specification':'pipeline.json','id':'two-generated'}),
                call('exec',argv_command(['/bin/sleep','3'])),
                {'role':'assistant','content':'Queued the dependent pipeline.'}]))
            config=Path(tmp)/'config.json'
            config.write_text(json.dumps({'model':'gpt-6.1-sol','max_requests':24,'max_subagents':4,'max_retries':0,
                'elastic':{'models':['gpt-6.1-luna']}}))
            t=Terminal(root,fixture,('--config',str(config)), extensions='+builder,+pipeline', queue=True)
            daemon_pid=None
            try:
                t.wait('| C:')
                t.send('Build both saved tools, then queue their dependent pipeline.\r')
                queue=t.default_queue
                record=queue/'.hrns/queue.record'
                deadline=time.monotonic()+20
                while time.monotonic()<deadline:
                    if record.exists():
                        state=json.loads(record.read_text())
                        job=next((row for row in state['jobs'] if row['id']=='two-generated'),None)
                        if job:break
                    if select.select([t.master],[],[],.05)[0]:t.data+=os.read(t.master,65536)
                else:self.fail('generated pipeline was not queued')
                self.assertEqual(job['status'],'queued',job)
                self.assertEqual(json.loads((root/job['pipeline_start']['path']).read_text()),pipeline)
                fixture.write_text(json.dumps([call('produce_a',{}),finish(['a.txt']),
                    call('produce_b',{}),finish(['b.txt'])]))
                deadline=time.monotonic()+30
                while time.monotonic()<deadline:
                    state=json.loads(record.read_text())
                    job=next(row for row in state['jobs'] if row['id']=='two-generated')
                    if job['status'] in ('returned','failed','unknown'):break
                    if select.select([t.master],[],[],.05)[0]:t.data+=os.read(t.master,65536)
                else:self.fail('queued generated pipeline did not finish')
                daemon_pid=job['owner_pid']
                self.assertEqual(job['status'],'returned',job)
                self.assertEqual(job['pipeline_outcome'],'completed')
                fixture.write_text(json.dumps([{'role':'assistant','content':'Both generated plugins ran in the pipeline.'}]))
                t.wait('Both generated plugins ran in the pipeline.',seconds=12)
                # The final text can be visible before the worker commits its done event.
                deadline = time.monotonic() + 5
                while True:
                    rows=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
                    if sum(row.get('type') == 'done' for row in rows) >= 2 or time.monotonic() >= deadline:
                        break
                    time.sleep(0.05)
                self.assertEqual([row.get('name') for row in rows if row.get('type')=='tool_start'
                    and row.get('name') in ('build_harness','queue_pipeline')],
                    ['build_harness','build_harness','queue_pipeline'])
                self.assertEqual(sum(row.get('type')=='done' for row in rows),2)
                self.assertEqual(sum(row.get('type')=='tui_queue_followup_start' for row in rows),1)
                self.assertTrue((root/'training-b/main-2/report.json').exists(),
                    [(row.get('type'),row.get('name'),row.get('result','')[:160]) for row in rows])
                for i,prefix in enumerate(('training-a','training-b'),1):
                    report=json.loads((root/prefix/f'main-{i}'/'report.json').read_text())
                    self.assertTrue(report['accepted'],(i,report))
                    self.assertEqual(report['rounds'][0]['passed'],1)
                self.assertEqual(len(job['pipeline_reports']),1)
                report=json.loads((root/job['pipeline_reports'][0]).read_text())
                self.assertEqual(report['status'],'completed')
                self.assertEqual((root/report['run']/'two'/'output-1').read_text(),'A-B')
                for i,(step,prefix) in enumerate(zip(report['steps'],('training-a','training-b')),1):
                    self.assertEqual(step['deployment']['plugins'][0]['sha256'],
                        hashlib.sha256((root/prefix/f'main-{i}'/'best.lua').read_bytes()).hexdigest())
                self.assertEqual(report['steps'][0]['deployment']['requested_model'],'gpt-6.1-sol')
                self.assertEqual(report['steps'][1]['deployment']['requested_model'],'gpt-6.1-luna')
                self.assertEqual(report['steps'][0]['model_receipt']['requested_models'],['gpt-6.1-sol']*2)
                self.assertEqual(report['steps'][1]['model_receipt']['requested_models'],['gpt-6.1-luna']*2)
                self.assertTrue(all(step['model_receipt']['requested_models_complete']
                    for step in report['steps']))
                detail_start=len(t.data)
                t.send('/job two-generated\r')
                t.wait('v stages',start=detail_start)
                summary_start=len(t.data)
                t.send('v')
                t.wait('パイプライン two-generated',start=summary_start)
                t.wait('requests /',start=summary_start)
                return_start=len(t.data)
                t.send('\x1b')
                t.wait('v stages',start=return_start)
                conversation_start=len(t.data)
                t.send('\x1b')
                t.wait('| C:',start=conversation_start)
                t.send('/quit\r');self.assertEqual(t.finish(),0)
                self.assertTrue(json.loads(t.restored.read_text()))
            finally:
                t.close()
                if daemon_pid is not None:
                    stop_test_daemon(daemon_pid)

    def test_tui_queued_pipeline_sends_parent_memory_to_selected_model(self):
        from test_native_web import call, finish
        marker='PARENT_MEMORY_MARKER_7b4a'
        received=[]
        counts={'local-default':0,'local-selected':0}
        lock=threading.Lock()
        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                body=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                model=body.get('model')
                with lock:
                    received.append(body)
                    counts[model]=counts.get(model,0)+1
                    number=counts[model]
                if model=='local-default' and number==1:
                    reply=call('queue_pipeline',{'specification':'pipeline.json','id':'memory-route'})
                elif model=='local-selected' and number==1:
                    reply=call('write',{'path':'out.txt','content':'ok'})
                elif model=='local-selected' and number==2:
                    reply=finish(['out.txt'])
                else:
                    reply={'choices':[{'message':{'role':'assistant','content':'Observed queued result.'},
                        'finish_reason':'stop'}],'usage':{'total_tokens':1}}
                payload=json.dumps(reply).encode()
                self.send_response(200)
                self.send_header('Content-Type','application/json')
                self.send_header('Content-Length',str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
            def log_message(self,*args):pass
        server=http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            with tempfile.TemporaryDirectory(prefix='hrns-tui-memory-route-',dir='/tmp') as tmp:
                root=Path(tmp)/'workspace';root.mkdir()
                (root/'pipeline.json').write_text(json.dumps({'id':'memory-route','output_prefix':'runs',
                    'steps':[{'id':'produce','objective':'Write out.txt then finish.',
                        'preset':'minimum','model':'local-selected','memory':[marker],
                        'outputs':['out.txt']}]}))
                config=Path(tmp)/'config.json'
                config.write_text(json.dumps({'model':'local-default',
                    'base_url':f'http://127.0.0.1:{server.server_port}/v1',
                    'elastic':{'models':['local-selected']},'max_requests':12,'max_subagents':2}))
                t=Terminal(root,None,('--config',str(config)), extensions='+pipeline', queue=True)
                try:
                    t.wait('| C:');t.send('Queue the saved pipeline.\r')
                    record=t.default_queue/'.hrns/queue.record'
                    deadline=time.monotonic()+25
                    while time.monotonic()<deadline:
                        if record.exists():
                            state=json.loads(record.read_text())
                            job=next((row for row in state['jobs'] if row['id']=='memory-route'),None)
                            if job and job['status'] in ('returned','failed','unknown'):break
                        if select.select([t.master],[],[],.05)[0]:t.data+=os.read(t.master,65536)
                    else:self.fail('selected-model pipeline did not finish')
                    self.assertEqual(job['status'],'returned',job)
                    report=json.loads((root/job['pipeline_reports'][0]).read_text())
                    self.assertEqual(report['status'],'completed',report)
                    self.assertEqual(report['steps'][0]['deployment']['requested_model'],'local-selected')
                    self.assertEqual(report['steps'][0]['model_receipt']['requested_models'],
                        ['local-selected','local-selected'])
                    with lock:
                        child_requests=[row for row in received if row.get('model')=='local-selected']
                    self.assertEqual(len(child_requests),2)
                    user_payloads=[]
                    for request in child_requests:
                        for message in request.get('messages',[]):
                            if message.get('role')=='user' and isinstance(message.get('content'),str):
                                try:user_payloads.append(json.loads(message['content']))
                                except json.JSONDecodeError:pass
                    self.assertTrue(any(marker in payload.get('parent_memory',[])
                        for payload in user_payloads),user_payloads)
                    self.assertEqual((root/report['steps'][0]['manifest']['out.txt']['path']).read_text(),'ok')
                    t.send('/quit\r');self.assertEqual(t.finish(),0)
                finally:t.close()
        finally:
            server.shutdown();thread.join();server.server_close()

    def test_ctrl_c_closes_jobs_view_then_stops_foreground_without_cancelling_job(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-overlay-interrupt-',dir='/tmp') as tmp:
            root=Path(tmp)/'workspace';root.mkdir()
            queue=Path(tmp)/'queue'
            fixture=Path(tmp)/'fixture.json'
            fixture.write_text(json.dumps([{'role':'assistant','tool_calls':[{
                'id':'slow','type':'function','function':{'name':'exec',
                    'arguments':json.dumps(argv_command(['/bin/sleep','10']))}}]},
                {'role':'assistant','content':'done'}]))
            t=Terminal(root,fixture,('--queue',str(queue),'--no-queue-autostart'))
            try:
                t.wait('| C:')
                t.send('/queue --id later Do this later.\r')
                t.wait('ジョブ later を投入しました')
                t.send('run\r')
                t.wait('▶ exec')
                mark=len(t.data)
                t.send('/jobs\r');t.wait('常時稼働ジョブ',mark)
                # Since fab805a1d Ctrl+C closes a list like Esc; the worker keeps running.
                t.send('\x03');time.sleep(.5)
                events=root/'.hrns/main.jsonl'
                self.assertFalse(any(json.loads(line).get('type')=='tui_worker_exit'
                                     for line in events.read_text().splitlines()))
                t.send('\x03')
                deadline=time.monotonic()+8
                while time.monotonic()<deadline:
                    rows=[json.loads(line) for line in events.read_text().splitlines()] if events.exists() else []
                    exits=[row for row in rows if row.get('type')=='tui_worker_exit']
                    if exits:break
                    if select.select([t.master],[],[],.05)[0]:
                        t.data += os.read(t.master,65536)
                else:self.fail('Ctrl+C did not stop the foreground worker')
                self.assertIs(exits[-1]['interrupted'],True)
                self.assertIsNone(t.process.poll())
                state=json.loads((queue/'.hrns/queue.record').read_text())
                self.assertEqual(state['jobs'][0]['status'],'queued')
                t.send('\x03')
                self.assertEqual(t.finish(),0)
                self.assertTrue(json.loads(t.restored.read_text()))
            finally:t.close()
