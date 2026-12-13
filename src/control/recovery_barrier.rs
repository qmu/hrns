//! Explicit evaluation-only rendezvous before inference; never normal approval policy.
use crate::error::{Context, Result};
use super::store::Store;
use serde_json::{Value,json};
use std::{collections::BTreeMap,thread,time::{Duration,Instant}};

pub struct Options {pub timeout:u64,pub native:bool}
pub fn options(args:impl Iterator<Item=String>) -> Result<(Vec<String>,Option<Options>)> {
    let mut rest=Vec::new();let mut mode=None;let mut timeout=None;
    let mut args=args;
    while let Some(flag)=args.next() {
        match flag.as_str() {
            "--evaluation-recovery-barrier" | "--evaluation-native-recovery-barrier" => {
                if mode.is_some() {bail!("duplicate or conflicting evaluation barrier");}
                mode=Some(flag=="--evaluation-native-recovery-barrier");
            }
            "--evaluation-barrier-timeout" => {
                if timeout.is_some() {bail!("duplicate evaluation barrier timeout");}
                timeout=Some(args.next().context("evaluation barrier timeout missing")?.parse::<u64>()?);
            }
            "--recover-stale-socket"=>rest.push(flag),
            _=>{
                rest.push(flag);
                if let Some(value)=args.next() {rest.push(value);}
            }
        }
    }
    if mode.is_none() && timeout.is_some() {bail!("evaluation timeout requires explicit barrier");}
    let timeout=timeout.unwrap_or(120);
    if !(1..=900).contains(&timeout) {bail!("evaluation barrier timeout outside bounds");}
    Ok((rest,mode.map(|native|Options{timeout,native})))
}

pub enum GatewayBarrier {Mcp(Barrier),Native(super::native_recovery_barrier::Barrier)}
impl GatewayBarrier {
    pub fn new(store:&Store,profile:&Value,options:Options) -> Result<Self> {
        if options.native {Ok(Self::Native(super::native_recovery_barrier::Barrier::new(store,profile,options.timeout)?))}
        else {Ok(Self::Mcp(Barrier::new(store,profile,options.timeout)?))}
    }
    pub fn policy_rejected(&mut self) {if let Self::Native(barrier)=self {barrier.close();}}
    pub fn intercept(&mut self,store:&Store,body:&Value) -> Result<bool> {
        match self {Self::Mcp(barrier)=>barrier.intercept(store,body),Self::Native(barrier)=>barrier.intercept(store,body)}
    }
}

fn mutation(body:&Value) -> Result<Option<Value>> {
    let mut calls=BTreeMap::new();let mut candidate=None;
    for item in body["input"].as_array().context("input required")? {
        let Some(id)=item["call_id"].as_str().filter(|id|id.is_ascii() && !id.is_empty() && id.len()<=256) else {continue};
        if item["type"]=="function_call" && matches!(item["name"].as_str(),Some("hrns_eval_write"|"hrns_eval_edit")) {
            if let Some(arguments)=item["arguments"].as_str() {
                let digest=aws_lc_rs::digest::digest(&aws_lc_rs::digest::SHA256,arguments.as_bytes());
                let hash:String=digest.as_ref().iter().map(|byte|format!("{byte:02x}")).collect();
                if calls.insert(id,hash).is_some() {bail!("ambiguous evaluation mutation");}
            }
        } else if item["type"]=="function_call_output" && item["output"].is_string() && let Some(hash)=calls.get(id) {
            candidate=Some(json!({"call_id":id,"arguments_sha256":hash}));
        }
    }
    Ok(candidate)
}

pub struct Barrier {timeout:Duration,armed:bool,closed:bool}
impl Barrier {
    pub fn new(store:&Store,profile:&Value,timeout:u64) -> Result<Self> {
        if profile!="opencode-mcp-v2" || !(1..=900).contains(&timeout) {bail!("evaluation barrier requires explicit MCP profile and bounded timeout");}
        for name in ["recovery-barrier.json","recovery-release.json"] {
            if store.load(name)?.is_some() {bail!("evaluation barrier requires a fresh run");}
        }
        Ok(Self{timeout:Duration::from_secs(timeout),armed:true,closed:false})
    }
    /// True means discard without invoking Broker::complete or spending its budget.
    /// The caller must validate the native request policy before entering this hook.
    pub fn intercept(&mut self,store:&Store,body:&Value) -> Result<bool> {
        if self.closed {return Ok(true);}
        if !self.armed {return Ok(false);}
        let Some(mut receipt)=mutation(body)? else {return Ok(false)};
        self.armed=false;self.closed=true;
        receipt["status"]=json!("waiting");store.save("recovery-barrier.json",&receipt)?;
        let deadline=Instant::now()+self.timeout;
        let status=loop {
            if super::stopped() {break "cancelled";}
            if Instant::now()>=deadline {break "expired";}
            if let Some(release)=store.load("recovery-release.json")? {
                if release!=json!({"action":"discard"}) {break "invalid_release";}
                self.closed=false;break "discarded";
            }
            thread::sleep(Duration::from_millis(10));
        };
        receipt["status"]=json!(status);store.save("recovery-barrier.json",&receipt)?;
        Ok(true)
    }
}
