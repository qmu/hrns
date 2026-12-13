import unittest
from frame_task_v1.task_registry import selected,comparison_profile
from frame_openai_fixture import FrameScript

class Profiles(unittest.TestCase):
    def test_invalid_native_qualification_client_selection_refuses_before_output(self):
        from pathlib import Path
        from qualify_repeated_native_cells import qualify
        for clients in [[],['hrns','hrns'],['unknown'],'hrns']:
            with self.assertRaises(ValueError):qualify(Path('/unused-output'),'frame-repair',clients=clients)

    def test_five_registered_families_share_explicit_image_and_keep_test_requirements(self):
        expected={'frame-repair':5,'journal-repair':5,'graph-build':1,'csv-record':2,'ttl-cache':2}
        images=set()
        for name,minimum in expected.items():
            oracle,_,_=selected(name);profile=comparison_profile(name);images.add(profile['rust_image'])
            self.assertEqual(profile['minimum_final_source_tests'],minimum)
            fixture=FrameScript('hrns',name,'synthetic');self.assertEqual(fixture.minimum_tests,minimum)
            self.assertTrue(fixture.writes);self.assertEqual(fixture.final_step,len(fixture.writes)+3)
            self.assertNotIn('tests/regression.rs',oracle.seed())
        self.assertEqual(len(images),1)
        with self.assertRaises(ValueError):comparison_profile('unknown')

if __name__=='__main__':unittest.main()
