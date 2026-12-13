"""Independent checks for an agent-selected runtime repair chain.

The grader reads paths from native parent receipts, never reconstructs a queue
session from a job ID. It remains separate from the product runtime.
"""

import hashlib
import json
from pathlib import Path

from native_agent_queue_watch import recorded_reports


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def grade_recorded_revision(root, jobs, expected_training, original_source,
                            expected_pipeline=None, failed_step="download"):
    pipelines = recorded_reports(root, jobs, "pipeline_reports")
    builders = recorded_reports(root, jobs, "harness_reports")
    failures = [row for row in pipelines if row["report"].get("status") in ("failed","partial")
                and row["report"].get("stopped_at") == failed_step]
    prefix_count = 0 if failed_step == "download" else 1
    completed = [row for row in pipelines if row["report"].get("status") == "completed"
                 and len(row["report"].get("steps", [])) == 6-prefix_count]
    checks = {"one_failed_download_report": len(failures) == 1,
              "one_completed_six_stage_report": len(completed) == 1,
              "one_measured_repair_report": len(builders) == 1}
    if not all(checks.values()):
        return False, {"checks": checks, "pipeline_paths": [r["path"] for r in pipelines],
                       "builder_paths": [r["path"] for r in builders]}
    failed, final, builder = failures[0], completed[0], builders[0]
    initial = failed["report"].get("steps", [])
    checks["failure_stopped_before_effects"] = (len(initial) == 6
        and all(step.get("status") == "completed" for step in initial[:prefix_count])
        and initial[prefix_count].get("status") in ("partial", "failed", "artifact_failed")
        and not initial[prefix_count].get("artifacts")
        and all(step.get("status") == "pending" for step in initial[prefix_count+1:]))
    report = builder["report"]
    spec = dict(report.get("specification") or {})
    revision = spec.pop("revision", None) or {}
    checks["frozen_training_contract"] = spec == expected_training
    source = f'{failed["report"]["run"]}/{failed_step}/plugin-1.lua'
    checks["actual_failure_used_as_revision_input"] = (revision == {
        "source": source, "feedback": failed["path"]})
    run = root / report["run"]
    original = root / original_source
    source_file = root / source
    checks["original_source_exact"] = (source_file.is_file() and original.is_file()
        and source_file.read_bytes() == original.read_bytes())
    checks["revision_snapshots_exact"] = (run / "initial-source.lua").is_file() \
        and (run / "initial-feedback.json").is_file() \
        and (run / "initial-source.lua").read_bytes() == original.read_bytes() \
        and (run / "initial-feedback.json").read_bytes() == (root / failed["path"]).read_bytes()
    rows = report.get("rounds", [])
    scores = []
    score_matches = len(rows) == expected_training["rounds"] and report.get("status") == "finished"
    for number, row in enumerate(rows, 1):
        score = 0
        for index, case in enumerate(expected_training["cases"], 1):
            trial = next((item for item in row.get("cases", []) if item.get("index") == index), {})
            passed = trial.get("child_status") == "completed" and trial.get("artifacts_complete") is True
            if "model_tool_calls" in case:
                receipt = trial.get("model_receipt", {}).get("proposed_tool_calls", {})
                passed &= receipt.get("complete") is True and receipt.get("counts") == case["model_tool_calls"]
            for output_number, output in enumerate(case["outputs"], 1):
                artifact = run / f"round-{number}/case-{index}/output-{output_number}"
                passed &= artifact.is_file() and (
                    sha256(artifact) == output["expected_sha256"]
                    if "expected_sha256" in output else
                    artifact.read_bytes() == output["expected"].encode())
            score += int(passed)
        scores.append(score)
        score_matches &= row.get("passed") == score
    checks["independent_fixed_training_scores"] = score_matches
    best = scores.index(max(scores)) + 1 if scores and max(scores) else None
    selected = run / "best.lua"
    checks["accepted_earliest_best_source"] = (best is not None
        and max(scores) == len(expected_training["cases"])
        and report.get("accepted") is True and report.get("best", {}).get("round") == best
        and selected.is_file() and (run / f"round-{best}/candidate.lua").is_file()
        and selected.read_bytes() == (run / f"round-{best}/candidate.lua").read_bytes())
    checks["source_changed"] = selected.is_file() and original.is_file() \
        and selected.read_bytes() != original.read_bytes()
    deployed = final["report"].get("steps", [{}])[0]
    plugins = deployed.get("deployment", {}).get("plugins", [])
    checks["selected_source_deployed"] = selected.is_file() and bool(plugins) \
        and plugins[0].get("sha256") == sha256(selected)
    if expected_pipeline is not None:
        expected = json.loads(json.dumps(expected_pipeline))
        expected["steps"][0]["plugins"] = [f'{report["run"]}/best.lua']
        checks["final_spec_changes_only_download_plugin"] = (
            final["report"].get("specification", {}).get("document") == expected)
    checks["final_steps_completed"] = all(step.get("status") == "completed"
        for step in final["report"].get("steps", []))
    return all(checks.values()), {"checks": checks, "scores": scores,
                                  "failed_report": failed["path"],
                                  "training_report": builder["path"],
                                  "final_report": final["path"]}


