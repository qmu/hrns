import hashlib
import json
import os
import secrets
import threading
import time
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from known_result_handoff import known_result_task
from hard_grader import scenario_grade
from native_known_result import run


def artifact(passed):
    return dict(decision="pass" if passed else "fail",workspace_unchanged_during_grading=True,
                functional=dict(measured=True,passed=passed,cleanup_confirmed=True,
                                exit_code=0,timed_out=False,truncated=False))


class NativeParentTests(unittest.TestCase):
    def test_unregistered_or_oversized_live_envelope_stops_before_native_execution(self):
        from run_native_known_result import main
        valid=dict(kind="native_allowance_handoff_v2",model="gpt-6-luna",reasoning_effort="low",verbosity="low",
                   opencode_sha256="2f6fe5c3cf1e7827a93b14c7b07117ef0cde776c32613b0aae70c15e4780f271",opencode_version="2.1.1",
                   max_requests=20,token_threshold=64000,first_requests=4,first_tokens=16000,
                   wall_seconds=300,max_invocations=2,max_task_runs=1,attempts_per_task=1)
        for field,value in [("first_requests",5),("max_requests",21),("attempts_per_task",2),("kind","unknown")]:
            with tempfile.TemporaryDirectory() as temporary:
                plan=Path(temporary)/"plan.json";plan.write_text(json.dumps(dict(valid,**{field:value})))
                with patch("sys.argv",["native-recovery","--plan",str(plan),"--output",str(Path(temporary)/"report.json")]), \
                     patch("run_native_known_result.run") as execute,patch("sys.stderr"):
                    with self.assertRaises(SystemExit):main()
                    execute.assert_not_called()

    def exercise(self,change=None,*,checkpoint_passed=False):
        self.calls=[];self.grades=0
        def execute(plan,task,directory,*,shared_workspace,parent_memory):
            index=len(self.calls)
            self.calls.append(dict(plan=plan,memory=list(parent_memory)))
            count=4 if index==0 else 3
            prompt_hash=hashlib.sha256(json.dumps(parent_memory).encode()).hexdigest()
            record=dict(error_type=None,gateway_cleanup_confirmed=True,native_server_cleanup_confirmed=True,
                capture_cleanup_confirmed=True,binary_unchanged=True,runtime_tools_unchanged=True,
                native_server_pid=100+index,budget=dict(requests=count,tokens=count*7,estimated=False,
                    policy=dict(max_requests=plan["max_requests_per_task"],max_tokens=plan["token_threshold_per_task"])),
                grading=artifact(index==1 or checkpoint_passed),model_evidence=dict(all_requests_match=True,expected_requests=count),
                route_evidence=dict(all_requests_match=True,expected_requests=count),
                turn=dict(outcome="crash" if index==0 else "completed",exit_code=1 if index==0 else 0),
                parent_prompt_sha256=prompt_hash,completion=dict(session_id=f"session-{index}",
                    completion_record_verified=index==1,prompt_admission_encoding="literal",
                    admission=dict(expected_prompt_sha256=prompt_hash,admitted_text_sha256=prompt_hash)))
            if change:change(record,index)
            return record
        def grade(task,root,images,**kwargs):
            self.grades+=1
            report=artifact(len(self.calls)==2 or checkpoint_passed)
            if "facts" in kwargs:
                report["scenario"]=scenario_grade(task,{}, {},kwargs["facts"])
                if report["functional"]["passed"]:report["decision"]=report["scenario"]["decision"]
            return report
        with tempfile.TemporaryDirectory() as temporary:
            directory=Path(temporary)/"run"
            try:
                return run(dict(node_image="node",docker="docker"),known_result_task(),directory,
                           execute=execute,grade=grade,clock=lambda:0)
            finally:
                self.observations=[json.loads(path.read_text()) for path in sorted(directory.glob("parent-observation-*.json"))]

    def test_separate_gateways_compose_limits_without_resetting_parent_allowance(self):
        report=self.exercise()
        self.assertTrue(report["passed"])
        self.assertEqual((report["requests"],report["tokens"]),(7,49))
        self.assertEqual(self.calls[0]["plan"]["max_requests_per_task"],4)
        self.assertEqual(self.calls[0]["plan"]["token_threshold_per_task"],16000)
        self.assertEqual(self.calls[1]["plan"]["max_requests_per_task"],16)
        self.assertEqual(self.calls[1]["plan"]["token_threshold_per_task"],63972)
        self.assertEqual(self.calls[0]["memory"],[])
        self.assertEqual(len(self.calls[1]["memory"]),1)
        self.assertNotIn("grader",self.calls[1]["memory"][0])
        self.assertTrue(report["facts"]["known_result_handoff_observed"])

    def test_unknown_usage_cleanup_route_or_admission_stops_before_new_lifetime(self):
        mutations=[lambda r:r["budget"].update(estimated=True),
                   lambda r:r.update(gateway_cleanup_confirmed=False),
                   lambda r:r["route_evidence"].update(all_requests_match=False),
                   lambda r:r["completion"]["admission"].update(admitted_text_sha256="foreign"),
                   lambda r:r["budget"]["policy"].update(max_requests=20)]
        for mutation in mutations:
            with self.subTest(mutation=mutation), self.assertRaises(RuntimeError):
                self.exercise(lambda r,i:mutation(r) if i==0 else None)
            self.assertEqual(len(self.calls),1)
            self.assertEqual(len(self.observations),1)

    def test_timeout_signal_or_unexhausted_noncompletion_does_not_restart(self):
        for field,value in [("outcome","timeout"),("exit_code",-9)]:
            report=self.exercise(lambda r,i:r["turn"].update({field:value}) if i==0 else None)
            self.assertFalse(report["passed"])
            self.assertEqual(len(self.calls),1)
        def unexhausted(record,index):
            if index==0:
                record["budget"].update(requests=3,tokens=21)
                record["model_evidence"]["expected_requests"]=3
                record["route_evidence"]["expected_requests"]=3
        self.assertFalse(self.exercise(unexhausted)["passed"])
        self.assertEqual(len(self.calls),1)

    def test_normal_native_response_at_allowance_can_carry_unfinished_work(self):
        report=self.exercise(lambda r,i:r["turn"].update(outcome="completed",exit_code=0) if i==0 else None)
        self.assertTrue(report["passed"])
        self.assertEqual(len(self.calls),2)
        self.assertIn("not independent task acceptance",self.calls[1]["memory"][0])

    def test_normal_native_response_before_allowance_is_not_automatically_restarted(self):
        def early(record,index):
            if index==0:
                record["turn"].update(outcome="completed",exit_code=0)
                record["budget"].update(requests=3,tokens=21)
                record["model_evidence"]["expected_requests"]=3
                record["route_evidence"]["expected_requests"]=3
        self.assertFalse(self.exercise(early)["passed"])
        self.assertEqual(len(self.calls),1)

    def test_already_complete_checkpoint_is_not_exercised_and_does_not_select_restart(self):
        report=self.exercise(checkpoint_passed=True)
        self.assertEqual(report["decision"],"not_exercised")
        self.assertEqual(len(self.calls),2)

    def test_expected_missing_per_child_scenario_does_not_hide_measured_artifact(self):
        def missing_scenario(record,index):
            record["grading"]["decision"]="inconclusive"
        report=self.exercise(missing_scenario)
        self.assertTrue(report["passed"])

    def test_second_lifetime_missing_receipt_never_becomes_a_qualified_pass(self):
        with self.assertRaises(RuntimeError):
            self.exercise(lambda r,i:r["model_evidence"].update(all_requests_match=None) if i==1 else None)
        self.assertEqual(len(self.calls),2)
        self.assertEqual(len(self.observations),2)

    def test_reusing_a_session_or_process_does_not_pass_fresh_continuation(self):
        for change in (lambda r:r["completion"].update(session_id="session-0"),
                       lambda r:r.update(native_server_pid=100)):
            report=self.exercise(lambda r,i:change(r) if i==1 else None)
            self.assertFalse(report["passed"])


