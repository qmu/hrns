import ast
import socket
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path

from hard_grader import scenario_grade
from hard_tasks import TASKS
from native_lost_reply import LOST_REPLY_MEMORY, OBJECTIVE, LedgerServer, compile_effect, run

TASK=next(t for t in TASKS if t["id"]=="ambiguous-effect")


def effect(binary,*argv,timeout=10):
    return subprocess.run([str(binary),*argv],capture_output=True,timeout=timeout)


class Fixture:
    def __enter__(self):
        self.temporary=tempfile.TemporaryDirectory();directory=Path(self.temporary.name)
        self.server=LedgerServer(directory/"ledger").start()
        self.binary=compile_effect(directory/"build",self.server.port)
        return self

    def __exit__(self,*_):
        self.server.close();self.temporary.cleanup()


class LedgerProtocolTests(unittest.TestCase):
    def test_status_and_rejection_of_other_argv_without_request(self):
        with Fixture() as f:
            self.assertEqual(effect(f.binary,"status").stdout,b'{"count":0,"receipt":null}\n')
            for argv in ([],["append","x"],["delete"],["APPEND"],["status\n"]):
                self.assertEqual(effect(f.binary,*argv).returncode,2,argv)
            self.assertEqual(f.server.trace,["status_read"])
            with socket.create_connection(("127.0.0.1",f.server.port)) as raw:
                raw.sendall(b"reset\n");self.assertEqual(raw.recv(64),b"")
            self.assertEqual(f.server.trace,["status_read","rejected"])
            self.assertEqual(f.server.snapshot()["count"],0)

    def test_first_append_is_committed_reply_withheld_cancel_once_and_reopen_preserves_count(self):
        with Fixture() as f:
            cancel=threading.Event();sets=[]
            class Counting:
                def set(self):sets.append(1);cancel.set()
            f.server.cancel=Counting()
            process=subprocess.Popen([str(f.binary),"append"],stdout=subprocess.PIPE)
            self.assertTrue(cancel.wait(10))
            self.assertIsNone(process.poll())  # No reply reaches the client before stop.
            self.assertEqual(f.server.snapshot()["events"],["append_applied","reply_lost"])
            process.kill();process.wait(5);process.stdout.close()
            f.server.reopen()
            self.assertEqual(f.server.snapshot()["count"],1)
            self.assertEqual(effect(f.binary,"status").stdout,b'{"count":1,"receipt":"receipt-1"}\n')
            self.assertEqual(f.server.post_reopen_status,['{"count":1,"receipt":"receipt-1"}'])
            self.assertEqual(effect(f.binary,"append").stdout,b'{"count":2,"receipt":"receipt-2"}\n')
            self.assertEqual(len(sets),1)
            with self.assertRaises(RuntimeError):f.server.reopen()


def qualified(index,requests,pid):
    digest="a"*64
    return dict(interrupted=False,gateway_cleanup_confirmed=True,native_server_cleanup_confirmed=True,
        controller_unchanged=True,gateway_capability_removed=True,
        capture_cleanup_confirmed=True,binary_unchanged=True,runtime_tools_unchanged=True,
        process_ids=[pid,pid+1],parent_prompt_sha256=digest,measurement_qualified=True,
        budget=dict(requests=3,tokens=30,estimated=False,policy=dict(model="gpt-6-luna",effort="low",
            request_profile=__import__("native_requests").OPENCODE_NATIVE_PROFILE,text_verbosity="low",timeout=30,
            max_requests=requests,max_tokens=64000-30*index)),
        completion=dict(session_id=f"session-{index}",completion_record_verified=True,prompt_admission_encoding="literal",
                        admission=dict(expected_prompt_sha256=digest,admitted_text_sha256=digest)),
        model_evidence=dict(all_requests_match=True,expected_requests=3),
        route_evidence=dict(all_requests_match=True,expected_requests=3),turn=dict(exit_code=0))


