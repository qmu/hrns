//! Bounded native-tool acknowledgement rendezvous, enabled only by evaluator CLI.
use super::store::Store;
use crate::error::{Context,Result};
use serde_json::{Value,json};
use std::{collections::{BTreeMap,BTreeSet},thread,time::{Duration,Instant}};

fn digest(text:&str) -> String {
    aws_lc_rs::digest::digest(&aws_lc_rs::digest::SHA256,text.as_bytes()).as_ref()
        .iter().map(|byte|format!("{byte:02x}")).collect()
}

fn acknowledgements(body:&Value) -> Result<Vec<(String,String,String)>> {
    let mut calls=BTreeMap::new();let mut outputs=BTreeSet::new();let mut paired=Vec::new();
    for item in body["input"].as_array().context("input required")? {
        let Some(id)=item["call_id"].as_str().filter(|id|id.is_ascii() && !id.is_empty() && id.len()<=256) else {continue};
        if item["type"]=="function_call" && matches!(item["name"].as_str(),Some("patch"|"shell"|"execute"|"subagent")) {
            if let Some(arguments)=item["arguments"].as_str() && calls.insert(id,digest(arguments)).is_some() {
                bail!("ambiguous native acknowledgement");
            }
        } else if item["type"]=="function_call_output" && let Some(args)=calls.get(id)
            && let Some(output)=item["output"].as_str() {
            if !outputs.insert(id) {bail!("duplicate native acknowledgement");}
            paired.push((id.to_owned(),args.clone(),digest(output)));
        }
    }
    Ok(paired)
}
pub struct Barrier {timeout:Duration,ticket:usize,seen:BTreeMap<String,(String,String)>,closed:bool}
impl Barrier {
    pub fn new(store:&Store,profile:&Value,timeout:u64) -> Result<Self> {
        if profile!="opencode-native-v1" || !(1..=900).contains(&timeout) {bail!("native evaluation barrier requires native OpenCode profile and bounded timeout");}
        if store.load("native-barrier-state.json")?.is_some() {bail!("fresh native evaluation run required");}
        for ticket in 1..=128 {
            for name in [format!("native-recovery-{ticket}.json"),format!("native-recovery-release-{ticket}.json")] {
                if store.load(&name)?.is_some() {bail!("fresh native evaluation run required");}
            }
        }
        store.save("native-barrier-state.json",&json!({"version":1,"max_tickets":128,"max_acknowledgements":4096}))?;
        Ok(Self{timeout:Duration::from_secs(timeout),ticket:0,seen:BTreeMap::new(),closed:false})
    }
    pub fn close(&mut self) {self.closed=true;}
    pub fn intercept(&mut self,store:&Store,body:&Value) -> Result<bool> {
        if self.closed {return Ok(true);}
        // Until all validation and release succeeds, any exception stays closed.
        self.closed=true;
        let paired=acknowledgements(body)?;
        for (id,args,output) in &paired {
            if let Some(previous)=self.seen.get(id) && previous!=&(args.clone(),output.clone()) {
                bail!("changed native acknowledgement");
            }
        }
        let fresh:Vec<_>=paired.into_iter().filter(|(id,_,_)|!self.seen.contains_key(id)).collect();
        if self.seen.len()+fresh.len()>4096 || (!fresh.is_empty() && self.ticket>=128) {bail!("native evaluation barrier capacity exceeded");}
        if fresh.is_empty() {self.closed=false;return Ok(false);}
        self.ticket+=1;
        let mut record=json!({"ticket":self.ticket,"status":"waiting","acknowledgements":fresh.iter().map(|(id,args,output)|
            json!({"call_id_sha256":digest(id),"arguments_sha256":args,"output_sha256":output})).collect::<Vec<_>>()});
        let path=format!("native-recovery-{}.json",self.ticket);
        store.save(&path,&record)?;
        let deadline=Instant::now()+self.timeout;
        let status=loop {
            if super::stopped() {break "cancelled";}
            if Instant::now()>=deadline {break "expired";}
            if let Some(release)=store.load(&format!("native-recovery-release-{}.json",self.ticket))? {
                if release==json!({"ticket":self.ticket,"action":"continue"}) {break "continued";}
                if release==json!({"ticket":self.ticket,"action":"discard"}) {break "discarded";}
                break "invalid_release";
            }
            thread::sleep(Duration::from_millis(10));
        };
        record["status"]=json!(status);store.save(&path,&record)?;
        if status!="continued" {return Ok(true);}
        for (id,args,output) in fresh {self.seen.insert(id,(args,output));}
        self.closed=false;Ok(false)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn ticket_and_acknowledgement_ceilings_close_before_another_receipt() {
        use std::{fs,os::unix::fs::DirBuilderExt,sync::atomic::{AtomicU64,Ordering}};
        static NEXT:AtomicU64=AtomicU64::new(0);
        let directory=std::env::temp_dir().join(format!("hrns-native-ticket-limit-{}-{}",std::process::id(),NEXT.fetch_add(1,Ordering::Relaxed)));
        fs::DirBuilder::new().mode(0o700).create(&directory).unwrap();
        let store=Store::open(&directory).unwrap();
        let body=|id:&str|json!({"input":[{"type":"function_call","name":"patch","call_id":id,"arguments":"{}"},{"type":"function_call_output","call_id":id,"output":"saved"}]});
        let mut gate=Barrier::new(&store,&json!("opencode-native-v1"),1).unwrap();
        gate.ticket=127;
        store.save("native-recovery-release-128.json",&json!({"ticket":128,"action":"continue"})).unwrap();
        assert!(!gate.intercept(&store,&body("last-ticket")).unwrap());
        assert_eq!(gate.ticket,128);
        assert!(gate.intercept(&store,&body("over-ticket")).is_err());
        assert!(gate.intercept(&store,&body("last-ticket")).unwrap());
        assert!(store.load("native-recovery-129.json").unwrap().is_none());
        gate.ticket=0;gate.closed=false;
        gate.seen=(0..4095).map(|index|(format!("seed-{index}"),("args".into(),"output".into()))).collect();
        store.save("native-recovery-release-1.json",&json!({"ticket":1,"action":"continue"})).unwrap();
        assert!(!gate.intercept(&store,&body("last-ack")).unwrap());
        assert_eq!(gate.seen.len(),4096);
        assert!(gate.intercept(&store,&body("over-ack")).is_err());
        assert!(gate.closed);
        assert!(store.load("native-recovery-2.json").unwrap().is_none());
        drop(store);fs::remove_dir_all(directory).unwrap();
    }
}
