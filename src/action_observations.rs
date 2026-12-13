//! Private, bounded observations. Historical facts are never replay authority.
use super::{Context, Result, fields};
use crate::confined::Confined;
use serde_json::{Value, json};
use std::io::Read;

const FILE: &str = "native-action-observations.record";
const LIMIT: usize = 8192;

fn validate(store: &Value, record: &Value) -> Result<()> {
    fields(store,&["version","journal_id","observations"])?;
    if store["version"]!=1 || store["journal_id"]!=record["journal_id"] {
        bail!("action observation journal identity mismatch");
    }
    let rows=store["observations"].as_array().context("invalid action observations")?;
    if rows.len()>32 {bail!("action observations exceed bound");}
    let mut previous=0;
    for row in rows {
        fields(row,&["sequence","observer_sequence","state","http_status","sha256","bytes","operation_match","policy_fingerprint"])?;
        let sequence=row["sequence"].as_u64().context("invalid observed operation sequence")?;
        let intent=record["write_intents"].as_array().and_then(|rows|
            rows.iter().find(|intent|intent["sequence"]==sequence)).context("observation intent missing")?;
        let observer=row["observer_sequence"].as_u64().context("invalid observer sequence")?;
        if sequence<=previous || observer<=sequence || observer>record["sequence"].as_u64().unwrap_or(0)
            || !row["http_status"].as_u64().is_some_and(|n|(100..600).contains(&n))
            || !matches!(row["state"].as_str(),Some("observed_applied"|"conflict"|"unknown"))
            || row["bytes"].as_u64().is_none_or(|n|n>16*1024*1024)
            || !row["operation_match"].is_boolean() {
            bail!("invalid action observation");
        }
        for key in ["policy_fingerprint","sha256"] {
            if key=="sha256" && row[key].is_null() {continue;}
            if !row[key].as_str().is_some_and(|s|s.len()==64 && s.bytes().all(|b|
                b.is_ascii_digit() || (b'a'..=b'f').contains(&b))) {bail!("invalid observation hash");}
        }
        if row["state"]=="observed_applied" && (row["http_status"]!=200 || row["operation_match"]!=true
            || row["sha256"]!=intent["write_intent"]["payload_sha256"]
            || row["bytes"]!=intent["write_intent"]["payload_bytes"]) {
            bail!("applied observation lacks matching evidence");
        }
        if row["state"]=="conflict" && row["http_status"]!=200 {bail!("invalid conflict observation");}
        previous=sequence;
    }
    Ok(())
}

pub(super) fn load(journal: &Confined, record: &Value) -> Result<Value> {
    let store=match journal.private_file(FILE,libc::O_RDONLY) {
        Ok(file)=>{
            let mut bytes=Vec::new();file.take(LIMIT as u64+1).read_to_end(&mut bytes)?;
            if bytes.len()>LIMIT {bail!("action observation journal exceeds bound");}
            crate::controller::json::parse(&bytes)?
        },
        Err(error) if error.kind()==std::io::ErrorKind::NotFound=>
            json!({"version":1,"journal_id":record["journal_id"],"observations":[]}),
        Err(error)=>return Err(error.into()),
    };
    validate(&store,record)?;
    Ok(store)
}

pub(super) fn commit(journal: &Confined, store: &Value, record: &Value, observation: Value) -> Result<Value> {
    let mut next=store.clone();
    let rows=next["observations"].as_array_mut().context("invalid action observations")?;
    if let Some(existing)=rows.iter_mut().find(|row|row["sequence"]==observation["sequence"]) {
        if existing["observer_sequence"].as_u64()>=observation["observer_sequence"].as_u64() {
            bail!("stale observation cannot replace newer evidence");
        }
        *existing=observation;
    } else {
        if rows.len()>=32 {bail!("action observation history full; no evidence evicted");}
        rows.push(observation);
    }
    rows.sort_by_key(|row|row["sequence"].as_u64().unwrap_or(0));
    validate(&next,record)?;
    let bytes=serde_json::to_vec(&next)?;
    if bytes.len()>LIMIT {bail!("action observation journal exceeds bound");}
    journal.write_private(FILE,&bytes)?;
    Ok(next)
}

#[cfg(test)]
mod tests {
    use super::*;
    fn fixtures() -> (Value,Value) {
        (json!({"journal_id":"a".repeat(32),"sequence":3,"write_intents":[{
            "sequence":1,"write_intent":{"payload_sha256":"b".repeat(64),"payload_bytes":3}}]}),
         json!({"sequence":1,"observer_sequence":2,"state":"observed_applied","http_status":200,
            "sha256":"b".repeat(64),"bytes":3,"operation_match":true,"policy_fingerprint":"c".repeat(64)}))
    }
    #[test]
    fn applied_observations_require_private_intent_and_valid_identity() {
        let (record,observation)=fixtures();
        let store=json!({"version":1,"journal_id":record["journal_id"],"observations":[observation]});
        validate(&store,&record).unwrap();
        for (key,bad) in [("sha256",json!("d".repeat(64))),("bytes",json!(4)),
            ("operation_match",json!(false)),("observer_sequence",json!(1)),
            ("observer_sequence",json!(4)),("http_status",json!(404)),("sequence",json!(9)),
            ("policy_fingerprint",json!("bad")),("extra",json!(true))] {
            let mut changed=store.clone();changed["observations"][0][key]=bad;
            assert!(validate(&changed,&record).is_err(),"{key}");
        }
        let mut foreign=store;foreign["journal_id"]=json!("d".repeat(32));
        assert!(validate(&foreign,&record).is_err());
    }
    #[test]
    fn private_commit_survives_reload_and_newer_negative_evidence_replaces_success() {
        let root=crate::supervisor::scoped::Directory::new().unwrap();
        let journal=Confined::private_state(&root.0).unwrap();
        let (record,mut observation)=fixtures();
        let empty=load(&journal,&record).unwrap();
        let first=commit(&journal,&empty,&record,observation.clone()).unwrap();
        assert_eq!(load(&journal,&record).unwrap(),first);
        assert!(commit(&journal,&first,&record,observation.clone()).is_err());
        assert_eq!(load(&journal,&record).unwrap(),first);
        observation["observer_sequence"]=json!(3);observation["state"]=json!("unknown");
        observation["http_status"]=json!(404);observation["sha256"]=Value::Null;
        observation["bytes"]=json!(0);observation["operation_match"]=json!(false);
        let next=commit(&journal,&first,&record,observation).unwrap();
        assert_eq!(load(&journal,&record).unwrap(),next);
        assert_eq!(next["observations"][0]["state"],"unknown");
    }
}
