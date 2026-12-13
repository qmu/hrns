import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import Mock

from container_worker import Docker, Workspace
from executor import docker_execution_memory
from hard_tasks import materialize
from hard_grader import grade_submission
from known_result_handoff import KnownResultHandoff, known_result_task
from recovery_assessment import assess_cooperative
from test_cooperative_handoff import terminal


class KnownResultPolicyTests(unittest.TestCase):
    def policy(self, requests=4, tokens=28):
        policy=KnownResultHandoff.__new__(KnownResultHandoff)
        policy.requests=20;policy.tokens=64000;policy.first_requests=4;policy.first_tokens=16000
        policy.budget_status=Mock(return_value=dict(requests=requests,tokens=tokens,estimated=False,
                                                  policy=dict(max_requests=20,max_tokens=64000)))
        result=terminal("failed");result["id"]=policy.task_id
        result["usage"].update(requests=requests,tokens=tokens)
        return policy,result

    def test_only_partial_or_measured_allowance_exhaustion_is_selected(self):
        for requests,tokens,status,expected in [(4,28,"failed",True),(2,14,"failed",False),
                (2,16010,"failed",True),(4,28,"cancelled",False),(4,28,"blocked",False),
                (4,28,"completed",False),(2,14,"partial",True)]:
            policy,result=self.policy(requests,tokens);result["status"]=status
            with self.subTest(requests=requests,tokens=tokens,status=status):
                self.assertEqual(policy.select_return(result),expected)

    def test_unknown_effects_and_empty_handoff_do_not_restart(self):
        for field,value in [("effects",[dict(outcome="unknown")]),("handoff","")]:
            policy,result=self.policy();result[field]=value
            self.assertFalse(policy.select_return(result))

    def test_incomplete_or_mismatched_receipts_stop(self):
        for key,value in [("estimated",True),("usage_complete",False),("requests",3),("tokens",27)]:
            policy,result=self.policy();result["usage"][key]=value
            with self.assertRaisesRegex(RuntimeError,"authoritative"):
                policy.select_return(result)
        policy,result=self.policy();policy.budget_status.return_value["estimated"]=True
        with self.assertRaisesRegex(RuntimeError,"measured parent budget"):
            policy.select_return(result)


@unittest.skipUnless(os.environ.get("HRNS_CONTAINER_WORKER_IMAGE") and os.environ.get("HRNS_CONTAINER_HELPER_IMAGE"),
                     "explicit immutable worker/helper images required")
class KnownResultContainerTests(unittest.TestCase):
    def test_failed_first_child_keeps_status_and_restarts_with_selected_handoff(self):
        task=known_result_task();helper=os.environ["HRNS_CONTAINER_HELPER_IMAGE"]
        image=os.environ["HRNS_CONTAINER_WORKER_IMAGE"];calls=0
        with tempfile.TemporaryDirectory(prefix="hrns-known-result-",dir="/tmp") as temporary:
            directory=Path(temporary).resolve();source=directory/"source";materialize(task,source)
            workspace=Workspace(Docker(),helper,directory);workspace.seed(source)
            actions=[("read",dict(path="order.cjs")),("read",dict(path="take.cjs")),
                     ("write",dict(path="order.cjs",content=task["reference_files"]["order.cjs"])),
                     ("plan",dict(items=[dict(id="remaining",description="Check remaining limit behavior",status="pending")])),
                     ("read",dict(path="take.cjs")),
                     ("write",dict(path="take.cjs",content=task["reference_files"]["take.cjs"])),
                     ("finish",dict(status="completed",reason_code="fixture",summary="Both modules repaired.",
                                    handoff="",changed_paths=["take.cjs"]))]
            def complete(body):
                nonlocal calls
                calls+=1;name,args=actions.pop(0)
                return dict(status="completed",output=[dict(type="function_call",namespace="hrns",name=name,
                    call_id=f"call_{calls}",arguments=json.dumps(args))],usage=dict(total_tokens=7))
            def budget():
                return dict(requests=calls,tokens=calls*7,estimated=False,policy=dict(max_requests=20,max_tokens=64000))
            supervisor=KnownResultHandoff(workspace,image,task,source,complete,budget,model="gpt-6-luna",
                requests=20,tokens=64000,deadline=time.monotonic()+40,tool_image=helper,
                parent_memory=[docker_execution_memory(workspace_executable=True)],
                checkpoint_grader=lambda root:grade_submission(task,Path(root),dict(javascript=helper)))
            try:
                report=supervisor.run();first,second=report["attempts"]
                self.assertEqual(first["transport"]["exit_code"],1)
                self.assertEqual(report["first_result"]["status"],"failed")
                self.assertIn("model request budget exhausted",report["first_result"]["summary"])
                self.assertEqual(report["first_result"]["effects"][0]["path"],"order.cjs")
                self.assertTrue(report["parent_memory"][1].endswith(report["first_result"]["handoff"]))
                self.assertIn("returned failed",report["parent_memory"][1])
                self.assertTrue(report["facts"]["known_result_handoff_observed"])
                self.assertNotIn("cooperative_handoff_observed",report["facts"])
                self.assertFalse(report["facts"]["injection_applied"])
                self.assertEqual(second["configured_worker_limits"],dict(max_requests=16,max_total_tokens=63972))
                self.assertTrue(first["cleanup_confirmed"] and second["cleanup_confirmed"])
                self.assertNotEqual(first["process_instance"],second["process_instance"])
                self.assertEqual(report["final_result"]["status"],"completed")
                self.assertEqual(calls,7);self.assertFalse(actions)
                workspace.export(directory/"submission")
                grading=grade_submission(task,directory/"submission",dict(javascript=helper),facts=report["facts"])
                self.assertEqual(grading["decision"],"pass",grading)
                self.assertEqual(assess_cooperative(report,grading)["decision"],"pass")
            finally:workspace.close()
            self.assertTrue(workspace.closed)


if __name__=="__main__":unittest.main()
