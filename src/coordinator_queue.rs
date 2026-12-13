//! Authority-owned snapshot CAS. Scheduling and executor binding are separate gates.
use super::{fields,hex32,identifier};
use crate::{confined::Confined,coordinator::Coordinator,error::{Context,Result}};
use serde_json::{json,Value};
use sha2::{Digest,Sha256};
use std::io::Read;
#[path="coordinator_jobs.rs"]
mod jobs;

pub(super) const PAYLOAD_LIMIT:usize=2*1024*1024;
const RECEIPTS:usize=256;
const RECORD_LIMIT:usize=PAYLOAD_LIMIT+256*1024;
pub(super) fn digest(bytes:&[u8])->String {format!("{:x}",Sha256::digest(bytes))}
fn leaf(workspace:&str)->String {format!("rpc-queue-{workspace}.json")}
fn initial(workspace:&str)->Value {
    json!({"version":1,"workspace_id":workspace,"revision":0,"payload":null,"payload_sha256":null,"receipts":{}})
}
pub(super) fn initialize(dir:&Confined,workspace:&str)->Result<()> {
    match dir.private_file(&leaf(workspace),libc::O_RDONLY) {
        Ok(_)=>{if load(dir,workspace)?!=initial(workspace) {bail!("queue bootstrap has been used");}},
        Err(e) if e.kind()==std::io::ErrorKind::NotFound=>dir.write_private(&leaf(workspace),&serde_json::to_vec(&initial(workspace))?)?,
        Err(e)=>return Err(e.into()),
    }
    Ok(())
}
fn payload(bytes:&[u8])->Result<Value> {
    if bytes.is_empty() || bytes.len()>PAYLOAD_LIMIT {bail!("queue payload exceeds bound");}
    let value=crate::controller::json::parse_bounded(bytes,PAYLOAD_LIMIT)?;
    // Canonical bytes make the durable hash refer to the exact data returned by read.
    if !value.is_object() || serde_json::to_vec(&value)?!=bytes {bail!("queue payload must be canonical JSON object");}
    Ok(value)
}
fn load(dir:&Confined,workspace:&str)->Result<Value> {
    let mut bytes=Vec::new();
    dir.private_file(&leaf(workspace),libc::O_RDONLY)?.take(RECORD_LIMIT as u64+1).read_to_end(&mut bytes)?;
    if bytes.len()>RECORD_LIMIT {bail!("authority queue record exceeds bound");}
    let state=crate::controller::json::parse_bounded(&bytes,RECORD_LIMIT)?;
    fields(&state,&["version","workspace_id","revision","payload","payload_sha256","receipts"])?;
    let revision=state["revision"].as_u64().context("invalid queue revision")?;
    let receipts=state["receipts"].as_object().filter(|r|r.len()<=RECEIPTS).context("invalid publication receipts")?;
    if state["version"]!=1 || state["workspace_id"]!=workspace {bail!("invalid queue binding");}
    if revision==0 {
        if state!=initial(workspace) {bail!("invalid initial queue");}
    } else {
        let bytes=serde_json::to_vec(&state["payload"])?;payload(&bytes)?;
        if state["payload_sha256"]!=digest(&bytes) || revision!=receipts.len() as u64 {bail!("invalid queue history");}
        let mut revisions=std::collections::BTreeSet::new();
        for (id,receipt) in receipts {
            identifier(&json!(id))?;validate_receipt(receipt)?;
            let n=receipt["revision"].as_u64().unwrap();
            if n>revision || !revisions.insert(n) {bail!("invalid publication revision");}
            if n==revision {
                if receipt["payload_sha256"]!=state["payload_sha256"] {bail!("queue receipt differs");}
                jobs::validate(&state["payload"],workspace,receipt["node_id"].as_str().unwrap(),receipt["generation"].as_u64().unwrap())?;
            }
        }
    }
    Ok(state)
}
pub(super) fn validate_receipt(value:&Value)->Result<()> {
    fields(value,&["node_id","generation","expected_revision","revision","payload_sha256"])?;
    identifier(&value["node_id"])?;hex32(&value["payload_sha256"])?;
    let revision=value["revision"].as_u64().filter(|n|*n>0).context("invalid publication revision")?;
    if value["generation"].as_u64().is_none_or(|n|n==0)
        || value["expected_revision"].as_u64().and_then(|n|n.checked_add(1))!=Some(revision) {bail!("invalid publication receipt");}
    Ok(())
}
fn metadata(state:&Value)->Value {
    json!({"workspace_id":state["workspace_id"],"revision":state["revision"],"payload_sha256":state["payload_sha256"]})
}
pub(super) fn read(dir:&Confined,workspace:&str,id:Option<&str>,body:bool,profiles:Option<&Value>)->Result<(Value,Vec<u8>)> {
    let state=load(dir,workspace)?;
    super::binding::validate(&state["payload"],profiles)?;
    let mut result=metadata(&state);
    if let Some(id)=id {result["publication_id"]=json!(id);result["receipt"]=state["receipts"].get(id).cloned().unwrap_or(Value::Null);}
    let bytes=if body && state["revision"]!=0 {serde_json::to_vec(&state["payload"])?} else {Vec::new()};
    if body {result["payload_bytes"]=json!(bytes.len());}
    Ok((result,bytes))
}
pub(super) fn publish(coordinator:&Coordinator,dir:&Confined,node:&str,request:&Value,bytes:&[u8],profiles:Option<&Value>)->Result<Value> {
    let workspace=request["workspace_id"].as_str().unwrap();
    let id=request["publication_id"].as_str().unwrap();
    if request["payload_bytes"].as_u64()!=Some(bytes.len() as u64) || request["payload_sha256"]!=digest(bytes) {bail!("queue payload binding differs");}
    let value=payload(bytes)?;
    super::binding::validate(&value,profiles)?;
    let generation=request["generation"].as_u64().unwrap();
    let expected=request["expected_revision"].as_u64().unwrap();
    coordinator.with_current(workspace,node,generation,request["token"].as_str().unwrap(),|check| {
        let mut state=load(dir,workspace)?;
        super::binding::validate(&state["payload"],profiles)?;
        let receipt=json!({"node_id":node,"generation":generation,"expected_revision":expected,
            "revision":expected.checked_add(1).context("queue revision exhausted")?,"payload_sha256":request["payload_sha256"]});
        if let Some(previous)=state["receipts"].get(id) {
            if previous!=&receipt {bail!("publication identity reused with different content");}
            return Ok(json!({"workspace_id":workspace,"publication_id":id,"receipt":previous}));
        }
        if state["revision"]!=expected {bail!("queue revision conflict");}
        if state["receipts"].as_object().unwrap().len()>=RECEIPTS {bail!("publication receipt capacity reached; no history discarded");}
        jobs::transition(&state["payload"],&value,workspace,node,generation)?;
        state["revision"]=receipt["revision"].clone();state["payload"]=value;
        state["payload_sha256"]=request["payload_sha256"].clone();state["receipts"][id]=receipt.clone();
        let encoded=serde_json::to_vec(&state)?;
        if encoded.len()>RECORD_LIMIT {bail!("authority queue record exceeds bound");}
        // The wrapper adds nesting to the input payload. Never commit a record
        // that the same bounded strict decoder would refuse after restart.
        crate::controller::json::parse_bounded(&encoded,RECORD_LIMIT)?;
        check()?;
        dir.write_private(&leaf(workspace),&encoded)?;
        Ok(json!({"workspace_id":workspace,"publication_id":id,"receipt":receipt}))
    })
}
