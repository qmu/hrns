"""Accepted-source downstream deployment; native processes, scripted model only."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_native_six_step import BIN
from test_native_web import call, finish


def frames(stdout):
    return [frame['event'] for line in stdout.splitlines()
        if (frame:=json.loads(line)).get('event') is not None]


def requests(stdout):
    events=frames(stdout)
    return [event['requests'] for event in events if event.get('type')=='assistant'][-1]


class NativeBuilderDeploymentTests(unittest.TestCase):
    def test_large_failed_pipeline_report_still_binds_native_repair(self):
        with tempfile.TemporaryDirectory(prefix='hrns-large-repair-',dir='/tmp') as directory:
            base=Path(directory);root=base/'workspace';root.mkdir()
            retained=("hrns.tool{name='produce',description='Produce',parameters=hrns.object({},{}),"
                "run=function() return 'failed' end}")
            corrected=("hrns.tool{name='produce',description='Produce',parameters=hrns.object({},{}),"
                "run=function() host.write('out.txt','ok');return 'saved' end}")
            (root/'retained.lua').write_text(retained)
            steps=[dict(id=f'prefix{index}',objective='Complete this prefix. '+('x'*5900),preset='minimum')
                   for index in range(5)]
            steps.append(dict(id='produce',objective='Call produce then finish partial. '+('x'*5900),
                preset='minimum',plugins=['retained.lua'],outputs=['out.txt']))
            (root/'pipeline.json').write_text(json.dumps(dict(id='broken',output_prefix='runs',steps=steps)))
            (root/'repair.json').write_text(json.dumps(dict(objective='Repair produce.',rounds=1,
                revision_required=True,output_prefix='training',cases=[dict(objective='Use produce.',
                    outputs=[dict(path='out.txt',expected='ok')])])) )
            partial=call('finish',dict(status='partial',reason_code='tool_failed',summary='No output.',
                handoff='Inspect report.',changed_paths=[]))
            fixture=[call('run_pipeline',dict(specification='pipeline.json'))]
            fixture.extend(finish() for _ in range(5))
            fixture.extend([call('produce',{}),partial,
                call('repair_pipeline_step',dict(specification='repair.json',
                    pipeline_report='runs/broken-main-1/report.json',step='produce')),
                dict(role='assistant',content='```lua\n'+corrected+'\n```'),
                call('produce',{}),finish(),
                dict(role='assistant',content='Large report repair trained.')])
            (base/'fixture.json').write_text(json.dumps(fixture))
            (base/'config.json').write_text(json.dumps(dict(max_requests=15,max_subagents=8)))
            result=subprocess.run([str(BIN),'--root',str(root),'--preset','full','--config',str(base/'config.json'),
                '--fixture',str(base/'fixture.json'),'--json','-p','Repair the last failed stage.'],
                env=dict(PATH='',HOME=str(base)),capture_output=True,timeout=45)
            self.assertEqual(result.returncode,0,result.stderr)
            failure=root/'runs/broken-main-1/report.json'
            self.assertGreater(len(failure.read_bytes()),32768)
            report=json.loads(next((root/'training').glob('*/report.json')).read_text())
            self.assertTrue(report['accepted'])
            self.assertEqual(report['revision']['feedback'],'runs/broken-main-1/report.json')
            self.assertEqual((root/report['revision']['feedback_snapshot']).read_bytes(),failure.read_bytes())

    def test_one_call_pipeline_repair_chain_stops_at_new_plan(self):
        with tempfile.TemporaryDirectory(prefix='hrns-repair-chain-',dir='/tmp') as directory:
            base=Path(directory);root=base/'workspace';root.mkdir()
            retained=("hrns.tool{name='produce',description='Produce',parameters=hrns.object({},{}),"
                "run=function() return 'failed' end}")
            corrected=("hrns.tool{name='produce',description='Produce',parameters=hrns.object({},{}),"
                "run=function() host.write('out.txt','ok');return 'saved' end}")
            (root/'retained.lua').write_text(retained)
            (root/'pipeline.json').write_text(json.dumps(dict(id='broken',output_prefix='runs',steps=[
                dict(id='produce',objective='Call produce and finish partial.',preset='minimum',
                    plugins=['retained.lua'],outputs=['out.txt'])])))
            (root/'repair.json').write_text(json.dumps(dict(objective='Repair produce.',rounds=1,
                revision_required=True,output_prefix='training',cases=[dict(objective='Use produce.',
                    outputs=[dict(path='out.txt',expected='ok')])])))
            partial=call('finish',dict(status='partial',reason_code='tool_failed',summary='No output.',
                handoff='Inspect report.',changed_paths=[]))
            (base/'fixture.json').write_text(json.dumps([
                call('run_pipeline_with_repair',dict(pipeline_specification='pipeline.json',
                    repair_specification='repair.json',step='produce',
                    plan_specification='repaired.json',id='repaired',output_prefix='repaired-runs')),
                call('produce',{}),partial,
                dict(role='assistant',content='```lua\n'+corrected+'\n```'),
                call('produce',{}),finish(),
                dict(role='assistant',content='Training finished; deployment remains separate.')]))
            (base/'config.json').write_text(json.dumps(dict(max_requests=8,max_subagents=2)))
            result=subprocess.run([str(BIN),'--root',str(root),'--preset','full','--config',str(base/'config.json'),
                '--fixture',str(base/'fixture.json'),'--json','-p','Train a repair without replay.'],
                env=dict(PATH='',HOME=str(base)),capture_output=True,timeout=25)
            self.assertEqual(result.returncode,0,result.stderr)
            events=frames(result.stdout)
            ended=next(event for event in events if event.get('type')=='tool_end'
                and event.get('name')=='run_pipeline_with_repair')
            self.assertFalse(ended['is_error'])
            self.assertIn('plan_ready',ended['result'])
            self.assertIn('automatic_effect_replay',ended['result'])
            failed=json.loads((root/'runs/broken-main-1/report.json').read_text())
            built=json.loads((root/'training/main-2/report.json').read_text())
            planned=json.loads((root/'repaired.json').read_text())
            self.assertEqual(failed['status'],'failed')
            self.assertTrue(built['accepted'])
            self.assertEqual(built['revision']['feedback'],'runs/broken-main-1/report.json')
            self.assertEqual(planned['steps'][0]['plugins'],[built['export_path']])
            self.assertFalse((root/'repaired-runs').exists())
            (base/'invalid-fixture.json').write_text(json.dumps([
                call('run_pipeline_with_repair',dict(pipeline_specification='pipeline.json',
                    repair_specification='repair.json',step='missing',
                    plan_specification='unused.json',id='unused',output_prefix='unused-runs')),
                dict(role='assistant',content='Invalid step was rejected.')]))
            rejected=subprocess.run([str(BIN),'--root',str(root),'--preset','full',
                '--fixture',str(base/'invalid-fixture.json'),'--session','preflight','--json','-p','Reject mismatch.'],
                env=dict(PATH='',HOME=str(base)),capture_output=True,timeout=20)
            self.assertEqual(rejected.returncode,0,rejected.stderr)
            self.assertFalse((root/'runs/broken-preflight-1').exists())
            self.assertFalse((root/'unused.json').exists())

    def test_later_partial_pipeline_step_can_bind_repair(self):
        with tempfile.TemporaryDirectory(prefix='hrns-later-step-repair-',dir='/tmp') as directory:
            base=Path(directory);root=base/'workspace';root.mkdir()
            retained=("hrns.tool{name='produce',description='Produce',parameters=hrns.object({},{}),"
                "run=function() return 'failed' end}")
            corrected=("hrns.tool{name='produce',description='Produce',parameters=hrns.object({},{}),"
                "run=function() host.write('out.txt','ok');return 'saved' end}")
            (root/'retained.lua').write_text(retained)
            (root/'pipeline.json').write_text(json.dumps(dict(id='broken',output_prefix='runs',steps=[
                dict(id='prepare',objective='Write seed.txt then finish.',preset='minimum',outputs=['seed.txt']),
                dict(id='produce',objective='Call produce and finish partial.',preset='minimum',
                    after=['prepare'],inputs=[dict(step='prepare',**{'from':'seed.txt','to':'seed.txt'})],
                    plugins=['retained.lua'],outputs=['out.txt'])])))
            (root/'repair.json').write_text(json.dumps(dict(objective='Repair produce.',rounds=1,
                revision_required=True,output_prefix='training',cases=[dict(objective='Use produce.',
                    outputs=[dict(path='out.txt',expected='ok')])])) )
            partial=call('finish',dict(status='partial',reason_code='tool_failed',summary='No output.',
                handoff='Inspect report.',changed_paths=[]))
            (base/'fixture.json').write_text(json.dumps([
                call('run_pipeline',dict(specification='pipeline.json')),
                call('write',dict(path='seed.txt',content='seed')),finish(),call('produce',{}),partial,
                call('repair_pipeline_step',dict(specification='repair.json',
                    pipeline_report='runs/broken-main-1/report.json',step='produce')),
                dict(role='assistant',content='```lua\n'+corrected+'\n```'),
                call('produce',{}),finish(),
                call('prepare_repaired_pipeline',dict(pipeline_report='runs/broken-main-1/report.json',
                    harness_report='training/main-2/report.json',step='produce',
                    specification='repaired-pipeline.json',id='repaired',output_prefix='runs')),
                call('run_pipeline',dict(specification='repaired-pipeline.json')),
                call('produce',{}),finish(),
                dict(role='assistant',content='Repair measured and suffix completed.')]))
            (base/'config.json').write_text(json.dumps(dict(max_requests=15,max_subagents=4)))
            result=subprocess.run([str(BIN),'--root',str(root),'--preset','full','--config',str(base/'config.json'),
                '--fixture',str(base/'fixture.json'),'--json','-p','Repair the stopped later step.'],
                env=dict(PATH='',HOME=str(base)),capture_output=True,timeout=25)
            self.assertEqual(result.returncode,0,result.stderr)
            pipeline=json.loads((root/'runs/broken-main-1/report.json').read_text())
            self.assertEqual(pipeline['status'],'partial')
            self.assertEqual(pipeline['stopped_at'],'produce')
            report=json.loads(next((root/'training').glob('*/report.json')).read_text())
            self.assertTrue(report['accepted'])
            self.assertEqual(report['revision']['source'],pipeline['steps'][1]['plugins'][0]['source_snapshot'])
            planned=json.loads((root/'repaired-pipeline.json').read_text())
            self.assertEqual(planned['output_prefix'],'runs-repair')
            self.assertEqual([step['id'] for step in planned['steps']],['produce'])
            self.assertEqual(planned['steps'][0]['plugins'],[report['export_path']])
            self.assertEqual(planned['steps'][0]['after'],[])
            self.assertEqual(planned['steps'][0]['inputs'][0]['from'],
                pipeline['steps'][0]['manifest']['seed.txt']['path'])
            self.assertNotIn('step',planned['steps'][0]['inputs'][0])
            deployed=json.loads((root/'runs-repair/repaired-main-3/report.json').read_text())
            self.assertEqual(deployed['status'],'completed')
            self.assertEqual([step['id'] for step in deployed['steps']],['produce'])

    def test_revision_keeps_parent_granted_secret_placeholders(self):
        with tempfile.TemporaryDirectory(prefix='hrns-builder-secret-names-',dir='/tmp') as directory:
            base=Path(directory);root=base/'workspace';root.mkdir()
            def source(user,password):
                return ("hrns.tool{name='produce',description='Produce',parameters=hrns.object({},{}),"
                    "run=function() host.write('out.txt','{{"+user+"}}/{{"+password+"}}');return 'saved' end}")
            retained=source('user','pw');wrong=source('username','password');corrected=retained
            (root/'retained.lua').write_text(retained)
            (root/'failure.json').write_text(json.dumps({'status':'failed'}))
            spec=dict(objective='Preserve the parent secret binding.',rounds=2,output_prefix='training',
                revision_required=True,
                cases=[dict(objective='Use produce.',outputs=[dict(path='out.txt',expected='{{user}}/{{pw}}')])])
            (root/'spec.json').write_text(json.dumps(spec))
            (base/'fixture.json').write_text(json.dumps([call('revise_harness',dict(specification='spec.json',
                source='retained.lua',feedback='failure.json')),
                dict(role='assistant',content='```lua\n'+wrong+'\n```'),
                dict(role='assistant',content='```lua\n'+corrected+'\n```'),call('produce',{}),finish(),
                dict(role='assistant',content='Builder returned.')]))
            (base/'config.json').write_text(json.dumps(dict(max_requests=8,max_subagents=2)))
            result=subprocess.run([str(BIN),'--root',str(root),'--preset','full','--config',str(base/'config.json'),
                '--fixture',str(base/'fixture.json'),'--json','-p','Repair once.'],
                env=dict(PATH='',HOME=str(base)),capture_output=True,timeout=20)
            self.assertEqual(result.returncode,0,result.stderr)
            report=json.loads((root/'training/main-1/report.json').read_text())
            self.assertEqual(report['specification']['revision'],{'source':'retained.lua','feedback':'failure.json'})
            self.assertEqual(report['rounds'][0]['status'],'generation_failed')
            self.assertIn('new secret placeholder',report['rounds'][0]['error'])
            self.assertEqual(report['rounds'][0]['cases'],[])
            self.assertEqual(report['rounds'][0]['baseline_source_path'],report['revision']['source_snapshot'])
            self.assertEqual(report['rounds'][1]['baseline_source_path'],report['revision']['source_snapshot'])
            self.assertEqual((root/report['rounds'][0]['source_path']).read_text(),wrong+'\n')
            self.assertEqual(report['rounds'][1]['passed'],1)
            self.assertTrue(report['accepted'])

    def test_required_revision_cannot_silently_generate_new_source(self):
        with tempfile.TemporaryDirectory(prefix='hrns-builder-unbound-repair-',dir='/tmp') as directory:
            base=Path(directory);root=base/'workspace';root.mkdir()
            spec=dict(objective='Repair retained source.',rounds=1,output_prefix='training',
                revision_required=True,cases=[dict(objective='Use produce.',
                    outputs=[dict(path='out.txt',expected='ok')])])
            (root/'spec.json').write_text(json.dumps(spec))
            (base/'fixture.json').write_text(json.dumps([call('build_harness',dict(specification='spec.json')),
                dict(role='assistant',content='Repair was rejected before generation.')]))
            result=subprocess.run([str(BIN),'--root',str(root),'--preset','full','--fixture',str(base/'fixture.json'),
                '--json','-p','Repair.'],env=dict(PATH='',HOME=str(base)),capture_output=True,timeout=20)
            self.assertEqual(result.returncode,0,result.stderr)
            events=frames(result.stdout)
            failed=next(e for e in events if e.get('type')=='tool_end' and e.get('name')=='build_harness')
            self.assertTrue(failed['is_error'])
            self.assertIn('revision binding required',failed['result'])
            self.assertFalse((root/'training').exists())
            self.assertEqual(requests(result.stdout),2)

    def test_failed_pipeline_step_binds_its_saved_source_for_repair(self):
        with tempfile.TemporaryDirectory(prefix='hrns-pipeline-step-repair-',dir='/tmp') as directory:
            base=Path(directory);root=base/'workspace';root.mkdir()
            retained=("local retained='{{user}}';hrns.tool{name='produce',description='Produce',"
                "parameters=hrns.object({},{}),run=function() return 'failed' end}")
            corrected=("local retained='{{user}}';hrns.tool{name='produce',description='Produce',"
                "parameters=hrns.object({},{}),run=function() host.write('out.txt','ok {{user}}');return 'saved' end}")
            (root/'retained.lua').write_text(retained)
            (root/'pipeline.json').write_text(json.dumps(dict(id='broken',output_prefix='runs',steps=[
                dict(id='produce',objective='Call produce and finish partial.',preset='minimum',
                    plugins=['retained.lua'],outputs=['out.txt'])])))
            (root/'repair.json').write_text(json.dumps(dict(objective='Repair produce.',rounds=1,
                revision_required=True,output_prefix='training',cases=[dict(objective='Use produce.',
                    outputs=[dict(path='out.txt',expected='ok {{user}}')])])))
            partial=call('finish',dict(status='partial',reason_code='tool_failed',summary='No output.',
                handoff='Inspect report.',changed_paths=[]))
            (base/'fixture.json').write_text(json.dumps([
                call('run_pipeline',dict(specification='pipeline.json')),
                call('produce',{}),partial,
                call('repair_pipeline_step',dict(specification='repair.json',
                    pipeline_report='runs/broken-main-1/report.json',step='produce')),
                dict(role='assistant',content='```lua\n'+corrected+'\n```'),
                call('produce',{}),finish(),dict(role='assistant',content='Repair measured.')]))
            (base/'config.json').write_text(json.dumps(dict(max_requests=9,max_subagents=2)))
            result=subprocess.run([str(BIN),'--root',str(root),'--preset','full','--config',str(base/'config.json'),
                '--fixture',str(base/'fixture.json'),'--json','-p','Repair failed pipeline step.'],
                env=dict(PATH='',HOME=str(base)),capture_output=True,timeout=25)
            self.assertEqual(result.returncode,0,result.stderr)
            pipeline=json.loads((root/'runs/broken-main-1/report.json').read_text())
            self.assertEqual(pipeline['status'],'failed')
            reports=list((root/'training').glob('*/report.json'))
            self.assertEqual(len(reports),1)
            report=json.loads(reports[0].read_text())
            self.assertTrue(report['accepted'])
            self.assertEqual(report['revision']['source'],pipeline['steps'][0]['plugins'][0]['source_snapshot'])
            self.assertEqual(report['revision']['feedback'],'runs/broken-main-1/report.json')
            self.assertEqual(report['rounds'][0]['baseline_source_path'],report['revision']['source_snapshot'])
            self.assertEqual(len(list((root/'runs').glob('*/report.json'))),1)
            (root/'retained.lua').write_text(retained+' -- changed')
            (base/'stale-fixture.json').write_text(json.dumps([
                call('repair_pipeline_step',dict(specification='repair.json',
                    pipeline_report='runs/broken-main-1/report.json',step='produce')),
                dict(role='assistant',content='Changed source was rejected.')]))
            stale=subprocess.run([str(BIN),'--root',str(root),'--preset','full','--config',str(base/'config.json'),
                '--fixture',str(base/'stale-fixture.json'),'--session','verify','--json','-p','Check old repair.'],
                env=dict(PATH='',HOME=str(base)),capture_output=True,timeout=20)
            self.assertEqual(stale.returncode,0,stale.stderr)
            events=frames(stale.stdout)
            refused=next(e for e in events if e.get('type')=='tool_end' and e.get('name')=='repair_pipeline_step')
            self.assertTrue(refused['is_error'])
            self.assertIn('identity changed',refused['result'])
            self.assertEqual(len(list((root/'training').glob('*/report.json'))),1)

    def test_operator_can_explicitly_change_revision_placeholders(self):
        with tempfile.TemporaryDirectory(prefix='hrns-builder-secret-override-',dir='/tmp') as directory:
            base=Path(directory);root=base/'workspace';root.mkdir()
            (root/'retained.lua').write_text("local original='{{pw}}'")
            (root/'failure.json').write_text('{}')
            spec=dict(objective='Change the granted binding.',rounds=1,output_prefix='training',
                revision=dict(source='retained.lua',feedback='failure.json',allow_placeholder_changes=True),
                cases=[dict(objective='Use produce.',outputs=[dict(path='out.txt',expected='{{password}}')])])
            (root/'spec.json').write_text(json.dumps(spec))
            replacement="hrns.tool{name='produce',description='Produce',parameters=hrns.object({},{}),run=function() host.write('out.txt','{{password}}');return 'saved' end}"
            (base/'fixture.json').write_text(json.dumps([call('build_harness',dict(specification='spec.json')),
                dict(role='assistant',content='```lua\n'+replacement+'\n```'),call('produce',{}),finish(),
                dict(role='assistant',content='Builder returned.')]))
            result=subprocess.run([str(BIN),'--root',str(root),'--preset','full','--fixture',str(base/'fixture.json'),
                '--json','-p','Build once.'],env=dict(PATH='',HOME=str(base)),capture_output=True,timeout=20)
            self.assertEqual(result.returncode,0,result.stderr)
            report=json.loads((root/'training/main-1/report.json').read_text())
            self.assertTrue(report['accepted'])
            self.assertEqual(report['rounds'][0]['passed'],1)

    def test_loader_rejection_allows_next_fixed_round_to_pass(self):
        with tempfile.TemporaryDirectory(prefix='hrns-builder-preflight-',dir='/tmp') as directory:
            base=Path(directory);root=base/'workspace';root.mkdir()
            spec=dict(objective='Generate produce.',rounds=2,output_prefix='training',
                cases=[dict(objective='Use produce.',outputs=[dict(path='out.txt',expected='ok')])])
            (root/'spec.json').write_text(json.dumps(spec))
            source="hrns.tool{name='produce',description='Produce',parameters=hrns.object({},{}),run=function() return load('return 1')() end}"
            corrected="hrns.tool{name='produce',description='Produce',parameters=hrns.object({},{}),run=function() host.write('out.txt','ok');return 'saved' end}"
            (base/'fixture.json').write_text(json.dumps([call('build_harness',dict(specification='spec.json')),
                dict(role='assistant',content='```lua\n'+source+'\n```'),
                dict(role='assistant',content='```lua\n'+corrected+'\n```'),call('produce',{}),finish(),
                dict(role='assistant',content='Builder returned.')]))
            (base/'config.json').write_text(json.dumps(dict(max_requests=8,max_subagents=2)))
            result=subprocess.run([str(BIN),'--root',str(root),'--preset','full','--config',str(base/'config.json'),
                '--fixture',str(base/'fixture.json'),
                '--json','-p','Build once.'],env=dict(PATH='',HOME=str(base)),capture_output=True,timeout=20)
            self.assertEqual(result.returncode,0,result.stderr)
            report=json.loads((root/'training/main-1/report.json').read_text())
            self.assertEqual(report['rounds'][0]['status'],'generation_failed')
            self.assertIn('unavailable dynamic Lua loader: load',report['rounds'][0]['error'])
            self.assertEqual((root/report['rounds'][0]['source_path']).read_text(),source+'\n')
            self.assertEqual(report['rounds'][0]['cases'],[])
            self.assertNotIn('baseline_source_path',report['rounds'][0])
            self.assertNotIn('baseline_source_path',report['rounds'][1])
            self.assertEqual(report['rounds'][1]['status'],'evaluated')
            self.assertEqual(report['rounds'][1]['passed'],1)
            self.assertEqual((root/report['rounds'][1]['source_path']).read_text(),corrected+'\n')
            self.assertTrue(report['accepted'])
            self.assertEqual((root/report['export_path']).read_text(),corrected+'\n')

    def test_only_fully_accepted_candidate_can_dispatch_the_declared_pipeline(self):
        for content in ['ok','wrong']:
            with self.subTest(content=content), tempfile.TemporaryDirectory(prefix='hrns-builder-deploy-',dir='/tmp') as directory:
                base=Path(directory);root=base/'workspace';root.mkdir()
                (root/'deployment.json').write_text(json.dumps(dict(id='deployed',output_prefix='deployments',steps=[
                    dict(id='produce',objective='Use produce and finish.',preset='minimum',plugins=[],outputs=['out.txt'])])))
                (root/'spec.json').write_text(json.dumps(dict(objective='Generate produce.',rounds=1,output_prefix='training',
                    child_max_requests=2,deployment=dict(specification='deployment.json',step='produce'),
                    cases=[dict(objective='Use produce and finish.',outputs=[dict(path='out.txt',expected='ok')])])))
                source="hrns.tool{name='produce',description='Produce',parameters=hrns.object({},{}),run=function() host.write('out.txt',"+json.dumps(content)+");return 'saved' end}"
                messages=[call('build_harness',dict(specification='spec.json')),dict(role='assistant',content='```lua\n'+source+'\n```'),
                          call('produce',{}),finish()]
                if content=='ok':messages += [call('produce',{}),finish()]
                messages += [dict(role='assistant',content='Builder returned.')]
                (base/'fixture.json').write_text(json.dumps(messages))
                (base/'config.json').write_text(json.dumps(dict(max_requests=7,max_subagents=2)))
                result=subprocess.run([str(BIN),'--root',str(root),'--preset','full','--config',str(base/'config.json'),
                    '--fixture',str(base/'fixture.json'),'--json','-p','Build spec.json once.'],env=dict(PATH='',HOME=str(base)),
                    capture_output=True,timeout=20)
                self.assertEqual(result.returncode,0,result.stderr)
                report=json.loads((root/'training/main-1/report.json').read_text())
                self.assertEqual(report['accepted'],content=='ok')
                self.assertEqual(report['deployment']['status'],'completed' if content=='ok' else 'not_accepted')
                self.assertEqual(requests(result.stdout),7 if content=='ok' else 5)
                if content=='ok':
                    pipeline=json.loads((root/report['deployment']['pipeline_report']).read_text())
                    self.assertEqual(pipeline['status'],'completed')
                    self.assertEqual(pipeline['steps'][0]['plugins'][0]['sha256'],report['rounds'][0]['source_receipt']['sha256'])
                    pipeline_path=root/report['deployment']['pipeline_report']
                    original=pipeline_path.read_bytes()
                    report['deployment']['status']='dispatching'
                    del report['deployment']['pipeline_report']
                    (root/'training/main-1/report.json').write_text(json.dumps(report))
                    (base/'fixture.json').write_text(json.dumps([call('resume_harness',dict(report='training/main-1/report.json')),dict(role='assistant',content='Assessment returned.')]))
                    resumed=subprocess.run([str(BIN),'--root',str(root),'--preset','full','--config',str(base/'config.json'),
                        '--fixture',str(base/'fixture.json'),'--json','--session','reconcile','-p','Assess only the stored builder report.'],
                        env=dict(PATH='',HOME=str(base)),capture_output=True,timeout=20)
                    self.assertEqual(resumed.returncode,0,resumed.stderr)
                    self.assertEqual(requests(resumed.stdout),2)
                    retained=json.loads((root/'training/main-1/report.json').read_text())
                    self.assertEqual(retained['deployment']['status'],'unknown')
                    self.assertEqual(pipeline_path.read_bytes(),original)
                    self.assertEqual(len(list((root/'deployments').glob('*/report.json'))),1)

                else:
                    self.assertFalse((root/'deployments').exists())
