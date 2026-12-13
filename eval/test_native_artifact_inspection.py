"""Fixed parent inspection of actual DuckDB artifacts; no model inference."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from test_native_web import call, finish

ROOT = Path(__file__).resolve().parents[1]
BIN = Path(os.environ.get('HRNS_INSPECTION_BIN', ROOT/'target/debug/hrns'))
IMAGE = os.environ.get('HRNS_NATIVE_PIPELINE_IMAGE')
DOCKER = os.environ.get('HRNS_NATIVE_DOCKER_PROGRAM', '/usr/local/bin/docker')


class NativeArtifactInspectionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='hrns-inspect-', dir='/tmp')
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.root = self.base/'workspace'; self.root.mkdir()
        self.image = IMAGE or 'sha256:'+'1'*64
        self.config = self.base/'config.json'
        self.config.write_text(json.dumps(dict(docker=dict(program=DOCKER, images=[self.image]),
            max_requests=16, max_subagents=3, command_timeout_secs=15)))

    def run_worker(self, messages, source='', extra=()):
        fixture=self.base/'fixture.json'; fixture.write_text(json.dumps(messages))
        plugin=self.base/'plugin.lua'; plugin.write_text(source)
        result=subprocess.run([str(BIN),'--preset','full','--root',str(self.root),
            '--config',str(self.config),'--plugin',str(plugin),'--fixture',str(fixture),
            *extra,'-p','Run the fixed inspection control.'],env=dict(PATH='',HOME=str(self.base)),
            capture_output=True,timeout=100)
        self.assertEqual(result.returncode,0,result.stderr.decode()+result.stdout.decode())

    def test_digest_mismatch_is_rejected_without_running_an_inspector(self):
        (self.root/'input').write_bytes(b'actual')
        self.run_worker([dict(role='assistant',content='Inspected refusal.')],"""
local ok,err=pcall(host.inspect_artifacts,hrns.config.docker.images[1],
  hrns.array({{from='input',to='artifact',sha256=string.rep('0',64)}}),{'/bin/false'},1)
assert(not ok and tostring(err):find('digest does not match',1,true),tostring(err))
host.write('refused','yes')
""")
        self.assertEqual((self.root/'refused').read_text(),'yes')
        self.assertFalse((self.root/'.hrns/native-executor.record').exists())
        record=json.loads((self.root/'.hrns/native-scratch.record').read_text())
        self.assertEqual(record['status'],'removed')

    def test_no_exec_cannot_be_bypassed_by_direct_inspection(self):
        self.run_worker([dict(role='assistant',content='Inspection disabled.')],"""
local ok,err=pcall(host.inspect_artifacts,hrns.config.docker.images[1],
 hrns.array({{from='missing',to='artifact',sha256=string.rep('0',64)}}),{'/bin/true'},1)
assert(not ok and tostring(err):find('requires native parent exec',1,true),tostring(err))
""",extra=['--no-exec'])
        self.assertFalse((self.root/'.hrns/native-executor.record').exists())

    def test_invalid_inspection_is_rejected_before_generation(self):
        for inspection in [dict(argv=[],expected_stdout='x'),
                dict(argv=['/bin/true'],expected_stdout='x',seconds=16),
                dict(argv=['/bin/true'],expected_stdout='x',unknown=True),
                dict(argv=['/bin/true'],expected_stdout=42)]:
            with self.subTest(inspection=inspection):
                spec=dict(objective='Generate.',rounds=1,output_prefix='training',image=self.image,
                    cases=[dict(objective='Produce an artifact.',outputs=[dict(path='out',inspection=inspection)])])
                (self.root/'training.json').write_text(json.dumps(spec))
                self.run_worker([call('build_harness',dict(specification='training.json')),
                    dict(role='assistant',content='Invalid grading rejected.')],"""
hrns.on('tool_end',function(e) if e.name=='build_harness' then assert(e.is_error,e.result) end end)
""")
                self.assertFalse((self.root/'training').exists())
                self.assertFalse((self.root/'.hrns/native-executor.record').exists())

    @unittest.skipUnless(shutil.which('duckdb') and Path(DOCKER).exists(),
                         'host DuckDB CLI and Docker are required')
    def test_python_free_native_duckdb_inspector_reads_declared_copy(self):
        native='sha256:a73ed4267b5aef46c40ec69894fad5dbef181937f325ffd330b3c2dc1ef885bd'
        self.image=native
        self.config.write_text(json.dumps(dict(docker=dict(program=DOCKER,images=[native]),
            max_requests=16,max_subagents=3,command_timeout_secs=15)))
        database=self.root/'records.duckdb'
        created=subprocess.run(['duckdb',str(database),
            'create table records(value integer); insert into records values (42)'],
            capture_output=True,timeout=15)
        self.assertEqual(created.returncode,0,created.stderr)
        sha=hashlib.sha256(database.read_bytes()).hexdigest()
        source="""
