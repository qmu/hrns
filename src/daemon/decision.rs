//! Running the scheduling policy and applying its decision.
use super::*;

pub(super) struct Decision {
    pub(super) job: Option<String>,
    pub(super) delay: u64,
    pub(super) enqueue: Option<Value>,
    pub(super) archive: Vec<String>,
    pub(super) state: Option<Value>,
}
pub(super) fn policy(source: &str, snapshot: &Value) -> Result<Decision> {
    let lua = Lua::new_with(
        StdLib::TABLE | StdLib::STRING | StdLib::MATH,
        mlua::LuaOptions::default(),
    )?;
    lua.set_memory_limit(4 * 1024 * 1024)?;
    let count = std::cell::Cell::new(0usize);
    lua.set_hook(
        HookTriggers::new().every_nth_instruction(1000),
        move |_, _| {
            count.set(count.get() + 1000);
            if count.get() > 200_000 {
                return Err(mlua::Error::RuntimeError(
                    "daemon policy instruction limit".into(),
                ));
            }
            Ok(VmState::Continue)
        },
    )?;
    let function: mlua::Function = lua
        .load(source)
        .set_name("daemon_policy")
        .set_mode(mlua::chunk::ChunkMode::Text)
        .eval()?;
    let value: mlua::Value = function.call(lua.to_value(snapshot)?)?;
    let result=crate::lua_json::snapshot(&lua,value,crate::lua_json::MAX_BYTES)?;
    let object = result
        .as_object()
        .context("daemon policy must return an object")?;
    if object.keys().any(|k| {
        !matches!(
            k.as_str(),
            "job" | "delay_secs" | "enqueue" | "archive" | "state"
        )
    }) {
        bail!("unsupported daemon policy result");
    }
    let delay = result["delay_secs"]
        .as_u64()
        .filter(|n| (1..=3600).contains(n))
        .context("daemon delay must be 1–3600 seconds")?;
    let job = match result.get("job") {
        None | Some(Value::Null) => None,
        Some(Value::String(s)) if id(s) => Some(s.clone()),
        _ => bail!("invalid policy job id"),
    };
    let enqueue = result.get("enqueue").cloned();
    if let Some(input) = &enqueue {
        validate_job(input)?;
    }
    let archive = match result.get("archive") {
        None => Vec::new(),
        Some(value) if value.as_object().is_some_and(|o| o.is_empty()) => Vec::new(),
        Some(value) => {
            let values = value
                .as_array()
                .filter(|v| v.len() <= 8)
                .context("archive must be an array of up to eight ids")?;
            let mut keys = std::collections::BTreeSet::new();
            for value in values {
                let key = value
                    .as_str()
                    .filter(|s| id(s))
                    .context("invalid archive job id")?;
                if !keys.insert(key.to_owned()) {
                    bail!("duplicate archive job id");
                }
            }
            keys.into_iter().collect()
        }
    };
    let state = result.get("state").cloned();
    if let Some(value) = &state
        && (!value.is_object() || serde_json::to_vec(value)?.len() > 16384)
    {
        bail!("policy state must be an object of at most 16 KiB");
    }
    Ok(Decision {
        job,
        delay,
        enqueue,
        archive,
        state,
    })
}
#[cfg(test)]
pub(super) fn apply_decision(queue: &Queue, queue_path: &Path, decision: &Decision, config: &Config) -> Result<Option<Value>> {
    apply_decision_for_policy(queue, queue_path, decision, config, "",None,None)
}
pub(super) fn apply_decision_for_policy(queue: &Queue, queue_path: &Path, decision: &Decision, config: &Config,
    identity: &str,owner_node:Option<&str>,fence:Option<&LeaseFence>) -> Result<Option<Value>> {
    if decision.job.is_none()
        && decision.enqueue.is_none()
        && decision.archive.is_empty()
        && decision.state.is_none()
    {
        return Ok(None);
    }
    let epoch = decision.job.as_ref().map(|_| owner_epoch()).transpose()?;
    queue.update_with_guard(fence,|state| {
        // Recheck under the claim lock before budget reservation or mutation.
        // Filtering the Lua snapshot alone is not authorization.
        for key in decision.job.iter().chain(decision.archive.iter()) {
            if let Some(job) = state["jobs"].as_array().unwrap().iter().find(|job| job["id"] == *key)
                && !job_policy_matches(job, identity) {
                bail!("job belongs to a different parent policy");
            }
        }
        let (main_grant,decision_grant,token_grant)=if let Some(key)=&decision.job {
            if let Some(job)=state["jobs"].as_array_mut().unwrap().iter_mut().find(|j|j["id"]==*key && j["status"]=="queued") {
                match goal::grants(job,config,now())? {Some(grants)=>grants,None=>return Ok(None)}
            } else {
                // Policies may enqueue and claim in the same atomic decision.
                // Inspect a prospective record without publishing it before reservation.
                let mut pending=decision.enqueue.as_ref().filter(|j|j["id"]==*key)
                    .context("policy must select a queued job")?.clone();
                pending["status"]=json!("queued");
                if pending.get("goal").is_some() {goal::initialize(&mut pending);}
                goal::grants(&mut pending,config,now())?.context("new goal expired before admission")?
            }
        } else {(config.max_requests as u64,0,config.max_total_tokens as u64)};
        // Reserve the entire native Provider allowance before any model call or
        // claim. Only native confirmed completion can return unused allowance.
        if decision.job.is_some() {
            if state.get("accounting_fault").is_some() {return Ok(None);}
            let mut budget = request_budget(state, config.daemon_max_requests)?;
            let mut tokens = token_budget(state, config.daemon_max_tokens)?;
            let Some(grant)=claim_add(state,main_grant,decision_grant,"request_reservation") else {return Ok(None);};
            let reserved = budget["reserved"].as_u64().unwrap();
            let Some(total)=claim_add(state,reserved,grant,"request_reservation") else {return Ok(None);};
            let limit = config.daemon_max_requests as u64;
            let Some(token_total)=claim_add(state,tokens["reserved"].as_u64().unwrap(),token_grant,"token_reservation") else {return Ok(None);};
            let Some(granted)=claim_add(state,budget["granted"].as_u64().unwrap(),grant,"request_reservation") else {return Ok(None);};
            let Some(tokens_granted)=claim_add(state,tokens["granted"].as_u64().unwrap(),token_grant,"token_reservation") else {return Ok(None);};
            let token_limit = config.daemon_max_tokens as u64;
            let request_exhausted = limit != 0 && total > limit;
            let token_exhausted = token_limit != 0 && token_total > token_limit;
            if request_exhausted || token_exhausted {
                budget["status"] = json!(if request_exhausted {"exhausted"} else {"available"});
                budget["next_grant"] = json!(grant);
                tokens["status"] = json!(if token_exhausted {"exhausted"} else {"available"});
                tokens["next_grant"] = json!(token_grant);
                state["request_budget"] = budget;
                state["token_budget"] = tokens;
                return Ok(None);
            }
            budget["reserved"] = json!(total);
            budget["granted"] = json!(granted);
            budget["status"] = json!("available");
            budget["next_grant"] = json!(grant);
            state["request_budget"] = budget;
            tokens["reserved"] = json!(token_total);
            tokens["granted"] = json!(tokens_granted);
            tokens["status"] = json!("available");
            tokens["next_grant"] = json!(token_grant);
            state["token_budget"] = tokens;
        }
        let mut archived = Vec::new();
        for key in &decision.archive {
            let job = state["jobs"]
                .as_array()
                .unwrap()
                .iter()
                .find(|j| j["id"] == *key)
                .context("archive job not found")?;
            if matches!(job["status"].as_str(), Some("queued" | "running")) {
                bail!("only terminal jobs may be archived");
            }
            archived.push(job.clone());
        }
        state["jobs"]
            .as_array_mut()
            .unwrap()
            .retain(|j| !decision.archive.iter().any(|key| j["id"] == *key));
        if let Some(input) = &decision.enqueue {
            if decision.archive.iter().any(|key| input["id"] == *key) {
                bail!("cannot reuse an archived job id");
            }
            queue.enqueue_at(state, input, now(), super::queue_store::PromptOrigin::Policy)?;
            if !identity.is_empty() {
                state["jobs"].as_array_mut().unwrap().last_mut().unwrap()["parent_policy"] = json!(identity);
            }
        }
        if let Some(value) = &decision.state {
            state["policy_state"] = value.clone();
        }
        let claimed = if let Some(key) = &decision.job {
            let owner_generation=state["owner_generation"].as_u64().unwrap_or(0);
            let job = state["jobs"]
                .as_array_mut()
                .unwrap()
                .iter_mut()
                .find(|j| j["id"] == *key && j["status"] == "queued")
                .context("policy must select a queued job")?;
            if !due(job, now()) {
                bail!("job is not due yet");
            }
            job["status"] = json!("running");
            job["started_at"] = json!(now());
            job["owner_pid"] = json!(std::process::id());
            job["owner_epoch"] = json!(epoch.as_deref().context("claim epoch missing")?);
            if owner_generation>0 {job["owner_generation"]=json!(owner_generation);}
            if let Some(node)=owner_node {job["owner_node_id"]=json!(node);}
            job["request_grant"] = json!({"main":main_grant,"decision":decision_grant});
            job["token_grant"] = json!(token_grant);
            goal::claim(job,now())?;
            let hash = format!(
                "{:x}",
                Sha256::digest(format!("{}\0{key}", queue_path.display()).as_bytes())
            );
            job["session"] = json!(format!("queue-{}", &hash[..32]));
            Some(job.clone())
        } else {
            None
        };
        let count = state
            .get("archived_jobs")
            .and_then(Value::as_u64)
            .unwrap_or(0);
        state["archived_jobs"] = json!(
            count
                .checked_add(archived.len() as u64)
                .context("archive count overflow")?
        );
        if !archived.is_empty() {
            let recent = state["recent_archives"].as_array().cloned().unwrap_or_default();
            let next = archived.iter().rev().map(|job| json!({
                "id":job["id"],"status":job["status"],"ended_at":job["ended_at"],
                "usage":job["usage"].as_object().map(|_| json!({
                    "requests":job["usage"]["requests"],"tokens":job["usage"]["tokens"],
                    "estimated":job["usage"]["estimated"],
                    "usage_complete":job["usage"]["usage_complete"]
                })),"pipeline_outcome":job["pipeline_outcome"],
                "harness_outcome":job["harness_outcome"],"harness_accepted":job["harness_accepted"],"agent_outcome":job["agent_outcome"],"agent_reason":job["agent_reason"],
                "harness_deployment_outcome":job["harness_deployment_outcome"],
                "repair_origin":job["repair_origin"]
            })).chain(recent).take(RECENT_ARCHIVES).collect::<Vec<_>>();
            state["recent_archives"] = json!(next);
        }
        let encoded=serde_json::to_vec(state)?;
        if encoded.len()>LIMIT {bail!("queue record exceeds limit");}
        crate::controller::json::parse_bounded(&encoded,LIMIT)?;
        queue.check_archive_batch(&archived)?;
        // Archive receipts precede the single queue/state/claim commit. If the
        // process dies in this gap, matching receipts make archival idempotent;
        // no model call occurs before the queue commit succeeds.
        for job in archived {
            queue.archive(&job)?;
        }
        Ok(claimed)
    })
}
