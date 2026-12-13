from pathlib import Path
import tempfile
import unittest
from review_observations import collect

class ReviewObservations(unittest.TestCase):
    def fixture(self,root):
        for name in ['build','functional-probes','operational']:(root/name).mkdir()
        for name in ['build.stdout','build.stderr','build-invocation.json','input-manifest.json']:(root/'build'/name).write_text('fixture')
        (root/'operational/command-0.stdout').write_text('[{"balance_minor":12000}]')
        return dict(build={'binary_sha256':'a'*64},functional={'grade_pass':True},operational={'grade_pass':True})

    def test_exact_content_hashes_and_empty_output_retained(self):
        import hashlib
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);args=self.fixture(root);(root/'build/build.stderr').write_bytes(b'')
            result=collect(root,**args);files=result['files']
            self.assertEqual(files['build/build.stderr']['bytes'],0)
            row=files['operational/command-0.stdout']
            self.assertEqual(row['sha256'],hashlib.sha256(row['content'].encode()).hexdigest())
            self.assertEqual(row['encoding'],'utf-8')

    def test_linked_and_oversized_observations_refused(self):
        for case in ['symlink','hardlink','large']:
            with self.subTest(case=case),tempfile.TemporaryDirectory() as t:
                root=Path(t);args=self.fixture(root);file=root/'operational/extra'
                if case=='symlink':file.symlink_to(root/'build/build.stdout')
                elif case=='hardlink':file.hardlink_to(root/'build/build.stdout')
                else:file.write_bytes(b'x'*(1024*1024+1))
                with self.assertRaises((ValueError,OSError)):collect(root,**args)
