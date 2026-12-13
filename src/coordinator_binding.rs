//! Private provisioning pins. These constrain declarations, not physical attestation.
use super::{fields,hex32,identifier,queue::digest};
use crate::error::{Context,Result};
use serde_json::{Value,json};
use std::collections::BTreeSet;

const HASHES:&[&str]=&["runtime_source_sha256","binary_sha256","plugins_sha256","capabilities_sha256","actions_sha256"];
pub(super) fn profile(value:&Value)->Result<()> {
    fields(value,&["root","runtime_source_sha256","binary_sha256","plugins_sha256","capabilities_sha256","actions_sha256","request_limit","token_limit"])?;
    let root=value["root"].as_str().context("registered node root missing")?;
    if !root.starts_with('/') || root.len()>1024 || root.chars().any(char::is_control)
        || root.split('/').skip(1).any(|part|part.is_empty() || part=="." || part=="..") {bail!("registered root must be an absolute normalized path");}
    for field in HASHES {hex32(&value[*field])?;}
    if !value["request_limit"].as_u64().is_some_and(|n|(1..=1_000_000_000).contains(&n))
        || !value["token_limit"].as_u64().is_some_and(|n|(1..=1_000_000_000_000).contains(&n)) {bail!("invalid provisioned budget ceilings");}
    Ok(())
}
pub(super) fn entry(entry:&Value,grants:&BTreeSet<String>)->Result<()> {
    let profiles=entry["bindings"].as_object().context("registered node bindings missing")?;
    if profiles.len()!=grants.len() || profiles.keys().any(|key|!grants.contains(key)) {bail!("registered workspace bindings differ from grants");}
    for value in profiles.values() {profile(value)?;}
    Ok(())
}
pub(super) fn profiles(config:&Value,workspace:&str)->Result<Option<Value>> {
    if config["version"]!=3 {return Ok(None);}
    let mut expected=json!({});let mut limits=None;
    for (node,entry) in config["nodes"].as_object().unwrap() {
        if let Some(value)=entry["bindings"].get(workspace) {
            let policy=(value["request_limit"].as_u64().unwrap(),value["token_limit"].as_u64().unwrap());
            if limits.is_some_and(|previous|previous!=policy) {bail!("workspace budget policy differs across registered nodes");}
            limits=Some(policy);expected[node]=value.clone();
        }
    }
    if limits.is_none() {bail!("registered workspace has no node profile");}
    Ok(Some(expected))
}
pub(super) fn validate(state:&Value,profiles:Option<&Value>)->Result<()> {
    let Some(profiles)=profiles else {return Ok(())};
    if state.is_null() {return Ok(());}
    if state["authority_version"]!=2 || state["execution_bindings"]!=*profiles {bail!("snapshot differs from private provisioning pins");}
    let mut roots=json!({});
    for (node,value) in profiles.as_object().unwrap() {roots[node]=value["root"].clone();}
    if state["node_bindings"]!=roots {bail!("snapshot node paths differ from registry");}
    let policy=profiles.as_object().unwrap().values().next().unwrap();
    for (field,limit) in [("request_budget","request_limit"),("token_budget","token_limit")] {
        if state[field]["limit"].as_u64().is_none_or(|n|n==0 || n>policy[limit].as_u64().unwrap()) {bail!("snapshot exceeds provisioned budget policy");}
    }
    for job in state["jobs"].as_array().context("registered queue jobs missing")? {
        if job.get("invocation_id").is_some() {
            let node=identifier(&job["owner_node_id"])?;
            let profile=profiles.get(node).context("claim node is not provisioned for workspace")?;
            if job["execution_binding_sha256"]!=digest(&serde_json::to_vec(profile)?) {bail!("claim differs from provisioned execution binding");}
        }
    }
    Ok(())
}