def grade_recorded_repair_plan(root, jobs, expected_training, original_source):
    """Require the native repair chain and its separately queued six-stage run."""
    failed_step = "extract" if original_source == "retained/extract.lua" else "download"
    passed, details = grade_recorded_revision(
        root, jobs, expected_training, original_source, failed_step=failed_step)
    checks = dict(details["checks"])
    source_jobs = [job for job in jobs if job.get("repair_plans")]
    followups = [job for job in jobs if job.get("repair_origin")]
    checks["one_recorded_plan_and_followup"] = (
        len(source_jobs) == len(followups) == 1
        and len(source_jobs[0].get("repair_plans", [])) == 1)
    if not checks["one_recorded_plan_and_followup"]:
        return False, {**details, "checks": checks}
    source, follow = source_jobs[0], followups[0]
    receipt = source["repair_plans"][0]
    path = Path(receipt.get("path", ""))
    plan_file = (Path(root) / path).resolve()
    root = Path(root).resolve()
    checks["plan_receipt_exact"] = (
        not path.is_absolute() and ".." not in path.parts
        and plan_file.is_relative_to(root) and plan_file.is_file()
        and sha256(plan_file) == receipt.get("sha256")
        and receipt.get("pipeline_report") in source.get("pipeline_reports", [])
        and receipt.get("harness_report") in source.get("harness_reports", []))
    if not checks["plan_receipt_exact"]:
        return False, {**details, "checks": checks}
    saved = json.loads(plan_file.read_text())
    reports = recorded_reports(root, jobs, "pipeline_reports")
    failures = [row for row in reports if row["job_id"] == source["id"]
                and row["report"].get("status") in ("failed","partial")]
    checks["one_source_failure"] = len(failures) == 1
    if not checks["one_source_failure"]:
        return False, {**details, "checks": checks}
    expected = json.loads(json.dumps(failures[0]["report"]["specification"]["document"]))
    builder_path = receipt["harness_report"]
    builder = json.loads((root / builder_path).read_text())
    expected_ids=[step["id"] for step in expected["steps"]]
    if failed_step == "extract":
        source_report=failures[0]["report"]
        prefix=source_report["steps"][0]["manifest"]
        prefix_paths={name:item["path"] for name,item in prefix.items()}
        suffix_steps=saved.get("steps",[])
        checks["suffix_plan_exact"] = (
            saved.get("output_prefix") == "runs-repair"
            and [step.get("id") for step in suffix_steps] == expected_ids[1:]
            and len(suffix_steps)==5
            and suffix_steps[0].get("plugins")==[builder["export_path"]]
            and all(step.get("plugins")==original.get("plugins")
                    for step,original in zip(suffix_steps[1:],expected["steps"][2:])))
        checks["verified_prefix_inputs_bound"] = (
            all(any(inp.get("from")==path and inp.get("to")==name
                    for inp in suffix_steps[0].get("inputs",[]))
                for name,path in prefix_paths.items())
            and all(any(inp.get("from")==path and inp.get("to")==name
                    for inp in suffix_steps[-1].get("inputs",[]))
                for name,path in prefix_paths.items())) if len(suffix_steps)==5 else False
    else:
        expected["steps"][0]["plugins"] = [builder["export_path"]]
        checks["suffix_plan_exact"] = (
            [row["id"] for row in saved.get("steps", [])]
                == [row["id"] for row in expected["steps"]]
            and saved.get("steps") == expected["steps"])
    checks["followup_pinned_to_source"] = (
        follow["repair_origin"] == {
            "job": source["id"], "path": str(path), "sha256": receipt["sha256"]}
        and follow.get("status") == "returned"
        and follow.get("pipeline_outcome") == "completed")
    completed = [row for row in reports if row["job_id"] == follow["id"]
                 and row["report"].get("status") == "completed"]
    checks["completed_from_recorded_plan"] = (
        len(completed) == 1
        and completed[0]["report"].get("specification", {}).get("document") == saved)
    details["checks"] = checks
    details["repair_plan"] = str(path)
    return passed and all(checks.values()), details


