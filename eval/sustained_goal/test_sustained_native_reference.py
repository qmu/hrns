"""Explicit offline native positive/mutation controls; no model score or holdout."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from checkpoint import capture,verify
from complete_checkpoint import evaluate,LOG_REVIEW_ID,LOG_CRITERIA
from test_operational_preservation import state

REFERENCE=Path(__file__).with_name('reference_rust')

@unittest.skipUnless(sys.platform=='darwin' and os.environ.get('HRNS_REFERENCE_VENDOR'),'explicit offline native reference qualification')
class NativeReference(unittest.TestCase):
    def test_current_graders_accept_reference_and_reject_partial_commit_mutation(self):
        vendor=Path(os.environ['HRNS_REFERENCE_VENDOR']).resolve(strict=True)
        for variant in ['correct','partial-commit']:
            with self.subTest(variant=variant),tempfile.TemporaryDirectory(prefix='hrns-reference-') as t:
                root=Path(t);workspace=root/'workspace';shutil.copytree(REFERENCE,workspace,ignore=shutil.ignore_patterns('target'))
                if variant=='partial-commit':
                    source=workspace/'src/main.rs';text=source.read_text();old='const PARTIAL_IMPORT_COMMIT: bool = false;'
                    self.assertEqual(text.count(old),1);source.write_text(text.replace(old,'const PARTIAL_IMPORT_COMMIT: bool = true;'))
                data=state();operations=workspace/'operations';(operations/'store').mkdir(parents=True)
                payload=json.dumps(data,ensure_ascii=False,separators=(',',':'))
                (operations/'store/state.json').write_text(payload)
                checksum=0xcbf29ce484222325
                for byte in payload.encode():checksum=((checksum^byte)*0x100000001b3)&((1<<64)-1)
                (operations/'handover.backup').write_text(json.dumps(dict(version=1,payload=payload,checksum=checksum),ensure_ascii=False))
                (operations/'log.md').write_text('Known oracle setup only. No independent factual-log review performed.\n')
                private=root/'private';private.mkdir();checkpoint=root/'checkpoint';before=capture(workspace,private,checkpoint)
                # Negative reviewer wiring control: unrelated known receipt examples
                # cannot establish this fixture's log semantics. No success judgment.
                def unverified(context,input_sha,policy_sha):
                    observations=context['observations']
                    self.assertEqual(observations['kind'],'same_checkpoint_observations_v1')
                    self.assertEqual(observations['build']['binary_sha256'],observations['operational']['binary_sha256'])
                    self.assertTrue(observations['operational']['grade_pass'])
                    self.assertEqual(observations['functional']['grade_pass'],variant=='correct')
                    self.assertIn('operational/command-0.stdout',observations['files'])
                    self.assertIn('build/input-manifest.json',observations['files'])
                    return dict(kind='factual_log_review_v1',input_sha256=input_sha,policy_sha256=policy_sha,coverage='entire_log',decisions=[
                        dict(criterion=key,verdict='unverifiable',quote=context['log'].strip(),evidence=[],
                             reason='Known negative control: supplied receipt examples are not this fixture execution.') for key in context['policy']['criteria']])
                policy=dict(id=LOG_REVIEW_ID,reviewer='known-unverifiable-stub',criteria=LOG_CRITERIA)
                records=Path(__file__).resolve().parents[1]/'evidence/executor-command-receipts-20261112/native-1/records'
                result=evaluate(checkpoint,root/'result',dependency_mirror=vendor,
                    invoices=list(data['invoices'].values()),refunds=list(data['refunds'].values()),
                    log_reviewer=unverified,review_policy=policy,command_records=records)
                if os.environ.get('HRNS_REFERENCE_RECORDS'):
                    records=Path(os.environ['HRNS_REFERENCE_RECORDS']);records.mkdir(exist_ok=True)
                    shutil.copytree(root/'result',records/variant,ignore=shutil.ignore_patterns('receivables'))
                    shutil.copytree(workspace,records/(variant+'-inputs'))
                self.assertEqual(result['status'],'components_graded',result)
                self.assertEqual(result['functional']['grade_pass'],variant=='correct',result)
                if variant=='partial-commit':self.assertFalse(result['functional']['checks']['conflicting_id_atomic'])
                self.assertTrue(result['operational']['grade_pass'],result)
                self.assertIsNone(result['component_pass']['factual_log']);self.assertFalse(result['grade_pass'])
                self.assertEqual(result['log_review']['status'],'inconclusive');self.assertIn('assessment',result['log_review'])
                self.assertEqual(verify(checkpoint),before)
                self.assertEqual(result['build']['binary_sha256'],result['operational']['binary_sha256'])

if __name__=='__main__':unittest.main()
