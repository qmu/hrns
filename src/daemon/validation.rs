//! Checks of queue records, job documents and repair plans.
use super::*;

/// Shared shape/invariants for per-job and cumulative goal usage.
pub(super) fn valid_usage(usage:&Value)->bool {
    usage.is_object()
        && (usage["scope"]=="worker_process" || (usage["scope"]=="worker_process_and_fan"
            && usage["fan_requests"].as_u64().zip(usage["requests"].as_u64()).is_some_and(|(fan,total)|fan<=total)
            && usage["fan_tokens"].as_u64().zip(usage["tokens"].as_u64()).is_some_and(|(fan,total)|fan<=total)
            && usage["fan_usage_uncertain"].is_boolean()
            && (usage["fan_usage_uncertain"]!=true || (usage["estimated"]==true && usage["usage_complete"]==false))))
        && ["requests","tokens","unaccounted_requests","terminal_token_overshoot","decision_calls","decision_tokens"]
            .iter().all(|key|usage[*key].is_u64())
        && usage["estimated"].is_boolean() && usage["usage_complete"].is_boolean()
}

// Shared by local queue loads and the authenticated authority snapshot path.
pub(crate) fn validate_queue_record(state: &Value) -> Result<()> {
    if state["version"] != 1
        || !state["jobs"].is_array()
        || state["jobs"].as_array().unwrap().len() > 128
    {
        bail!("invalid queue record");
    }
    if state.get("workspace_id").is_some_and(|value|value.as_str().is_none_or(|id|
        id.is_empty() || id.len()>64 || !id.bytes().all(|byte|
            byte.is_ascii_alphanumeric() || byte==b'-' || byte==b'_'))) {
        bail!("invalid queue workspace identity");
    }
    if let Some(bindings)=state.get("node_bindings") {
        let bindings=bindings.as_object().context("invalid queue node bindings")?;
        if bindings.len()>16 || state["workspace_id"].as_str().is_none() || bindings.iter().any(|(node,path)|
            !storage::valid_name(node) || node.len()>64 || path.as_str().is_none_or(|path|
                path.len()>1024 || !Path::new(path).is_absolute())) {
            bail!("invalid queue node bindings");
        }
    }
    if state.get("owner_generation").is_some_and(|value|value.as_u64().is_none_or(|value|value==0)) {
        bail!("invalid queue owner generation");
    }
    if state["recovery"].get("owner_node_id").is_some_and(|value|!value.is_null() &&
        value.as_str().is_none_or(|id|id.is_empty() || id.len()>64 || !id.bytes().all(|byte|
            byte.is_ascii_alphanumeric() || byte==b'-' || byte==b'_'))) {
        bail!("invalid queue recovery node identity");
    }
    if state.get("archived_jobs").is_some_and(|v| !v.is_u64()) {
        bail!("invalid archived job count");
    }
    if let Some(fault)=state.get("accounting_fault")
        && (fault["version"]!=1 || fault["kind"]!="counter_overflow"
            || fault.as_object().is_none_or(|object|object.len()!=3)
            || !matches!(fault["scope"].as_str(),Some("request_reservation"|"token_reservation"|
                "request_settlement"|"token_settlement"|"usage_totals")))
    {bail!("invalid persisted accounting fault");}
    if let Some(totals)=state.get("usage_totals")
        && (totals["version"]!=1
            || ["recorded_jobs","unreported_jobs","incomplete_jobs","requests","tokens","unaccounted_requests"]
                .iter().any(|key|!totals[*key].is_u64())
            || !totals["estimated"].is_boolean() || !totals["historical_unknown"].is_boolean()
            || totals.as_object().is_none_or(|object|object.len()!=9))
    { bail!("invalid queue usage totals"); }
    if let Some(recent) = state.get("recent_archives") {
        let rows = recent.as_array().context("invalid recent archives")?;
        if rows.len() > RECENT_ARCHIVES { bail!("too many recent archives"); }
        let mut recent_ids = std::collections::BTreeSet::new();
        for row in rows {
            let object = row.as_object().context("invalid recent archive summary")?;
            if object.keys().any(|key| !matches!(key.as_str(),
                "id" | "status" | "ended_at" | "usage" | "pipeline_outcome" |
                "harness_outcome" | "harness_accepted" | "harness_deployment_outcome" | "repair_chain_outcome" |
                "agent_outcome" | "agent_reason" | "repair_origin"))
                || row.get("ended_at").is_some_and(|value| !value.is_null() && !value.is_u64())
                || row.get("usage").is_some_and(|value| !value.is_null() &&
                    (!value.is_object() || serde_json::to_vec(value).map_or(true, |bytes| bytes.len() > 2048)))
                || ["pipeline_outcome", "harness_outcome", "harness_deployment_outcome", "repair_chain_outcome", "agent_outcome", "agent_reason"]
                    .iter().any(|key| row.get(*key).is_some_and(|value| !value.is_null() &&
                        value.as_str().is_none_or(|text| text.len() > 32)))
                || row.get("harness_accepted").is_some_and(|value| !value.is_null() && !value.is_boolean())
                || row.get("repair_origin").is_some_and(|value| !value.is_null() && !repair_origin(value))
            { bail!("invalid recent archive summary"); }
            let key = row["id"].as_str().context("recent archive id missing")?;
            if !id(key) || !recent_ids.insert(key) || !matches!(row["status"].as_str(),
                Some("returned" | "failed" | "cancelled" | "unknown")) {
                bail!("invalid recent archive");
            }
        }
    }
    if let Some(value) = state.get("policy_state")
        && (!value.is_object() || serde_json::to_vec(value)?.len() > 16384)
    {
        bail!("invalid persisted daemon policy state");
    }
    let mut ids = std::collections::BTreeSet::new();
    for job in state["jobs"].as_array().unwrap() {
        let key = job["id"].as_str().context("queue job id missing")?;
        goal::validate_record(job)?;
        if job.get("prompt_origin").is_some_and(|origin|
            !matches!(origin.as_str(), Some("user" | "agent" | "policy")))
        {
            bail!("invalid queued prompt origin");
        }
        goal_receipt::validate(job)?;
        if job.get("owner_generation").is_some_and(|value|value.as_u64().is_none_or(|value|value==0)) {
            bail!("invalid queued owner generation");
        }
        if job.get("owner_node_id").is_some_and(|value|value.as_str().is_none_or(|id|
            id.is_empty() || id.len()>64 || !id.bytes().all(|byte|
                byte.is_ascii_alphanumeric() || byte==b'-' || byte==b'_'))) {
            bail!("invalid queued owner node identity");
        }
        if job.get("parent_policy").is_some_and(|v| !valid_parent_policy(v)) {
            bail!("invalid queued parent policy");
        }
        if job.get("pipeline_start").is_some_and(|v|!pipeline_start(v)) {bail!("invalid queued pipeline start snapshot");}
        if job.get("harness_start").is_some_and(|v|!harness_start(v)) {bail!("invalid queued harness start snapshot");}
        if job.get("repair_start").is_some_and(|v|!repair_start(v)) {bail!("invalid queued repair start snapshot");}
        if job.get("input_bindings").is_some_and(|v|!valid_bindings(v,64)) {bail!("invalid queued general input bindings");}
        if job.get("pipeline_resume").is_some_and(|p|p.as_str().is_none_or(|p|!pipeline_report_path(p))) {bail!("invalid queued pipeline resume path");}
        if job.get("pipeline_reports").is_some_and(|v|v.as_array().is_none_or(|paths|
            paths.len()>16 || paths.iter().any(|p|p.as_str().is_none_or(|p|!pipeline_report_path(p))))) {
            bail!("invalid queued pipeline report list");
        }
        if job.get("pipeline_intents").is_some_and(|v|v.as_array().is_none_or(|paths|
            paths.len()>16 || paths.iter().any(|p|p.as_str().is_none_or(|p|!pipeline_report_path(p))))) {
            bail!("invalid queued pipeline intent list");
        }
        if job.get("harness_resume").is_some_and(|p|p.as_str().is_none_or(|p|!pipeline_report_path(p))) {bail!("invalid queued harness resume path");}
        if job.get("harness_accepted").is_some_and(|value|!value.is_boolean()) {bail!("invalid queued harness acceptance");}
        if job.get("agent_outcome").is_some_and(|value|value!="partial")
            || job.get("agent_reason").is_some_and(|value|!matches!(value.as_str(),Some("broker_budget_exhausted"|"token_budget_exhausted"|"quota_exhausted"|"admission_halted"|"admission_refused"|"provider_usage_limit")))
            || job.get("agent_outcome").is_some()!=job.get("agent_reason").is_some() {
            bail!("invalid queued agent outcome");
        }
        if job.get("harness_deployment_outcome").is_some_and(|value|value.as_str().is_none_or(|text|text.len()>32)) {bail!("invalid queued harness deployment outcome");}
        if job.get("harness_deployment_report").is_some_and(|value|value.as_str().is_none_or(|path|!pipeline_report_path(path))) {bail!("invalid queued harness deployment report");}
        if ["pipeline_start", "pipeline_resume", "harness_start", "harness_resume", "repair_start"].iter().filter(|field|job.get(**field).is_some()).count()>1 {bail!("ambiguous queued typed action");}
        if job.get("repair_chain_outcome").is_some_and(|value|value.as_str().is_none_or(|text|text.len()>32)) {bail!("invalid queued repair chain outcome");}
        if job.get("repair_effects_reason").is_some_and(|value|repair_effects_reason(value).is_none()) {bail!("invalid queued repair effect reason");}
        if job.get("repair_suffix_report").is_some_and(|value|value.as_str().is_none_or(|path|!pipeline_report_path(path))) {bail!("invalid queued repair suffix report");}
        if job.get("repair_suffix_outcome").is_some_and(|value|value.as_str().is_none_or(|text|text.len()>32)) {bail!("invalid queued repair suffix outcome");}
        if job.get("repair_confined_effects_verified").is_some_and(|value|!value.is_boolean()) {bail!("invalid queued repair effect proof");}
        if job.get("harness_reports").is_some_and(|v|v.as_array().is_none_or(|paths|
            paths.len()>16 || paths.iter().any(|p|p.as_str().is_none_or(|p|!pipeline_report_path(p))))) {
            bail!("invalid queued harness report list");
        }
        if job.get("harness_intents").is_some_and(|v|v.as_array().is_none_or(|paths|
            paths.len()>16 || paths.iter().any(|p|p.as_str().is_none_or(|p|!pipeline_report_path(p))))) {
            bail!("invalid queued harness intent list");
        }
        if job.get("repair_plans").is_some_and(|v|v.as_array().is_none_or(|plans|
            plans.len()>16 || plans.iter().any(|plan|!repair_plan(plan)))) {
            bail!("invalid queued repair plan list");
        }
        if job.get("repair_origin").is_some_and(|v|!repair_origin(v) || job.get("pipeline_start").is_none()) {
            bail!("invalid queued repair origin");
        }
        if job.get("cancel_requested_at").is_some_and(|value|!value.is_u64()) {
            bail!("invalid queued cancellation request");
        }
        if job.get("owner_epoch").is_some_and(|value|value.as_str().is_none_or(|value|!valid_owner_epoch(value))) {
            bail!("invalid queued owner epoch");
        }
        if let Some(usage)=job.get("usage") && !valid_usage(usage) {
            bail!("invalid queued job usage");
        }
        if !id(key)
            || !ids.insert(key)
            || job["prompt"]
                .as_str()
                .is_none_or(|s| s.trim().is_empty() || s.len() > 16384)
            || job
                .get("not_before")
                .is_some_and(|v| v.as_u64().is_none_or(|n| n > 253402300799))
            || !matches!(
                job["status"].as_str(),
                Some("queued" | "running" | "returned" | "failed" | "cancelled" | "unknown")
            )
        {
            bail!("invalid queue job");
        }
    }
    Ok(())
}
pub(super) fn valid_parent_policy(value: &Value) -> bool {
    value.as_str().is_some_and(|s| s.len() == 64
        && s.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b)))
}
pub(crate) fn validate_job(input: &Value) -> Result<()> {
    let object = input.as_object().context("job must be an object")?;
    if object
        .keys()
        .any(|key| !matches!(key.as_str(), "id" | "prompt" | "not_before" | "pipeline_start" | "pipeline_resume" | "harness_start" | "harness_resume" | "repair_start" | "input_bindings" | "repair_origin" | "goal"))
    {
        bail!("unsupported queue job field");
    }
    if let Some(limits)=input.get("goal") {
        goal::validate_new(limits,now())?;
        if ["pipeline_start","pipeline_resume","harness_start","harness_resume","repair_start"].iter().any(|k|input.get(*k).is_some()) {bail!("goal must be a general job");}
    }
    if input["id"].as_str().is_none_or(|s| !id(s)) {
        bail!("job id must be 1–40 letters/digits/hyphens/underscores");
    }
    if input["prompt"]
        .as_str()
        .is_none_or(|s| s.trim().is_empty() || s.len() > 16384)
    {
        bail!("prompt must be 1–16384 bytes");
    }
    if input
        .get("not_before")
        .is_some_and(|v| v.as_u64().is_none_or(|n| n > 253402300799))
    {
        bail!("not_before must be a nonnegative Unix timestamp before year 10000");
    }
    if input.get("pipeline_resume").is_some_and(|p|p.as_str().is_none_or(|p|!pipeline_report_path(p))) {
        bail!("invalid pipeline resume path");
    }
    if input.get("harness_resume").is_some_and(|p|p.as_str().is_none_or(|p|!pipeline_report_path(p))) {
        bail!("invalid harness resume path");
    }
    if input.get("pipeline_start").is_some_and(|v|!pipeline_start(v)) {
        bail!("invalid pipeline start snapshot");
    }
    if input.get("repair_origin").is_some_and(|v|!repair_origin(v))
        || input.get("repair_origin").is_some() && input.get("pipeline_start").is_none() {
        bail!("invalid repair origin");
    }
    if input.get("harness_start").is_some_and(|v|!harness_start(v)) {
        bail!("invalid harness start snapshot");
    }
    if input.get("repair_start").is_some_and(|v|!repair_start(v)) {
        bail!("invalid repair start snapshot");
    }
    if input.get("input_bindings").is_some_and(|v|!valid_bindings(v,64)) {
        bail!("invalid general job input bindings");
    }
    if ["pipeline_start", "pipeline_resume", "harness_start", "harness_resume", "repair_start"].iter().filter(|key|input.get(**key).is_some()).count()>1 {
        bail!("queue job selects more than one typed action");
    }
    Ok(())
}
pub(super) fn valid_bindings(value:&Value,max_paths:usize) -> bool {
    let Some(bindings)=value.as_object() else {return false};
    bindings.len()<=max_paths && serde_json::to_vec(bindings).is_ok_and(|bytes|bytes.len()<=32768)
        && bindings.values().try_fold(0u64,|sum,row|sum.checked_add(row["bytes"].as_u64()?))
            .is_some_and(|bytes|bytes<=64*1024*1024+65536)
        && bindings.iter().all(|(name,receipt)| {
            let Some(row)=receipt.as_object() else {return false};
            let Some(digest)=row.get("sha256").and_then(Value::as_str) else {return false};
            !name.is_empty() && name.len()<=512 && !name.chars().any(char::is_control)
                && !name.split('/').any(|p|p.is_empty() || p=="." || p==".." || p==".hrns" || p==".git")
                && Path::new(name).components().all(|p|matches!(p,std::path::Component::Normal(_)))
                && row.len()==2 && row.get("bytes").and_then(Value::as_u64).is_some_and(|n|n<=4*1024*1024)
                && digest.len()==64 && digest.bytes().all(|b|b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
        })
}
pub(crate) fn verify_bound_files(root:&Confined,bindings:&Value,max_paths:usize,
    file_limit:usize,cancelled:&AtomicBool)->Result<()> {
    if !valid_bindings(bindings,max_paths) {bail!("invalid declared input bindings");}
    for (path,receipt) in bindings.as_object().unwrap() {
        let (bytes,sha256)=root.sha256_receipt(path,file_limit,cancelled)?;
        if receipt["bytes"]!=json!(bytes) || receipt["sha256"]!=json!(sha256) {
            bail!("queued general input changed before execution: {path}");
        }
    }
    Ok(())
}

pub(super) fn typed_start(value:&Value,max_paths:usize) -> bool {
    let Some(object)=value.as_object() else {return false};
    if !(object.len()==2 || object.len()==3 && object.contains_key("bindings"))
        || !object.contains_key("path") || !object.contains_key("sha256") {return false;}
    let Some(path)=object["path"].as_str() else {return false};
    let Some(sha)=object["sha256"].as_str() else {return false};
    object.get("bindings").is_none_or(|bindings|valid_bindings(bindings,max_paths))
        && !path.is_empty() && path.len()<=512 && path.ends_with(".json")
        && !path.chars().any(char::is_control)
        && !path.split('/').any(|p|p.is_empty() || p=="." || p==".." || p==".hrns" || p==".git")
        && Path::new(path).components().all(|p|matches!(p,std::path::Component::Normal(_)))
        && sha.len()==64 && sha.bytes().all(|b|b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
}
pub(super) fn pipeline_start(value:&Value) -> bool {typed_start(value,320)}
pub(super) fn harness_start(value:&Value) -> bool {
    typed_start(value,512)
        && value["path"].as_str().is_some_and(|path|path.starts_with("harness-jobs/"))
}
pub(super) fn repair_start(value:&Value) -> bool {
    typed_start(value,512) && value.get("bindings").is_some()
        && value["path"].as_str().is_some_and(|path|path.starts_with("repair-jobs/"))
}
pub(super) fn pipeline_report_path(value:&str) -> bool {
    !value.is_empty() && value.len()<=512 && value.ends_with("/report.json")
        && !value.chars().any(char::is_control)
        && !value.split('/').any(|p|p.is_empty() || p=="." || p==".." || p==".hrns")
        && Path::new(value).components().all(|p|matches!(p,std::path::Component::Normal(_)))
}
pub(super) fn repair_plan(value:&Value) -> bool {
    let Some(object)=value.as_object() else {return false};
    (object.len()==4 || object.len()==6) && object.contains_key("path") && object.contains_key("sha256")
        && object.contains_key("pipeline_report") && object.contains_key("harness_report")
        && typed_start(&json!({"path":value["path"],"sha256":value["sha256"]}),0)
        && value["pipeline_report"].as_str().is_some_and(pipeline_report_path)
        && value["harness_report"].as_str().is_some_and(pipeline_report_path)
        && (object.len()==4 || ["pipeline_report_sha256","harness_report_sha256"].iter()
            .all(|field|value[*field].as_str().is_some_and(|sha|sha.len()==64
                && sha.bytes().all(|b|b.is_ascii_digit() || (b'a'..=b'f').contains(&b)))))
}
pub(super) fn repair_effects_reason(value:&Value) -> Option<&str> {
    value.as_str().filter(|reason| matches!(*reason,
        "repair_state" | "stopped_state" | "target" | "training_state" | "training_result"
        | "stopped_image" | "stopped_deployment" | "stopped_receipts"
        | "stopped_publication" | "stopped_command" | "training_image"
        | "training_deployment" | "training_receipts" | "training_publication"
        | "training_command"))
}
pub(crate) fn repair_suffix_may_have_started(job:&Value) -> bool {
    if !job["repair_suffix_report"].is_null() {return true;}
    let (Some(intents),Some(reports),Some(plans))=(job["pipeline_intents"].as_array(),
        job["pipeline_reports"].as_array(),job["repair_plans"].as_array()) else {return true};
    if plans.is_empty() || intents.len()!=plans.len() || reports.len()!=plans.len() {return true;}
    let mut planned=HashSet::new();
    for plan in plans {
        let Some(report)=plan["pipeline_report"].as_str().filter(|path|pipeline_report_path(path)) else {return true};
        if !planned.insert(report) || !reports.iter().any(|value|value.as_str()==Some(report)) {return true;}
    }
    let mut started=HashSet::new();
    for intent in intents {
        let Some(report)=intent.as_str().filter(|path|pipeline_report_path(path)) else {return true};
        if !started.insert(report) {return true;}
    }
    let mut returned=HashSet::new();
    for report in reports {
        let Some(path)=report.as_str().filter(|path|pipeline_report_path(path)) else {return true};
        if !returned.insert(path) {return true;}
    }
    started!=planned || returned!=planned
}
pub(super) fn repair_suffix_may_have_started_with_reports(job:&Value,root:&Path) -> bool {
    if repair_suffix_may_have_started(job) {return true;}
    // A queue path alone is not evidence that its saved local report survived.
    let Ok(workspace)=Confined::open(root) else {return true};
    for plan in job["repair_plans"].as_array().into_iter().flatten() {
        for (field,digest,kind) in [("pipeline_report","pipeline_report_sha256","native_pipeline_v1"),
            ("harness_report","harness_report_sha256","native_harness_training_v1")] {
            let Some(path)=plan[field].as_str().filter(|path|pipeline_report_path(path)) else {return true};
            let Ok(content)=workspace.read(path,LIMIT) else {return true};
            let current=format!("{:x}",Sha256::digest(content.as_bytes()));
            if plan[digest].as_str()!=Some(current.as_str()) {
                return true;
            }
            let Ok(report)=parse(content.as_bytes()) else {return true};
            if report["kind"]!=kind || report["run"].as_str()
                .is_none_or(|run|format!("{run}/report.json")!=path) {return true;}
        }
    }
    false
}
pub(super) fn repair_origin(value:&Value) -> bool {
    let Some(object)=value.as_object() else {return false};
    object.len()==3 && value["job"].as_str().is_some_and(id)
        && value["path"].as_str().is_some_and(pipeline_report_path_or_plan)
        && value["sha256"].as_str().is_some_and(|sha|sha.len()==64
            && sha.bytes().all(|b|b.is_ascii_digit() || (b'a'..=b'f').contains(&b)))
}
pub(crate) fn verify_repair_stopped_plugins(workspace:&Confined,plan:&Value) -> Result<()> {
    let path=plan["pipeline_report"].as_str().context("repair source pipeline report missing")?;
    let bytes=workspace.read_bytes(path,LIMIT)?;
    if format!("{:x}",Sha256::digest(&bytes))!=plan["pipeline_report_sha256"] {
        bail!("repair source pipeline report bytes changed");
    }
    let report=parse(&bytes)?;
    let run=report["run"].as_str().context("repair source run missing")?;
    if report["kind"]!="native_pipeline_v1" || format!("{run}/report.json")!=path {
        bail!("repair source pipeline report identity differs");
    }
    let stopped=report["stopped_at"].as_str().context("repair stopped step missing")?;
    let step=report["steps"].as_array().context("repair source steps missing")?.iter()
        .find(|step|step["id"]==stopped).context("repair stopped step not recorded")?;
    let plugins=step["plugins"].as_array().context("repair stopped plugins missing")?;
    if plugins.len()>4 {bail!("repair stopped plugin limit exceeded");}
    for (index,plugin) in plugins.iter().enumerate() {
        let snapshot=plugin["source_snapshot"].as_str().context("repair plugin snapshot missing")?;
        let expected_path=format!("{run}/{stopped}/plugin-{}.lua",index+1);
        if snapshot!=expected_path || snapshot.len()>512
            || snapshot.split('/').any(|part|part.is_empty() || part=="." || part==".."
                || part==".hrns" || part==".git")
            || !Path::new(snapshot).components().all(|part|
                matches!(part,std::path::Component::Normal(_))) {
            bail!("repair plugin snapshot path differs");
        }
        let expected_sha=plugin["sha256"].as_str().context("repair plugin digest missing")?;
        if expected_sha.len()!=64 || !expected_sha.bytes()
            .all(|byte|byte.is_ascii_digit() || (b'a'..=b'f').contains(&byte)) {
            bail!("repair plugin digest invalid");
        }
        let (_,current_sha)=workspace.sha256_receipt(snapshot,16*1024,&AtomicBool::new(false))?;
        if current_sha!=expected_sha {bail!("repair plugin snapshot changed");}
    }
    Ok(())
}
pub(super) fn verify_repair_origin(root:&Path, queue:&Queue, state:&Value, input:&Value) -> Result<()> {
    let Some(origin)=input.get("repair_origin") else {return Ok(())};
    if !repair_origin(origin) {bail!("invalid repair origin");}
    let source_id=origin["job"].as_str().unwrap();
    let source=state["jobs"].as_array().context("queue jobs missing")?.iter()
        .find(|job|job["id"]==source_id).cloned()
        .or(queue.archived(source_id)?).context("repair origin job missing")?;
    if source["status"]!="returned" || source["repair_chain_outcome"]!="plan_ready" {
        bail!("repair source has no completed, unrun suffix plan; inspect its effects");
    }
    if repair_suffix_may_have_started_with_reports(&source,root) {
        bail!("cannot confirm repair suffix unstarted; inspect saved reports and effects");
    }
    let plan=source["repair_plans"].as_array()
        .and_then(|plans|plans.iter().find(|plan|plan["path"]==origin["path"]
            && plan["sha256"]==origin["sha256"]))
        .context("repair origin receipt is not recorded by source job")?;
    let workspace=Confined::open(root)?;
    verify_repair_stopped_plugins(&workspace,plan)?;
    let original=workspace.read_bytes(origin["path"].as_str().unwrap(),32768)?;
    if format!("{:x}",Sha256::digest(&original))!=origin["sha256"] {
        bail!("repair origin bytes changed");
    }
    let start=&input["pipeline_start"];
    if !pipeline_start(start) {bail!("repair continuation needs pinned pipeline start");}
    let snapshot=workspace.read_bytes(start["path"].as_str().unwrap(),32768)?;
    if format!("{:x}",Sha256::digest(&snapshot))!=start["sha256"]
        || parse(&snapshot)?!=parse(&original)? {
        bail!("queued pipeline differs from recorded repair plan");
    }
    Ok(())
}
pub(super) fn pipeline_report_path_or_plan(value:&str) -> bool {
    !value.is_empty() && value.len()<=512 && value.ends_with(".json")
        && !value.chars().any(char::is_control)
        && !value.split('/').any(|p|p.is_empty() || p=="." || p==".." || p==".hrns" || p==".git")
        && Path::new(value).components().all(|p|matches!(p,std::path::Component::Normal(_)))
}
