import json,os,tempfile,unittest
from pathlib import Path
from provider_pause import observe
from registered_four_client_comparison import order,task_inputs
class Pause(unittest.TestCase):
    def test_missing_and_explicit_states_do_not_attest_provider_availability(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);self.assertFalse(observe(root)['blocked'])
            p=root/'inference-pause.json'
            for paused in (False,True):
                p.write_text(json.dumps(dict(paused=paused)));p.chmod(0o600)
                r=observe(root);self.assertEqual(r['blocked'],paused);self.assertFalse(r['provider_availability_verified'])
    def test_invalid_public_symlink_and_fifo_fail_closed(self):
        for variant in ('invalid','public','symlink','fifo'):
            with tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);p=root/'inference-pause.json'
                if variant=='symlink':
                    target=root/'private';target.write_text('{"paused":false}');target.chmod(0o600);p.symlink_to(target)
                elif variant=='fifo':os.mkfifo(p,0o600)
                else:p.write_text('bad' if variant=='invalid' else '{"paused":false}');p.chmod(0o644 if variant=='public' else 0o600)
                self.assertTrue(observe(root)['blocked'])
    def test_sixty_unique_trials_and_five_contracts(self):
        rows=order();self.assertEqual(len(rows),60);self.assertEqual(len({(r['task'],r['client'],r['repeat']) for r in rows}),60)
        self.assertEqual(len(task_inputs()),5)
if __name__=='__main__':unittest.main()
