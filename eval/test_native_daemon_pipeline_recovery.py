"""Actual native daemon death/restart; fixed child responses, no real inference."""
import json
import socket
import struct
import subprocess
import threading
import time
import unittest

import test_native_daemon as daemon
from test_native_web import call, finish


class DaemonPipelineRecoveryTests(unittest.TestCase):
    setUp=daemon.NativeDaemonTests.setUp
    stop_all=daemon.NativeDaemonTests.stop_all
    enqueue=daemon.NativeDaemonTests.enqueue
    state=daemon.NativeDaemonTests.state
    until=daemon.NativeDaemonTests.until
    launch=daemon.NativeDaemonTests.launch
    result=daemon.NativeDaemonTests.result
    def test_docker_preflight_failure_reaches_child_and_pipeline_without_unknown(self):
        tools=self.base/'tools';tools.mkdir()
        docker=tools/'docker-fixture'
        docker.write_text('#!/bin/sh\n'
            'if [ "$1" = context ]; then printf "unix:///var/run/docker.sock\\n"; exit 0; fi\n'
            'if [ "$1" = --host ]; then shift 2; fi\n'
            'if [ "$1" = info ]; then exit 1; fi\n'
            'printf "%s\\n" "$1" > "'+str(tools/'unexpected')+'"\nexit 99\n')
        docker.chmod(0o700)
        image='sha256:'+'a'*64
        config=self.base/'config.json'
        config.write_text(json.dumps(dict(docker=dict(program=str(docker),images=[image]),
            max_requests=12,max_total_tokens=50000,command_timeout_secs=15)))
        (self.root/'pipeline.json').write_text(json.dumps(dict(id='preflight',output_prefix='runs',steps=[
            dict(id='one',objective='Run the command once; on failure finish partial.',preset='minimum',
                image=image,plugins=[],outputs=[])])))
        partial=call('finish',dict(status='partial',reason_code='tool_failed',
            summary='Docker preflight failed; command not started.',handoff='No command effect.',changed_paths=[]))
        failed={'role':'assistant','content':'Pipeline stopped at the first child; inspect its failed report.'}
        self.fixture.write_text(json.dumps([call('run_pipeline',{'specification':'pipeline.json'}),
            call('exec',{'argv':['/bin/true']}),partial,failed]))
        self.assertEqual(self.enqueue('preflight','Run the pipeline.').returncode,0)
        parent=self.launch(['--config',str(config),'--allow-exec','--daemon-wakes','1'])
        _,stderr=parent.communicate(timeout=35)
        self.assertEqual(parent.returncode,0,stderr)
        job=self.result('preflight')
        self.assertEqual(len(job['pipeline_reports']),1)
        report=json.loads((self.root/job['pipeline_reports'][0]).read_text())
        self.assertEqual(job['status'],'returned',job)
        self.assertEqual(report['status'],'failed',report)
        self.assertEqual(report['steps'][0]['status'],'partial',report)
        self.assertFalse((tools/'unexpected').exists())
        self.assertFalse((self.root/'.hrns/native-executor.record').exists())

    def test_first_report_write_is_recovered_after_owner_kill(self):
        self.enqueue('source','Run the pipeline.').check_returncode()
        (self.root/'child.lua').write_text("hrns.tool{name='child',description='Write',parameters=hrns.object({},{}),run=function() host.write('done.txt','once');return 'saved' end}")
        (self.root/'pipeline.json').write_text(json.dumps(dict(id='first-write',output_prefix='runs',steps=[
            dict(id='one',objective='Use child.',preset='minimum',plugins=['child.lua'],outputs=['done.txt'])])))
        endpoint=self.base/'executor.sock'
        listener=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
        listener.bind(str(endpoint));listener.listen(1);listener.settimeout(15)
        self.addCleanup(listener.close)
        reached=threading.Event();errors=[]
        def barrier():
            try:
                connection,_=listener.accept()
                with connection:
                    connection.settimeout(20)
                    def exact(size):
                        data=b''
                        while len(data)<size:
                            part=connection.recv(size-len(data))
                            if not part:raise RuntimeError('executor request truncated')
                            data+=part
                        return data
                    length=struct.unpack('>I',exact(4))[0]
                    request=json.loads(exact(length))
                    if request['argv']!=['test-barrier']:raise RuntimeError('unexpected command')
                    reached.set()
                    connection.recv(1)
            except Exception as error:errors.append(type(error).__name__)
        thread=threading.Thread(target=barrier,daemon=True);thread.start()
        config=self.base/'config.json'
        config.write_text(json.dumps(dict(executor_socket=str(endpoint),max_requests=8,command_timeout_secs=30)))
        plugin=self.base/'first-write-barrier.lua'
        plugin.write_text("local armed=false;hrns.on('before_request',function() if armed then return end;armed=true;local record=host.record_pipeline;host.record_pipeline=function(path) host.exec({'test-barrier'},30);return record(path) end end)")
        self.fixture.write_text(json.dumps([call('run_pipeline',{'specification':'pipeline.json'}),call('child',{}),finish()]))
        first=self.launch(['--config',str(config),'--plugin',str(plugin),'--allow-exec'])
        self.until(lambda: reached.is_set(),seconds=20)
        self.assertEqual(errors,[])
        source=self.state()['jobs'][0]
        self.assertEqual(source['status'],'running')
        self.assertNotIn('pipeline_reports',source)
        self.assertEqual(len(source['pipeline_intents']),1)
        path=source['pipeline_intents'][0]
        self.assertEqual(json.loads((self.root/path).read_text())['steps'][0]['status'],'pending')
        first.kill();first.communicate(timeout=8)
        thread.join(timeout=3);self.assertFalse(thread.is_alive());self.assertEqual(errors,[])
        self.fixture.write_text(json.dumps([call('child',{}),finish()]))
        second=self.launch(['--config',str(config),'--allow-exec'])
        self.until(lambda: len(self.state()['jobs'])==2 and self.state()['jobs'][1]['status']=='returned',seconds=25)
        jobs=self.state()['jobs']
        self.assertEqual(jobs[0]['status'],'unknown')
        self.assertEqual(jobs[0]['pipeline_reports'],[path])
        self.assertEqual(jobs[1]['pipeline_resume'],path)
        self.assertEqual(jobs[1]['pipeline_outcome'],'completed')
        self.assertEqual((self.root/path).parent.joinpath('one/output-1').read_text(),'once')
        second.terminate();second.communicate(timeout=8)

    def exercise_pipeline_recovery(self, changed=False, repeat_crash=False, request_ceiling=None):
        self.enqueue('source', 'Execute the prepared pipeline once.').check_returncode()
        (self.root/'seed.txt').write_text('seed')
        (self.root/'first.lua').write_text("hrns.tool{name='first',description='First',parameters=hrns.object({},{}),run=function() host.write('one.txt',host.read('input.txt'));return 'saved' end}")
        (self.root/'second.lua').write_text("hrns.tool{name='second',description='Second',parameters=hrns.object({},{}),run=function() host.write('two.txt',host.read('input.txt')..' continued');return 'saved' end}")
        specification=dict(id='wake',output_prefix='runs',steps=[
            dict(id='one',objective='Use first then finish.',preset='minimum',plugins=['first.lua'],inputs=[{'from':'seed.txt','to':'input.txt'}],outputs=['one.txt']),
            dict(id='two',objective='Use second then finish.',preset='minimum',plugins=['second.lua'],after=['one'],inputs=[{'step':'one','from':'one.txt','to':'input.txt'}],outputs=['two.txt'])])
        if repeat_crash:
            (self.root/'third.lua').write_text("hrns.tool{name='third',description='Third',parameters=hrns.object({},{}),run=function() host.write('three.txt',host.read('input.txt')..' again');return 'saved' end}")
            specification['steps'].append(dict(id='three',objective='Use third then finish.',preset='minimum',plugins=['third.lua'],after=['two'],inputs=[{'step':'two','from':'two.txt','to':'input.txt'}],outputs=['three.txt']))
        (self.root/'pipeline.json').write_text(json.dumps(specification))
        listener=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
        endpoint=self.base/'executor.sock';listener.bind(str(endpoint));listener.listen(1)
        listener.settimeout(15);self.addCleanup(listener.close)
        reached=threading.Event();errors=[];checkpoints=[]
        def barrier():
            try:
                for _ in range(2 if repeat_crash else 1):
                    connection,_=listener.accept()
                    with connection:
                        connection.settimeout(20)
                        def exact(size):
                            data=b''
                            while len(data)<size:
                                chunk=connection.recv(size-len(data))
                                if not chunk:raise RuntimeError('executor request truncated')
                                data+=chunk
                            return data
                        length=struct.unpack('>I',exact(4))[0]
                        request=json.loads(exact(length))
                        if request['argv']!=['test-barrier']:raise RuntimeError('unexpected command')
                        checkpoints.append(True);reached.set()
                        connection.recv(1)  # EOF after test-owned daemon SIGKILL; no command executes.
            except Exception as error:errors.append(type(error).__name__)
        thread=threading.Thread(target=barrier,daemon=True);thread.start()
        config=self.base/'config.json'
        configuration=dict(executor_socket=str(endpoint),max_requests=8,command_timeout_secs=30)
        if request_ceiling is not None:configuration['daemon_max_requests']=request_ceiling
        config.write_text(json.dumps(configuration))
        plugin=self.base/'barrier.lua'
        condition="(e.step=='one' or e.step=='two')" if repeat_crash else "e.step=='one'"
        plugin.write_text("hrns.on('pipeline_step',function(e) if "+condition+" and e.status=='completed' then host.exec({'test-barrier'},30) end end)")
        extra=['--config',str(config),'--plugin',str(plugin),'--allow-exec']
        self.fixture.write_text(json.dumps([call('run_pipeline',{'specification':'pipeline.json'}),call('first',{}),finish()]))
        first=self.launch(extra)
        self.until(lambda: reached.is_set(),seconds=20)
        self.assertEqual(errors,[])
        source=self.state()['jobs'][0]
        self.assertEqual(len(source['pipeline_reports']),1)
        report=source['pipeline_reports'][0];path=self.root/report
        self.assertEqual(source['pipeline_intents'],[report])
        original=path.read_bytes();before=json.loads(original)
        self.assertEqual([step['status'] for step in before['steps']],['completed','pending']+(['pending'] if repeat_crash else []))
        first.kill();first.communicate(timeout=8)
        if not repeat_crash:
            thread.join(timeout=3);self.assertFalse(thread.is_alive())
        self.assertEqual(errors,[])
        if changed:(self.root/'seed.txt').write_text('changed')
        # Typed recovery has no parent model turn; only the pending child consumes these.
        self.fixture.write_text(json.dumps([] if changed else [call('second',{}),finish()]))
        second=self.launch(extra)
        if repeat_crash:
            self.until(lambda: len(checkpoints)==2,seconds=20)
            intermediate=path.read_bytes();saved=json.loads(intermediate)
            self.assertEqual([step['status'] for step in saved['steps']],['completed','completed','pending'])
            second.kill();second.communicate(timeout=8);thread.join(timeout=3)
            self.assertFalse(thread.is_alive());self.assertEqual(errors,[])
            if request_ceiling is not None:
                self.fixture.write_text('[]')
                # A single wake is allowed to remain standby while the killed
                # owner's lease is live. Observe natural expiry before testing
                # the budget gate after takeover; do not shorten the grant.
                observed=subprocess.run([str(daemon.BIN),'coordinator-status',str(self.queue),self.state()['workspace_id']],
                    env=self.env,capture_output=True,text=True,timeout=5)
                self.assertEqual(observed.returncode,0,observed.stderr)
                deadline=json.loads(observed.stdout)['deadline_ms']
                self.until(lambda: time.time_ns()//1_000_000>deadline+100,seconds=8)
                for _ in range(2):
                    exhausted=self.launch([*extra,'--daemon-wakes','1'])
                    stdout,stderr=exhausted.communicate(timeout=10)
                    self.assertEqual(exhausted.returncode,0,stderr)
                    state=self.state()
                    self.assertEqual(len(state['jobs']),2)
                    self.assertEqual([job['status'] for job in state['jobs']],['unknown','unknown'])
                    self.assertEqual(state['request_budget']['reserved'],16)
                    self.assertEqual(state['request_budget']['limit'],16)
                    self.assertEqual(state['request_budget']['status'],'exhausted')
                    self.assertEqual(path.read_bytes(),intermediate)
                    self.assertFalse((path.parent/'three/output-1').exists())
                    self.assertFalse(any(e.get('type')=='daemon_job' for e in map(json.loads,stdout.splitlines())))
                    events=[e for e in map(json.loads,stdout.splitlines()) if e.get('type')=='daemon_budget']
                    self.assertEqual(len(events),1 if _==0 else 0)
                status=subprocess.run([str(daemon.BIN),'queue',str(self.queue),'status'],env=self.env,capture_output=True,timeout=10)
                self.assertEqual(status.returncode,0,status.stderr)
                self.assertEqual(json.loads(status.stdout)['request_budget']['reserved'],16)
                return
            self.fixture.write_text(json.dumps([call('third',{}),finish()]))
            second=self.launch(extra)
        expected_jobs=3 if repeat_crash else 2
        def finished():
            jobs=self.state()['jobs']
            return len(jobs)==expected_jobs and jobs[-1]['status']=='returned'
        self.until(finished,seconds=25)
        jobs=self.state()['jobs']
        self.assertEqual(jobs[0]['status'],'unknown')
        self.assertEqual(jobs[0]['prompt'],'Execute the prepared pipeline once.')
        self.assertEqual(jobs[-1]['pipeline_resume'],report)
        summary=json.loads(jobs[-1]['response'])
        self.assertEqual(summary['status'],'blocked' if changed else 'completed')
        self.assertEqual(jobs[-1]['pipeline_outcome'],summary['status'])
        status=subprocess.run([str(daemon.BIN),'queue',str(self.queue),'status'],env=self.env,capture_output=True,timeout=10)
        self.assertEqual(status.returncode,0,status.stderr)
        self.assertEqual(json.loads(status.stdout)['jobs'][-1]['pipeline_outcome'],summary['status'])
        if changed:
            self.assertEqual(path.read_bytes(),original)
            self.assertFalse((path.parent/'two/output-1').exists())
        else:
            after=json.loads(path.read_text())
            self.assertEqual(after['status'],'completed')
            self.assertEqual(after['steps'][0],before['steps'][0])
            self.assertEqual((path.parent/'resume-1-before.json').read_bytes(),original)
            self.assertEqual((path.parent/'two/output-1').read_text(),'seed continued')
            self.assertEqual(after['resumptions'][0]['budget_before']['requests_remaining'],8)
            self.assertEqual(after['steps'][1]['model_receipt']['requests'],2)
            self.assertEqual(jobs[-1]['pipeline_reports'],[report])
            if repeat_crash:
                self.assertEqual(jobs[1]['status'],'unknown')
                self.assertEqual(after['steps'][:2],saved['steps'][:2])
                self.assertEqual((path.parent/'resume-2-before.json').read_bytes(),intermediate)
                self.assertEqual((path.parent/'three/output-1').read_text(),'seed continued again')
                self.assertEqual(len(after['resumptions']),2)
                self.assertEqual(after['resumptions'][1]['budget_before']['requests_remaining'],8)
        second.terminate();stdout,stderr=second.communicate(timeout=8)
        self.assertEqual(second.returncode,0,stderr)
        events=[json.loads(line) for line in stdout.splitlines()]
        self.assertTrue(any(e.get('pipeline_outcome')==summary['status'] for e in events))
        third=self.launch([*extra,'--daemon-wakes','1'])
        third.communicate(timeout=10);self.assertEqual(third.returncode,0)
        self.assertEqual(len(self.state()['jobs']),expected_jobs)
        self.assertEqual(self.state()['jobs'][0]['status'],'unknown')

    def test_typed_resume_paths_are_validated_without_starting_worker(self):
        for index,value in enumerate(['../outside/report.json','/absolute/report.json','runs/.hrns/report.json','runs//report.json','runs/bad\n/report.json',None,4]):
            self.assertNotEqual(self.enqueue('invalid-'+str(index),pipeline_resume=value).returncode,0)
        self.assertEqual(self.enqueue('typed',pipeline_resume='runs/valid/report.json').returncode,0)

    def test_restart_continues_pending_tail_once_without_replaying_original_prompt(self):
        self.exercise_pipeline_recovery()

    def test_changed_input_returns_blocked_without_model_turn_or_repeat(self):
        self.exercise_pipeline_recovery(changed=True)

    def test_second_owner_loss_continues_only_third_step_and_preserves_both_checkpoints(self):
        self.exercise_pipeline_recovery(repeat_crash=True)

    def test_request_ceiling_survives_two_crashes_and_blocks_further_inference(self):
        self.exercise_pipeline_recovery(repeat_crash=True,request_ceiling=16)
