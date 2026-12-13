//! Sticky typed snapshot rules using the existing daemon queue schema.
use super::{digest,super::{hex32,identifier}};
use crate::error::{Context,Result};
use serde_json::{json,Value};
use std::collections::BTreeMap;
#[path="coordinator_budget.rs"]
mod budget;

const INPUT:&[&str]=&["id","prompt","not_before","pipeline_start","pipeline_resume","harness_start","harness_resume","repair_start","input_bindings","repair_origin"];
const CLAIM:&[&str]=&["invocation_id","execution_binding_sha256","owner_node_id","owner_generation","owner_pid","owner_epoch","session","started_at","request_grant","token_grant"];
const MUTABLE:&[&str]=&["status","ended_at","reason","effects_may_have_occurred","cancel_requested_at","response","error","cancel_outcome",
    "usage","pipeline_intents","pipeline_reports","harness_intents","harness_reports","repair_plans",
    "pipeline_outcome","harness_outcome","harness_accepted","agent_outcome","agent_reason",
    "harness_deployment_outcome","harness_deployment_report","repair_chain_outcome","repair_effects_reason",
    "repair_suffix_report","repair_suffix_outcome","repair_confined_effects_verified","request_settlement","token_settlement"];
fn typed(state:&Value)->bool {state.get("authority_version").is_some()}
fn input(job:&Value)->Value {
    let mut input=json!({});
    for field in INPUT {if let Some(value)=job.get(*field) {input[*field]=value.clone();}}
    input
}
fn fixed(job:&Value)->Value {
    let mut value=job.clone();
    for key in CLAIM.iter().chain(MUTABLE.iter()) {value.as_object_mut().unwrap().remove(*key);}
    value
}
fn invocation(workspace:&str,job:&Value)->Result<String> {
    Ok(digest(&serde_json::to_vec(&json!({"version":1,"workspace_id":workspace,"job_id":job["id"],"spec":fixed(job)}))?))
}
fn jobs(state:&Value)->BTreeMap<&str,&Value> {
    state["jobs"].as_array().unwrap().iter().map(|job|(job["id"].as_str().unwrap(),job)).collect()
}
pub(super) fn validate(state:&Value,workspace:&str,node:&str,generation:u64)->Result<()> {
    if !typed(state) {return Ok(());}
    if !matches!(state["authority_version"].as_u64(),Some(1|2)) || state["workspace_id"]!=workspace
        || state["owner_generation"]!=generation || state["recovery"]["owner_node_id"]!=node
        || state["recovery"]["owner_generation"]!=generation {bail!("authority queue owner binding differs");}
    crate::daemon::validate_queue_record(state)?;
    if state["root"].as_str().is_none() || state["node_bindings"].get(node)!=Some(&state["root"]) {
        bail!("authority queue node path differs");
    }
    let mut invocations=std::collections::BTreeSet::new();
    for job in state["jobs"].as_array().unwrap() {
        crate::daemon::validate_job(&input(job))?;
        if job["automatic_replay"]!=false || !job["enqueued_at"].is_u64() {bail!("invalid authority queue enqueue metadata");}
        if job["status"]=="queued" || job["status"]=="cancelled" && job.get("invocation_id").is_none() {
            if CLAIM.iter().any(|field|job.get(*field).is_some()) {bail!("unclaimed job has execution identity");}
            if job.as_object().unwrap().keys().any(|key|!(INPUT.contains(&key.as_str())
                || ["status","enqueued_at","automatic_replay","parent_policy"].contains(&key.as_str())
                || job["status"]=="cancelled" && ["ended_at","reason"].contains(&key.as_str()))) {
                bail!("unclaimed job contains fabricated execution metadata");
            }
        } else {
            if job["invocation_id"]!=invocation(workspace,job)?
                || !invocations.insert(job["invocation_id"].as_str().unwrap()) {bail!("job invocation identity differs");}
            identifier(&job["owner_node_id"])?;hex32(&job["owner_epoch"])?;
            if !job["owner_generation"].as_u64().is_some_and(|n|n>0 && n<=generation)
                || job["owner_pid"].as_u64().is_none_or(|n|n==0) || !job["started_at"].is_u64()
                || job["session"].as_str().is_none_or(|s|!crate::storage::valid_name(s) || s.len()>64)
                || !job["request_grant"]["main"].is_u64() || !job["request_grant"]["decision"].is_u64()
                || !job["token_grant"].is_u64() {bail!("invalid authority job claim");}
            if job["status"]=="running" && (job["owner_generation"]!=generation || job["owner_node_id"]!=node) {
                bail!("previous owner running job must become unknown");
            }
        }
        if matches!(job["status"].as_str(),Some("returned"|"failed"|"cancelled"|"unknown")) && !job["ended_at"].is_u64() {
            bail!("terminal authority job has no end timestamp");
        }
        if (job["status"]=="unknown" || job.get("invocation_id").is_some()
            && matches!(job["status"].as_str(),Some("failed"|"cancelled")))
            && job["effects_may_have_occurred"]!=true {bail!("interrupted job lost effect uncertainty");}
        for field in ["response","error"] {
            if job.get(field).is_some_and(|v|v.as_str().is_none_or(|s|s.chars().count()>4096)) {bail!("invalid authority job result text");}
        }
    }
    if state["authority_version"]==2 {budget::validate(state)?;}
    Ok(())
}
pub(super) fn transition(old:&Value,next:&Value,workspace:&str,node:&str,generation:u64)->Result<()> {
    if typed(old) && !typed(next) {bail!("authority queue cannot downgrade to opaque snapshot");}
    if !typed(next) {return Ok(());}
    if !typed(old) && !old.is_null() {bail!("opaque snapshot requires explicit migration before authority binding");}
    if next["authority_version"]!=2 || typed(old) && old["authority_version"]!=2 {bail!("authority queue version requires explicit migration");}
    validate(next,workspace,node,generation)?;
    budget::transition(old,next)?;
    if typed(old) && old["node_bindings"]!=next["node_bindings"] {bail!("node path bindings require explicit migration");}
    let previous=if old.is_null() {BTreeMap::new()} else {jobs(old)};
    let following=jobs(next);
    for (id,before) in &previous {
        let after=following.get(id).context("authority job history cannot be discarded")?;
        if fixed(before)!=fixed(after) {bail!("authority job specification changed");}
        match before["status"].as_str().unwrap() {
            "queued"=>{
                if !matches!(after["status"].as_str(),Some("queued"|"running"|"cancelled")) {bail!("invalid queued job transition");}
            },
            "running"=>{
                if !matches!(after["status"].as_str(),Some("running"|"returned"|"failed"|"cancelled"|"unknown")) {bail!("running job cannot replay");}
                for field in CLAIM {if before.get(*field)!=after.get(*field) {bail!("job claim identity changed");}}
                if before["owner_generation"]!=generation || before["owner_node_id"]!=node {
                    if after["status"]!="unknown" {bail!("takeover cannot complete another owner invocation");}
                    let mut expected=(*before).clone();
                    for field in ["status","ended_at","reason","effects_may_have_occurred"] {
                        if let Some(value)=after.get(field) {expected[field]=value.clone();}
                    }
                    if &expected!=*after {bail!("takeover changed unverified job evidence");}
                }
            },
            _=>{if before!=after {bail!("terminal authority job is immutable; use a verified followup");}},
        }
    }
    for (id,job) in following {
        if !previous.contains_key(id) {
            if job["status"]!="queued" {bail!("new authority job must start queued");}
            if job.as_object().unwrap().keys().any(|key|!INPUT.contains(&key.as_str())
                && !["status","enqueued_at","automatic_replay","parent_policy"].contains(&key.as_str())) {
                bail!("new authority job contains fabricated execution metadata");
            }
        }
    }
    Ok(())
}
