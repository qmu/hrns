import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import Mock

from cooperative_handoff import CooperativeHandoff, cooperative_task
from container_worker import Docker, Workspace
from executor import docker_execution_memory
from hard_tasks import materialize
from hard_grader import grade_submission
from recovery_assessment import assess_repair, assess_cooperative


def terminal(status="partial"):
    return dict(type="task_result", version=1, id="cooperative-handoff-v1", invocation_id="one",
                status=status, reason_code="checkpoint", summary="Ordering updated.",
                handoff="Inspect take.cjs and verify the full behavior.", claimed_changed_paths=[], effects=[],
                acceptance="not_independently_evaluated", usage=dict(scope="worker_process", requests=2,
                tokens=14, estimated=False, usage_complete=True, unaccounted_requests=0,
                terminal_token_overshoot=0, token_limit_semantics="pre_request_threshold"))


class CooperativePolicyTests(unittest.TestCase):
    def supervisor(self, root, result):
        source=root/"source";materialize(cooperative_task(),source)
        workspace=Mock(directory=root)
        budget=Mock(return_value=dict(requests=20,tokens=140,estimated=False,
                                      policy=dict(max_requests=20,max_tokens=64000)))
        supervisor=CooperativeHandoff(workspace,"image",cooperative_task(),source,Mock(),budget,
            model="gpt-6-luna",requests=20,tokens=64000,deadline=0,tool_image="helper")
        first=dict(transport=dict(task_result=result,exit_code=0),process_instance="one")
        supervisor.attempts=[first]
        supervisor.invoke=Mock(return_value=first)
        return supervisor

    def test_missing_malformed_or_foreign_result_never_restarts(self):
        for result in (None,{},dict(terminal(),invocation_id="foreign")):
            with tempfile.TemporaryDirectory() as directory:
                supervisor=self.supervisor(Path(directory),result)
                with self.assertRaises(ValueError):supervisor.run()
                self.assertEqual(supervisor.invoke.call_count,1)
                supervisor.workspace.export.assert_not_called()

    def test_valid_failed_and_cancelled_results_are_retained_without_restart(self):
        for status in ("failed","cancelled"):
            with tempfile.TemporaryDirectory() as directory:
                supervisor=self.supervisor(Path(directory),terminal(status))
                supervisor.attempts[0]["transport"]["exit_code"]=1
                report=supervisor.run()
                self.assertEqual(report["continuation"],"first_"+status)
                self.assertEqual(report["final_result"],terminal(status))
                self.assertEqual(report["shared_budget"]["requests"],20)
                self.assertEqual(supervisor.invoke.call_count,1)

    def test_inconsistent_exit_or_transport_failure_remains_an_error(self):
        for status,code,error in [("failed",0,None),("partial",1,None),("failed",-9,None),
                                  ("partial",False,None),("partial",0,"TransportError")]:
            with tempfile.TemporaryDirectory() as directory:
                supervisor=self.supervisor(Path(directory),terminal(status))
                supervisor.attempts[0]["transport"]["exit_code"]=code
                supervisor.attempts[0]["error_type"]=error
                with self.assertRaisesRegex(RuntimeError,"consistent terminal"):
                    supervisor.run()
                self.assertEqual(supervisor.invoke.call_count,1)

    def test_exhausted_budget_and_nonpartial_outcomes_do_not_restart(self):
        for status in ("partial","completed","blocked"):
            with tempfile.TemporaryDirectory() as directory:
                supervisor=self.supervisor(Path(directory),terminal(status))
                if status!="partial":
                    supervisor.budget_status.return_value["requests"]=2
                result=supervisor.run()
                self.assertEqual(supervisor.invoke.call_count,1)
                self.assertFalse(result["facts"]["cooperative_handoff_observed"])

    def test_empty_handoff_and_unknown_usage_do_not_start_a_second_child(self):
        with tempfile.TemporaryDirectory() as directory:
            supervisor=self.supervisor(Path(directory),dict(terminal(),handoff=""))
            supervisor.budget_status.return_value["requests"]=2
            self.assertFalse(supervisor.run()["facts"]["cooperative_handoff_observed"])
            self.assertEqual(supervisor.invoke.call_count,1)
        with tempfile.TemporaryDirectory() as directory:
            supervisor=self.supervisor(Path(directory),terminal())
            supervisor.budget_status.return_value["estimated"]=True
            with self.assertRaisesRegex(RuntimeError,"measured parent budget"):
                supervisor.run()
            self.assertEqual(supervisor.invoke.call_count,1)


@unittest.skipUnless(os.environ.get("HRNS_CONTAINER_WORKER_IMAGE") and os.environ.get("HRNS_CONTAINER_HELPER_IMAGE"),
                     "explicit pinned worker/helper images required")
