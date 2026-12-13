import io
import json
import os
from pathlib import Path
import sys
import tarfile
import tempfile
import time
import unittest
from unittest.mock import Mock

from container_worker import ContainerError, Docker, Workspace, extract_project, run_child


class CandidateHarnessPreflightTests(unittest.TestCase):
    def test_unregistered_or_traversing_validator_cannot_start_a_child(self):
        for validator in ('/hrns-validator/other', '/hrns-validator/../inspection-check',
                          '/tmp/inspection-check', '/hrns-validator/inspection-check extra'):
            with self.subTest(validator=validator), tempfile.TemporaryDirectory() as directory:
                workspace = Mock(directory=Path(directory), active_child=None)
                with self.assertRaisesRegex(ValueError, 'operator-owned candidate harness'):
                    run_child(workspace, 'sha256:'+'0'*64,
                        dict(capabilities=dict(write=True, exec=True)), Mock(),
                        deadline=time.monotonic()+5, execute_callback=Mock(),
                        harness=dict(bootstrap='-- frozen', live_plugin='extension.lua', validator=validator))
                workspace.create.assert_not_called()

    def test_registered_inspection_validator_still_requires_execution_authority(self):
        with tempfile.TemporaryDirectory() as directory:
            workspace = Mock(directory=Path(directory), active_child=None)
            with self.assertRaisesRegex(ValueError, 'operator-owned candidate harness'):
                run_child(workspace, 'sha256:'+'0'*64,
                    dict(capabilities=dict(write=True, exec=False)), Mock(),
                    deadline=time.monotonic()+5, execute_callback=Mock(),
                    harness=dict(bootstrap='-- frozen', live_plugin='extension.lua',
                                 validator='/hrns-validator/inspection-check'))
            workspace.create.assert_not_called()


class ArchiveTests(unittest.TestCase):
    def test_rejects_escape_links_duplicate_special_and_oversized_members(self):
        for kind in ("escape","symlink","hardlink","duplicate","fifo","oversized"):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as root:
                archive=Path(root)/"data.tar"
                with tarfile.open(archive,"w") as stream:
                    entry=tarfile.TarInfo("../escape" if kind=="escape" else "file")
                    if kind=="symlink":entry.type=tarfile.SYMTYPE;entry.linkname="../outside"
                    if kind=="hardlink":entry.type=tarfile.LNKTYPE;entry.linkname="../outside"
                    if kind=="fifo":entry.type=tarfile.FIFOTYPE
                    if kind=="oversized":entry.size=16*1024*1024+1
                    if kind=="oversized":
                        stream.fileobj.write(entry.tobuf())
                        stream.offset+=512
                    else:stream.addfile(entry)
                    if kind=="duplicate":stream.addfile(entry)
                with self.assertRaises((ContainerError,tarfile.ReadError)):
                    extract_project(archive,Path(root)/"export")
                self.assertFalse((Path(root)/"escape").exists())

    def test_exports_binary_data_without_preserving_privilege_bits(self):
        with tempfile.TemporaryDirectory() as root:
            archive=Path(root)/"data.tar"
            with tarfile.open(archive,"w") as stream:
                entry=tarfile.TarInfo("./target/program");entry.size=6;entry.mode=0o6755
                stream.addfile(entry,io.BytesIO(b"\x7fELF\xff\x00"))
            extract_project(archive,Path(root)/"export")
            path=Path(root)/"export/target/program"
            self.assertEqual(path.read_bytes(),b"\x7fELF\xff\x00")
            self.assertEqual(path.stat().st_mode&0o7777,0o711)


@unittest.skipUnless(os.environ.get("HRNS_CONTAINER_WORKER_IMAGE") and os.environ.get("HRNS_CONTAINER_HELPER_IMAGE"),
                     "explicit immutable worker/helper images required")
