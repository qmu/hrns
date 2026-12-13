"""Offline broker roundtrip with observation outside the nonroot worker."""
import json
import os
from pathlib import Path
import tempfile
import time
import unittest

from container_worker import Docker, Workspace, run_child
from source_read_sidecar import SourceReadSidecar,SourceReadGroup


@unittest.skipUnless(all(os.environ.get(name) for name in (
    "HRNS_CONTAINER_WORKER_IMAGE", "HRNS_CONTAINER_HELPER_IMAGE",
    "HRNS_SOURCE_READ_TRACER", "HRNS_SOURCE_READ_GATE")), "explicit worker/helper and static observer/gate required")
class SidecarTests(unittest.TestCase):
    def exercise(self, *, oversized_authority=False, callback_failure=False, observer_failure=False,
                 initial_tree_overflow=False, extra_startup_fd=False, extra_startup_thread=False):
        with tempfile.TemporaryDirectory(prefix="hrns-sidecar-", dir="/tmp") as root:
            directory=Path(root).resolve(); source=directory/"source";source.mkdir()
            (source/"input.txt").write_text("abcdefghij")
            helper=os.environ["HRNS_CONTAINER_HELPER_IMAGE"]
            workspace=Workspace(Docker(),helper,directory)
            deadline=time.monotonic()+30
            audit=SourceReadSidecar(workspace.docker,helper,os.environ["HRNS_SOURCE_READ_TRACER"],
                                   os.environ["HRNS_SOURCE_READ_GATE"],workspace.owner,deadline)
            if extra_startup_fd:
                audit.gate=Path(os.environ['HRNS_SOURCE_READ_EXTRA_FD_GATE']).resolve(strict=True)
            if extra_startup_thread:
                audit.gate=Path(os.environ['HRNS_SOURCE_READ_EXTRA_THREAD_GATE']).resolve(strict=True)
            if observer_failure:
                # The root-invoked gate refuses to run as an observer and exits
                # before readiness. The actual worker gate must stay closed.
                audit.tracer=Path(os.environ["HRNS_SOURCE_READ_GATE"]).resolve(strict=True)
            if oversized_authority:
                wrap=audit.wrap
                def excessive(args,image):
                    args=wrap(args,image)
                    index=args.index(image)
                    args[index:index]=["--cap-add","SYS_PTRACE"]
                    return args
                audit.wrap=excessive
            def response(name,args):
                return dict(status="completed",output=[dict(type="function_call",namespace="hrns",
                    name=name,call_id=name,arguments=json.dumps(args))],usage=dict(total_tokens=7))
            replies=[response("read",dict(path="input.txt")),response("finish",dict(status="completed",
                reason_code="offline",summary="Observed source.",handoff="",changed_paths=[]))]
            requests=[]
            def complete(body):
                requests.append(body)
                if callback_failure:
                    raise RuntimeError("injected parent callback failure")
                return replies.pop(0)
            try:
                workspace.seed(source)
                if initial_tree_overflow:
                    setup=workspace.tool(dict(argv=['node','-e',
                        "require('node:fs').mkdirSync('d/'.repeat(65),{recursive:true})"],timeout_secs=10,output_limit=256),
                        helper,deadline=deadline)
                    self.assertTrue(setup['cleanup_confirmed'])
                    self.assertEqual(setup['exit_code'],0)
                result=run_child(workspace,os.environ["HRNS_CONTAINER_WORKER_IMAGE"],
                    dict(version=1,id="observe",invocation_id="one",objective="Read input.txt and report.",
                         capabilities=dict(write=extra_startup_thread,exec=False)),complete,deadline=deadline,source_read_audit=audit)
                result["observer_phase"]=audit.phase
                result["observer_diagnostics"]=audit.start_diagnostics
                self.assertTrue(result["cleanup_confirmed"],result)
                self.assertTrue(result["source_read_audit_cleanup_confirmed"],result)
                if extra_startup_thread:
                    workspace.export(directory/'export')
                    proof=directory/'export/startup-peer-read.txt'
                    result['operator_startup_peer_read']=proof.read_text() if proof.exists() else None
                if oversized_authority or callback_failure or observer_failure or initial_tree_overflow or extra_startup_fd or extra_startup_thread:
                    if initial_tree_overflow or extra_startup_fd or extra_startup_thread:
                        self.assertEqual(result['observer_phase'],'observer_readiness',result)
                    self.assertNotIn("transport",result)
                    self.assertNotIn("source_read_audit",result)
                    self.assertEqual(len(requests),1 if callback_failure else 0)
                    if extra_startup_thread:self.assertIsNone(result['operator_startup_peer_read'])
                    return result
                self.assertEqual(result.get("transport",{}).get("task_result",{}).get("status"),"completed",result)
                self.assertEqual(result["transport"]["exit_code"],0,result)
                self.assertTrue(result["source_read_audit_cleanup_confirmed"],result)
                self.assertTrue(result["source_read_audit"]["complete"],result)
                self.assertEqual(result["source_read_audit"]["report"]["source_read_upper_bound_bytes"],10)
                self.assertEqual(len(requests),2)
                self.assertFalse(replies)
                return result
            finally:
                audit.close()
                workspace.close()

    def test_actual_worker_broker_and_separate_observer_complete_together(self):
        self.exercise()

    @unittest.skipUnless(os.environ.get('HRNS_SOURCE_READ_EXTRA_FD_GATE'), 'explicit extra-FD gate required')
    def test_extra_inherited_descriptor_keeps_gate_closed_before_any_request(self):
        self.exercise(extra_startup_fd=True)

    @unittest.skipUnless(os.environ.get('HRNS_SOURCE_READ_EXTRA_THREAD_GATE'), 'explicit extra-thread gate required')
    def test_existing_thread_keeps_gate_closed_before_any_peer_read(self):
        self.exercise(extra_startup_thread=True)

    def test_inventory_overflow_keeps_actual_candidate_gate_closed(self):
        self.exercise(initial_tree_overflow=True)

    def test_extra_candidate_authority_stops_before_gate_release_or_model_request(self):
        self.exercise(oversized_authority=True)

    def test_parent_callback_failure_cleans_up_both_containers_without_measured_zero(self):
        self.exercise(callback_failure=True)

    def test_observer_exit_before_readiness_keeps_candidate_gate_closed(self):
        self.exercise(observer_failure=True)

    def test_worker_and_real_external_command_reads_are_aggregated(self):
        self.group_exercise()

    def group_exercise(self, *, tool_image=None, command=None, expected_bytes=20,
                       extra_files=None, expected_stdout=None):
        with tempfile.TemporaryDirectory(prefix="hrns-read-group-",dir="/tmp") as root:
            directory=Path(root).resolve();source=directory/"source";source.mkdir()
            (source/"input.txt").write_text("abcdefghij")
            for name, content in (extra_files or {}).items():
                (source/name).write_text(content)
            workspace=Workspace(Docker(),os.environ["HRNS_CONTAINER_HELPER_IMAGE"],directory)
            group=SourceReadGroup(workspace,os.environ["HRNS_CONTAINER_WORKER_IMAGE"],
                os.environ["HRNS_SOURCE_READ_TRACER"],os.environ["HRNS_SOURCE_READ_GATE"],time.monotonic()+30,tool_image=tool_image)
            def response(name,args):
                return dict(status="completed",output=[dict(type="function_call",namespace="hrns",
                    name=name,call_id=name,arguments=json.dumps(args))],usage=dict(total_tokens=7))
            queue=[response("read",dict(path="input.txt")),
                response("exec",dict(argv=command or ["node","-e","const fs=require('fs');if(fs.readFileSync(0).length)throw Error('stdin');fs.readFileSync('input.txt');console.log('checked')"])),
                response("finish",dict(status="completed",reason_code="offline",summary="Observed both reads.",handoff="",changed_paths=[]))]
            try:
                workspace.seed(source)
                result=group.run(dict(version=1,id="group",invocation_id="one",objective="Read and verify.",
                    capabilities=dict(write=True,exec=True)),lambda body:queue.pop(0))
                self.assertEqual(result.get("transport",{}).get("task_result",{}).get("status"),"completed",result)
                self.assertEqual(len(group.entries),2,group.entries)
                self.assertTrue(group.facts()["read_audit_complete"],group.entries)
                if expected_bytes is None:
                    minimum=10+sum(len(content.encode()) for content in (extra_files or {}).values())
                    self.assertGreaterEqual(group.facts()["source_read_bytes"],minimum,group.entries)
                    self.assertLessEqual(group.facts()["source_read_bytes"],24*1024,group.entries)
                else:self.assertEqual(group.facts()["source_read_bytes"],expected_bytes)
                self.assertEqual(group.entries[1]["result"]["exit_code"],0)
                if expected_stdout is not None:
                    self.assertEqual(group.entries[1]["result"]["stdout"],expected_stdout)
                elif command:self.assertTrue(group.entries[1]["result"]["stdout"].startswith("rustc "))
                else:self.assertEqual(group.entries[1]["result"]["stdout"],"checked\n")
                self.assertFalse(queue)
                return dict(worker=result,entries=group.entries,facts=group.facts())
            finally:workspace.close()

    @unittest.skipUnless(os.environ.get("HRNS_RUST_GRADER_IMAGE"),"explicit pinned Rust tool image required")
    def test_rust_tool_image_uses_the_same_observation_path(self):
        self.group_exercise(tool_image=os.environ["HRNS_RUST_GRADER_IMAGE"],command=["rustc","--version"],expected_bytes=10)

    @unittest.skipUnless(os.environ.get("HRNS_RUST_GRADER_IMAGE"),"explicit pinned Rust tool image required")
    def test_actual_rust_compilation_preserves_complete_worker_and_tool_observation(self):
        self.group_exercise(tool_image=os.environ["HRNS_RUST_GRADER_IMAGE"],
            command=["/bin/busybox","sh","-c",
                "rustc --crate-type=lib --emit=metadata /workspace/lib.rs -o /tmp/hrns-check.rmeta && printf 'checked\\n'"],
            extra_files={"lib.rs":"pub fn answer() -> u32 { 42 }\n"},
            expected_bytes=None,expected_stdout="checked\n")