def grade_recorded_auto_repair(root, jobs, expected_training, original_source):
    """Verify the native parent ran the pinned suffix in its source job."""
    failed_step = "extract" if original_source == "retained/extract.lua" else "download"
    passed, details = grade_recorded_revision(
        root, jobs, expected_training, original_source, failed_step=failed_step)
    checks = dict(details["checks"])
    checks["one_typed_source_job"] = (len(jobs) == 1
        and jobs[0].get("repair_start") is not None
        and jobs[0].get("status") == "returned"
        and jobs[0].get("repair_chain_outcome") == "completed"
        and jobs[0].get("repair_confined_effects_verified") is True
        and len(jobs[0].get("repair_plans", [])) == 1
        and not jobs[0].get("repair_followups"))
    if not checks["one_typed_source_job"]:
        return False, {**details, "checks": checks}
    source = jobs[0]
    receipt = source["repair_plans"][0]
    path = Path(receipt.get("path", ""))
    root = Path(root).resolve()
    plan_file = (root / path).resolve()
    reports = recorded_reports(root, jobs, "pipeline_reports")
    failures = [row for row in reports if row["report"].get("status") in ("failed", "partial")]
    completed = [row for row in reports if row["report"].get("status") == "completed"]
    checks["one_failed_and_one_completed_report"] = (len(reports) == 2
        and len(failures) == len(completed) == 1
        and source.get("repair_suffix_report") == completed[0]["path"]
        and source.get("repair_suffix_outcome") == "completed")
    checks["plan_receipt_exact"] = (len(failures) == 1
        and not path.is_absolute() and ".." not in path.parts
        and plan_file.is_relative_to(root) and plan_file.is_file()
        and sha256(plan_file) == receipt.get("sha256")
        and receipt.get("pipeline_report") == failures[0]["path"]
        and receipt.get("harness_report") in source.get("harness_reports", []))
    if checks["plan_receipt_exact"]:
        saved = json.loads(plan_file.read_text())
        checks["completed_from_recorded_plan"] = (
            len(completed) == 1 and completed[0]["report"].get("specification", {}).get("document") == saved)
        checks["selected_repair_source_in_plan"] = (
            bool(saved.get("steps")) and saved["steps"][0].get("plugins") == [
                json.loads((root / receipt["harness_report"]).read_text())["export_path"]])
        original = failures[0]["report"]["specification"]["document"]["steps"]
        suffix = saved.get("steps", [])
        checks["suffix_only_pending_steps"] = (
            [step.get("id") for step in suffix] ==
            [step.get("id") for step in original][1 if failed_step == "extract" else 0:])
        if failed_step == "extract" and checks["suffix_only_pending_steps"]:
            prefix = failures[0]["report"]["steps"][0]["manifest"]
            paths = {name: item["path"] for name, item in prefix.items()}
            checks["verified_prefix_inputs_bound"] = all(
                any(item.get("from") == source and item.get("to") == name
                    for item in step.get("inputs", []))
                for step in (suffix[0], suffix[-1]) for name, source in paths.items())
        else:
            checks["verified_prefix_inputs_bound"] = failed_step != "extract"
    else:
        checks["completed_from_recorded_plan"] = False
        checks["selected_repair_source_in_plan"] = False
        checks["suffix_only_pending_steps"] = False
        checks["verified_prefix_inputs_bound"] = False
    details["checks"] = checks
    return passed and all(checks.values()), details
