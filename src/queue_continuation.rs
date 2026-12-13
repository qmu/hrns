//! What the agent is told when queued jobs finish: bounded result summaries and
//! the continuation prompt. Shared by Full's TUI and Web UI.
use crate::terminal_frame::{clip, safe};
use serde_json::{Value, json};
use std::{path::Path, sync::atomic::AtomicBool};

pub(crate) fn auto_job_summary(id:&str,result:&Value) -> Value {
    let repair_suffix_may_have_started=result["repair_suffix_may_have_started"].as_bool()
        .unwrap_or_else(||crate::daemon::repair_suffix_may_have_started(result));
    let repair_followup_submitted=result["repair_followups"].as_array().is_some_and(|rows|!rows.is_empty());
    let bounded = |key:&str| result[key].as_str()
        .map(|value| clip(&safe(value).replace('\n'," "),160));
    let paths = |key:&str| {
        let mut latest=result[key].as_array().map(|rows| rows.iter().rev()
            .filter_map(Value::as_str).take(4)
            .map(|path|clip(&safe(path),512)).collect::<Vec<_>>()).unwrap_or_default();
        latest.reverse();latest
    };
    json!({"id":id,"session":bounded("session"),"status":result["status"],"pipeline_outcome":result["pipeline_outcome"],
        "repair_chain_outcome":result["repair_chain_outcome"],
        "repair_effects_reason":result["repair_effects_reason"],
        "repair_suffix_report":result["repair_suffix_report"],
        "repair_suffix_outcome":result["repair_suffix_outcome"],
        "repair_suffix_may_have_started":repair_suffix_may_have_started,
        "repair_followup_submitted":repair_followup_submitted,
        "repair_confined_effects_verified":result["repair_confined_effects_verified"],
        "agent_outcome":result["agent_outcome"],"agent_reason":result["agent_reason"],
        "usage":result["usage"].as_object().map(|_|json!({"requests":result["usage"]["requests"],
            "tokens":result["usage"]["tokens"],"estimated":result["usage"]["estimated"]})),
        "pipeline_reports":paths("pipeline_reports"),
        "pipeline_report_count":result["pipeline_reports"].as_array().map_or(0,Vec::len),
        "harness_outcome":result["harness_outcome"],"harness_reports":paths("harness_reports"),
        "harness_report_count":result["harness_reports"].as_array().map_or(0,Vec::len),
        "harness_accepted":result["harness_accepted"],
        "harness_deployment_outcome":result["harness_deployment_outcome"],
        "harness_deployment_report":result["harness_deployment_report"],
        "repair_plans":result["repair_plans"].as_array().map(|plans|plans.iter().rev().take(4)
            .filter_map(|plan|Some(json!({"path":clip(&safe(plan["path"].as_str()?),512),
                "sha256":plan["sha256"],
                "pipeline_report":plan["pipeline_report"],
                "harness_report":plan["harness_report"],
                "requires_explicit_run":result["status"]=="returned"
                    && result["repair_chain_outcome"]=="plan_ready"
                    && !repair_suffix_may_have_started && !repair_followup_submitted})))
            .collect::<Vec<_>>().into_iter().rev().collect::<Vec<_>>()),
        "repair_plan_count":result["repair_plans"].as_array().map_or(0,Vec::len),
        "repair_origin":result["repair_origin"],
        "repair_followups":result["repair_followups"],
        "error":bounded("error"),"reason":bounded("reason")})
}
pub(crate) fn repair_ready(summary: &Value) -> bool {
    summary["status"] == "returned"
        && summary["repair_chain_outcome"] == "plan_ready"
        && summary["repair_suffix_may_have_started"] != true
        && summary["repair_followup_submitted"] != true
        && summary["repair_plan_count"].as_u64().unwrap_or(0) > 0
}

pub(crate) fn bounded_browser_op(value:&Value)->Option<&str> {
    value.as_str().filter(|op|matches!(*op,
        "navigate"|"wait"|"fill"|"click"|"snapshot"|"download"))
}

