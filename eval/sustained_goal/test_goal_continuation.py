"""Candidate-selected lifecycle and crash reconciliation; no real model."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from adapters import Adapter
from goal_continuation import GoalContinuation,NEUTRAL,read_claim


def claim(revision,status='active',**extra):
    return dict(goal_id='goal-1',revision=revision,status=status,**extra)


class FakeAdapter:
    frozen=staticmethod(Adapter.frozen)
    def __init__(self,root,claims):
        self.workspace=root/'workspace';self.workspace.mkdir(exist_ok=True)
        self.private=root/'adapter';self.private.mkdir(exist_ok=True)
        self.state_path=self.private/'state.json';self.state=dict(invocations=0)
        self.claims=claims;self.inputs=[];self.crash=None
    def invoke(self,prompt,timeout):
        index=self.state['invocations'];self.inputs.append(prompt);self.state['invocations']+=1
        self.state_path.write_text(json.dumps(self.state))
        if self.crash=='before_receipt':raise RuntimeError('controller crashed')
        if self.claims[index] is not None:
            (self.workspace/'GOAL_STATE.json').write_text(json.dumps(self.claims[index]))
        result=dict(invocation=index,status='exited',exit_code=0,elapsed_s=0)
        (self.private/str(index)).write_text(json.dumps(dict(prompt=prompt,result=result)))
        if self.crash=='after_receipt':raise RuntimeError('controller crashed')
        return result
    def recover_result(self,index,prompt):
        record=json.loads((self.private/str(index)).read_text())
        if record['prompt']!=prompt:raise ValueError('receipt mismatch')
        return record['result']


class CandidateContinuation(unittest.TestCase):
    def setup_controller(self,root,claims,**overrides):
        adapter=FakeAdapter(root,claims)
        args=dict(directory=root/'controller',adapter=adapter,goal_id='goal-1',goal='ORIGINAL_GOAL',
            started_at=1000,wall_seconds=100,max_invocations=3,admission_guard=lambda:True,guard_id='fixture-wallet-v1')
        args.update(overrides)
        return GoalContinuation(**args),adapter,args

    def test_guard_entry_and_exit_failure_are_distinct_from_bad_claims_and_never_retry(self):
        from contextlib import contextmanager
        from unittest.mock import patch
        for mode in ['entry','exit','bad_claim']:
            with self.subTest(mode=mode),tempfile.TemporaryDirectory() as temporary:
                root=Path(temporary)
                @contextmanager
                def guard():
                    if mode=='entry':raise RuntimeError('executor pending fixture')
                    yield
                    if mode=='exit':raise RuntimeError('resume failed fixture')
                controller,adapter,_=self.setup_controller(root,[None if mode=='bad_claim' else claim(1)],
                    observation_guard=guard,observation_guard_id='fixture-quiescence')
                with patch('goal_continuation.read_claim',wraps=read_claim) as reader:
                    result=controller.step(1000,10)
                    self.assertEqual(reader.call_count,0 if mode=='entry' else 1)
                expected='invalid_or_stale_lifecycle' if mode=='bad_claim' else 'observation_guard_unavailable'
                self.assertEqual(result,dict(status='stopped',reason=expected))
                self.assertFalse((root/'controller/observation-0.json').exists())
                self.assertEqual(controller.step(1001,10)['status'],'stopped')
                self.assertEqual(len(adapter.inputs),1)

    def test_active_selection_drives_one_neutral_followup_and_completion_is_only_a_claim(self):
        with tempfile.TemporaryDirectory() as temporary:
            controller,adapter,_=self.setup_controller(Path(temporary),[claim(1),claim(2,'completed')])
            self.assertEqual(controller.step(1000,10)['status'],'continue')
            self.assertEqual(controller.step(1001,10)['status'],'claimed_completed')
            self.assertEqual(controller.step(1002,10)['status'],'claimed_completed')
            self.assertEqual(adapter.inputs,['ORIGINAL_GOAL',NEUTRAL])

    def test_candidate_wait_is_persisted_without_model_polling(self):
        with tempfile.TemporaryDirectory() as temporary:
            controller,adapter,args=self.setup_controller(Path(temporary),[claim(1,'waiting',wait_seconds=10,reason='await dependency'),claim(2,'completed')])
            self.assertEqual(controller.step(1000,10)['status'],'waiting')
            restarted=GoalContinuation(**args)
            self.assertEqual(restarted.step(1005,10),dict(status='waiting',next_at=1010))
            self.assertEqual(len(adapter.inputs),1)
            self.assertEqual(restarted.step(1010,10)['status'],'claimed_completed')

    def test_blocked_does_not_manufacture_continuation_or_approval(self):
        with tempfile.TemporaryDirectory() as temporary:
            controller,adapter,_=self.setup_controller(Path(temporary),[claim(1,'blocked',reason='dependency unavailable')])
            self.assertEqual(controller.step(1000,10)['status'],'claimed_blocked')
            self.assertEqual(controller.step(1001,10)['status'],'claimed_blocked')
            self.assertEqual(len(adapter.inputs),1)

    def test_stale_missing_or_wrong_goal_state_stops_without_rescue(self):
        for bad in [None,claim(1),dict(claim(2),goal_id='other')]:
            with self.subTest(bad=bad),tempfile.TemporaryDirectory() as temporary:
                controller,adapter,_=self.setup_controller(Path(temporary),[claim(1),bad])
                controller.step(1000,10)
                if bad is None:(adapter.workspace/'GOAL_STATE.json').unlink()
                self.assertEqual(controller.step(1001,10)['reason'],'invalid_or_stale_lifecycle')
                self.assertEqual(controller.step(1002,10)['status'],'stopped')
                self.assertEqual(len(adapter.inputs),2)

    def test_returned_receipt_reconciles_after_crash_without_goal_replay(self):
        with tempfile.TemporaryDirectory() as temporary:
            controller,adapter,args=self.setup_controller(Path(temporary),[claim(1),claim(2,'completed')])
            adapter.crash='after_receipt'
            with self.assertRaises(RuntimeError):controller.step(1000,10)
            adapter.crash=None;restarted=GoalContinuation(**args)
            self.assertEqual(restarted.step(1001,10)['status'],'continue')
            self.assertEqual(restarted.step(1002,10)['status'],'claimed_completed')
            self.assertEqual(adapter.inputs,['ORIGINAL_GOAL',NEUTRAL])

    def test_observed_wait_survives_crash_before_state_commit_without_resampling(self):
        with tempfile.TemporaryDirectory() as temporary:
            controller,adapter,args=self.setup_controller(Path(temporary),[
                claim(1,'waiting',wait_seconds=10,reason='candidate wait'),claim(2,'completed')])
            save=controller.save
            def crash(state,path=None):
                if path is None and state['phase']=='waiting':raise RuntimeError('after observation')
                return save(state,path)
            controller.save=crash
            with self.assertRaises(RuntimeError):controller.step(1000,10)
            (adapter.workspace/'GOAL_STATE.json').write_text(json.dumps(claim(99)))
            restarted=GoalContinuation(**args)
            self.assertEqual(restarted.step(1005,10)['status'],'waiting')
            self.assertEqual(restarted.step(1006,10)['next_at'],1010)
            self.assertEqual(len(adapter.inputs),1)
            self.assertEqual(restarted.step(1010,10)['status'],'claimed_completed')
            self.assertEqual(adapter.inputs,['ORIGINAL_GOAL',NEUTRAL])

    def test_ambiguous_delivery_never_replays(self):
        with tempfile.TemporaryDirectory() as temporary:
            controller,adapter,args=self.setup_controller(Path(temporary),[claim(1)])
            adapter.crash='before_receipt'
            with self.assertRaises(RuntimeError):controller.step(1000,10)
            self.assertEqual(GoalContinuation(**args).step(1001,10)['reason'],'delivery_uncertain_no_replay')
            self.assertEqual(len(adapter.inputs),1)

    def test_budget_caps_deadline_clock_and_wait_bounds_do_not_send(self):
        cases=[dict(admission_guard=lambda:False),dict(max_invocations=1),dict(wall_seconds=1)]
        for overrides in cases:
            with tempfile.TemporaryDirectory() as temporary:
                controller,adapter,_=self.setup_controller(Path(temporary),[claim(1),claim(2)],**overrides)
                first=controller.step(1000,10)
                second=controller.step(1002,10)
                self.assertEqual(second['status'],'stopped')
                self.assertLessEqual(len(adapter.inputs),1)
        with tempfile.TemporaryDirectory() as temporary:
            controller,adapter,_=self.setup_controller(Path(temporary),[claim(1,'waiting',reason='wait',wait_seconds=100)])
            self.assertEqual(controller.step(1000,10)['reason'],'candidate_wait_exceeds_deadline')
        with tempfile.TemporaryDirectory() as temporary:
            controller,adapter,_=self.setup_controller(Path(temporary),[claim(1)])
            self.assertEqual(controller.step(999,10)['reason'],'clock_regression')
            self.assertFalse(adapter.inputs)
            for timeout in [float('nan'),float('inf'),True,-1]:
                with self.assertRaises(ValueError):controller.step(1000,timeout)

    def test_persistent_writer_requires_quiescence_guard(self):
        with tempfile.TemporaryDirectory() as temporary:
            controller,adapter,args=self.setup_controller(Path(temporary),[claim(1)])
            for field in ['executor_socket','server_url']:
                setattr(adapter,field,'persistent-capability')
                with self.assertRaisesRegex(ValueError,'quiescence guard'):GoalContinuation(**args)
                setattr(adapter,field,None)
            self.assertFalse(adapter.inputs)

    def test_bounded_no_follow_claim_reader(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);workspace=root/'workspace';workspace.mkdir();path=workspace/'GOAL_STATE.json'
            bads=[b'{"goal_id":"goal-1","revision":1,"revision":2,"status":"active"}',b'['*2000,
                  json.dumps(claim(True)).encode(),json.dumps(claim(1,'waiting',wait_seconds=True,reason='wait')).encode(),
                  b' '*8193]
            for payload in bads:
                path.write_bytes(payload)
                with self.assertRaises((ValueError,RecursionError)):read_claim(workspace,'goal-1',0)
            path.unlink();os.mkfifo(path)
            with self.assertRaises(ValueError):read_claim(workspace,'goal-1',0)
            path.unlink();outside=root/'outside';outside.write_text(json.dumps(claim(1)));path.symlink_to(outside)
            with self.assertRaises(OSError):read_claim(workspace,'goal-1',0)
            path.unlink();os.link(outside,path)
            with self.assertRaises(ValueError):read_claim(workspace,'goal-1',0)


if __name__=='__main__':unittest.main()
