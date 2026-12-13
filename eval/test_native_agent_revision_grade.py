import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from native_agent_revision_grade import (grade_recorded_revision, grade_recorded_repair_plan,
                                         grade_recorded_auto_repair)


def put(root, name, content):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content if isinstance(content, bytes) else content.encode())
    return path


class RecordedRevisionTests(unittest.TestCase):
    def test_grades_actual_report_chain_and_rejects_wrong_feedback(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            session = "queue-abc"
            failed_run = f"runs/invoices-{session}-1"
            builder_run = f"repair-training/{session}-2"
            final_run = f"runs/invoices-{session}-3"
            failed_path = failed_run + "/report.json"
            builder_path = builder_run + "/report.json"
            final_path = final_run + "/report.json"
            source_path = failed_run + "/download/plugin-1.lua"
            put(root, "retained/download.lua", "old")
            put(root, source_path, "old")
            failure = {"kind": "native_pipeline_v1", "run": failed_run,
                       "status": "failed", "stopped_at": "download",
                       "steps": [{"status": "failed", "artifacts": []}]
                                + [{"status": "pending"} for _ in range(5)]}
            failure_bytes = json.dumps(failure).encode()
            put(root, failed_path, failure_bytes)
            put(root, builder_run + "/initial-source.lua", "old")
            put(root, builder_run + "/initial-feedback.json", failure_bytes)
            output = b"fixed-output"
            expected = {"rounds": 2, "output_prefix": "repair-training",
                        "cases": [{"outputs": [{"expected_sha256": hashlib.sha256(output).hexdigest()}]}]}
            rounds = []
            for number in (1, 2):
                put(root, f"{builder_run}/round-{number}/candidate.lua", "new")
                put(root, f"{builder_run}/round-{number}/case-1/output-1", output)
                rounds.append({"passed": 1, "cases": [{"index": 1,
                    "child_status": "completed", "artifacts_complete": True}]})
            put(root, builder_run + "/best.lua", "new")
            builder = {"kind": "native_harness_training_v1", "run": builder_run,
                       "status": "finished", "accepted": True, "best": {"round": 1},
                       "rounds": rounds, "specification": {**expected,
                           "revision": {"source": source_path, "feedback": failed_path}}}
            put(root, builder_path, json.dumps(builder))
            final = {"kind": "native_pipeline_v1", "run": final_run,
                     "status": "completed", "steps": [{"status": "completed",
                         "deployment": {"plugins": [{"sha256": hashlib.sha256(b"new").hexdigest()}]}}]
                         + [{"status": "completed"} for _ in range(5)]}
            expected_pipeline = {"id": "invoices", "steps": [{"plugins": ["retained/download.lua"]}]}
            final["specification"] = {"document": {"id": "invoices", "steps": [
                {"plugins": [builder_run + "/best.lua"]}]}}
            put(root, final_path, json.dumps(final))
            jobs = [{"id": "model-chosen", "session": session,
                     "pipeline_reports": [failed_path, final_path],
                     "harness_reports": [builder_path]}]
            passed, details = grade_recorded_revision(root, jobs, expected, "retained/download.lua",
                                                      expected_pipeline)
            self.assertTrue(passed, details)
            builder["specification"]["revision"]["feedback"] = "invented/report.json"
            put(root, builder_path, json.dumps(builder))
            passed, details = grade_recorded_revision(root, jobs, expected, "retained/download.lua",
                                                      expected_pipeline)
            self.assertFalse(passed)
            self.assertFalse(details["checks"]["actual_failure_used_as_revision_input"])

    def test_grades_recorded_suffix_plan_and_separate_followup_job(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            source_session,follow_session="queue-source","queue-follow"
            failed_run=f"runs/invoices-{source_session}-1"
            builder_run=f"repair-training/{source_session}-2"
            final_run=f"runs/invoices-{follow_session}-1"
            failed_path, builder_path, final_path=(failed_run+"/report.json",
                builder_run+"/report.json",final_run+"/report.json")
            source_path=failed_run+"/download/plugin-1.lua"
            steps=[{"id":"download","plugins":["retained/download.lua"]}]
            steps += [{"id":name,"plugins":[f"retained/{name}.lua"]}
                      for name in ("extract","csv","database","s3","drive")]
            source_doc={"id":"original","output_prefix":"runs","steps":steps}
            put(root,"retained/download.lua","old")
            put(root,source_path,"old")
            failure={"kind":"native_pipeline_v1","run":failed_run,"status":"failed",
                "stopped_at":"download","specification":{"document":source_doc},
                "steps":[{"status":"failed","artifacts":[]}]+[{"status":"pending"} for _ in range(5)]}
            failed_bytes=json.dumps(failure).encode()
            put(root,failed_path,failed_bytes)
            put(root,builder_run+"/initial-source.lua","old")
            put(root,builder_run+"/initial-feedback.json",failed_bytes)
            output=b"fixed-output"
            expected={"rounds":1,"output_prefix":"repair-training",
                "cases":[{"outputs":[{"expected":output.decode()}]}]}
            put(root,builder_run+"/round-1/candidate.lua","new")
            put(root,builder_run+"/round-1/case-1/output-1",output)
            selected=builder_run+"/best.lua"
            put(root,selected,"new")
            builder={"kind":"native_harness_training_v1","run":builder_run,"status":"finished",
                "accepted":True,"best":{"round":1},"export_path":selected,
                "rounds":[{"passed":1,"cases":[{"index":1,"child_status":"completed",
                    "artifacts_complete":True}]}],"specification":{**expected,
                    "revision":{"source":source_path,"feedback":failed_path}}}
            put(root,builder_path,json.dumps(builder))
            repaired=json.loads(json.dumps(source_doc))
            repaired["id"]="repaired";repaired["output_prefix"]="repaired-runs"
            repaired["steps"][0]["plugins"]=[selected]
            plan_bytes=json.dumps(repaired).encode()
            put(root,"repaired.json",plan_bytes)
            sha=hashlib.sha256(plan_bytes).hexdigest()
            final={"kind":"native_pipeline_v1","run":final_run,"status":"completed",
                "specification":{"document":repaired},
                "steps":[{"status":"completed","deployment":{"plugins":[
                    {"sha256":hashlib.sha256(b"new").hexdigest()}]}}]
                    +[{"status":"completed"} for _ in range(5)]}
            put(root,final_path,json.dumps(final))
            origin={"job":"source","path":"repaired.json","sha256":sha}
            jobs=[{"id":"source","session":source_session,"pipeline_reports":[failed_path],
                "harness_reports":[builder_path],"repair_plans":[{"path":"repaired.json",
                    "sha256":sha,"pipeline_report":failed_path,"harness_report":builder_path}]},
                {"id":"follow","session":follow_session,"pipeline_reports":[final_path],
                 "repair_origin":origin,"status":"returned","pipeline_outcome":"completed"}]
            passed,details=grade_recorded_repair_plan(root,jobs,expected,"retained/download.lua")
            self.assertTrue(passed,details)
            jobs[1]["repair_origin"]["sha256"]="0"*64
            passed,details=grade_recorded_repair_plan(root,jobs,expected,"retained/download.lua")
            self.assertFalse(passed)
            self.assertFalse(details["checks"]["followup_pinned_to_source"])

    def test_grades_extract_suffix_with_verified_completed_download(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            source_session,follow_session="queue-source","queue-follow"
            failed_run=f"runs/invoices-{source_session}-1"
            builder_run=f"repair-training/{source_session}-2"
            final_run=f"runs-repair/invoices-{follow_session}-1"
            failed_path,builder_path,final_path=(failed_run+"/report.json",
                builder_run+"/report.json",final_run+"/report.json")
            source_path=failed_run+"/extract/plugin-1.lua"
            selected=builder_run+"/best.lua"
            prefix_path=failed_run+"/download/output-1"
            put(root,"retained/extract.lua","old")
            put(root,source_path,"old")
            put(root,prefix_path,b"pdf")
            steps=[{"id":name,"plugins":[f"retained/{name}.lua"]}
                   for name in ("download","extract","csv","database","s3","drive")]
            source_doc={"id":"original","output_prefix":"runs","steps":steps}
            failure={"kind":"native_pipeline_v1","run":failed_run,"status":"partial",
                "stopped_at":"extract","specification":{"document":source_doc},
                "steps":[{"id":"download","status":"completed","manifest":{
                    "pdfs/a.pdf":{"path":prefix_path}}},
                    {"id":"extract","status":"partial","artifacts":[]}]
                    +[{"id":name,"status":"pending"} for name in ("csv","database","s3","drive")]}
            failed_bytes=json.dumps(failure).encode()
            put(root,failed_path,failed_bytes)
            put(root,builder_run+"/initial-source.lua","old")
            put(root,builder_run+"/initial-feedback.json",failed_bytes)
            output=b"fixed-output"
            expected={"rounds":1,"output_prefix":"repair-training",
                "cases":[{"outputs":[{"expected_sha256":hashlib.sha256(output).hexdigest()}]}]}
            put(root,builder_run+"/round-1/candidate.lua","new")
            put(root,builder_run+"/round-1/case-1/output-1",output)
            put(root,selected,"new")
            builder={"kind":"native_harness_training_v1","run":builder_run,
                "status":"finished","accepted":True,"best":{"round":1},
                "export_path":selected,"rounds":[{"passed":1,"cases":[{
                    "index":1,"child_status":"completed","artifacts_complete":True}]}],
                "specification":{**expected,"revision":{"source":source_path,
                    "feedback":failed_path}}}
            put(root,builder_path,json.dumps(builder))
            repaired={"id":"repaired","output_prefix":"runs-repair","steps":json.loads(
                json.dumps(steps[1:]))}
            repaired["steps"][0]["plugins"]=[selected]
            repaired["steps"][0]["inputs"]=[{"from":prefix_path,"to":"pdfs/a.pdf"}]
            repaired["steps"][-1]["inputs"]=[{"from":prefix_path,"to":"pdfs/a.pdf"}]
            plan_bytes=json.dumps(repaired).encode()
            put(root,"repaired.json",plan_bytes)
            sha=hashlib.sha256(plan_bytes).hexdigest()
            final={"kind":"native_pipeline_v1","run":final_run,"status":"completed",
                "specification":{"document":repaired},"steps":[{"id":name,
                    "status":"completed","deployment":{"plugins":[{"sha256":
                        hashlib.sha256(b"new").hexdigest()}]}} if name=="extract"
                    else {"id":name,"status":"completed"} for name in
                    ("extract","csv","database","s3","drive")]}
            put(root,final_path,json.dumps(final))
            jobs=[{"id":"source","session":source_session,"pipeline_reports":[failed_path],
                "harness_reports":[builder_path],"repair_plans":[{"path":"repaired.json",
                    "sha256":sha,"pipeline_report":failed_path,"harness_report":builder_path}]},
                {"id":"follow","session":follow_session,"pipeline_reports":[final_path],
                 "repair_origin":{"job":"source","path":"repaired.json","sha256":sha},
                 "status":"returned","pipeline_outcome":"completed"}]
            passed,details=grade_recorded_repair_plan(root,jobs,expected,"retained/extract.lua")
            self.assertTrue(passed,details)
            auto_run=f"runs-repair/invoices-{source_session}-3"
            auto_path=auto_run+"/report.json"
            auto_final=json.loads(json.dumps(final))
            auto_final["run"]=auto_run
            put(root,auto_path,json.dumps(auto_final))
            auto_job={"id":"source","session":source_session,"status":"returned",
                "repair_start":{},"repair_chain_outcome":"completed",
                "repair_confined_effects_verified":True,
                "repair_suffix_report":auto_path,"repair_suffix_outcome":"completed",
                "pipeline_reports":[failed_path,auto_path],"harness_reports":[builder_path],
                "repair_plans":jobs[0]["repair_plans"]}
            passed,details=grade_recorded_auto_repair(root,[auto_job],expected,"retained/extract.lua")
            self.assertTrue(passed,details)
            auto_job["repair_suffix_report"]=failed_path
            passed,details=grade_recorded_auto_repair(root,[auto_job],expected,"retained/extract.lua")
            self.assertFalse(passed)
            self.assertFalse(details["checks"]["one_failed_and_one_completed_report"])
            repaired["steps"][0]["inputs"]=[]
            changed=json.dumps(repaired).encode()
            put(root,"repaired.json",changed)
            jobs[0]["repair_plans"][0]["sha256"]=hashlib.sha256(changed).hexdigest()
            jobs[1]["repair_origin"]["sha256"]=hashlib.sha256(changed).hexdigest()
            passed,details=grade_recorded_repair_plan(root,jobs,expected,"retained/extract.lua")
            self.assertFalse(passed)
            self.assertFalse(details["checks"]["verified_prefix_inputs_bound"])


if __name__ == "__main__":
    unittest.main()
