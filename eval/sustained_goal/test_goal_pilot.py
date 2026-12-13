"""Failed checkpoints never become rescue prompts or stop candidate-owned work."""
import unittest
from pathlib import Path
import tempfile
from budget import Budget
from goal_pilot import drive_goal,goal_admission


class GoalDriver(unittest.TestCase):
    def test_real_wallet_pending_and_halt_block_new_invocations(self):
        with tempfile.TemporaryDirectory() as temporary:
            prices=dict(input=1000000,cached=100000,cache_write=2000000,output=4000000)
            cap=dict(tokens=1000000,micro_usd=10000000,requests=4)
            def wallet():return Budget(Path(temporary)/'wallet',prices,cap,cap)
            self.assertTrue(goal_admission(wallet,'goal'))
            instance=wallet();instance.reserve('pending','goal',100,16);instance.close()
            self.assertFalse(goal_admission(wallet,'goal'))
            instance=wallet();instance.settle('pending',dict(input=1,cached=0,cache_write=0,output=1));instance.close()
            self.assertTrue(goal_admission(wallet,'goal'))
            instance=wallet();instance.halt('synthetic stop');instance.close()
            self.assertFalse(goal_admission(wallet,'goal'))

    def test_partial_work_is_observed_without_feedback_and_false_completion_stays_false(self):
        events=iter([dict(status='continue',revision=1),dict(status='claimed_completed',revision=2)])
        instances=[];observations=[];progress=[]
        class Controller:
            def step(self,now,timeout):return next(events)
        def make():
            instances.append(Controller());return instances[-1]
        def observe(index):
            observations.append(index);return dict(status='graded',grade_pass=False,feedback='DO_NOT_DELIVER')
        result=drive_goal(make,lambda:1000,20,observe,progress.append)
        self.assertEqual(len(instances),2)
        self.assertEqual(observations,[0,1])
        self.assertFalse(result['goal_accepted'])
        self.assertNotIn('DO_NOT_DELIVER',str(progress))

    def test_wait_poll_does_not_create_a_checkpoint_or_request(self):
        events=iter([dict(status='waiting',revision=1),dict(status='waiting',next_at=1002),dict(status='claimed_completed',revision=2)])
        class Controller:
            def step(self,now,timeout):return next(events)
        sleeps=[];observations=[]
        result=drive_goal(Controller,lambda:1000,20,lambda index:observations.append(index) or dict(status='graded',grade_pass=True),lambda x:None,sleeps.append)
        self.assertEqual(observations,[0,1]);self.assertEqual(sleeps,[1]);self.assertTrue(result['goal_accepted'])


if __name__=='__main__':unittest.main()
