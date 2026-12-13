import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from native_memory_task_v1 import test_registration as previous
from .registration import REQUIRED,design,sha,verify_files
from . import live


class StagedRegistration(unittest.TestCase):
    def test_fixed_staging_and_source_identity(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);plan=previous.MemoryRegistration().fixture(root)
            plan.update(design())
            for name in REQUIRED-set(plan['sources']):
                p=root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(name);plan['sources'][name]=sha(p)
            self.assertTrue(verify_files(plan,root))
            mutations=[lambda p:p['task'].update(phase1_local_requests=8),
                lambda p:p['task'].update(preparation_tools=['read','write']),
                lambda p:p['task'].update(phase2_context_bytes=32768),
                lambda p:p.update(kind='native_memory_quality_pilot_v1'),
                lambda p:p.update(task_definition='native_memory_task_v1'),
                lambda p:p['sources'].pop('eval/native_memory_task_v2/oracle.py')]
            for mutate in mutations:
                bad=copy.deepcopy(plan);mutate(bad)
                with self.assertRaises(ValueError):verify_files(bad,root)

    def test_unpushed_plan_cannot_enter_engine(self):
        with patch.object(live,'verify_pushed',side_effect=ValueError('not pushed')),patch.object(live,'ParentSession') as parent,patch.object(live,'execute') as engine:
            with self.assertRaises(ValueError):live.run(Path('/not-registered'))
            parent.assert_not_called();engine.assert_not_called()

    def test_parent_dispatch_rejects_other_client(self):
        from frame_task_v1.parent import ParentSession
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp)/'plan.json';p.write_text(json.dumps(dict(kind='native_memory_quality_pilot_v2')))
            with patch('native_memory_task_v2.registration.verify_pushed',return_value={}):
                with self.assertRaisesRegex(ValueError,'client changed'):
                    ParentSession(Path(__file__).resolve().parents[2]/'target/debug/hrns','claude',Path(temp)/'unused',registration=p)
            self.assertFalse((Path(temp)/'unused').exists())