class GroupFactsTests(unittest.TestCase):
    def test_missing_or_unclean_command_observation_invalidates_the_entire_sum(self):
        import copy
        group=SourceReadGroup.__new__(SourceReadGroup)
        valid=dict(cleanup_confirmed=True,source_read_audit_cleanup_confirmed=True,
            source_read_audit=dict(complete=True,report=dict(source_read_upper_bound_bytes=10)))
        group.entries=[dict(role="worker",result=copy.deepcopy(valid)),dict(role="tool",result=None)]
        self.assertFalse(group.facts()["read_audit_complete"])
        self.assertIsNone(group.facts()["source_read_bytes"])
        group.entries[1]["result"]=copy.deepcopy(valid)
        self.assertEqual(group.facts()["source_read_bytes"],20)
        group.entries[1]["result"]["source_read_audit_cleanup_confirmed"]=False
        self.assertIsNone(group.facts()["source_read_bytes"])
        group.entries[1]["result"]=copy.deepcopy(valid)
        group.entries[1]["cleanup_error"]="RuntimeError"
        self.assertIsNone(group.facts()["source_read_bytes"])

    def test_partial_boolean_or_absent_worker_counts_are_not_accepted(self):
        group=SourceReadGroup.__new__(SourceReadGroup)
        group.entries=[]
        self.assertFalse(group.facts()["read_audit_complete"])
        group.entries=[dict(role="tool",result=dict(cleanup_confirmed=True,
            source_read_audit_cleanup_confirmed=True,source_read_audit=dict(complete=True,
                report=dict(source_read_upper_bound_bytes=3))))]
        self.assertIsNone(group.facts()["source_read_bytes"])
        group.entries[0]["role"]="worker"
        group.entries[0]["result"]["source_read_audit"]["report"]["source_read_upper_bound_bytes"]=False
        self.assertIsNone(group.facts()["source_read_bytes"])


if __name__=="__main__":unittest.main()