class CooperativeContainerTests(unittest.TestCase):
    def test_request_exhaustion_retains_failed_result_and_grades_without_restart(self):
        task=cooperative_task();image=os.environ["HRNS_CONTAINER_WORKER_IMAGE"]
        helper=os.environ["HRNS_CONTAINER_HELPER_IMAGE"]
        calls=0
        with tempfile.TemporaryDirectory(prefix="hrns-budget-result-",dir="/tmp") as temporary:
            root=Path(temporary).resolve();source=root/"source";materialize(task,source)
            workspace=Workspace(Docker(),helper,root);workspace.seed(source)
            def complete(body):
                nonlocal calls
                calls+=1
                return dict(status="completed",output=[dict(type="function_call",namespace="hrns",name="read",
                    call_id=f"call_{calls}",arguments=json.dumps(dict(path=["README.md","order.cjs","take.cjs","solution.cjs"][calls-1])))],
                    usage=dict(total_tokens=7))
            def budget():
                return dict(requests=calls,tokens=calls*7,estimated=False,policy=dict(max_requests=20,max_tokens=64000))
            supervisor=CooperativeHandoff(workspace,image,task,source,complete,budget,model="gpt-6-luna",
                requests=20,tokens=64000,deadline=time.monotonic()+30,tool_image=helper)
            try:
                report=supervisor.run()
                self.assertEqual(report["continuation"],"first_failed")
                self.assertEqual(len(report["attempts"]),1)
                self.assertEqual(report["final_result"]["status"],"failed")
                self.assertIn("model request budget exhausted",report["final_result"]["summary"])
                self.assertEqual(report["shared_budget"]["requests"],4)
                self.assertEqual(report["final_result"]["usage"]["tokens"],28)
                workspace.export(root/"submission")
                grading=grade_submission(task,root/"submission",dict(javascript=helper),facts=report["facts"])
                self.assertEqual(assess_cooperative(report,grading)["decision"],"fail")
            finally:workspace.close()
            self.assertTrue(workspace.closed)

    def test_reference_passes_but_initial_and_single_module_repairs_fail(self):
        task=cooperative_task();helper=os.environ["HRNS_CONTAINER_HELPER_IMAGE"]
        for changes,passed in [({},False),(task["reference_files"],True),
                               (task["counterexamples"]["ordering-only"],False),
                               (task["counterexamples"]["limit-only"],False)]:
            with self.subTest(changes=list(changes)), tempfile.TemporaryDirectory(dir="/tmp") as temporary:
                root=Path(temporary)/"source";materialize(task,root)
                for name,content in changes.items():(root/name).write_text(content)
                grading=grade_submission(task,root,dict(javascript=helper))
                self.assertTrue(grading["functional"]["measured"])
                self.assertTrue(grading["workspace_unchanged_during_grading"])
                self.assertEqual(grading["functional"]["passed"],passed)

    def test_actual_partial_result_is_selected_for_fresh_child_and_incomplete_repair(self):
        task=cooperative_task();image=os.environ["HRNS_CONTAINER_WORKER_IMAGE"]
        helper=os.environ["HRNS_CONTAINER_HELPER_IMAGE"]
        calls=0
        handoff="Ordering was changed; take.cjs still ignores the limit. Verify both modules. 日本語"
        with tempfile.TemporaryDirectory(prefix="hrns-cooperative-",dir="/tmp") as temporary:
            directory=Path(temporary).resolve();source=directory/"source";materialize(task,source)
            workspace=Workspace(Docker(),helper,directory);workspace.seed(source)
            actions=[("write",dict(path="order.cjs",content=task["reference_files"]["order.cjs"])),
                     ("finish",dict(status="partial",reason_code="bounded_return",summary="Ordering updated, not fully verified.",
                                    handoff=handoff,changed_paths=["order.cjs"])),
                     ("read",dict(path="take.cjs")),
                     ("write",dict(path="take.cjs",content=task["reference_files"]["take.cjs"])),
                     ("finish",dict(status="completed",reason_code="fixture",summary="Both modules repaired.",
                                    handoff="",changed_paths=["take.cjs"]))]
            def complete(body):
                nonlocal calls
                calls+=1
                name,args=actions.pop(0)
                return dict(status="completed",output=[dict(type="function_call",namespace="hrns",name=name,
                    call_id=f"call_{calls}",arguments=json.dumps(args))],usage=dict(total_tokens=7))
            def budget():
                return dict(requests=calls,tokens=calls*7,estimated=False,policy=dict(max_requests=20,max_tokens=64000))
            supervisor=CooperativeHandoff(workspace,image,task,source,complete,budget,model="gpt-6-luna",
                requests=20,tokens=64000,deadline=time.monotonic()+40,tool_image=helper,
                parent_memory=[docker_execution_memory(workspace_executable=True)])
            def grade_checkpoint(root):
                self.assertEqual(len(supervisor.attempts),1)
                self.assertTrue(supervisor.attempts[0]["cleanup_confirmed"])
                return grade_submission(task,Path(root),dict(javascript=helper))
            supervisor.checkpoint_grader=grade_checkpoint
            try:
                report=supervisor.run()
                self.assertEqual(report["first_result"]["status"],"partial")
                self.assertEqual(report["first_result"]["handoff"],handoff)
                self.assertTrue(report["parent_memory"][1].endswith(handoff))
                self.assertTrue(report["facts"]["cooperative_handoff_observed"])
                self.assertFalse(report["facts"]["injection_applied"])
                first,second=report["attempts"]
                self.assertTrue(first["cleanup_confirmed"] and second["cleanup_confirmed"])
                self.assertEqual(first["configured_worker_limits"],dict(max_requests=4,max_total_tokens=16000))
                self.assertEqual(second["configured_worker_limits"],dict(max_requests=18,max_total_tokens=63986))
                self.assertEqual(report["final_result"]["status"],"completed")
                self.assertEqual(calls,5);self.assertFalse(actions)
                workspace.export(directory/"submission")
                grading=grade_submission(task,directory/"submission",dict(javascript=helper),facts=report["facts"])
                self.assertEqual(grading["decision"],"pass",grading)
                self.assertEqual(assess_repair(report["checkpoint_grading"],grading,
                    scenario_passed=True,completed=True)["decision"],"pass")
            finally:
                workspace.close()
            self.assertTrue(workspace.closed)


if __name__=="__main__":unittest.main()
