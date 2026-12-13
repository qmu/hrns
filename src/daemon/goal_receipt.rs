//! Parent-authored completion WAL: never infer completion from candidate state alone.
use super::*;
const FIELD:&str="goal_completion";
pub(super) fn binding(job:&Value)->Result<String> {
    let mut value=json!({"id":job["id"],"session":job["session"],"prompt":job["prompt"],
        "goal":job["goal"],"progress":job["goal_progress"],"request_grant":job["request_grant"],
        "token_grant":job["token_grant"],"inputs":job["input_bindings"]});
    if let Some(input)=job.get("goal_note_input") {value["goal_note_input"]=input.clone();}
    Ok(format!("{:x}",Sha256::digest(serde_json::to_vec(&value)?)))
}

fn number(value:&Value,key:&str)->Result<u64> {value[key].as_u64().context("invalid goal completion counter")}
fn claim(value:&Value)->Result<crate::goal::Claim> {
    let object=value.as_object().context("goal completion claim missing")?;
    let revision=number(value,"revision")?;
    let reason=value["reason"].as_str().context("goal completion reason missing")?;
    let lifecycle=match value["status"].as_str() {
        Some("active")=>crate::goal::Lifecycle::Active,
        Some("completed")=>crate::goal::Lifecycle::Completed,
        Some("blocked")=>crate::goal::Lifecycle::Blocked,
        Some("waiting")=>crate::goal::Lifecycle::Waiting(number(value,"wait_seconds")?),
        _=>bail!("invalid goal completion lifecycle"),
    };
    let waiting=matches!(lifecycle,crate::goal::Lifecycle::Waiting(_));
    if revision==0 || revision>1_000_000_000 || reason.len()>4096
        || object.len()!=if waiting {4} else {3}
        || !waiting && value.get("wait_seconds").is_some()
        || matches!(lifecycle,crate::goal::Lifecycle::Waiting(s) if !(1..=86400).contains(&s))
        || matches!(lifecycle,crate::goal::Lifecycle::Waiting(_)|crate::goal::Lifecycle::Blocked) && reason.trim().is_empty() {
        bail!("goal completion claim outside bounds");
    }
    Ok(crate::goal::Claim {revision,lifecycle,reason:reason.to_owned()})
}
fn known_usage(usage:&Value)->Result<Value> {
    if usage["usage_complete"]!=true || usage["estimated"]!=false || usage["unaccounted_requests"]!=0
        || usage["cumulative_token_overflow"]==true || usage["fan_usage_uncertain"]==true {
        bail!("goal completion usage uncertain");
    }
    let mut out=json!({"scope":usage["scope"],"usage_complete":true,"estimated":false,"cumulative_token_overflow":false});
    if !matches!(usage["scope"].as_str(),Some("worker_process"|"worker_process_and_fan")) {bail!("goal completion scope invalid");}
    for key in ["requests","tokens","decision_calls","decision_tokens","unaccounted_requests","terminal_token_overshoot"] {
        out[key]=json!(number(usage,key)?);
    }
    if usage["scope"]=="worker_process_and_fan" {
        for key in ["fan_requests","fan_tokens"] {out[key]=json!(number(usage,key)?);}
        if usage["fan_usage_uncertain"]!=false {bail!("goal completion fan usage unknown");}
        out["fan_usage_uncertain"]=json!(false);
    }
    Ok(out)
}
pub(super) fn validate(job:&Value)->Result<()> {
    let Some(r)=job.get(FIELD) else {return Ok(());};
    let fields=match r["version"].as_u64() {Some(1)=>14,Some(2)=>15,_=>bail!("unsupported goal completion version")};
    if r["version"]==2 && (r.get("broker_stop_reason").is_none()
        || if r["broker_budget_stopped"]==true {
            !matches!(r["broker_stop_reason"].as_str(),Some("quota_exhausted"|"admission_halted"|"admission_refused"|"provider_usage_limit"))
        } else {!r["broker_stop_reason"].is_null()}) {bail!("invalid goal completion stop reason");}
    if job.get("goal").is_none() || r.as_object().is_none_or(|o|o.len()!=fields) || r["binding_sha256"]!=binding(job)? || r["epoch"]!=job["owner_epoch"] || r["owner_pid"]!=job["owner_pid"] || r["owner_node_id"]!=job["owner_node_id"]
        || number(r,"owner_generation")?!=job["owner_generation"].as_u64().unwrap_or(0)
        || !valid_owner_epoch(r["epoch"].as_str().unwrap_or(""))
        || !valid_owner_epoch(r["policy_identity"].as_str().unwrap_or(""))
        || !(1..=u32::MAX as u64).contains(&number(r,"owner_pid")?)
        || number(r,"completed_at")?>253402300799
        || r["response"].as_str().is_none_or(|s|s.chars().count()>4096)
        || !r["broker_budget_stopped"].is_boolean() || !r["token_budget_stopped"].is_boolean()
        || r["calls"].as_array().is_none_or(|a|a.len()!=2)
        || serde_json::to_vec(r)?.len()>32768 {bail!("invalid native goal completion record");}
    claim(&r["claim"])?;known_usage(&r["usage"])?;
    for (index,key,grant) in [(0,"requests","main"),(1,"decision_calls","decision")] {
        let count=r["calls"][index].as_u64().context("invalid completion request count")?;
        if count!=number(&r["usage"],key)? || count>number(&job["request_grant"],grant)? {bail!("goal completion counts differ from reservation");}
    }
    Ok(())
}
/// The root run's spend, answer and budget stops that a completion receipt records.
pub(super) struct Finish<'a> {
    pub(super) usage:&'a Value,
    pub(super) calls:(usize,usize),
    pub(super) response:&'a str,
    pub(super) broker:Option<&'static str>,
    pub(super) token:bool,
}
/// Called only after Runtime's fenced, successful root finish receipt was checked.
pub(super) fn prepare(job:&mut Value,policy:&str,claim:&crate::goal::Claim,finish:Finish<'_>,timestamp:u64)->Result<()> {
    let Finish{usage,calls,response,broker,token}=finish;
    if job.get(FIELD).is_some() || job["status"]!="running" {bail!("goal completion already recorded or not running");}
    let usage=known_usage(usage)?;
    let binding=binding(job)?;
    job[FIELD]=json!({"version":2,"binding_sha256":binding,"epoch":job["owner_epoch"],"owner_pid":job["owner_pid"],
        "owner_generation":job["owner_generation"].as_u64().unwrap_or(0),"owner_node_id":job["owner_node_id"],"policy_identity":policy,
        "claim":claim.value(),"usage":usage,"calls":[calls.0,calls.1],"response":bounded(response),
        "broker_budget_stopped":broker.is_some(),"broker_stop_reason":broker,"token_budget_stopped":token,"completed_at":timestamp});
    validate(job)
}
pub(super) fn usage_is_known(usage:&Value)->bool {known_usage(usage).is_ok()}
/// One atomic queue transaction adopts and settles a proven completion. No tools run.
pub(super) fn observe(state:&mut Value,key:&str,config:&Config,policy:&str,timestamp:u64,recover:bool)->Result<bool> {
    let job=state["jobs"].as_array().unwrap().iter().find(|j|j["id"]==key).context("completion job missing")?;
    let Some(r)=job.get(FIELD).cloned() else {return Ok(false);};
    validate(job)?;
    let c=claim(&r["claim"])?;
    let generation=state["owner_generation"].as_u64().unwrap_or(0);
    if job["status"]!="running" || r["policy_identity"]!=policy || timestamp<number(&r,"completed_at")?
        || c.revision<=number(&job["goal_progress"],"revision")? {return Ok(false);}
    let epoch=r["epoch"].as_str().unwrap();
    if recover {
        if generation<=number(&r,"owner_generation")? {bail!("completion recovery needs a newer owner generation");}
        let node=state["recovery"]["owner_node_id"].clone();
        let job=state["jobs"].as_array_mut().unwrap().iter_mut().find(|j|j["id"]==key).unwrap();
        job["owner_pid"]=json!(std::process::id());job["owner_generation"]=json!(generation);
        if !node.is_null() {job["owner_node_id"]=node;}
    } else if !owned(job,epoch,generation) {bail!("goal completion owner differs");}
    let calls=(usize::try_from(r["calls"][0].as_u64().unwrap())?,usize::try_from(r["calls"][1].as_u64().unwrap())?);
    accounting_step(state,"request_settlement",|s|settle_requests(s,key,epoch,calls,config.daemon_max_requests))?;
    accounting_step(state,"token_settlement",|s|settle_tokens(s,key,epoch,Some(&r["usage"]),config.daemon_max_tokens,true))?;
    accounting_step(state,"usage_totals",|s|record_queue_usage(s,key,Some(&r["usage"])))?;
    let accounting_fault=state.get("accounting_fault").is_some();
    let job=state["jobs"].as_array_mut().unwrap().iter_mut().find(|j|j["id"]==key).unwrap();
    job["status"]=json!(if accounting_fault {"unknown"} else {"returned"});job["ended_at"]=r["completed_at"].clone();job["response"]=r["response"].clone();
    if r["broker_budget_stopped"]==true || r["token_budget_stopped"]==true {
        job["agent_outcome"]=json!("partial");
        job["agent_reason"]=json!(if r["broker_budget_stopped"]==true {r["broker_stop_reason"].as_str().unwrap_or("admission_refused")} else {"token_budget_exhausted"});
    }
    if !job["cancel_requested_at"].is_null() {job["cancel_outcome"]=json!("requested_too_late; returned result retained");}
    goal::settle(job,Some(&c),Some(&r["usage"]),number(&r,"completed_at")?)?;
    job["goal_progress"]["last_receipt"]["completion_sha256"]=json!(format!("{:x}",Sha256::digest(serde_json::to_vec(&r)?)));
    job["goal_progress"]["last_receipt"]["recovered"]=json!(recover);
    job["goal_progress"]["last_receipt"]["original_owner_pid"]=r["owner_pid"].clone();
    job["goal_progress"]["last_receipt"]["original_owner_generation"]=r["owner_generation"].clone();
    job["goal_progress"]["last_receipt"]["original_owner_node_id"]=r["owner_node_id"].clone();
    if accounting_fault {job["goal_progress"]["reason"]=json!("Completion retained; queue accounting fault prevents automatic continuation.");}
    job.as_object_mut().unwrap().remove(FIELD);
    Ok(true)
}

