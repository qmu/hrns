import copy
import unittest
from native_queue import checkpoint_observation


def job():
    return dict(status='queued',not_before=200,goal_progress=dict(status='waiting',revision=3,last_receipt=dict(revision=3),
        usage=dict(usage_complete=True,estimated=False,unaccounted_requests=0)))


class CheckpointObserverTests(unittest.TestCase):
    def test_multiple_iterations_are_not_forced_into_one_per_event(self):
        result=checkpoint_observation(job(),1,now=100)
        self.assertEqual(result['kind'],'settled_waiting')
        self.assertEqual(result['acceptance'],'not_assessed');self.assertEqual(result['quiescence'],'not_established')
        self.assertIsNone(checkpoint_observation(job(),4,now=100))

    def test_unknown_usage_unseen_note_due_wakeup_and_inflight_work_are_not_ready(self):
        changes=[('status','running'),('not_before',100),('cancel_requested_at',10),('goal_note_input',{'index':1}),
            ('goal_notes',[{'id':'new'}]),('goal_notes_delivered',True)]
        for key,value in changes:
            j=job();j[key]=value
            self.assertIsNone(checkpoint_observation(j,1,now=100),key)
        for change in [dict(status='active'),dict(revision=True),dict(last_receipt=dict(revision=2)),
            dict(usage=dict(usage_complete=False,estimated=True,unaccounted_requests=1))]:
            j=job();j['goal_progress'].update(change);self.assertIsNone(checkpoint_observation(j,1,now=100))

    def test_observation_timeout_never_stops_or_replays_the_owner(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import Mock,patch
        from native_queue import NativeQueueGoal
        observer=NativeQueueGoal.__new__(NativeQueueGoal)
        observer.process=Mock();observer.process.poll.return_value=None
        observer.observe=Mock(return_value=dict(status='running'))
        with tempfile.TemporaryDirectory() as tmp:
            observer.private=Path(tmp)
            with patch('native_queue.time.monotonic',side_effect=[0,0,2]),patch('native_queue.time.sleep'):
                with self.assertRaises(TimeoutError):observer.wait_checkpoint(1,minimum_revision=1)
            self.assertEqual(list(Path(tmp).iterdir()),[])
        observer.process.terminate.assert_not_called();observer.process.kill.assert_not_called()
        observer.observe.assert_called_once()

    def test_terminal_unknown_is_observed_without_turning_into_acceptance(self):
        j=job();j['status']='unknown';j['goal_progress']['usage']['estimated']=True
        result=checkpoint_observation(j,1,now=100)
        self.assertEqual(result['kind'],'terminal');self.assertFalse(result['known_usage'])
        self.assertEqual(result['acceptance'],'not_assessed')