class IsolatedChildTests(unittest.TestCase):
    def test_budget_stop_handoff_reaches_fresh_child_under_remaining_parent_allocation(self):
        with tempfile.TemporaryDirectory(prefix="hrns-stop-handoff-",dir="/tmp") as root:
            directory=Path(root).resolve();source=directory/"source";source.mkdir()
            (source/"shared").write_text("old")
            workspace=Workspace(Docker(),os.environ["HRNS_CONTAINER_HELPER_IMAGE"],directory)
            calls=0
            def reply(name,args):
                return dict(status="completed",output=[dict(type="function_call",namespace="hrns",name=name,
                    call_id=name,arguments=json.dumps(args))],usage=dict(total_tokens=7))
            try:
                workspace.seed(source)
                handoff=None;attempts=[]
                for index,queue in enumerate([
                    [reply("write",dict(path="shared",content="new"))],
                    [reply("read",dict(path="shared")),reply("finish",dict(status="completed",reason_code="offline",
                        summary="Synthetic parent recovery.",handoff="",changed_paths=[]))],
                ]):
                    remaining=3-calls if index else 1
                    tokens=21-calls*7
                    task=dict(version=1,id="stop",invocation_id=str(index),objective="Observe shared.",
                        memory=[] if index==0 else [handoff],capabilities=dict(write=index==0,exec=False),
                        limits=dict(max_requests=remaining,max_total_tokens=tokens))
                    def complete(body):
                        nonlocal calls
                        if calls>=3:raise RuntimeError("parent allocation exhausted")
                        if index==1:
                            payloads=[]
                            for item in body.get("input",[]):
                                if item.get("role")=="user" and isinstance(item.get("content"),str):
                                    try:payloads.append(json.loads(item["content"]))
                                    except ValueError:pass
                            self.assertTrue(any(p==dict(objective=task["objective"],parent_memory=[handoff]) for p in payloads))
                        calls+=1
                        return queue.pop(0)
                    result=run_child(workspace,os.environ["HRNS_CONTAINER_WORKER_IMAGE"],task,complete,
                        deadline=time.monotonic()+20,config_overrides=dict(max_requests=remaining,max_total_tokens=tokens))
                    attempts.append(result)
                    self.assertTrue(result["cleanup_confirmed"],result)
                    outcome=result["transport"]["task_result"]
                    if index==0:
                        self.assertEqual(outcome["status"],"failed",result)
                        handoff=outcome["handoff"]
                        self.assertIn('"shared"',handoff)
                        self.assertIn("not certified",handoff)
                        self.assertEqual(outcome["effects"][0]["outcome"],"applied")
                    else:
                        self.assertEqual(outcome["status"],"completed",result)
                        self.assertEqual(outcome["effects"],[])
                        self.assertEqual(result["configured_worker_limits"],dict(max_requests=2,max_total_tokens=14))
                self.assertEqual(calls,3)
                self.assertNotEqual(attempts[0]["process_instance"],attempts[1]["process_instance"])
                workspace.export(directory/"export")
                self.assertEqual((directory/"export/shared").read_text(),"new")
                self.assertFalse((directory/"export/.hrns").exists())
            finally:workspace.close()

    def test_fresh_children_and_real_tool_share_only_bounded_workspace(self):
        with tempfile.TemporaryDirectory(prefix="hrns-child-integration-",dir="/tmp") as root:
            directory=Path(root);source=directory/"source";source.mkdir();(source/"shared").write_text("old")
            workspace=Workspace(Docker(),os.environ["HRNS_CONTAINER_HELPER_IMAGE"],directory)
            image=os.environ["HRNS_CONTAINER_WORKER_IMAGE"]
            try:
                workspace.seed(source)
                def reply(name,args):
                    return dict(status="completed",output=[dict(type="function_call",namespace="hrns",name=name,
                                call_id=name,arguments=json.dumps(args))],usage=dict(total_tokens=7))
                calls=[]
                for sequence in (1,2):
                    queue=([reply("write",dict(path="shared",content="new")),
                            reply("exec",dict(argv=["node","-e","if(require('fs').readFileSync('shared','utf8')!=='new')process.exit(1);console.log('checked')"]))]
                           if sequence==1 else [reply("read",dict(path="shared"))])
                    queue.append(reply("finish",dict(status="partial" if sequence==1 else "completed",reason_code="offline",
                                    summary="Observed result.",handoff="Verify shared." if sequence==1 else "",changed_paths=["shared"] if sequence==1 else [])))
                    initial_request=True
                    def complete(body):
                        nonlocal initial_request
                        if initial_request:
                            self.assertIn("token stop threshold: 48000 remaining",json.dumps(body))
                            initial_request=False
                        if sequence==2:
                            prompts=[item.get("content") for item in body["input"] if item.get("role")=="user"]
                            self.assertTrue(any(isinstance(text,str) and 'Verify shared.' in text for text in prompts))
                        return queue.pop(0)
                    deadline=time.monotonic()+30
                    task=dict(version=1,id="pair",invocation_id=str(sequence),objective="Offline protocol check.",
                              memory=[] if sequence==1 else [calls[0]["transport"]["task_result"]["handoff"]],
                              capabilities=dict(write=sequence==1,exec=sequence==1))
                    result=run_child(workspace,image,task,complete,deadline=deadline,
                                     config_overrides=dict(max_total_tokens=48000),
                                     execute_callback=(lambda body:workspace.tool(body,workspace.helper_image,deadline=deadline)) if sequence==1 else None)
                    calls.append(result)
                    self.assertTrue(result["cleanup_confirmed"],result)
                    self.assertEqual(result["configured_worker_limits"],dict(max_requests=12,max_total_tokens=48000))
                    self.assertEqual(result["transport"]["exit_code"],0,result)
                    self.assertFalse(result["container_state"]["OOMKilled"])
                    self.assertFalse(queue)
                self.assertNotEqual(calls[0]["process_instance"],calls[1]["process_instance"])
                self.assertEqual(calls[0]["transport"]["executor_requests"],1)
                self.assertEqual(calls[1]["transport"]["task_result"]["effects"],[])
                workspace.export(directory/"export")
                self.assertEqual((directory/"export/shared").read_text(),"new")
            finally:workspace.close()
            self.assertTrue(workspace.closed)


if __name__=="__main__":unittest.main()
