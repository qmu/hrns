"""Synthetic event-stream controls; kernel/ptrace integration remains separate."""
import json
import os
from pathlib import Path
import unittest
import uuid

from container_worker import Docker


@unittest.skipUnless(os.environ.get('HRNS_SOURCE_READ_STATE_PROBE') and os.environ.get('HRNS_CONTAINER_HELPER_IMAGE'),
                     'explicit ARM64 state probe and immutable helper image required')
class SourceReadStateTests(unittest.TestCase):
    def observe(self, mode):
        docker=Docker();image=os.environ['HRNS_CONTAINER_HELPER_IMAGE'];docker.inspect(image)
        probe=Path(os.environ['HRNS_SOURCE_READ_STATE_PROBE']).resolve(strict=True)
        name='hrns-read-state-'+uuid.uuid4().hex;owner=uuid.uuid4().hex
        docker.run(['create','--name',name,'--label','io.hrns.executor.owner='+owner,
            '--pull=never','--network=none','--read-only','--user=65532:65532','--cap-drop=ALL',
            '--security-opt','no-new-privileges:true','--memory=16m','--memory-swap=16m',
            '--pids-limit=8','--cpus=1','--log-driver=none','--entrypoint=/phase-probe',
            '--mount',f'type=bind,src={probe},dst=/phase-probe,readonly',image,mode])
        try:
            return json.loads(docker.run(['start','--attach',name]))
        finally:
            metadata=json.loads(docker.run(['inspect',name]))[0]
            self.assertEqual(metadata['Config']['Labels']['io.hrns.executor.owner'],owner)
            docker.run(['rm','--force',name])

    def test_initial_unpaired_exit_is_still_permitted(self):
        self.assertEqual(self.observe('initial-exit'),dict(initial_exit=0))

    def test_unpaired_exit_after_number_zero_roundtrip_is_rejected(self):
        self.assertEqual(self.observe('zero-pair'),dict(entry=0,matched_exit=0,unpaired_exit=-1))

    def test_unpaired_exit_after_nonzero_roundtrip_is_rejected(self):
        self.assertEqual(self.observe('nonzero-pair'),dict(entry=0,matched_exit=0,unpaired_exit=-1))

    def test_reused_thread_slot_gets_fresh_initial_phase(self):
        self.assertEqual(self.observe('slot-reuse'),dict(entry=0,matched_exit=0,cleanup=0,
                                                       same_slot=True,fresh_initial_exit=0))


if __name__=='__main__':unittest.main()
