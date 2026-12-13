import hashlib
import tempfile
import unittest
from pathlib import Path

from run_hrns_queue_chain_live import check_artifacts


class ChainArtifactChecks(unittest.TestCase):
    def test_requires_exact_outputs_and_matching_handoff_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            first=root/'runs/one/output-1'
            second=root/'runs/two/output-1'
            first.parent.mkdir(parents=True)
            second.parent.mkdir(parents=True)
            first.write_text('7\n')
            second.write_text('14\n')
            digest=hashlib.sha256(first.read_bytes()).hexdigest()
            plan={'first_step_id':'one','second_step_id':'two','first_output':'number.txt',
                'expected_first_artifact':'7\n','expected_second_artifact':'14\n'}
            report={'run':'runs','steps':[
                {'id':'one','manifest':{'number.txt':{'sha256':digest}}},
                {'id':'two','inputs':[{'sha256':digest}]}]}
            self.assertEqual(check_artifacts(root,report,plan),(True,True))
            report['steps'][1]['inputs'][0]['sha256']='0'*64
            self.assertEqual(check_artifacts(root,report,plan),(True,False))
            report['steps'][1]['inputs'][0]['sha256']=digest
            second.write_text('13\n')
            self.assertEqual(check_artifacts(root,report,plan),(False,True))


if __name__=='__main__': unittest.main()