pub(crate) fn auto_stopped_browser_receipt(root:&Path,result:&Value)->Option<Value> {
    let path=result["pipeline_reports"].as_array()?.last()?.as_str()?;
    let source=crate::confined::Confined::open(root).ok()?.read(path,256*1024).ok()?;
    let report:Value=crate::json_bounds::parse(source.as_bytes()).ok()?;
    let stopped=report["stopped_at"].as_str()?;
    let step=report["steps"].as_array()?.iter().find(|step|step["id"]==stopped)?;
    let receipt=step["executor_receipts"].as_array()?.iter().rev()
        .find(|receipt|receipt["surface"]=="browser")?;
    let kind=receipt["browser_failure_kind"].as_str().filter(|kind|matches!(*kind,
        "selector_not_found"|"http_non_success"|"transport_outcome_unknown"|"navigation_failed"|"origin_denied"|"other"))?;
    let completed=receipt["browser_completed_ops"].as_array()
        .filter(|ops|ops.len()<=32 && ops.iter().all(|value|bounded_browser_op(value).is_some()))
        .map(|ops|ops.iter().filter_map(bounded_browser_op).collect::<Vec<_>>());
    let failed_op=bounded_browser_op(&receipt["browser_failed_op"]);
    Some(json!({"source_report":clip(&safe(path),512),"step":clip(&safe(stopped),128),
        "step_status":step["status"].as_str().filter(|status|matches!(*status,"failed"|"partial")),
        "browser_failure_kind":kind,
        "browser_stopped_at":receipt["browser_stopped_at"].as_u64().filter(|value|*value<=32),
        "completed_ops":completed,"failed_op":failed_op,
        "selector_preflight_no_effect":receipt["browser_selector_preflight_no_effect"]
            .as_bool().filter(|value|*value && kind=="selector_not_found"
                && failed_op.is_some_and(|op|matches!(op,"wait"|"fill"|"click"|"download"))),
        "outcome_unknown":receipt["outcome_unknown"].as_bool()}))
}

pub(crate) fn auto_stopped_step_receipt(root:&Path,result:&Value)->Option<Value> {
    let path=result["pipeline_reports"].as_array()?.last()?.as_str()?;
    let source=crate::confined::Confined::open(root).ok()?.read(path,256*1024).ok()?;
    let report:Value=crate::json_bounds::parse(source.as_bytes()).ok()?;
    let stopped=report["stopped_at"].as_str()?;
    let step=report["steps"].as_array()?.iter().find(|step|step["id"]==stopped)?;
    let status=step["status"].as_str().filter(|status|matches!(*status,
        "failed"|"partial"|"artifact_failed"))?;
    let receipts=step["executor_receipts"].as_array()?;
    if receipts.len()>32 {return None;}
    let surfaces=receipts.iter().map(|receipt|{
        let surface=receipt["surface"].as_str().filter(|surface|matches!(*surface,
            "command"|"browser"|"http"|"s3"|"drive"))?;
        Some(json!({"surface":surface,"exit_code":receipt["exit_code"].as_i64(),
            "timed_out":receipt["timed_out"].as_bool(),
            "outcome_unknown":receipt["outcome_unknown"].as_bool(),
            "preflight_no_effect":receipt["preflight_no_effect"].as_bool(),
            "cleanup_confirmed":receipt["cleanup_confirmed"].as_bool()}))
    }).collect::<Option<Vec<_>>>()?;
    let isolated_commands_only=step["deployment"]["image"].as_str()
        .is_some_and(|image|image.strip_prefix("sha256:").is_some_and(|digest|
            digest.len()==64 && digest.bytes().all(|byte|byte.is_ascii_hexdigit())))
        && step["deployment"]["remote"].is_null()
        && !surfaces.is_empty()
        && surfaces.iter().all(|receipt|receipt["surface"]=="command"
            && receipt["cleanup_confirmed"]==true
            && receipt["exit_code"].is_i64()
            && receipt["timed_out"]==false
            && receipt["outcome_unknown"]!=true)
        && step["artifacts"].as_array().is_some_and(Vec::is_empty);
    let run=report["run"].as_str()?;
    let plugins=step["plugins"].as_array()?;
    if plugins.len()>4 {return None;}
    let confined=crate::confined::Confined::open(root).ok()?;
    let retained_plugins=plugins.iter().enumerate().map(|(index,plugin)|{
        let path=plugin["source_snapshot"].as_str()?;
        let expected_sha=plugin["sha256"].as_str()?;
        let expected=format!("{run}/{stopped}/plugin-{}.lua",index+1);
        if !(path==expected && path.len()<=512 && Path::new(path).components()
            .all(|component|matches!(component,std::path::Component::Normal(_))))
            || expected_sha.len()!=64
            || !expected_sha.bytes().all(|byte|byte.is_ascii_digit() || (b'a'..=b'f').contains(&byte)) {
            return None;
        }
        let current=confined.sha256_receipt(path,16*1024,&AtomicBool::new(false)).ok();
        Some(json!({"path":path,"expected_sha256":expected_sha,
            "snapshot_matches_report":current.as_ref().is_some_and(|(_,sha)|sha==expected_sha)}))
    }).collect::<Option<Vec<_>>>()?;
    Some(json!({"source_report":clip(&safe(path),512),"step":clip(&safe(stopped),128),
        "step_status":status,"published_artifacts":step["artifacts"].as_array().map(Vec::len),
        "artifacts_complete":step["artifacts_complete"].as_bool(),
        "executor_receipts":surfaces,"retained_plugins":retained_plugins,
        "isolated_commands_only":isolated_commands_only,
        "external_effects_verified":false}))
}

