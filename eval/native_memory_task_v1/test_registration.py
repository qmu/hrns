import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from .registration import REQUIRED,design,sha,verify_files
from . import live

ROOT=Path(__file__).resolve().parents[2]


class MemoryRegistration(unittest.TestCase):
    def fixture(self,root):
        artifact=json.loads((ROOT/'eval/evidence/native-memory-usage-linux-20261115/build.json').read_text())
        parent=root/'parent';parent.write_text('test parent identity only')
        docker=root/'docker';docker.write_text('test Docker identity only')
        sources={}
        for name in REQUIRED:
            path=root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(name);sources[name]=sha(path)
        runtime=dict(docker=str(docker),hrns=artifact['binary'],helper_image='sha256:'+'a'*64,rust_image='sha256:'+'b'*64)
        return dict(design(),parent=str(parent),runtime_plan=runtime,sources=sources,
            runtimes={str(parent):sha(parent),str(docker):sha(docker),artifact['binary']:artifact['binary_sha256']},
            artifact=artifact,output='eval/evidence/test-memory',notes='unit fixture, never executed')

    def test_design_budget_is_not_mutable_through_a_returned_plan(self):
        plan=design();plan['limits']['requests']=999
        self.assertEqual(design()['limits']['requests'],8)

    def test_fixed_contract_and_each_mutation_before_any_execution(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);plan=self.fixture(root);self.assertTrue(verify_files(plan,root))
            mutations=[lambda p:p.update(kind='native_journal_comparison_v1'),lambda p:p.update(client='claude'),
                lambda p:p.update(attempts=True),lambda p:p['limits'].update(requests=9),
                lambda p:p['model'].update(thinking='adaptive'),lambda p:p.update(output='../escape'),
                lambda p:p.update(parent_factory='synthetic'),lambda p:p['runtime_plan'].update(endpoint='http://anything'),
                lambda p:p['artifact'].update(binary_sha256='0'*64),lambda p:p['sources'].pop('eval/native_memory_task_v1/live.py'),
                lambda p:p['runtimes'].update({p['parent']:'0'*64})]
            for mutate in mutations:
                bad=copy.deepcopy(plan);mutate(bad)
                with self.assertRaises((ValueError,KeyError)):verify_files(bad,root)

    def test_unpushed_plan_never_constructs_parent_or_engine(self):
        with patch.object(live,'verify_pushed',side_effect=ValueError('not pushed')),patch.object(live,'ParentSession') as parent,patch.object(live,'execute') as execute:
            with self.assertRaises(ValueError):live.run(Path('/not-registered'))
            parent.assert_not_called();execute.assert_not_called()

    def test_parent_memory_dispatch_rejects_non_hrns_client(self):
        from frame_task_v1.parent import ParentSession
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'plan.json';path.write_text(json.dumps(dict(kind='native_memory_quality_pilot_v1')))
            with patch('native_memory_task_v1.registration.verify_pushed',return_value=dict(kind='native_memory_quality_pilot_v1')):
                with self.assertRaisesRegex(ValueError,'client changed'):
                    ParentSession(ROOT/'target/debug/hrns','claude',Path(temp)/'unused',registration=path)
            self.assertFalse((Path(temp)/'unused').exists())
