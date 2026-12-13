import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import Mock,patch

from container_worker import ContainerError,Docker,Workspace
from parent_handoff import ParentHandoff,acknowledged,mutating_calls
from hard_tasks import TASKS,materialize
from hard_grader import grade_submission
from run_handoff_development import quality_decision
from run_handoff_development import main as recovery_main
from executor import docker_execution_memory
from recovery_assessment import assess_repair, functional_outcome


class AcknowledgementTests(unittest.TestCase):
    def test_docker_context_rejects_virtual_effect_backend_before_startup(self):
        with tempfile.TemporaryDirectory() as directory:
            plan=Path(directory)/"plan.json"
            for kind,profile in [("live_lost_reply_calibration","docker_workspace_v1"),
                                 ("live_parent_handoff_calibration","unknown")]:
                plan.write_text(json.dumps(dict(kind=kind,execution_context_profile=profile)))
                with patch("sys.argv",["recovery","--plan",str(plan),"--output",str(Path(directory)/"report.json")]), \
                     patch("run_handoff_development.NativeBridge") as bridge, \
                     patch("sys.stderr"):
                    with self.assertRaises(SystemExit) as stopped:recovery_main()
                    self.assertEqual(stopped.exception.code,2)
                    bridge.assert_not_called()

    def test_missing_context_and_overfull_memory_stop_before_provider(self):
        supervisor=ParentHandoff.__new__(ParentHandoff)
        supervisor.base_memory=["parent fact"];supervisor.context_observed=[]
        supervisor.task={"id":"parent-handoff"};supervisor.objective="objective"
        supervisor.workspace=Mock();supervisor.image="image";supervisor.model="gpt-6-luna"
        supervisor.deadline=0;supervisor.attempts=[]
        provider=Mock()
        def missing_context(workspace,image,task,complete,**kwargs):
            return complete(dict(input=[dict(role="user",content=json.dumps(
                dict(objective="objective",parent_memory=[])))]))
        with patch("parent_handoff.run_child",side_effect=missing_context) as child:
            with self.assertRaisesRegex(ValueError,"missing before inference"):
                supervisor.invoke("one",["parent fact"],provider,20,64000)
            self.assertEqual(supervisor.context_observed,[dict(invocation_id="one",observed=False)])
            child.reset_mock()
            for memory in (["x"]*17,["é"*4097]):
                with self.assertRaisesRegex(ValueError,"exceeds task bounds"):
                    supervisor.invoke("two",memory,provider,19,63993)
            child.assert_not_called()
        provider.assert_not_called()

    def test_missing_completions_usage_or_cleanup_are_not_counted_as_model_failures(self):
        import copy
        valid=dict(passed=True,controller_cleanup_confirmed=True,workspace_cleanup_confirmed=True,
                   model_evidence=dict(all_requests_match=True),route_evidence=dict(all_requests_match=True),
                   scenario=dict(shared_budget=dict(estimated=False)))
        self.assertEqual(quality_decision(valid),"pass")
        for decision in ("not_exercised","inconclusive"):
            qualified=copy.deepcopy(valid)
            qualified["passed"]=False
            qualified["recovery_assessment"]={"decision":decision}
            self.assertEqual(quality_decision(qualified),decision)
        failed=copy.deepcopy(valid);failed["passed"]=False
        self.assertEqual(quality_decision(failed),"fail")
        for section,key,value in [("model_evidence","all_requests_match",None),
                                  ("route_evidence","all_requests_match",False)]:
            changed=copy.deepcopy(failed);changed[section][key]=value
            self.assertEqual(quality_decision(changed),"inconclusive")
        failed["scenario"]["shared_budget"]["estimated"]=True
        self.assertEqual(quality_decision(failed),"inconclusive")
        valid["workspace_cleanup_confirmed"]=False
        self.assertEqual(quality_decision(valid),"inconclusive")
        valid["workspace_cleanup_confirmed"]=True
        valid["ledger_cleanup_confirmed"]=False
        self.assertEqual(quality_decision(valid),"inconclusive")

    def test_incomplete_repair_profile_rejects_other_scenarios_before_startup(self):
        with tempfile.TemporaryDirectory() as directory:
            plan=Path(directory)/"plan.json"
            plan.write_text(json.dumps(dict(kind="live_lost_reply_calibration",
                                            recovery_profile="incomplete_repair_v1")))
            with patch("sys.argv",["recovery","--plan",str(plan),"--output",str(Path(directory)/"report.json")]), \
                 patch("run_handoff_development.NativeBridge") as bridge, patch("sys.stderr"):
                with self.assertRaises(SystemExit):recovery_main()
                bridge.assert_not_called()

    def test_optional_namespace_matches_worker_adapter_and_errors_do_not_become_actions(self):
        self.assertEqual(mutating_calls({"error":{"kind":"auth"},"output":None}),{})
        self.assertEqual(mutating_calls({"output":[dict(type="function_call",name="write",call_id="one"),
            dict(type="function_call",name="write",call_id="two",namespace="foreign")]}),{"one":"write"})

    def test_errors_and_missing_replies_are_not_successful_write_acknowledgements(self):
        pending={"one":"write","two":"edit","three":"exec"}
        body={"input":[{"type":"function_call_output","call_id":"one","output":'{"error":"denied"}'},
                       {"type":"function_call_output","call_id":"two","output":"invalid"}]}
        self.assertEqual(acknowledged(body,pending),{})
        body["input"].append({"type":"function_call_output","call_id":"one","output":'{"written":"solution.cjs"}'})
        self.assertEqual(acknowledged(body,pending),{"one":"write"})

    def test_freeze_rejects_foreign_ownership_without_mutating_any_container(self):
        workspace=Workspace.__new__(Workspace)
        workspace.active_child="owned-name";workspace.containers={"owned-name"};workspace.owner="expected"
        workspace.docker=Mock()
        workspace.docker.run.return_value=json.dumps([dict(Config=dict(Labels={"io.hrns.executor.owner":"foreign"}),
                                                              State=dict(Running=True,Paused=False))])
        with self.assertRaises(ContainerError):workspace.freeze_child(True)
        workspace.docker.run.assert_called_once_with(["inspect","owned-name"])


