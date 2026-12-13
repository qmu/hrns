"""Actual native daemon SIGKILL at a builder boundary; scripted model only."""
import json
import socket
import struct
import threading
import unittest

import test_native_daemon as daemon
from test_native_web import call, finish


class NativeBuilderOwnerLossTests(unittest.TestCase):
    setUp = daemon.NativeDaemonTests.setUp
    stop_all = daemon.NativeDaemonTests.stop_all
    enqueue = daemon.NativeDaemonTests.enqueue
    state = daemon.NativeDaemonTests.state
    until = daemon.NativeDaemonTests.until
    launch = daemon.NativeDaemonTests.launch

    def test_first_training_report_write_is_recovered_after_owner_kill(self):
        source="hrns.tool{name='produce',description='Produce',parameters=hrns.object({},{}),run=function() host.write('out.txt','ok');return 'saved' end}"
        (self.root/'spec.json').write_text(json.dumps(dict(objective='Generate produce.',rounds=1,
            output_prefix='training',child_max_requests=2,
            cases=[dict(objective='Use produce and finish.',outputs=[dict(path='out.txt',expected='ok')])])))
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
                    request=json.loads(exact(struct.unpack('>I',exact(4))[0]))
                    if request['argv']!=['builder-barrier']:raise RuntimeError('unexpected command')
                    reached.set();connection.recv(1)
            except Exception as error:errors.append(type(error).__name__)
        thread=threading.Thread(target=barrier,daemon=True);thread.start()
        config=self.base/'config.json'
        config.write_text(json.dumps(dict(executor_socket=str(endpoint),max_requests=5,max_subagents=2,command_timeout_secs=30)))
        plugin=self.base/'first-write-barrier.lua'
        plugin.write_text("local armed=false;hrns.on('before_request',function() if armed then return end;armed=true;local record=host.record_harness;host.record_harness=function(path) host.exec({'builder-barrier'},30);return record(path) end end)")
        self.fixture.write_text(json.dumps([call('build_harness',dict(specification='spec.json')),
            dict(role='assistant',content='```lua\n'+source+'\n```'),call('produce',{}),finish()]))
        self.enqueue('build').check_returncode()
        first=self.launch(['--config',str(config),'--plugin',str(plugin),'--allow-exec'])
        self.until(reached.is_set,seconds=20)
        job=self.state()['jobs'][0]
        self.assertEqual(job['status'],'running')
        self.assertNotIn('harness_reports',job)
        self.assertEqual(len(job['harness_intents']),1)
        path=job['harness_intents'][0]
        self.assertEqual(json.loads((self.root/path).read_text())['rounds'],[])
        first.kill();first.communicate(timeout=8)
        thread.join(timeout=3);self.assertFalse(thread.is_alive());self.assertEqual(errors,[])
        self.fixture.write_text(json.dumps([dict(role='assistant',content='```lua\n'+source+'\n```'),call('produce',{}),finish()]))
        second=self.launch(['--config',str(config),'--allow-exec'])
        self.until(lambda: len(self.state()['jobs'])==2 and self.state()['jobs'][1]['status']=='returned',seconds=25)
        jobs=self.state()['jobs']
        self.assertEqual(jobs[0]['status'],'unknown')
        self.assertEqual(jobs[0]['harness_reports'],[path])
        self.assertEqual(jobs[1]['harness_resume'],path)
        self.assertEqual(jobs[1]['harness_outcome'],'finished',jobs)
        self.assertEqual(json.loads((self.root/path).read_text())['rounds'][0]['status'],'evaluated')
        second.terminate();second.communicate(timeout=8)

    def exercise_owner_loss(self, changed=False, unknown=False, deployment=False, deployment_crash=False):
        source = "hrns.tool{name='produce',description='Produce',parameters=hrns.object({},{}),run=function() host.write('out.txt','ok');return 'saved' end}"
        generation = dict(role='assistant', content='```lua\n'+source+'\n```')
        (self.root/'spec.json').write_text(json.dumps(dict(objective='Generate produce.', rounds=2,
            output_prefix='training', child_max_requests=2,
            cases=[dict(objective='Use produce and finish.', outputs=[dict(path='out.txt', expected='ok')])])))
        if deployment:
            spec=json.loads((self.root/'spec.json').read_text())
            spec['deployment']=dict(specification='deployment.json',step='produce')
            (self.root/'spec.json').write_text(json.dumps(spec))
            (self.root/'deployment.json').write_text(json.dumps(dict(id='deployed',output_prefix='deployments',
                steps=[dict(id='produce',objective='Use produce and finish.',preset='minimum',plugins=[],outputs=['out.txt'])])))
        if deployment_crash:
            document=json.loads((self.root/'deployment.json').read_text())
            (self.root/'tail.lua').write_text("hrns.tool{name='tail',description='Tail',parameters=hrns.object({},{}),run=function() host.write('final.txt',host.read('input.txt')..' tail');return 'saved' end}")
            document['steps'].append(dict(id='tail',objective='Use tail and finish.',preset='minimum',plugins=['tail.lua'],
                after=['produce'],inputs=[dict(step='produce',**{'from':'out.txt'},to='input.txt')],outputs=['final.txt']))
            (self.root/'deployment.json').write_text(json.dumps(document))
        listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        endpoint = self.base/'executor.sock'
        listener.bind(str(endpoint));listener.listen(1);listener.settimeout(20)
        self.addCleanup(listener.close)
        reached = threading.Event()
        errors = []
        checkpoints = []

        def barrier():
            try:
                for _ in range(2 if deployment_crash else 1):
                    connection, _ = listener.accept()
                    with connection:
                        connection.settimeout(25)
                        def exact(size):
                            result = b''
                            while len(result)<size:
                                part=connection.recv(size-len(result))
                                if not part:raise RuntimeError('truncated barrier')
                                result+=part
                            return result
                        request=json.loads(exact(struct.unpack('>I',exact(4))[0]))
                        if request['argv']!=['builder-barrier']:raise RuntimeError('unexpected command')
                        checkpoints.append(True);reached.set()
                        connection.recv(1)
            except Exception as error:
                errors.append(type(error).__name__)

        thread=threading.Thread(target=barrier,daemon=True);thread.start()
        config=self.base/'config.json'
        config.write_text(json.dumps(dict(executor_socket=str(endpoint),max_requests=5,max_subagents=2,command_timeout_secs=30)))
        plugin=self.base/'barrier.lua'
        plugin.write_text("hrns.on('harness_round',function(e) if e.round==1 and e.status=="+json.dumps('evaluating' if unknown else 'evaluated')+" then host.exec({'builder-barrier'},30) end end)")
        if deployment_crash:
            with plugin.open('a') as stream:stream.write("\nhrns.on('pipeline_step',function(e) if e.step=='produce' and e.status=='completed' then host.exec({'builder-barrier'},30) end end)")
        extra=['--config',str(config),'--plugin',str(plugin),'--allow-exec']
        self.fixture.write_text(json.dumps([call('build_harness',dict(specification='spec.json')),
            generation,call('produce',{}),finish()]))
        self.enqueue('build').check_returncode()
        first=self.launch(extra)
        self.until(reached.is_set,seconds=20)
        report=next((self.root/'training').glob('*/report.json'))
        before=report.read_bytes();original=json.loads(before)
        self.assertEqual(original['rounds'][0]['status'],'evaluating' if unknown else 'evaluated')
        first.kill();first.communicate(timeout=8)
        if not deployment_crash:
            thread.join(timeout=3)
            self.assertFalse(thread.is_alive())
        self.assertEqual(errors,[])
        if changed:
            target=(self.root/'deployment.json') if deployment else (report.parent/'round-1/candidate.lua')
            target.write_text('{}' if deployment else '-- changed')
        remaining=[generation,call('produce',{}),finish()]
        if deployment:remaining += [call('produce',{}),finish()]
        self.fixture.write_text(json.dumps([] if changed or unknown else remaining))
        second=self.launch(extra)
        if deployment_crash:
            self.until(lambda: len(checkpoints)==2,seconds=20)
            intermediate=json.loads(report.read_text())
            pipeline_path=self.root/intermediate['deployment']['pipeline_report']
            prefix=json.loads(pipeline_path.read_text())['steps'][0]
            self.assertEqual(prefix['status'],'completed')
            second.kill();second.communicate(timeout=8)
            thread.join(timeout=3);self.assertFalse(thread.is_alive());self.assertEqual(errors,[])
            self.fixture.write_text(json.dumps([call('tail',{}),finish()]))
            third=self.launch(extra)
            self.until(lambda: len(self.state()['jobs'])==4 and self.state()['jobs'][3]['status']=='returned',seconds=25)
            final=json.loads(report.read_text());pipeline=json.loads(pipeline_path.read_text())
            self.assertEqual(final['deployment']['status'],'completed')
            self.assertEqual(pipeline['status'],'completed')
            self.assertEqual(pipeline['steps'][0],prefix)
            self.assertEqual([j['status'] for j in self.state()['jobs']],['unknown','unknown','returned','returned'])
            self.assertEqual(self.state()['jobs'][2]['request_settlement']['main_calls'],2)
            self.assertEqual(self.state()['jobs'][3]['request_settlement']['main_calls'],0)
            self.assertEqual((self.root/pipeline['steps'][1]['manifest']['final.txt']['path']).read_text(),'ok tail')
            third.terminate();_,stderr=third.communicate(timeout=8);self.assertEqual(third.returncode,0,stderr)
            return
        self.until(lambda: len(self.state()['jobs'])==2 and self.state()['jobs'][1]['status']=='returned',seconds=20)
        job=self.state()['jobs'][1]
        self.assertEqual(job['harness_resume'],str(report.relative_to(self.root)))
        self.assertEqual(job['harness_outcome'],'blocked' if changed or unknown else 'finished')
        if changed or unknown:
            self.assertEqual(report.read_bytes(),before)
            self.assertEqual(job['request_settlement']['main_calls'],0)
            self.assertFalse((report.parent/'round-2/candidate.lua').exists())
            return
        after=json.loads(report.read_text())
        self.assertEqual(after['status'],'finished')
        self.assertTrue(after['accepted'])
        self.assertEqual(after['rounds'][0],original['rounds'][0])
        self.assertEqual(len(after['rounds']),2)
        self.assertEqual(after['best']['round'],1)
        self.assertEqual((report.parent/'resume-1-before.json').read_bytes(),before)
        self.assertEqual([j['status'] for j in self.state()['jobs']],['unknown','returned'])
        self.assertEqual(self.state()['jobs'][1]['request_settlement']['main_calls'],5 if deployment else 3)
        if deployment:
            self.assertEqual(after['deployment']['status'],'completed')
            deployed=json.loads((self.root/after['deployment']['pipeline_report']).read_text())
            self.assertEqual(deployed['status'],'completed')
            self.assertEqual(deployed['steps'][0]['plugins'][0]['sha256'],after['rounds'][0]['source_receipt']['sha256'])
            self.assertEqual((self.root/deployed['steps'][0]['manifest']['out.txt']['path']).read_text(),'ok')
        second.terminate();_,stderr=second.communicate(timeout=8)
        self.assertEqual(second.returncode,0,stderr)

    def test_new_owner_automatically_runs_only_the_second_fixed_round(self):
        self.exercise_owner_loss()

    def test_changed_source_returns_blocked_without_inference_or_replay(self):
        self.exercise_owner_loss(changed=True)

    def test_typed_harness_path_rejects_escape_and_ambiguous_resume(self):
        for index,path in enumerate(['../report.json','/x/report.json','x/.hrns/report.json','x//report.json',None,4]):
            self.assertNotEqual(self.enqueue('bad-'+str(index),harness_resume=path).returncode,0)
        self.assertNotEqual(self.enqueue('both',harness_resume='x/report.json',pipeline_resume='y/report.json').returncode,0)
        self.assertEqual(self.enqueue('valid',harness_resume='training/x/report.json').returncode,0)

    def test_interrupted_trial_is_not_replayed_or_sent_to_a_model(self):
        self.exercise_owner_loss(unknown=True)

    def test_recovered_accepted_source_runs_declared_downstream_pipeline(self):
        self.exercise_owner_loss(deployment=True)

    def test_second_owner_loss_continues_deployment_tail_then_reconciles_builder(self):
        self.exercise_owner_loss(deployment=True,deployment_crash=True)

    def test_changed_declared_deployment_blocks_before_any_more_inference(self):
        self.exercise_owner_loss(changed=True,deployment=True)