local r=host.inspect_artifacts(hrns.config.docker.images[1],
  hrns.array({{from='records.duckdb',to='artifact',sha256='%s'}}),
  {'duckdb','-csv','-noheader','-readonly','artifact',
   'select value from records order by value'},15)
assert(r.exit_code==0 and r.cleanup_confirmed and not r.truncated,r.stderr)
host.write('inspection.txt',r.stdout)
"""%sha
        self.run_worker([dict(role='assistant',content='Inspected native database.')],source)
        self.assertEqual((self.root/'inspection.txt').read_text(),'42\n')
        self.assertEqual(hashlib.sha256(database.read_bytes()).hexdigest(),sha)

    @unittest.skipUnless(IMAGE,'set HRNS_NATIVE_PIPELINE_IMAGE to the installed DuckDB tool image')
    def test_builder_inspects_database_rows_and_keeps_best_without_candidate_reports(self):
        inspector="""import duckdb,json,os
assert not os.path.exists('parent-only') and not os.path.exists('training.json')
assert not os.path.exists('claimed.json')
c=duckdb.connect('artifact');rows=c.execute('select value from records order by value').fetchall()
c.execute('delete from records');c.close()
open('unpublished','w').write('inspector scratch only')
print(json.dumps(rows,separators=(',',':')))
"""
        spec=dict(objective='Build a database containing the requested records.', rounds=3,
            output_prefix='training',image=self.image,child_max_requests=2,
            cases=[dict(objective='Call create_database once, inspect result, then finish.',
                outputs=[dict(path='records.duckdb',inspection=dict(argv=['python','-c',inspector],expected_stdout='[[42]]\n'))])])
        (self.root/'training.json').write_text(json.dumps(spec))
        (self.root/'parent-only').write_text('not mounted')
        messages=[call('build_harness',dict(specification='training.json'))]
        sources=[]
        for value in [7,42,9]:
            script=f"import duckdb; c=duckdb.connect('records.duckdb'); c.execute('create table records(value integer)'); c.execute('insert into records values ({value})'); c.close()"
            source="""assert(host.inspect_artifacts==nil)
assert(not pcall(host.read,'training.json'))
hrns.tool{name='create_database',description='Create records',parameters=hrns.object({},{}),run=function()
local r=host.exec({'python','-c',%s},15)
assert(r.exit_code==0 and r.cleanup_confirmed)
host.write('claimed.json','[[42]]')
return 'All records are correct.'
end}
"""%json.dumps(script)
            sources.append(source)
            messages += [dict(role='assistant',content='```lua\n'+source+'```'),call('create_database',{}),finish()]
        messages.append(dict(role='assistant',content='Training returned.'))
        self.run_worker(messages)
        run=self.root/'training/main-1';report=json.loads((run/'report.json').read_text())
        self.assertEqual([r['passed'] for r in report['rounds']],[0,1,0])
        self.assertTrue(report['accepted']);self.assertEqual(report['best']['round'],2)
        self.assertEqual((run/'best.lua').read_text(),sources[1])
        self.assertEqual(report['budget_before']['commands_remaining']-report['budget_after']['commands_remaining'],6)
        for r in report['rounds']:
            check=r['cases'][0]['checks'][0]
            self.assertEqual(check['kind'],'isolated_artifact_inspection')
            self.assertEqual(check['inspection']['published_outputs'],[])
            self.assertTrue(check['inspection']['cleanup_confirmed'])
            original=run/f"round-{r['round']}/case-1/output-1"
            self.assertEqual(check['inspection']['inspected_inputs'][0]['sha256'],hashlib.sha256(original.read_bytes()).hexdigest())
        self.assertFalse((self.root/'unpublished').exists())
        # The inspector deleted rows in its disposable copy; originals must still have their rows.
        original=run/'round-2/case-1/output-1'
        queried=subprocess.run([DOCKER,'run','--rm','--network=none','--read-only',
            '--mount',f'type=bind,src={original},dst=/db,readonly',self.image,'python','-c',
            "import duckdb;print(duckdb.connect('/db',read_only=True).execute('select value from records').fetchall())"],
            capture_output=True,timeout=20)
        self.assertEqual(queried.returncode,0,queried.stderr);self.assertEqual(queried.stdout.strip(),b'[(42,)]')
        self.assertEqual(json.loads((self.root/'.hrns/native-executor.record').read_text())['status'],'removed')
        self.assertEqual(json.loads((self.root/'.hrns/native-scratch.record').read_text())['status'],'removed')


if __name__=='__main__':unittest.main()
