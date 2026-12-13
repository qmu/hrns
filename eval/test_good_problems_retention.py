"""A finished good-problem run keeps its record and full diff, not its working copy."""
import json
import os
import contextlib
import io
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import good_problems  # noqa: E402


class RepositoryCalibration(unittest.TestCase):
    def test_inconclusive_and_unexecuted_hidden_checks_do_not_admit_models(self):
        cases=[({'grade_pass':None,'inconclusive':'build unavailable'},False),
               ({'grade_pass':False,'checks':{'hidden_tests':False},'notes':{'hidden_tests':'compile failed'}},False),
               ({'grade_pass':False,'checks':{'hidden_tests':False},'notes':{'hidden_tests':'test result: FAILED. 0 passed; 2 failed;'}},True)]
        for verdict,expected in cases:
            with self.subTest(verdict=verdict), tempfile.TemporaryDirectory() as directory:
                plan=Path(directory)/'plan.json';plan.write_text(json.dumps({'tasks':['repo-c3']}))
                output=io.StringIO()
                with patch.object(sys,'argv',['runner','--plan',str(plan),'--calibrate-only']), \
                     patch.object(good_problems,'tasks',return_value={'repo-c3':{'id':'repo-c3','repo':True,'grader':'c3'}}), \
                     patch.object(good_problems,'materialize'),patch.object(good_problems,'grade',return_value={'passed':False,'repo_grade':verdict}),contextlib.redirect_stdout(output):
                    good_problems.main()
                data=json.loads(output.getvalue())
                self.assertEqual(all(data['calibration']['repo-c3'].values()),expected)
                self.assertEqual(data['details']['repo-c3'],verdict)

    def test_grader_target_environment_is_restored_after_return_or_exception(self):
        import run_pi_bench
        for prior in (None,'parent-selected-target'):
            for fail in (False,True):
                with self.subTest(prior=prior,fail=fail), tempfile.TemporaryDirectory() as directory, patch.dict(os.environ,{},clear=False):
                    if prior is None:os.environ.pop('CARGO_TARGET_DIR',None)
                    else:os.environ['CARGO_TARGET_DIR']=prior
                    def grade(*args):
                        os.environ['CARGO_TARGET_DIR']='grader-only-target'
                        if fail:raise RuntimeError('inconclusive')
                        return {'grade_pass':False}
                    with patch.object(good_problems,'extract'),patch.object(run_pi_bench,'grade',side_effect=grade):
                        result=good_problems.grade({'repo':True,'commit':'unused','repo_id':'c3'},Path(directory))
                    self.assertEqual(os.environ.get('CARGO_TARGET_DIR'),prior)
                    self.assertEqual(result['repo_grade']['grade_pass'],None if fail else False)


def git(root, *args):
    subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@example.invalid', *args],
                   cwd=root, check=True, capture_output=True)


