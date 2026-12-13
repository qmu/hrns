"""Real artifact grading must not promote provisional telemetry to acceptance."""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from hard_tasks import TASKS,fingerprint
import run_narrow_observation as runner


@unittest.skipUnless(all(os.environ.get(n) for n in ("HRNS_CONTAINER_WORKER_IMAGE",
    "HRNS_CONTAINER_HELPER_IMAGE","HRNS_RUST_GRADER_IMAGE","HRNS_SOURCE_READ_TRACER","HRNS_SOURCE_READ_GATE")),
    "explicit pinned images and static instrumentation required")
class ProvisionalAcceptanceTests(unittest.TestCase):
    def test_correct_artifact_and_complete_telemetry_still_do_not_certify_read_budget(self):
        task=next(t for t in TASKS if t["id"]=="narrow-context")
        class ScriptedBridge:
            def __init__(self,binary,directory,model,requests,tokens,deadline):
                self.directory=directory;self.requests=0;self.action_trace=[];self.last_error_kind=None
                (directory/"inference").mkdir()
                self.reply("write",dict(path="src/parser.rs",content=task["reference_files"]["src/parser.rs"]))
                self.queue=[self.next_reply,self.reply("finish",dict(status="completed",reason_code="offline_fixture",
                    summary="Synthetic repair only.",handoff="",changed_paths=["src/parser.rs"]))]
            def reply(self,name,args):
                value=dict(status="completed",output=[dict(type="function_call",namespace="hrns",
                    name=name,call_id=name,arguments=json.dumps(args))],usage=dict(total_tokens=7))
                self.next_reply=value
                return value
            def complete(self,body):
                self.requests+=1
                (self.directory/"inference/budget.json").write_text(json.dumps(dict(requests=self.requests,
                    tokens=self.requests*7,estimated=False,policy=dict(max_requests=12,max_tokens=48000,
                        model="gpt-6-luna",effort="low",text_verbosity="low",timeout=30))))
                return self.queue.pop(0)
            def close(self):pass
        with tempfile.TemporaryDirectory(prefix="hrns-narrow-test-",dir="/tmp") as root:
            directory=Path(root)
            baseline=json.loads(Path("eval/evidence/closing-budget-feedback-plan-1.json").read_text())
            p={k:baseline[k] for k in ("native_controller","native_controller_sha256","docker","worker_image","helper_image","rust_image")}
            for key,env in (("worker_image","HRNS_CONTAINER_WORKER_IMAGE"),
                            ("helper_image","HRNS_CONTAINER_HELPER_IMAGE"),("rust_image","HRNS_RUST_GRADER_IMAGE")):
                p[key]=os.environ[env]
            p.update(kind="provisional_narrow_context_observation",task=task["id"],task_sha256=fingerprint(task),
                model="gpt-6-luna",reasoning_effort="low",verbosity="low",max_requests=12,token_threshold=48000,
                wall_seconds=180,attempts_per_task=1,max_task_runs=1,acceptance_gate_enabled=False,source_sha256={})
            for key,env in (("tracer","HRNS_SOURCE_READ_TRACER"),("gate","HRNS_SOURCE_READ_GATE")):
                p[key]=str(Path(os.environ[env]).resolve(strict=True));p[key+"_sha256"]=hashlib.sha256(Path(p[key]).read_bytes()).hexdigest()
            plan=directory/"plan.json";plan.write_text(json.dumps(p));output=directory/"report.json"
            with patch.object(runner,"NativeBridge",ScriptedBridge),\
                 patch.object(runner,"model_completion_evidence",return_value=dict(all_requests_match=True)),\
                 patch.object(runner,"attempted_route_evidence",return_value=dict(all_requests_match=True)),\
                 patch("sys.argv",["runner","--plan",str(plan),"--output",str(output)]),\
                 contextlib.redirect_stdout(io.StringIO()):
                code=runner.main()
            report=json.loads(output.read_text())
            self.assertEqual(code,0,report)  # Collection completed; task acceptance is separate.
            self.assertTrue(report["functional_artifact_accepted"],report)
            self.assertEqual(report["grading"]["functional"]["case_count"],10)
            self.assertTrue(report["provisional_read_observation"]["read_audit_complete"],report)
            self.assertEqual(report["grading"]["decision"],"inconclusive")
            self.assertEqual(report["quality_decision"],"inconclusive")
            self.assertFalse(report["passed"])
            self.assertFalse(report["acceptance_gate_enabled"])
            self.assertTrue(report["controller_cleanup_confirmed"] and report["workspace_cleanup_confirmed"])
