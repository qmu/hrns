import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import run_concise_descriptions_ab as pilot


class GuidancePilotTests(unittest.TestCase):
    def test_uncertain_grading_stops_after_known_failure_without_retry(self):
        with tempfile.TemporaryDirectory() as temporary:
            base=Path(temporary);path=base/'plan.json';path.write_text(json.dumps(dict(recipe='/operator/recipe.lua')))
            rows=[dict(status='unaccepted',grade=dict(measured=True)),dict(status='inconclusive',grade=dict(measured=False))]
            with patch.object(pilot,'validate'),patch.object(pilot,'cell',side_effect=rows) as cell,patch.object(pilot,'uncertain',return_value=False):
                self.assertFalse(pilot.run(path,base/'run-1'))
            result=json.loads((base/'run-1/result.json').read_text())
            self.assertEqual(cell.call_count,2)
            self.assertEqual(result['unexercised'],pilot.ORDER[2:])
            self.assertEqual(cell.call_args_list[0].args[0]['coding_plugins'],[])
            self.assertEqual(cell.call_args_list[1].args[0]['coding_plugins'],['/operator/recipe.lua'])
            self.assertEqual(result['rows'][0]['status'],'unaccepted')

    def test_pushed_archive_verification_handles_binary_and_rejects_new_local_bytes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)
            def git(*args):return subprocess.run(['git','-c','core.hooksPath=/dev/null','-c','commit.gpgsign=false','-c','user.name=Fixture','-c','user.email=fixture@example.invalid',*args],cwd=root,capture_output=True,check=True)
            git('init','-b','main');source=root/'source with spaces.bin';source.write_bytes(b'\x00original\xff')
            git('add','.');git('commit','-m','fixture');git('branch','frozen');git('branch','--set-upstream-to=frozen','main')
            with patch.object(pilot,'ROOT',root):
                pilot.verify_pushed({source.name:pilot.digest(source)})
                source.write_bytes(b'\x00changed\xff')
                with self.assertRaises(AssertionError):pilot.verify_pushed({source.name:pilot.digest(source)})


if __name__=='__main__':unittest.main()
