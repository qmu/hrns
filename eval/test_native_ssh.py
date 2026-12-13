"""Native parent -> SSH process -> native child; scripted models only.
Set HRNS_SSH_HOST and HRNS_SSH_WORKER for the same integration on a real host.
"""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
BIN = Path(os.environ.get('HRNS_SSH_BIN', ROOT / 'target/debug/hrns')).resolve()


def call(name, args):
    return dict(choices=[dict(message=dict(role='assistant', tool_calls=[dict(id=name, type='function',
        function=dict(name=name, arguments=json.dumps(args)))]), finish_reason='tool_calls')], usage=dict(total_tokens=7))


def finish(paths):
    return call('finish', dict(status='completed', reason_code='offline', summary='done',
                             handoff='', changed_paths=paths))


class NativeSshTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='hrns-ssh-control-')
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.root = self.base / 'workspace'
        self.root.mkdir()
        (self.root / 'seed.txt').write_text('seed\n')
        host = os.environ.get('HRNS_SSH_HOST')
        if host:
            self.target = dict(ssh='/usr/bin/ssh', scp='/usr/bin/scp', host=host,
                               worker=os.environ['HRNS_SSH_WORKER'], seconds=15)
        else:
            ssh = self.base / 'ssh'
            ssh.write_text('#!/bin/sh\nfor arg do last="$arg"; done\nexec /bin/sh -c "$last"\n')
            scp = self.base / 'scp'
            scp.write_text('#!/bin/sh\nfor arg do prev="$last"; last="$arg"; done\nexec /bin/cp "$prev" "${last#*:}"\n')
            ssh.chmod(0o700); scp.chmod(0o700)
            self.target = dict(ssh=str(ssh), scp=str(scp), host='fixture', worker=str(BIN), seconds=10)

    def run_parent(self, plugin, messages, subagents=1):
        (self.base / 'parent.lua').write_text(plugin)
        (self.base / 'fixture.json').write_text(json.dumps(messages))
        (self.base / 'config.json').write_text(json.dumps(dict(max_requests=len(messages), max_subagents=subagents,
            max_total_tokens=10000, ssh=dict(pi=self.target))))
        (self.base / 'task.json').write_text(json.dumps(dict(version=1, id='parent', invocation_id='one',
            objective='exercise remote child', capabilities=dict(write=True, exec=False))))
        result = subprocess.run([str(BIN), '--root', str(self.root), '--task', str(self.base/'task.json'),
            '--config', str(self.base/'config.json'), '--fixture', str(self.base/'fixture.json'),
            '--plugin', str(self.base/'parent.lua'), '--preset', 'full', '-p'],
            capture_output=True, timeout=120)
        self.assertEqual(result.returncode, 0, result.stderr.decode() + result.stdout.decode())
        terminal = json.loads(result.stdout)
        self.assertEqual(terminal['status'], 'completed', terminal)
        return terminal

    def test_native_parent_deploys_and_collects_only_declared_output(self):
        plugin = '''local checked=false
        table.insert(hrns.hooks.before_finish,function() assert(checked) end)
        hrns.tool{name='launch',description='SSH integration',parameters=hrns.object({},{}),run=function()
          local r=hrns.delegate({version=1,id='remote',invocation_id='one',objective='use specialised tool',
            capabilities={write=true,exec=false},limits={max_requests=2}},
            {inputs={{from='seed.txt',to='input.txt'}},outputs={{from='out.txt',to='published.txt'}}},
            {remote='pi',preset='minimum',plugins={[[
              assert(not hrns.delegate)
              hrns.tool{name='special',description='transform',parameters=hrns.object({},{}),run=function()
                host.write('out.txt',host.read('input.txt')..'remote\\n')
                host.write('scratch.txt','not exported')
                return 'saved'
              end}
            ]]}})
          assert(r.artifacts_complete and r.cleanup_confirmed and r.backend=='ssh',hrns.encode(r))
          assert(r.result.status=='completed' and r.model_receipt.requests==2,hrns.encode(r))
          assert(r.deployment.remote=='pi' and #r.artifacts==1)
          assert(r.remote_receipt.worker_reaped and r.remote_receipt.status=='returned')
          checked=true; return r
        end}'''
        result = self.run_parent(plugin, [call('launch', {}), call('special', {}),
            finish(['out.txt', 'scratch.txt']), finish([])])
        self.assertEqual(result['usage']['requests'], 4)
        self.assertEqual((self.root/'published.txt').read_text(), 'seed\nremote\n')
        self.assertFalse((self.root/'scratch.txt').exists())
        self.assertFalse((self.root/'out.txt').exists())

    def test_pipeline_transfers_remote_artifact_to_local_child(self):
        (self.root/'step.lua').write_text("""hrns.tool{name='special',description='transform',
          parameters=hrns.object({},{}),run=function()
            host.write('out.txt',host.read('input.txt')..'step\\n');return 'saved'
          end}""")
        spec = dict(id='ssh-pipeline', output_prefix='runs', steps=[
            dict(id='remote', objective='transform', remote='pi', preset='minimum', plugins=['step.lua'],
                 inputs=[dict(from_='seed.txt', to='input.txt')], outputs=['out.txt'], limits=dict(max_requests=2)),
            dict(id='local', objective='transform remote output', after=['remote'], preset='minimum',
                 plugins=['step.lua'], inputs=[dict(step='remote', from_='out.txt', to='input.txt')],
                 outputs=['out.txt'], limits=dict(max_requests=2))])
        for step in spec['steps']:
            for item in step['inputs']:
                item['from'] = item.pop('from_')
        (self.root/'pipeline.json').write_text(json.dumps(spec))
        result = self.run_parent('', [call('run_pipeline', dict(specification='pipeline.json')),
            call('special', {}), finish(['out.txt']), call('special', {}), finish(['out.txt']), finish([])], subagents=2)
        reports = list((self.root/'runs').glob('*/report.json'))
        self.assertEqual(len(reports), 1)
        report = json.loads(reports[0].read_text())
        self.assertEqual(report['status'], 'completed', report)
        self.assertEqual(report['steps'][0]['deployment']['remote'], 'pi')
        self.assertEqual(report['steps'][1]['inputs'][0]['sha256'], report['steps'][0]['manifest']['out.txt']['sha256'])
        self.assertEqual((reports[0].parent/'local/output-1').read_text(), 'seed\nstep\nstep\n')
        self.assertEqual(result['usage']['requests'], 6)
        from test_native_web import Server
        server=Server(self.base, [], binary=BIN)
        try:
            row=next(row for row in server.api('/api/fleet')['rows'] if row['task']=='ssh-pipeline/remote')
            receipt=report['steps'][0]['remote_receipt']
            self.assertEqual(row['target'],'pi')
            self.assertFalse(row['deployment_requested'])
            self.assertEqual(row['seconds'],receipt['wall_seconds'])
            self.assertEqual(row['metrics_scope'],'remote_worker')
            expected=receipt['peaks_bytes'].get('VmHWM') if receipt['memory_available'] else None
            self.assertEqual(row['vmhwm_kib'],expected//1024 if expected else None)
        finally:
            server.close()

    def test_missing_output_is_not_published(self):
        plugin = """hrns.tool{name='launch',description='Missing output',parameters=hrns.object({},{}),run=function()
          local ok=pcall(hrns.delegate,{version=1,id='r',invocation_id='one',objective='finish without output',
            capabilities={write=true,exec=false},limits={max_requests=1}},
            {inputs=hrns.array({}),outputs={{from='missing.txt',to='must-not-exist.txt'}}},
            {remote='pi',preset='minimum',plugins=hrns.array({})})
          assert(not ok);return 'missing output refused'
        end}"""
        result = self.run_parent(plugin, [call('launch', {}), finish([]), finish([])])
        self.assertEqual(result['usage']['requests'], 3)
        self.assertFalse((self.root/'must-not-exist.txt').exists())

    def test_cleanup_failure_does_not_publish_remote_output(self):
        if os.environ.get('HRNS_SSH_HOST'):
            self.skipTest('fault injection uses the local fake SSH transport')
        Path(self.target['ssh']).write_text(
            '#!/bin/sh\nfor arg do last="$arg"; done\n'
            'case "$last" in *"rm -rf --"*|*" remote-clean "*) exit 73;; esac\n'
            'exec /bin/sh -c "$last"\n')
        plugin = """hrns.tool{name='launch',description='Cleanup fault',parameters=hrns.object({},{}),run=function()
          local ok,err=pcall(hrns.delegate,{version=1,id='r',invocation_id='one',objective='produce output',
            capabilities={write=true,exec=false},limits={max_requests=2}},
            {inputs=hrns.array({}),outputs={{from='out.txt',to='must-not-exist.txt'}}},
            {remote='pi',preset='minimum',plugins={[=[hrns.tool{name='produce',description='produce',
              parameters=hrns.object({},{}),run=function()host.write('out.txt','remote');return 'saved' end}]=]}})
          assert(not ok and tostring(err):find('remote cleanup unconfirmed',1,true),tostring(err))
          return 'cleanup failed; output withheld'
        end}"""
        self.run_parent(plugin, [call('launch', {}), call('produce', {}), finish(['out.txt']), finish([])])
        self.assertFalse((self.root/'must-not-exist.txt').exists())

    def test_unknown_target_refused_before_child_request(self):
        plugin = '''hrns.tool{name='launch',description='Reject missing target',parameters=hrns.object({},{}),run=function()
          local ok=pcall(hrns.delegate,{version=1,id='r',invocation_id='one',objective='x',
            capabilities={write=true,exec=false}}, {inputs=hrns.array({}),outputs=hrns.array({})},
            {remote='not-configured',preset='minimum',plugins=hrns.array({})})
          assert(not ok);return 'rejected'
        end}'''
        result = self.run_parent(plugin, [call('launch', {}), finish([])])
        self.assertEqual(result['usage']['requests'], 2)

if __name__ == '__main__':
    unittest.main()