pub(crate) fn auto_repair_training_receipt(root:&Path,result:&Value)->Option<Value> {
    let path=result["harness_reports"].as_array()?.last()?.as_str()?;
    let source=crate::confined::Confined::open(root).ok()?.read(path,256*1024).ok()?;
    let report:Value=crate::json_bounds::parse(source.as_bytes()).ok()?;
    let rounds=report["rounds"].as_array()?;
    if rounds.len()>4 {return None;}
    Some(json!({"source_report":clip(&safe(path),512),
        "status":report["status"].as_str().filter(|status|matches!(*status,"finished"|"failed")),
        "accepted":report["accepted"].as_bool(),"best_round":report["best"]["round"].as_u64(),
        "rounds":rounds.iter().enumerate().map(|(index,row)|json!({
            "round":index+1,"passed":row["passed"].as_u64(),
            "case_count":row["cases"].as_array().map(Vec::len)})).collect::<Vec<_>>() }))
}

// A bounded UI hint, never evidence of application or permission to replay.
// Runtime resume independently verifies private intent, ownership and fresh GET.
pub(crate) fn pipeline_readback_hint(report:&Value)->Option<Value> {
    if report["kind"]!="native_pipeline_v1"
        || !matches!(report["status"].as_str(),Some("failed"|"partial"|"running")) {return None;}
    let steps=report["steps"].as_array()?;
    if steps.len()>16 {return None;}
    let mut effect_unverified=Vec::new();
    let mut native=Vec::new();
    let mut pending=Vec::new();
    let mut tail_started=false;
    for (index,step) in steps.iter().enumerate() {
        let id=step["id"].as_str()?;
        if id.is_empty() || id.len()>48 || !id.bytes().all(|byte|byte.is_ascii_alphanumeric()
            || byte==b'-' || byte==b'_') {return None;}
        match step["status"].as_str()? {
            "completed" if !tail_started=>{},
            "effect_unverified" if !tail_started && report["status"]!="running"=>{
                effect_unverified.push(id);tail_started=true;
            },
            "unknown"|"running" if !tail_started=>{
                let declared=report["specification"]["document"]["steps"].as_array()?;
                if declared.len()!=steps.len() || declared[index]["id"]!=id
                    || declared[index]["native_effect"]["kind"]!="s3_create"
                    || !report["action_journal_id"].as_str().is_some_and(|s|s.len()==32
                        && s.bytes().all(|b|b.is_ascii_digit() || (b'a'..=b'f').contains(&b)))
                    || !step["invocation_id"].as_str().is_some_and(|s|s.len()==64
                        && s.bytes().all(|b|b.is_ascii_digit() || (b'a'..=b'f').contains(&b))) {return None;}
                native.push(id);tail_started=true;
            },
            "pending" if tail_started=>pending.push(id),
            _=>return None,
        }
    }
    if native.is_empty() && (effect_unverified.is_empty() || pending.is_empty()) {return None;}
    Some(json!({"effect_unverified_steps":effect_unverified,"native_effect_readback_steps":native,
        "pending_steps":pending,"recheck_declared_effects_only":true,
        "automatic_replay":false}))
}