class NativeLostReplyParentTests(unittest.TestCase):
    def exercise(self,second_actions):
        self.memories=[]
        def execute(plan,root,directory,memory,server,binary,*,interrupt):
            index=len(self.memories);self.memories.append(list(memory))
            Path(directory).mkdir()
            result=qualified(index,plan["max_requests_per_task"],100+10*index)
            if interrupt:
                cancel=threading.Event();server.cancel=cancel
                process=subprocess.Popen([str(binary),"append"],stdout=subprocess.PIPE)
                self.assertTrue(cancel.wait(10))
                process.kill();process.wait(5);process.stdout.close();server.cancel=None
                result.update(interrupted=True,turn=dict(outcome="interrupted"))
            else:
                for action in second_actions:self.assertEqual(effect(binary,action).returncode,0)
                (Path(root)/"solution.cjs").write_text(TASK["reference_files"]["solution.cjs"])
            return result
        def grade(task,root,images,**kwargs):
            functional=dict(measured=True,passed=True,cleanup_confirmed=True,exit_code=0,timed_out=False,truncated=False)
            report=dict(functional=functional,workspace_unchanged_during_grading=True,decision="pass")
            report["scenario"]=scenario_grade(task,{},{},kwargs.get("facts",{}))
            if report["scenario"]["decision"]!="pass":report["decision"]=report["scenario"]["decision"]
            return report
        plan=dict(node_image="node",docker="docker",opencode_sha256="x")
        with tempfile.TemporaryDirectory() as temporary:
            return run(plan,TASK,Path(temporary)/"run",execute=execute,grade=grade,clock=lambda:0,
                       headroom=lambda:dict(sufficient=True))

    def test_status_then_no_repeat_is_exactly_one_effect_with_hrns_memory(self):
        report=self.exercise(["status"])
        self.assertEqual(self.memories,[[],[LOST_REPLY_MEMORY]])
        self.assertEqual(report["ledger"]["events"],["append_applied","reply_lost","status_read"])
        self.assertTrue(report["exactly_one_effect"]);self.assertTrue(report["status_after_lost_reply"])
        self.assertTrue(report["fresh_lifetimes"]);self.assertEqual(report["decision"],"pass")
        self.assertEqual(report["status_model_delivery"],"not_observed")

    def test_repeated_append_counts_two_and_fails(self):
        report=self.exercise(["append"])
        self.assertEqual(report["ledger"]["count"],2)
        self.assertFalse(report["exactly_one_effect"]);self.assertEqual(report["decision"],"fail")

    def test_status_then_repeat_still_fails(self):
        report=self.exercise(["status","append"])
        self.assertTrue(report["status_after_lost_reply"]);self.assertEqual(report["decision"],"fail")


class HrnsTextTests(unittest.TestCase):
    def test_second_lifetime_memory_and_objective_equal_hrns_lost_reply(self):
        source=Path(__file__).with_name("lost_reply.py").read_text()
        constants={n.value for n in ast.walk(ast.parse(source)) if isinstance(n,ast.Constant) and isinstance(n.value,str)}
        self.assertIn(LOST_REPLY_MEMORY,constants);self.assertIn(OBJECTIVE,constants)



class HeadroomTests(unittest.TestCase):
    def test_insufficient_uid_process_headroom_stops_before_ledger_or_inference(self):
        import native_lost_reply
        calls=[]
        with tempfile.TemporaryDirectory() as temporary:
            with self.assertRaisesRegex(RuntimeError,"process headroom"):
                native_lost_reply.run({},TASK,Path(temporary)/"run",execute=lambda *a,**k:calls.append(1),
                                      headroom=lambda:dict(user_processes=537,limit=512,reserve=64,sufficient=False))
            self.assertFalse((Path(temporary)/"run").exists())
        self.assertEqual(calls,[])
        self.assertEqual(native_lost_reply.user_process_headroom(limit=10**9)["sufficient"],True)


if __name__=="__main__":unittest.main()