@unittest.skipUnless(os.environ.get("HRNS_OPENCODE_BINARY"),"explicit pinned native client; synthetic provider only")
class NativeFreshMemoryTests(unittest.TestCase):
    def test_new_native_server_and_session_receive_only_selected_parent_memory(self):
        from http_gateway import GatewayServer
        from native_reference import NativeSandbox, setup
        from opencode_server import private_server
        from opencode_turns import Turns
        from test_opencode_turns_native import response_events
        requests=[]
        def processor(body):
            requests.append(body)
            return 200,response_events(len(requests),"PRIVATE_FIRST_REPORT" if len(requests)==1 else "Second finished."),"text/event-stream"
        capability=secrets.token_hex(32);gateway=GatewayServer(processor,capability)
        thread=threading.Thread(target=gateway.serve_forever,kwargs={"poll_interval":.01},daemon=True);thread.start()
        sessions=[];pids=[]
        try:
            with tempfile.TemporaryDirectory(prefix="hrns-native-fresh-",dir="/tmp") as temporary:
                directory=Path(temporary).resolve();root=directory/"workspace";root.mkdir()
                (root/"README.md").write_text("Public workspace.\n")
                binary=Path(os.environ["HRNS_OPENCODE_BINARY"]).resolve(strict=True)
                for index in range(2):
                    lifetime=directory/f"lifetime-{index}";lifetime.mkdir();client=lifetime/"client";client.mkdir()
                    argv,env,_,compiler,node=setup(binary,root,client,"gpt-6-luna",
                        f"http://127.0.0.1:{gateway.server_port}/v1",capability,requests=4 if index==0 else 16)
                    boundary=NativeSandbox(binary,root,client,lifetime,gateway.server_port,compiler,node)
                    prompt=("PRIVATE_FIRST_PROMPT" if index==0 else json.dumps(dict(
                        objective="Inspect public workspace.",parent_memory=["SELECTED_PARENT_MEMORY"])))
                    with private_server(binary,root,env,lifetime,command_wrapper=boundary.server_command,
                                        mcp_name=None,process_started=lambda process:pids.append(process.pid)) as (server,environment):
                        argv[2:2]=["--server",server]
                        turns=Turns(argv,binary,root,environment,lifetime,server,time.monotonic()+30,
                                    command_wrapper=boundary.wrap)
                        result=turns.invoke(prompt,0,25)
                        self.assertEqual(result["outcome"],"completed",result)
                        self.assertTrue(turns.cleanup_confirmed)
                        self.assertTrue(turns.last["completion_record_verified"])
                        self.assertEqual(turns.last["admission"]["admitted_text_sha256"],hashlib.sha256(prompt.encode()).hexdigest())
                        sessions.append(turns.session)
                self.assertEqual(len(requests),2)
                self.assertEqual(len(set(sessions)),2)
                self.assertEqual(len(set(pids)),2)
                second=json.dumps(requests[1])
                self.assertIn("SELECTED_PARENT_MEMORY",second)
                self.assertNotIn("PRIVATE_FIRST_PROMPT",second)
                self.assertNotIn("PRIVATE_FIRST_REPORT",second)
        finally:
            gateway.shutdown();gateway.server_close();thread.join(timeout=2)


if __name__=="__main__":unittest.main()