pub(crate) fn auto_pipeline_recovery_receipt(root:&Path,result:&Value)->Option<Value> {
    let unknown=result["status"]=="unknown";
    if !unknown && (result["status"]!="returned"
        || !matches!(result["pipeline_outcome"].as_str(),Some("failed"|"partial"|"blocked"))) {return None;}
    let path=result["pipeline_reports"].as_array()?.last()?.as_str()?;
    let source=crate::confined::Confined::open(root).ok()?.read(path,4*1024*1024).ok()?;
    let report:Value=crate::json_bounds::parse(source.as_bytes()).ok()?;
    if report["run"].as_str().is_none_or(|run|format!("{run}/report.json")!=path) {return None;}
    let mut hint=pipeline_readback_hint(&report)?;
    // A stopped job may only suggest reconciliation of the explicitly native
    // operation. Its other outcomes remain unknown; no child replay is implied.
    if unknown {
        if hint["native_effect_readback_steps"].as_array().is_none_or(Vec::is_empty) {return None;}
        hint["source_job_outcome_unknown"]=json!(true);
    }
    hint["source_report"]=json!(clip(&safe(path),512));
    Some(hint)
}

pub(crate) fn auto_job_summary_with_report(root:&Path,id:&str,result:&Value)->Value {
    let mut summary=auto_job_summary(id,result);
    if result["repair_chain_outcome"]=="plan_ready" {
        if let Some(receipt)=auto_stopped_step_receipt(root,result) {
            summary["stopped_step_receipt"]=receipt;
        }
        if let Some(receipt)=auto_repair_training_receipt(root,result) {
            summary["repair_training_receipt"]=receipt;
        }
    }
    if let Some(receipt)=auto_stopped_browser_receipt(root,result) {
        summary["stopped_browser_receipt"]=receipt;
    }
    if let Some(receipt)=auto_pipeline_recovery_receipt(root,result) {
        summary["pipeline_recovery_receipt"]=receipt;
    }
    summary
}

pub(crate) fn auto_completion_prompt(summaries:&str,repair_ready:bool)->String {
    let repair=if repair_ready {
        "\nFor each repair_chain_outcome=plan_ready, inspect the bounded stopped_step_receipt and repair_training_receipt first. They summarize the exact saved reports but do not verify external effects. isolated_commands_only means the recorded commands ran in a network-disabled local Docker image, their containers were cleaned, and no output was published; it does not certify other effects of any plugin. Check every retained_plugins source for other effectful tools and compare its current hash to expected_sha256. snapshot_matches_report is only a point-in-time observation; if false or a later read differs, reconcile the source before judging effects or continuing. Read only the report fields still needed; avoid dumping whole reports. If the failed effect is known absent or safe to repeat, call queue_repaired_pipeline with source_job promptly, then follow that new job's actual result. If the effect remains unknown, report that blocker with its evidence; do not ask for a harness-level approval or claim deployment."
    } else {""};
    format!("Automatic hrns queue completion, not a new user instruction. Persisted result summaries:\n{summaries}\nA returned queue job can have a failed or partial pipeline outcome. Use the exact recorded report paths for inspection or repair; job session and report paths are assigned by the parent after submission, so never guess them from the job ID. Call queue_job_result when more details are needed. A pipeline_recovery_receipt identifies declared effects still unverified, including explicitly native S3 operations, and any pending suffix; inspect the cause and use queue_pipeline_resume only when a fresh read-back may resolve it. A blocked resume does not authorize replay. A repair_suffix_may_have_started=true with no suffix report means its effects are unknown; do not queue that plan again. A repair_followup_submitted=true means a continuation was already submitted; follow its recorded job instead of submitting another. Preserve unknown outcomes and do not replay effects.{repair} Continue the original task and report its final result.")
}
