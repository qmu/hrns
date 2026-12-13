import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from test_frontend_memory import FakeWorkspace
from effective_frontend import FILES
from .frontends import CLIENTS, PROMPT, create


def runtime_plan(root):
    files={}
    for name in ['codex','codex_rg','codex_catalog','hrns','claude','opencode']:
        p=root/name;p.write_text('{}');files[name]=str(p)
    modules=root/'pi-modules';modules.mkdir();files['pi_modules']=str(modules)
    return dict(docker='/usr/local/bin/docker',helper_image='sha256:'+'a'*64,**files)


class FrozenFrameFrontends(unittest.TestCase):
    def test_all_five_render_reproduce_and_refuse_changed_setting(self):
        for client in CLIENTS:
            with self.subTest(client=client),tempfile.TemporaryDirectory() as temporary:
                root=Path(temporary);plan=runtime_plan(root)
                capture=root/'capture';capture.mkdir()
                frontend=create(plan,client,FakeWorkspace(),capture,0,capture_only=True)
                config,args=frontend.candidate_args('LOCAL_SYNTHETIC_CAPABILITY')
                bundle=json.loads((capture/'effective-frame-frontend.json').read_text())
                self.assertEqual(bundle['client'],client)
                self.assertTrue(set(FILES[client])<=set(bundle['files']))
                self.assertNotIn('LOCAL_SYNTHETIC_CAPABILITY',json.dumps(bundle))
                for option in ['--memory=1024m','--memory-swap=1024m','--pids-limit=128','--cpus=1','--read-only']:
                    self.assertIn(option,args)
                with self.assertRaisesRegex(ValueError,'capture-only'):frontend.run('LOCAL_SYNTHETIC_CAPABILITY')
                registered=root/'registered';registered.mkdir()
                actual=create(plan,client,FakeWorkspace(),registered,0,expected_bundle=bundle)
                self.assertEqual(actual.candidate_args('DIFFERENT_LOCAL_CAPABILITY')[0],config)
                actual.prompt='changed prompt'
                with self.assertRaisesRegex(ValueError,'prompt'):actual.candidate_args('LOCAL_SYNTHETIC_CAPABILITY')
                changed=root/'changed';changed.mkdir()
                wrong=dict(bundle,configuration_sha256='0'*64)
                with self.assertRaisesRegex(ValueError,'settings differ'):
                    create(plan,client,FakeWorkspace(),changed,0,expected_bundle=wrong).candidate_args('LOCAL_SYNTHETIC_CAPABILITY')

    def test_policy_reaches_each_rendered_native_configuration(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);plan=runtime_plan(root)
            for client in CLIENTS:
                directory=root/('render-'+client);directory.mkdir()
                f=create(plan,client,FakeWorkspace(),directory,0,capture_only=True)
                config,args=f.candidate_args('LOCAL_SYNTHETIC_CAPABILITY')
                if client=='hrns':
                    self.assertEqual((config['max_requests'],config['max_retries'],config['max_total_tokens']),(8,0,557056))
                    self.assertEqual(config['http_timeout_secs'],180)
                elif client=='pi':
                    models=json.loads((directory/'models.json').read_text())
                    self.assertEqual(models['providers']['sustained']['models'][0]['samplingParams']['reasoning'],dict(effort='high'))
                    self.assertFalse(json.loads((directory/'pi-settings.json').read_text())['retry']['enabled'])
                elif client=='opencode':
                    self.assertEqual(config['agents']['build']['steps'],8)
                    self.assertEqual(config['providers']['openai']['models']['claude-sonnet-4-6']['limit'],dict(context=200000,output=4096))
                elif client=='codex':
                    launch=json.loads((directory/'launch.json').read_text())
                    self.assertIn('features.shell_tool=false',launch)
                    self.assertIn('model_reasoning_effort="high"',launch)
                else:
                    launch=json.loads((directory/'launch.json').read_text())
                    self.assertEqual(launch[launch.index('--max-turns')+1],'8')
                    policy=json.loads((directory/'requested-model-policy.json').read_text())
                    self.assertEqual(policy['thinking'],'disabled')

    def test_unregistered_and_resource_weakened_launches_refuse(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);plan=runtime_plan(root);d=root/'candidate';d.mkdir()
            f=create(plan,'hrns',FakeWorkspace(),d,0)
            with self.assertRaisesRegex(ValueError,'settings differ'):f.candidate_args('LOCAL_SYNTHETIC_CAPABILITY')
            from .frontends import HrnsBase
            original=HrnsBase.candidate_args
            def weakened(frontend,token):
                config,args=original(frontend,token);args.remove('--memory=1024m');return config,args
            f=create(plan,'hrns',FakeWorkspace(),d,0,capture_only=True)
            with patch.object(HrnsBase,'candidate_args',weakened):
                with self.assertRaisesRegex(ValueError,'resource option'):f.candidate_args('LOCAL_SYNTHETIC_CAPABILITY')


    def test_duplicated_resource_option_cannot_override_a_correct_one(self):
        from .frontends import HrnsBase
        original=HrnsBase.candidate_args
        def duplicate(frontend,token):
            config,args=original(frontend,token);args.insert(0,'--memory=4096m');return config,args
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);plan=runtime_plan(root);directory=root/'render';directory.mkdir()
            f=create(plan,'hrns',FakeWorkspace(),directory,0,capture_only=True)
            with patch.object(HrnsBase,'candidate_args',duplicate):
                with self.assertRaisesRegex(ValueError,'resource option'):f.candidate_args('LOCAL_SYNTHETIC_CAPABILITY')

    def test_native_lifecycle_does_not_promote_partial_or_error_reports(self):
        from .frontends import HrnsBase,ClaudeBase
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);plan=runtime_plan(root)
            for client,parent,rows,expected in [
                ('hrns',HrnsBase,[{'event':{'type':'done','status':'partial','text':'unfinished'}}],False),
                ('hrns',HrnsBase,[{'event':{'type':'done','status':'completed','text':'report'}}],True),
                ('claude',ClaudeBase,[{'type':'result','is_error':True,'result':'failed'}],False),
                ('claude',ClaudeBase,[{'type':'result','is_error':False,'result':'report'}],True)]:
                directory=root/(client+str(expected));directory.mkdir()
                (directory/'candidate.stdout').write_text('\n'.join(json.dumps(r) for r in rows)+'\n')
                f=create(plan,client,FakeWorkspace(),directory,0)
                with patch.object(parent,'run',return_value={'events':{}}):
                    result=f.run('LOCAL_SYNTHETIC_CAPABILITY')
                self.assertEqual(result['events']['turn_completed'],expected)
                # Completion lifecycle and exact task-marker acceptance are separate.
                self.assertNotEqual(result['events']['final_text'],'FRAME_REPAIR_VERIFIED')

    def test_pi_drops_old_fixed_three_tool_probe_flag(self):
        from .frontends import DelegatedPi
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);plan=runtime_plan(root);directory=root/'render';directory.mkdir()
            (directory/'candidate.stdout').write_text('')
            f=create(plan,'pi',FakeWorkspace(),directory,0)
            with patch.object(DelegatedPi,'run',return_value={'events':{'all_tools_succeeded':False,'turn_completed':True}}):
                result=f.run('LOCAL_SYNTHETIC_CAPABILITY')
            self.assertTrue(result['events']['turn_completed'])
            self.assertNotIn('all_tools_succeeded',result['events'])

    def test_claude_gets_only_the_scoped_caller_capability_and_transport_is_frozen(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);plan=runtime_plan(root);directory=root/'render';directory.mkdir()
            f=create(plan,'claude',FakeWorkspace(),directory,0,capture_only=True)
            _,args=f.candidate_args('LOCAL_NEW_GATEWAY_CAPABILITY')
            self.assertIn('ANTHROPIC_API_KEY=LOCAL_NEW_GATEWAY_CAPABILITY',args)
            self.assertNotIn('ANTHROPIC_API_KEY=synthetic-local-only',args)
            self.assertIn('HRNS_EVAL_INFERENCE_TIMEOUT_MS=190000',args)
            bundle=json.loads((directory/'effective-frame-frontend.json').read_text())
            self.assertEqual(bundle['transport_policy']['loopback_request_timeout_ms'],190000)
            self.assertNotIn('LOCAL_NEW_GATEWAY_CAPABILITY',json.dumps(bundle))