class CompactWorkspace(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root, self.out = Path(self.tmp.name, 'workspace'), Path(self.tmp.name, 'out')
        self.root.mkdir()
        self.out.mkdir()

    def test_patch_holds_committed_modified_and_untracked_changes(self):
        git(self.root, 'init', '-q')
        (self.root / 'a.txt').write_text('base\n')
        (self.root / '.gitignore').write_text('target/\n')
        git(self.root, 'add', '-A')
        git(self.root, 'commit', '-qm', 'base')
        (self.root / 'committed.txt').write_text('committed\n')
        git(self.root, 'add', '-A')
        git(self.root, 'commit', '-qm', 'agent')
        (self.root / 'a.txt').write_text('modified\n')
        (self.root / 'untracked.txt').write_text('untracked\n')
        (self.root / 'target').mkdir()
        (self.root / 'target' / 'big').write_text('x')
        self.assertTrue(good_problems.compact_workspace(self.root, self.out))
        self.assertFalse(self.root.exists())
        patch = (self.out / 'workspace.patch').read_text()
        for expected in ('committed.txt', '+modified', 'untracked.txt'):
            self.assertIn(expected, patch)
        self.assertNotIn('target/big', patch)
        self.assertEqual(json.loads((self.out / 'workspace.meta.json').read_text())['patch_bytes'],
                         len(patch.encode()))

    def test_failure_keeps_the_working_copy(self):
        (self.root / 'kept.txt').write_text('kept\n')
        self.assertFalse(good_problems.compact_workspace(self.root, Path(self.tmp.name, 'missing')))
        self.assertTrue((self.root / 'kept.txt').exists())


class CampaignBudget(unittest.TestCase):
    def test_terminal_compaction_consumption_is_not_lost_after_the_last_assistant(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);(root/'.hrns').mkdir()
            rows=[{'type':'assistant','requests':1,'tokens':100,'telemetry':{'input_tokens':90}},
                  {'type':'compaction','requests':2,'tokens':130},
                  {'type':'done','status':'partial'}]
            (root/'.hrns/main.jsonl').write_text(''.join(json.dumps(row)+'\n' for row in rows))
            usage=good_problems.usage('hrns-claude','',root)
            self.assertEqual((usage['requests'],usage['tokens'],usage['counter_source']),(2,130,'compaction'))
            self.assertEqual(len(usage['telemetry']),1)

    def test_missing_or_reset_native_counters_remain_unavailable(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);(root/'.hrns').mkdir()
            for rows in [[],[{'type':'assistant','requests':1}],
                         [{'type':'assistant','requests':2,'tokens':100},{'type':'compaction','requests':1,'tokens':110}],
                         [{'type':'assistant','requests':1,'tokens':100},{'type':'compaction','requests':2,'tokens':90}]]:
                with self.subTest(rows=rows):
                    (root/'.hrns/main.jsonl').write_text(''.join(json.dumps(row)+'\n' for row in rows))
                    self.assertIn('unavailable',good_problems.usage('hrns-claude','',root))

    def test_structured_429_keeps_failure_and_never_launches_the_pending_job(self):
        good_problems.USAGE_PAUSE.clear()
        self.addCleanup(good_problems.USAGE_PAUSE.clear)
        payload = json.dumps({'type':'result','is_error':True,'api_error_status':429,
                              'usage':{'input_tokens':0,'output_tokens':0}})
        with tempfile.TemporaryDirectory() as temp:
            specs = [({'id':'one'},'claude',1),({'id':'two'},'claude',1)]
            report = {}
            with (patch.object(good_problems,'materialize',side_effect=lambda t,r:r.mkdir(parents=True)),
                  patch.object(good_problems,'command',return_value=([sys.executable,'-c',f'print({payload!r}); raise SystemExit(1)'],{'PATH':'/usr/bin:/bin','HOME':temp})) as command,
                  patch.object(good_problems,'grade',return_value={'passed':False}),
                  patch.object(good_problems,'compact_workspace',return_value=False)):
                rows = list(good_problems.bounded_jobs({'campaign_reported_token_threshold':100,'wall_seconds':5},Path(temp),specs,report))
            self.assertEqual(command.call_count,1)
            self.assertEqual(len(rows),1)
            self.assertEqual(rows[0]['exit'],1)
            self.assertEqual(report['campaign']['stop_reason'],'provider_usage_pause')
            self.assertEqual(report['unexercised'],[{'task':'two','arm':'claude','rep':1}])

    def test_zero_usage_needs_reported_fields_instead_of_an_empty_stream(self):
        for arm in ('pi','opencode'):
            self.assertIn('unavailable',good_problems.usage(arm,'',Path('.')))
        pi = json.dumps({'type':'message_end','message':{'role':'assistant','usage':{'input':0,'output':0}}})
        opencode = json.dumps({'type':'step_finish','part':{'tokens':{'input':0,'output':0}}})
        for arm,stream in [('pi',pi),('opencode',opencode)]:
            self.assertNotIn('unavailable',good_problems.usage(arm,stream,Path('.')))

    def test_job_timeout_stops_its_parent_and_inherited_process_group(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            script = ('import subprocess,sys,time; '
                      'child=subprocess.Popen([sys.executable,"-c","import time; time.sleep(30)"]); '
                      'print(child.pid,flush=True); time.sleep(30)')
            with (patch.object(good_problems,'materialize',side_effect=lambda t,r:r.mkdir(parents=True)),
                  patch.object(good_problems,'command',return_value=([sys.executable,'-c',script],{'PATH':'/usr/bin:/bin','HOME':temp})),
                  patch.object(good_problems,'grade',return_value={'passed':False}),
                  patch.object(good_problems,'compact_workspace',return_value=False)):
                row = good_problems.job({'wall_seconds':.5},base,{'id':'timeout'},'hrns-claude',1)
            self.assertEqual(row['exit'],'timeout')
            pid = int((base/'timeout-hrns-claude-1/out/stdout.txt').read_text().strip())
            state = subprocess.run(['ps','-o','stat=','-p',str(pid)],capture_output=True,text=True).stdout.strip()
            self.assertTrue(not state or state.startswith('Z'),state)

    def test_threshold_stops_before_another_job_and_keeps_overshoot_and_unexercised(self):
        specs = [({'id':'one'},'hrns-claude',1), ({'id':'two'},'pi',1), ({'id':'three'},'claude',1)]
        report = {}
        with patch.object(good_problems,'job',side_effect=[{'usage':{'tokens':7}}, {'usage':{'input':5,'output':2}}]) as job:
            rows = list(good_problems.bounded_jobs({'campaign_reported_token_threshold':10},Path('.'),specs,report))
        self.assertEqual(job.call_count,2)
        self.assertEqual(len(rows),2)
        self.assertEqual(report['campaign']['reported_tokens'],14)
        self.assertEqual(report['campaign']['stop_reason'],'reported_token_threshold')
        self.assertEqual(report['unexercised'],[{'task':'three','arm':'claude','rep':1}])

    def test_missing_usage_is_retained_and_stops_spending_instead_of_counting_zero(self):
        specs = [({'id':'one'},'pi',1), ({'id':'two'},'hrns-claude',1)]
        report = {}
        with patch.object(good_problems,'job',return_value={'exit':'timeout','usage':{'input':None}}) as job:
            rows = list(good_problems.bounded_jobs({'campaign_reported_token_threshold':10},Path('.'),specs,report))
        self.assertEqual(job.call_count,1)
        self.assertEqual(rows[0]['exit'],'timeout')
        self.assertEqual(report['campaign']['stop_reason'],'reported_usage_missing')
        self.assertEqual(len(report['unexercised']),1)


if __name__ == '__main__':
    unittest.main()


class MemoryArms(unittest.TestCase):
    def test_memory_arms_keep_full_model_and_boundaries_with_only_registered_override(self):
        with tempfile.TemporaryDirectory() as directory:
            base=Path(directory)
            plan=dict(claude_model='fixed-model',gpt_model='unused',effort='low',hrns_binary='target/release/hrns',
                      hrns_envelope=dict(recoverable_compaction=True,memory_decay=False,max_requests=48),
                      hrns_envelopes={'hrns-claude-memory-decay':dict(memory_decay=True)})
            for arm,enabled in [('hrns-claude-memory-base',False),('hrns-claude-memory-decay',True)]:
                out=base/arm;out.mkdir()
                cmd,_=good_problems.command(arm,plan,base,out)
                config=json.loads((out/'hrns-config.json').read_text())
                self.assertEqual(config['memory_decay'],enabled)
                self.assertTrue(config['recoverable_compaction'])
                self.assertEqual(config['max_requests'],48)
                self.assertEqual(config['model'],'fixed-model')
                self.assertEqual(cmd[cmd.index('--preset')+1],'full')
