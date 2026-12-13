import copy,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from native_memory_task_v1 import test_registration as previous
from . import summary_budget_revision as revision


class SummaryBudgetRevision(unittest.TestCase):
    def test_revision_freezes_new_binary_without_changing_closed_contract(self):
        from .registration import design as closed_design
        self.assertNotEqual(closed_design()['qualified_linux_binary_sha256'],revision.BINARY)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);plan=previous.MemoryRegistration().fixture(root);plan.update(revision.design())
            artifact=json.loads((revision.ROOT/'eval/evidence/native-summary-budget-linux-v2-20261115/build.json').read_text())
            plan['artifact']=artifact;plan['runtime_plan']['hrns']=artifact['binary']
            plan['runtimes'][artifact['binary']]=artifact['binary_sha256']
            from native_memory_task_v1.registration import sha
            for name in revision.REQUIRED-set(plan['sources']):
                path=root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(name);plan['sources'][name]=sha(path)
            self.assertTrue(revision.verify_files(plan,root))
            bad=copy.deepcopy(plan);bad.update(kind='native_memory_quality_pilot_v2')
            with self.assertRaises(ValueError):revision.verify_files(bad,root)
            bad=copy.deepcopy(plan);bad['limits']['requests']=9
            with self.assertRaises(ValueError):revision.verify_files(bad,root)

    def test_unpushed_revision_never_starts_execution(self):
        with patch.object(revision,'verify_pushed',side_effect=ValueError('not pushed')),patch.object(revision,'execute') as execute:
            with self.assertRaises(ValueError):revision.run(Path('/not-pushed'))
            execute.assert_not_called()

    def test_observed_budget_is_typed_and_from_completed_compaction(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp);self.assertEqual(revision.summary_budgets(path),[])
            values=[dict(type='compaction',summary_body_budget_bytes=v) for v in (True,0,-1,'128',128)]
            values.append(dict(type='assistant',summary_body_budget_bytes=999))
            (path/'phase-2.stdout').write_text('\n'.join(json.dumps(dict(event=e)) for e in values))
            self.assertEqual(revision.summary_budgets(path),[128])

    def test_parent_dispatch_cannot_select_another_client(self):
        from frame_task_v1.parent import ParentSession
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);path=root/'plan.json';path.write_text(json.dumps(revision.design()))
            with patch.object(revision,'verify_pushed',return_value={}):
                with self.assertRaisesRegex(ValueError,'client changed'):
                    ParentSession(revision.ROOT/'target/debug/hrns','claude',root/'unused',registration=path)
            self.assertFalse((root/'unused').exists())