#[cfg(test)]
mod tests {
    use super::*;
    const POLICY:&str="1111111111111111111111111111111111111111111111111111111111111111";
    fn fixture()->(crate::supervisor::scoped::Directory,Queue,Config,u64) {
        let dir=crate::supervisor::scoped::Directory::new().unwrap();
        let queue=Queue::open(&dir.0.join("queue")).unwrap();let timestamp=now();
        let config=Config{max_requests:4,max_total_tokens:100,daemon_max_requests:20,daemon_max_tokens:1000,..Config::default()};
        let decision=Decision{job:Some("goal".into()),delay:1,enqueue:Some(json!({"id":"goal","prompt":"Original goal",
            "goal":{"max_iterations":3,"max_requests":6,"token_threshold":500,"deadline":timestamp+600,"iteration_seconds":60}})),archive:vec![],state:None};
        apply_decision(&queue,&dir.0,&decision,&config).unwrap();
        queue.update(|s| {s["owner_generation"]=json!(1);s["jobs"][0]["owner_generation"]=json!(1);
            s["jobs"][0]["owner_node_id"]=json!("producer");Ok(())}).unwrap();
        let timestamp=queue.load().unwrap()["jobs"][0]["goal_progress"]["last_observed_at"].as_u64().unwrap();
        (dir,queue,config,timestamp)
    }
    fn usage()->Value {json!({"scope":"worker_process","requests":2,"tokens":20,"decision_calls":0,
        "decision_tokens":0,"unaccounted_requests":0,"terminal_token_overshoot":0,"estimated":false,"usage_complete":true})}
    fn record(queue:&Queue,timestamp:u64) {
        let c=crate::goal::Claim{revision:1,lifecycle:crate::goal::Lifecycle::Waiting(5),reason:"Wait for dependency".into()};
        queue.update(|s|prepare(&mut s["jobs"][0],POLICY,&c,Finish{usage:&usage(),calls:(2,0),response:"Partial result",broker:None,token:false},timestamp)).unwrap();
    }
    #[test]
    fn stopped_completion_preserves_reason_and_accepts_legacy_record_shape() {
        let (_dir,queue,_config,t)=fixture();
        let c=crate::goal::Claim{revision:1,lifecycle:crate::goal::Lifecycle::Waiting(5),reason:"Wait".into()};
        queue.update(|s|prepare(&mut s["jobs"][0],POLICY,&c,Finish{usage:&usage(),calls:(2,0),response:"Partial",broker:Some("admission_halted"),token:false},t)).unwrap();
        let job=queue.load().unwrap()["jobs"][0].clone();
        assert_eq!(job[FIELD]["version"],2);assert_eq!(job[FIELD]["broker_stop_reason"],"admission_halted");
        let mut legacy=job.clone();legacy[FIELD]["version"]=json!(1);
        legacy[FIELD].as_object_mut().unwrap().remove("broker_stop_reason");validate(&legacy).unwrap();
        for value in [json!("private-unknown-value"),Value::Null,json!(true)] {
            let mut invalid=job.clone();invalid[FIELD]["broker_stop_reason"]=value;
            assert!(validate(&invalid).is_err());
        }
        let mut missing=job;missing[FIELD].as_object_mut().unwrap().remove("broker_stop_reason");
        assert!(validate(&missing).is_err());
    }
    #[test]
    fn provider_usage_stop_remains_partial_and_blocks_goal_readmission() {
        let (_dir,queue,config,t)=fixture();
        let c=crate::goal::Claim{revision:1,lifecycle:crate::goal::Lifecycle::Blocked,reason:"Provider usage stopped".into()};
        queue.update(|s|prepare(&mut s["jobs"][0],POLICY,&c,Finish{usage:&usage(),calls:(2,0),response:"Partial",broker:Some("provider_usage_limit"),token:false},t)).unwrap();
        queue.update(|s| {s["owner_generation"]=json!(2);s["recovery"]=json!({"owner_node_id":"observer"});
            assert!(observe(s,"goal",&config,POLICY,t+1,true)?);Ok(())}).unwrap();
        let job=queue.load().unwrap()["jobs"][0].clone();
        assert_eq!(job["agent_outcome"],"partial");
        assert_eq!(job["agent_reason"],"provider_usage_limit");
        assert_eq!(job["goal_progress"]["status"],"blocked");
        assert_eq!(job["status"],"returned");
        goal::validate_record(&job).unwrap();
    }

