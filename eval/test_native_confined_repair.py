"""Full typed repair runs a confined suffix without a foreground model decision."""
import hashlib
import json
import os
from contextlib import contextmanager
from pathlib import Path
import select
import shutil
import tempfile
import time
import unittest

from test_native_terminal import Terminal
from test_native_web import call, finish


IMAGE = 'sha256:a73ed4267b5aef46c40ec69894fad5dbef181937f325ffd330b3c2dc1ef885bd'


@contextmanager
def retained_failure_directory():
    base = Path(tempfile.mkdtemp(prefix='hrns-confined-repair-', dir='/tmp'))
    try:
        yield base
    except BaseException:
        print(f'confined repair diagnostics retained in {base}')
        raise
    else:
        shutil.rmtree(base)


@unittest.skipUnless(shutil.which('docker'), 'Docker required for confined command control')
class NativeConfinedRepairTests(unittest.TestCase):
    def test_typed_parent_auto_runs_only_confined_repaired_suffix(self):
        self.exercise(unexpected_surface=False)

    def test_typed_parent_keeps_plan_when_browser_surface_is_recorded(self):
        self.exercise(unexpected_surface=True)

    def exercise(self, unexpected_surface):
        with retained_failure_directory() as base:
            root = base / 'workspace'
            root.mkdir()
            queue = base / '.hrns' / 'queues' / hashlib.sha256(str(root.resolve()).encode()).hexdigest()
            command = "'hrns-browser','invalid'" if unexpected_surface else "'/bin/busybox','true'"
            retained = ("hrns.tool{name='produce',description='Produce',parameters=hrns.object({},{}),"
                f"run=function() host.exec({{{command}}},10);return 'failed' end}}")
            corrected = ("hrns.tool{name='produce',description='Produce',parameters=hrns.object({},{}),"
                "run=function() host.exec({'/bin/busybox','true'},10);"
                "host.write('out.txt','ok');return 'saved' end}")
            (root / 'retained.lua').write_text(retained)
            (root / 'pipeline.json').write_text(json.dumps(dict(id='broken',output_prefix='runs',steps=[
                dict(id='prepare',objective='Write seed.txt then finish.',preset='minimum',outputs=['seed.txt']),
                dict(id='produce',objective='Call produce then finish partial.',preset='minimum',
                    image=IMAGE,after=['prepare'],inputs=[dict(step='prepare',**{'from':'seed.txt','to':'seed.txt'})],
                    plugins=['retained.lua'],outputs=['out.txt'],**{'exec':True})])))
            (root / 'repair.json').write_text(json.dumps(dict(objective='Repair produce.',rounds=1,
                revision_required=True,output_prefix='training',image=IMAGE,
                cases=[dict(objective='Use produce.',outputs=[dict(path='out.txt',expected='ok')])])))
            config = base / 'config.json'
            config.write_text(json.dumps(dict(max_requests=14,max_subagents=4,
                docker=dict(program=shutil.which('docker'),images=[IMAGE]))))
            fixture = base / 'fixture.json'
            fixture.write_text(json.dumps([call('queue_repair_chain',dict(
                pipeline_specification='pipeline.json',repair_specification='repair.json',
                step='produce',plan_specification='repaired.json',id='repaired',
                output_prefix='runs',job_id='repair')),
                call('exec',dict(argv=['/bin/sleep','2'])),
                dict(role='assistant',content='Queued.')]))
            terminal = Terminal(root, fixture, ('--config',str(config)))
            try:
                terminal.wait('| C:')
                terminal.send('Queue repair.\r')
                record = queue / '.hrns' / 'queue.record'
                deadline = time.monotonic() + 15
                while time.monotonic() < deadline:
                    if record.exists() and any(j['id']=='repair' for j in json.loads(record.read_text())['jobs']):
                        break
                    if select.select([terminal.master],[],[],.05)[0]:
                        terminal.data += os.read(terminal.master,65536)
                else: self.fail('repair job not queued')
                fixture.write_text(json.dumps([
                    call('write',dict(path='seed.txt',content='seed')),finish(),
                    call('produce',{}),call('finish',dict(status='partial',reason_code='tool_failed',
                        summary='No output',handoff='No files saved',changed_paths=[])),
                    dict(role='assistant',content='```lua\n'+corrected+'\n```'),
                    call('produce',{}),finish(),call('produce',{}),finish()]))
                deadline = time.monotonic() + 120
                while time.monotonic() < deadline:
                    job = next(j for j in json.loads(record.read_text())['jobs'] if j['id']=='repair')
                    if job['status'] in ('returned','failed','unknown'): break
                    if select.select([terminal.master],[],[],.05)[0]:
                        terminal.data += os.read(terminal.master,65536)
                else: self.fail('repair job did not return')
                self.assertEqual(job['status'],'returned',job.get('error'))
                if unexpected_surface:
                    self.assertEqual(job['repair_chain_outcome'],'plan_ready',job)
                    self.assertIsNone(job.get('repair_suffix_report'))
                    self.assertEqual(len(job['pipeline_reports']),1)
                    self.assertEqual(len(job['repair_plans']),1)
                    self.assertFalse((root / 'runs-repair').exists())
                    self.assertEqual(len(json.loads(record.read_text())['jobs']),1)
                    return
                self.assertEqual(job['repair_chain_outcome'],'completed',job)
                self.assertTrue(job['repair_confined_effects_verified'])
                self.assertEqual(job['repair_suffix_outcome'],'completed')
                self.assertEqual(len(job['pipeline_reports']),2)
                self.assertEqual(len(job['repair_plans']),1)
                suffix = json.loads((root / job['repair_suffix_report']).read_text())
                self.assertEqual(suffix['status'],'completed')
                self.assertEqual([step['id'] for step in suffix['steps']],['produce'])
                self.assertEqual(suffix['steps'][0]['inputs'][0]['sha256'],
                    json.loads((root / job['pipeline_reports'][0]).read_text())['steps'][0]['manifest']['seed.txt']['sha256'])
                self.assertEqual((root / suffix['steps'][0]['manifest']['out.txt']['path']).read_text(),'ok')
                self.assertEqual(len(json.loads(record.read_text())['jobs']),1)
            finally:
                terminal.close()


if __name__ == '__main__': unittest.main()
