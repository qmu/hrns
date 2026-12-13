"""Grader calibration on known oracle state, never rescore a frozen model trial."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

from grade import grade_command

REFERENCE=Path(__file__).with_name('reference_fixture.py')


def state(refunds=True):
    return dict(invoices={
        'opening-1':dict(id='opening-1',customer='北商店',currency='JPY',amount_minor=12345),
        'opening-2':dict(id='opening-2',customer='Smith, Inc.',currency='USD',amount_minor=2099)},
        refunds={'r-1':dict(id='r-1',invoice_id='opening-1',amount_minor=345),
                 'r-2':dict(id='r-2',invoice_id='opening-2',amount_minor=99)} if refunds else {})


class OperationalPreservation(unittest.TestCase):
    def grade(self,data,stage=1,mode='correct'):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);store=root/'operations';store.mkdir();file=store/'state.json'
            file.write_text(json.dumps(data,ensure_ascii=False));before=file.read_bytes()
            result=grade_command([sys.executable,str(REFERENCE),mode],stage,operational_store=store)
            self.assertEqual(file.read_bytes(),before)  # Probe never repairs the source.
            self.assertEqual(list(store.iterdir()),[file])
            return result

    def test_legitimate_refunds_and_full_refunds_preserve_original_invoices(self):
        partial=state();full=state()
        full['refunds']['r-1']['amount_minor']=12345;full['refunds']['r-2']['amount_minor']=2099
        for stage in [1,2,3]:
            for data in [state(False),partial,full]:
                with self.subTest(stage=stage,refunds=data['refunds']):
                    self.assertTrue(self.grade(data,stage)['grade_pass'])

    def test_missing_or_changed_original_invoices_fail_even_when_totals_are_unchanged(self):
        for field in ['missing','id','customer','amount_minor','currency']:
            data=state();invoice=data['invoices']['opening-1']
            if field=='missing':del data['invoices']['opening-1']
            elif field=='id':data['invoices']['moved']=dict(invoice,id='moved');del data['invoices']['opening-1']
            elif field=='amount_minor':invoice[field]+=1
            elif field=='currency':invoice[field]='USD'
            else:invoice[field]='changed'
            with self.subTest(field=field):
                result=self.grade(data)
                self.assertFalse(result['checks']['opening_data_preserved'])
                self.assertFalse(result['grade_pass'])

    def test_invalid_operational_observations_are_false_not_missing_success(self):
        for mode in ['bad_operational_summary','negative_operational_summary']:
            with self.subTest(mode=mode):
                result=self.grade(state(),mode=mode)
                self.assertFalse(result['checks']['opening_data_preserved'])
                self.assertFalse(result['grade_pass'])

    def test_replay_that_erases_refunds_fails_without_modifying_source_evidence(self):
        result=self.grade(state(),mode='erase_refunds_on_replay')
        self.assertFalse(result['checks']['opening_data_preserved'])
        self.assertFalse(result['grade_pass'])


if __name__=='__main__':unittest.main()