    #[test]
    fn durable_completion_is_adopted_once_without_replaying_or_resetting_spend() {
        let (_dir,queue,config,t)=fixture();record(&queue,t);
        let before=queue.load().unwrap();assert!(before["jobs"][0].get(FIELD).is_some());
        queue.update(|s| {s["owner_generation"]=json!(2);s["recovery"]=json!({"owner_node_id":"observer"});
            assert!(observe(s,"goal",&config,POLICY,t+20,true)?);Ok(())}).unwrap();
        let after=queue.load().unwrap();let job=&after["jobs"][0];
        assert_eq!(job["status"],"queued");assert_eq!(job["not_before"],t+5);
        assert_eq!(job["session"],before["jobs"][0]["session"]);assert_eq!(job["owner_node_id"],"observer");
        assert_eq!(job["usage"]["requests"],2);assert_eq!(job["usage"]["tokens"],20);
        assert_eq!(job["goal_progress"]["iterations"],1);assert_eq!(job["goal_progress"]["revision"],1);
        assert_eq!(job["goal_progress"]["last_receipt"]["recovered"],true);
        assert_eq!(job["goal_progress"]["last_receipt"]["original_owner_node_id"],"producer");
        assert_eq!(after["request_budget"]["refunded"],2);assert_eq!(after["request_budget"]["settled_calls"],2);
        assert_eq!(after["token_budget"]["settled_tokens"],20);assert_eq!(after["usage_totals"]["recorded_jobs"],1);
        assert!(job.get(FIELD).is_none());
        queue.update(|s| {assert!(!observe(s,"goal",&config,POLICY,t+21,true)?);Ok(())}).unwrap();
        assert_eq!(queue.load().unwrap(),after);
    }
    #[test]
    fn missing_changed_stale_or_forged_receipts_never_grant_reentry() {
        let (_dir,queue,config,t)=fixture();let mut absent=queue.load().unwrap();
        assert!(!observe(&mut absent,"goal",&config,POLICY,t,true).unwrap());record(&queue,t);
        let before=queue.load().unwrap();let mut changed=before.clone();changed["owner_generation"]=json!(2);
        let snapshot=changed.clone();assert!(!observe(&mut changed,"goal",&config,&"2".repeat(64),t+1,true).unwrap());assert_eq!(changed,snapshot);
        assert!(!observe(&mut changed,"goal",&config,POLICY,t-1,true).unwrap());
        for (key,value) in [("epoch",json!("0".repeat(64))),("calls",json!([1,0])),("owner_generation",json!(9))] {
            let mut bad=before.clone();bad["jobs"][0][FIELD][key]=value;assert!(validate(&bad["jobs"][0]).is_err());
        }
        for field in ["prompt","goal","goal_progress","request_grant"] {
            let mut changed=before.clone();
            changed["jobs"][0][field]=match field {
                "prompt"=>json!("Another goal"),"goal"=>{let mut g=changed["jobs"][0][field].clone();g["max_requests"]=json!(7);g},
                "goal_progress"=>{let mut g=changed["jobs"][0][field].clone();g["revision"]=json!(1);g},
                _=>json!({"main":5,"decision":0})};
            assert!(validate(&changed["jobs"][0]).is_err());
        }
        let c=crate::goal::Claim{revision:1,lifecycle:crate::goal::Lifecycle::Active,reason:"Still working".into()};
        let mut bad_usage=usage();bad_usage["estimated"]=json!(true);
        assert!(!usage_is_known(&bad_usage));let mut job=absent["jobs"][0].clone();
        assert!(prepare(&mut job,POLICY,&c,Finish{usage:&bad_usage,calls:(2,0),response:"Unknown spend",broker:None,token:false},t).is_err());
        assert!(job.get(FIELD).is_none());
    }
    #[test]
    fn accounting_fault_preserves_completion_but_never_queues_more_work() {
        let (_dir,queue,config,t)=fixture();record(&queue,t);
        queue.update(|s| {s["usage_totals"]=json!({"version":1,"recorded_jobs":0,"unreported_jobs":0,
            "incomplete_jobs":0,"requests":0,"tokens":u64::MAX,"unaccounted_requests":0,"estimated":false,"historical_unknown":false});
            assert!(observe(s,"goal",&config,POLICY,t,false)?);Ok(())}).unwrap();
        let after=queue.load().unwrap();assert_eq!(after["accounting_fault"]["scope"],"usage_totals");
        assert_eq!(after["jobs"][0]["status"],"unknown");assert_eq!(after["jobs"][0]["goal_progress"]["status"],"unknown");
        assert_eq!(after["jobs"][0]["usage"]["tokens"],20);
        assert!(after["jobs"][0]["goal_progress"]["last_receipt"]["completion_sha256"].is_string());
    }
}
