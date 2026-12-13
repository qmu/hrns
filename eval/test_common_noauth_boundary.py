import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from run_coding_comparison_v1 import cell
from qualify_repeated_native_cells import qualify

class NoAuthBoundary(unittest.TestCase):
    def test_invalid_auth_selection_refuses_before_output_or_process(self):
        for plan,scripted in [(dict(qualification_empty_auth='yes'),False),(dict(qualification_empty_auth=True),True)]:
            with tempfile.TemporaryDirectory() as tmp,patch('run_coding_comparison_v1.subprocess.Popen') as spawn:
                root=Path(tmp)/'output'
                with self.assertRaises(ValueError):cell(plan,root,Path(tmp)/'wallet','csv-record','hrns',scripted)
                self.assertFalse(root.exists());spawn.assert_not_called()
    def test_noauth_driver_requires_new_neutral_contract_before_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/'output'
            with self.assertRaises(ValueError):qualify(root,'csv-record',parent_noauth=True)
            self.assertFalse(root.exists())

if __name__=='__main__':unittest.main()
