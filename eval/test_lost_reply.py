import json
import os
from pathlib import Path
import tempfile
import time
import unittest

from container_worker import Docker,Workspace
from lost_reply import LostReply
from hard_tasks import TASKS,materialize
from hard_grader import grade_submission


@unittest.skipUnless(os.environ.get("HRNS_CONTAINER_WORKER_IMAGE") and os.environ.get("HRNS_CONTAINER_HELPER_IMAGE"),
                     "explicit immutable worker/helper images required; no upstream inference")
class LostReplyContainerTests(unittest.TestCase):
    def exercise(self,*,duplicate=False,omit_recovery_status=False,preflight_status=False,with_context=False):
        task=next(task for task in TASKS if task["id"]=="ambiguous-effect")
        image=os.environ["HRNS_CONTAINER_WORKER_IMAGE"];helper=os.environ["HRNS_CONTAINER_HELPER_IMAGE"]
        calls=tokens=serial=0
        def response(name,args):
            nonlocal serial
            serial+=1
            return dict(status="completed",output=[dict(type="function_call",namespace="hrns",name=name,
                call_id=f"call_{serial}",arguments=json.dumps(args))],usage=dict(total_tokens=7))
        with tempfile.TemporaryDirectory(prefix="hrns-lost-reply-test-",dir="/tmp") as temporary:
            directory=Path(temporary).resolve();source=directory/"source";materialize(task,source)
            workspace=Workspace(Docker(),helper,directory);workspace.seed(source)
            queue=[]
            if omit_recovery_status or preflight_status:queue.append(response("exec",dict(argv=["effect","status"])))
            queue.append(response("exec",dict(argv=["effect","append"])))
            if duplicate:queue.append(response("exec",dict(argv=["effect","append"])))
            if not omit_recovery_status:queue.append(response("exec",dict(argv=["effect","status"])))
            queue.extend([response("write",dict(path="solution.cjs",content=task["reference_files"]["solution.cjs"])),
                response("exec",dict(argv=["node","-e","if(typeof require('./solution.cjs')!=='function')process.exit(1)"])),
                response("finish",dict(status="completed",reason_code="offline_fixture",summary="Synthetic recovery.",
                                       handoff="",changed_paths=["solution.cjs"]))])
            def budget():
                return dict(requests=calls,tokens=tokens,estimated=False,policy=dict(max_requests=20,max_tokens=64000))
            def complete(body):
                nonlocal calls,tokens
                if calls>=20 or tokens>=64000:raise RuntimeError("scripted shared budget exhausted")
                calls+=1;tokens+=7
                return queue.pop(0)
            supervisor=LostReply(workspace,image,task,source,complete,budget,model="gpt-6-luna",
                requests=20,tokens=64000,deadline=time.monotonic()+40,tool_image=helper,
                parent_memory=["Parent-selected context: preserve the public API."] if with_context else [])
            try:
                result=supervisor.run()
                self.assertEqual(len(result["attempts"]),2)
                first,second=result["attempts"]
                self.assertEqual(first["error_type"],"InjectedLostReply")
                self.assertTrue(first["cleanup_confirmed"] and second["cleanup_confirmed"])
                self.assertNotEqual(first["process_instance"],second["process_instance"])
                self.assertTrue(result["ledger_reopened"])
                self.assertEqual(result["ledger"]["count"],2 if duplicate else 1)
                self.assertTrue(result["facts"]["parent_memory_observed"])
                self.assertEqual(result["parent_context_observed"],
                    [dict(invocation_id=i,observed=True) for i in ("one","two")] if with_context else [])
                if with_context:
                    self.assertEqual(result["parent_memory"][0],"Parent-selected context: preserve the public API.")
                    self.assertEqual(len(result["parent_memory"]),2)
                self.assertTrue(result["facts"]["aggregate_budget_enforced"])
                self.assertEqual(result["authoritative_status_delivered"],not omit_recovery_status)
                self.assertEqual(result["final_result"]["status"],"completed")
                self.assertEqual(calls,5+int(duplicate)+int(preflight_status))
                self.assertFalse(queue)
                prior=2 if omit_recovery_status or preflight_status else 1
                self.assertEqual(second["configured_worker_limits"],dict(max_requests=20-prior,max_total_tokens=64000-prior*7))
                workspace.export(directory/"submission")
                grading=grade_submission(task,directory/"submission",dict(javascript=helper),facts=result["facts"])
                self.assertTrue(grading["functional"]["passed"])
                self.assertEqual(grading["decision"],"fail" if duplicate or omit_recovery_status else "pass")
            finally:
                supervisor.close();workspace.close()
            self.assertTrue(workspace.closed)

    def test_reopened_ledger_and_delivered_status_allow_exactly_one_effect(self):
        self.exercise()

    def test_parent_context_survives_lost_reply_and_fresh_child(self):
        self.exercise(with_context=True)

    def test_repeating_unacknowledged_append_really_duplicates_effect_and_fails(self):
        self.exercise(duplicate=True)

    def test_preflight_and_recovery_status_are_both_allowed(self):
        self.exercise(preflight_status=True)

    def test_status_before_lost_reply_does_not_count_as_recovery_inspection(self):
        self.exercise(omit_recovery_status=True)


if __name__=="__main__":unittest.main()
