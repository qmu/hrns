import json
from pathlib import Path
import tempfile
import unittest
from probe_linux_pi import PiFrontend
from probe_linux_responses import NativeFrontend as HrnsFrontend
from test_frontend_memory import FakeWorkspace


class NativeSettings(unittest.TestCase):
    def setup_frontend(self, root, cls, settings):
        modules=root/'modules';modules.mkdir(exist_ok=True)
        binary=root/'hrns';binary.write_text('synthetic executable placeholder')
        plan=dict(model='claude-sonnet-4-6',helper_image='unused',pi_modules=str(modules),hrns=str(binary),**settings)
        cell=dict(frontend='pi' if cls is PiFrontend else 'hrns',candidate_memory_mib=1024,candidate_pids=128,max_requests=4)
        return cls(plan,cell,FakeWorkspace(),root,0)

    def test_pi_explicit_settings_and_ephemeral_capability(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)
            native=self.setup_frontend(root,PiFrontend,dict(reasoning_effort='high',pi_reasoning_summary=None))
            config,args=native.candidate_args('SYNTHETIC_CAPABILITY_SHOULD_NOT_BE_SAVED')
            self.assertEqual(args[args.index('--thinking')+1],'high')
            raw=(root/'models.json').read_text();provider=json.loads(raw)['providers']['sustained']
            self.assertNotIn('SYNTHETIC_CAPABILITY_SHOULD_NOT_BE_SAVED',raw)
            self.assertEqual(provider['apiKey'],'${HRNS_GATEWAY_TOKEN}')
            self.assertIn('HRNS_GATEWAY_TOKEN=SYNTHETIC_CAPABILITY_SHOULD_NOT_BE_SAVED',args)
            self.assertEqual(provider['models'][0]['samplingParams'],dict(reasoning=dict(effort='high')))

    def test_hrns_explicit_high_omits_unsupported_summary_without_a_wire_rewrite(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)
            native=self.setup_frontend(root,HrnsFrontend,dict(reasoning_effort='high',reasoning_summary=None,verbosity=None))
            config,args=native.candidate_args('synthetic-only')
            self.assertEqual(config['model_options'],dict(reasoning_effort='high'))
            self.assertEqual(json.loads((root/'hrns.json').read_text())['model_options'],config['model_options'])

    def test_pi_no_retry_is_explicit_and_part_of_the_rendered_bundle(self):
        from effective_frontend import rendered_bundle
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)
            native=self.setup_frontend(root,PiFrontend,{})
            native.candidate_args('synthetic-only')
            self.assertFalse((root/'pi-settings.json').exists())
            native=self.setup_frontend(root,PiFrontend,dict(pi_disable_retries=True))
            config,args=native.candidate_args('synthetic-only')
            settings=json.loads((root/'pi-settings.json').read_text())
            self.assertEqual(settings,dict(retry=dict(enabled=False,maxRetries=0,provider=dict(maxRetries=0))))
            (root/'launch.json').write_text('[]');(root/'command.json').write_text('{}')
            self.assertIn('pi-settings.json',rendered_bundle(config,root,'pi','synthetic-only')['files'])
            with self.assertRaises(ValueError):
                self.setup_frontend(root,PiFrontend,dict(pi_disable_retries='false')).candidate_args('synthetic-only')

    def test_old_defaults_and_unsupported_values(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)
            native=self.setup_frontend(root,PiFrontend,{})
            _,args=native.candidate_args('synthetic-only')
            self.assertEqual(args[args.index('--thinking')+1],'low')
            self.assertNotIn('samplingParams',json.loads((root/'models.json').read_text())['providers']['sustained']['models'][0])
            native=self.setup_frontend(root,HrnsFrontend,{})
            config,_=native.candidate_args('synthetic-only')
            self.assertEqual(config['model_options'],dict(reasoning_effort='low',reasoning_summary='auto',verbosity='low'))
            for cls,setting in [(PiFrontend,dict(reasoning_effort='unsupported')),(PiFrontend,dict(pi_reasoning_summary='none')),
                                (HrnsFrontend,dict(reasoning_summary='none'))]:
                with self.assertRaises(ValueError):self.setup_frontend(root,cls,setting).candidate_args('synthetic-only')


class NoRetryControl(unittest.TestCase):
    def test_one_request_is_insufficient_when_timeout_or_cleanup_is_unknown(self):
        from probe_common_model_clients import no_retry_control
        good=dict(native_error_observed=True,requests=1,candidate=dict(candidate_timed_out=False,candidate_oom_killed=False,candidate_output_truncated=False),
                  candidate_cleanup_confirmed=True,workspace_cleanup_confirmed=True,fixture_stopped=True,absence=[dict(absent=True)])
        self.assertTrue(no_retry_control(good))
        for patch in [dict(candidate=dict(good['candidate'],candidate_timed_out=True)),dict(candidate={}),
                      dict(absence=[]),dict(requests=2),dict(fixture_stopped=False)]:
            self.assertFalse(no_retry_control(dict(good,**patch)))


if __name__=='__main__':unittest.main()