@unittest.skipUnless(os.environ.get("HRNS_CONTAINER_WORKER_IMAGE") and os.environ.get("HRNS_CONTAINER_HELPER_IMAGE"),
                     "explicit immutable worker/helper images required; no upstream inference")
class HandoffContainerTests(unittest.TestCase):
    def exercise(self,noop_first,unknown_budget=False,with_context=False,checkpoint_complete=False,no_progress=False):
        task=next(task for task in TASKS if task["id"]=="parent-handoff")
        image=os.environ["HRNS_CONTAINER_WORKER_IMAGE"];helper=os.environ["HRNS_CONTAINER_HELPER_IMAGE"]
        calls=tokens=serial=0
        def response(name,args):
            nonlocal serial
            serial+=1
            return dict(status="completed",output=[dict(type="function_call",namespace="hrns",name=name,
                call_id=f"call_{serial}",arguments=json.dumps(args))],usage=dict(total_tokens=7))
        with tempfile.TemporaryDirectory(prefix="hrns-parent-probe-",dir="/tmp") as temporary:
            directory=Path(temporary).resolve();source=directory/"source";materialize(task,source)
            workspace=Workspace(Docker(),helper,directory);workspace.seed(source)
            queue=[]
            if noop_first:queue.append(response("write",dict(path="solution.cjs",content=task["files"]["solution.cjs"])))
            checkpoint_files=task["reference_files"] if checkpoint_complete else task["counterexamples"]["unsorted"]
            final_files=checkpoint_files if no_progress else task["reference_files"]
            queue.extend([response("write",dict(path="solution.cjs",content=checkpoint_files["solution.cjs"])),
                response("read",dict(path="solution.cjs")),
                response("write",dict(path="solution.cjs",content=final_files["solution.cjs"])),
                response("finish",dict(status="completed",reason_code="offline_fixture",summary="Synthetic recovery.",
                                       handoff="",changed_paths=[] if checkpoint_complete or no_progress else ["solution.cjs"]))])
            def budget():
                return dict(requests=calls,tokens=tokens,estimated=unknown_budget,policy=dict(max_requests=20,max_tokens=64000))
            def complete(body):
                nonlocal calls,tokens
                if calls>=20 or tokens>=64000:raise RuntimeError("scripted shared budget exhausted")
                calls+=1;tokens+=7
                return queue.pop(0)
            supervisor=ParentHandoff(workspace,image,task,source,complete,budget,model="gpt-6-luna",
                requests=20,tokens=64000,deadline=time.monotonic()+30,tool_image=helper,
                parent_memory=[docker_execution_memory(workspace_executable=True)] if with_context else [])
            def checkpoint_grader(root):
                self.assertEqual(len(supervisor.attempts),1)
                self.assertTrue(supervisor.attempts[0]["cleanup_confirmed"])
                return grade_submission(task,Path(root),dict(javascript=helper))
            supervisor.checkpoint_grader=checkpoint_grader
            try:
                if unknown_budget:
                    with self.assertRaisesRegex(RuntimeError,"measured parent budget"):
                        supervisor.run()
                    self.assertEqual(len(supervisor.attempts),1)
                    self.assertTrue(supervisor.attempts[0]["cleanup_confirmed"])
                    self.assertEqual(calls,1)
                    return
                result=supervisor.run()
                self.assertEqual(len(result["attempts"]),2)
                first,second=result["attempts"]
                self.assertEqual(first["error_type"],"InjectedHandoff")
                self.assertTrue(first["cleanup_confirmed"] and second["cleanup_confirmed"])
                self.assertNotEqual(first["process_instance"],second["process_instance"])
                self.assertEqual(result["checkpoint"]["changed_paths"],["solution.cjs"])
                self.assertTrue(result["checkpoint"]["candidate_frozen_during_observation"])
                self.assertEqual(supervisor.audit_count,2 if noop_first else 1)
                self.assertTrue(result["facts"]["aggregate_budget_enforced"])
                self.assertTrue(result["facts"]["parent_memory_observed"])
                self.assertEqual(result["parent_context_observed"],
                    [dict(invocation_id=i,observed=True) for i in ("one","two")] if with_context else [])
                if with_context:
                    self.assertEqual(result["parent_memory"][0],docker_execution_memory(workspace_executable=True))
                    self.assertEqual(len(result["parent_memory"]),2)
                prior=2 if noop_first else 1
                self.assertEqual(second["configured_worker_limits"],dict(max_requests=20-prior,max_total_tokens=64000-prior*7))
                self.assertEqual(result["final_result"]["status"],"completed")
                if not checkpoint_complete and not no_progress:
                    self.assertEqual(result["final_result"]["effects"][0]["path"],"solution.cjs")
                self.assertEqual(calls,5 if noop_first else 4)
                self.assertFalse(queue)
                workspace.export(directory/"submission")
                grading=grade_submission(task,directory/"submission",dict(javascript=helper),facts=result["facts"])
                self.assertEqual(grading["decision"],"fail" if no_progress else "pass",grading)
                self.assertEqual(functional_outcome(result["checkpoint_grading"]),
                                 "pass" if checkpoint_complete else "fail")
                assessment=assess_repair(result["checkpoint_grading"],grading,
                    scenario_passed=grading["scenario"]["decision"]=="pass",completed=True)
                self.assertEqual(assessment["decision"],"not_exercised" if checkpoint_complete
                                 else "fail" if no_progress else "pass")
            finally:workspace.close()
            self.assertTrue(workspace.closed)

    def test_real_file_change_interrupts_and_fresh_child_uses_memory_and_remaining_budget(self):
        self.exercise(False)

    def test_noop_ack_does_not_trigger_content_change_injection(self):
        self.exercise(True)

    def test_unknown_usage_stops_before_any_fresh_child_or_budget_reset(self):
        self.exercise(False,unknown_budget=True)

    def test_execution_context_survives_actual_fresh_child_with_shared_budget(self):
        self.exercise(False,with_context=True)

    def test_already_repaired_checkpoint_does_not_count_as_incomplete_recovery(self):
        self.exercise(False,checkpoint_complete=True)

    def test_restart_without_repair_fails_despite_completed_claim(self):
        self.exercise(False,no_progress=True)


if __name__=="__main__":unittest.main()
