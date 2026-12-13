//! Native queue admission and settlement for one continuing goal.
use super::*;
const POLICY: &str = include_str!("../../examples/goal.lua");
pub(crate) fn policy_source() -> &'static str { POLICY }
fn n(value:&Value,key:&str)->Result<u64> {value[key].as_u64().context("invalid native goal counter")}
fn spec(value:&Value)->Result<()> {
    let object=value.as_object().context("goal limits must be an object")?;
    if object.len()!=5 || n(value,"max_iterations")?==0 || n(value,"max_iterations")?>4096
        || !(1..=1_000_000).contains(&n(value,"max_requests")?)
        || !(1..=1_000_000_000).contains(&n(value,"token_threshold")?)
        || !(31..=3600).contains(&n(value,"iteration_seconds")?)
        || !(1..=253402300799).contains(&n(value,"deadline")?) {bail!("native goal limits outside bounds");}
    Ok(())
}
fn spent_requests(usage:&Value)->Result<u64> {n(usage,"requests")?.checked_add(n(usage,"decision_calls")?).context("goal request count overflow")}
fn empty_usage()->Value {json!({"scope":"worker_process","requests":0,"tokens":0,"decision_calls":0,
    "decision_tokens":0,"unaccounted_requests":0,"terminal_token_overshoot":0,"estimated":false,"usage_complete":true})}
pub(super) fn validate_new(value:&Value,timestamp:u64)->Result<()> {
    spec(value)?;
    if n(value,"deadline")?<=timestamp.saturating_add(30) || n(value,"deadline")?>timestamp.saturating_add(30*86400) {
        bail!("goal deadline must leave over 30 seconds and be within 30 days");
    }
    Ok(())
}
pub(super) fn initialize(job:&mut Value) {
    job["goal_progress"]=json!({"version":1,"iterations":0,"revision":0,"status":"active",
        "reason":"Initial goal admitted.","last_observed_at":now(),"usage":empty_usage()});
}
pub(super) fn validate_record(job:&Value)->Result<()> {
    goal_notes::validate(job)?;
    if job.get("goal").is_none() {
        if job.get("goal_progress").is_some() {bail!("goal state without limits");}
        return Ok(());
    }
    spec(&job["goal"])?;
    if ["pipeline_start","pipeline_resume","harness_start","harness_resume","repair_start"].iter().any(|k|job.get(*k).is_some()) {
        bail!("goal cannot select a typed pipeline or harness action");
    }
    let p=&job["goal_progress"];
    if p.as_object().is_none_or(|o|o.keys().any(|k|!matches!(k.as_str(),"version"|"iterations"|"revision"|"status"|"reason"|"last_observed_at"|"usage"|"last_receipt"))) {bail!("unknown goal progress field");}
    if job.get("goal_iteration_deadline").is_some_and(|v|v.as_u64().is_none_or(|d|d>job["goal"]["deadline"].as_u64().unwrap())) {bail!("invalid goal iteration deadline");}
    if p["version"]!=1 || n(p,"iterations")?>n(&job["goal"],"max_iterations")?
        || n(p,"revision")?>1_000_000_000 || n(p,"last_observed_at")?>253402300799
        || p["reason"].as_str().is_none_or(|s|s.len()>4096)
        || !matches!(p["status"].as_str(),Some("active"|"waiting"|"claimed_completed"|"blocked"|"stopped"|"unknown"))
        || job["status"]=="queued" && !matches!(p["status"].as_str(),Some("active"|"waiting")) {
        bail!("invalid persisted native goal state");
    }
    let u=&p["usage"];
    if !validation::valid_usage(u) {bail!("invalid goal usage");}
    if let Some(receipt)=p.get("last_receipt")
        && (!valid_owner_epoch(receipt["epoch"].as_str().unwrap_or("")) || !receipt["revision"].is_u64()
            || serde_json::to_vec(receipt)?.len()>8192) {bail!("invalid goal iteration receipt");}
    Ok(())
}
fn stop(job:&mut Value,reason:&str,timestamp:u64) {
    job["status"]=json!("returned");job["ended_at"]=json!(timestamp);
    job["goal_progress"]["status"]=json!("stopped");job["goal_progress"]["reason"]=json!(reason);
    job["response"]=json!(format!("Goal incomplete; native owner stopped: {reason}"));
}
/// Shrink the next provider grants to the original goal's remaining allowance.
pub(super) fn grants(job:&mut Value,config:&Config,timestamp:u64)->Result<Option<(u64,u64,u64)>> {
    if job.get("goal").is_none() {return Ok(Some((config.max_requests as u64,
        config.elastic.pointer("/decision/max_calls").and_then(Value::as_u64).unwrap_or(0),config.max_total_tokens as u64)));}
    validate_record(job)?;
    let s=&job["goal"];let p=&job["goal_progress"];
    let reason=if timestamp<n(p,"last_observed_at")? {Some("clock moved backwards")}
        else if timestamp.saturating_add(30)>=n(s,"deadline")? {Some("goal deadline")}
        else if n(p,"iterations")?>=n(s,"max_iterations")? {Some("iteration limit")}
        else if spent_requests(&p["usage"])?>=n(s,"max_requests")? {Some("request limit")}
        else if n(&p["usage"],"tokens")?>=n(s,"token_threshold")? {Some("token threshold")}
        else if p["usage"]["usage_complete"]!=true || p["usage"]["estimated"]!=false || n(&p["usage"],"unaccounted_requests")?!=0 {Some("usage uncertain")}
        else {None};
    if let Some(reason)=reason {stop(job,reason,timestamp);return Ok(None);}
    let requests=n(s,"max_requests")?-spent_requests(&p["usage"])?;
    let decision=config.elastic.pointer("/decision/max_calls").and_then(Value::as_u64).unwrap_or(0).min(requests.saturating_sub(1));
    let main=(config.max_requests as u64).min(requests-decision);
    let tokens=(config.max_total_tokens as u64).min(n(s,"token_threshold")?-n(&p["usage"],"tokens")?);
    Ok(Some((main,decision,tokens)))
}
pub(super) fn claim(job:&mut Value,timestamp:u64)->Result<()> {
    if job.get("goal").is_none() {return Ok(());}
    goal_notes::claim(job)?;
    job["goal_progress"]["iterations"]=json!(n(&job["goal_progress"],"iterations")?.checked_add(1).context("goal iterations overflow")?);
    job["goal_iteration_deadline"]=json!(timestamp.saturating_add(n(&job["goal"],"iteration_seconds")?).min(n(&job["goal"],"deadline")?));
    // A new epoch has its own settlement. The preceding receipt stays in goal_progress.
    for key in ["request_settlement","token_settlement","ended_at","error","agent_outcome","agent_reason","cancel_outcome"] {job.as_object_mut().unwrap().remove(key);}
    Ok(())
}
fn aggregate(previous:&Value,current:&Value)->Result<Value> {
    let mut sum=empty_usage();
    for key in ["requests","tokens","decision_calls","decision_tokens","unaccounted_requests","terminal_token_overshoot"] {
        sum[key]=json!(n(previous,key)?.checked_add(n(current,key)?).context("goal usage overflow")?);
    }
    sum["estimated"]=json!(previous["estimated"]==true || current["estimated"]==true);
    sum["usage_complete"]=json!(previous["usage_complete"]==true && current["usage_complete"]==true);
    if previous["scope"]=="worker_process_and_fan" || current["scope"]=="worker_process_and_fan" {
        sum["scope"]=json!("worker_process_and_fan");
        for key in ["fan_requests","fan_tokens"] {sum[key]=json!(previous[key].as_u64().unwrap_or(0).checked_add(current[key].as_u64().unwrap_or(0)).context("goal fan usage overflow")?);}
        sum["fan_usage_uncertain"]=json!(previous["fan_usage_uncertain"]==true || current["fan_usage_uncertain"]==true);
    }
    Ok(sum)
}
/// Called in the same fenced queue transaction as native request/token settlement.
pub(super) fn settle(job:&mut Value,claim:Option<&crate::goal::Claim>,usage:Option<&Value>,timestamp:u64)->Result<()> {
    if job.get("goal").is_none() {return Ok(());}
    let clock_backwards=timestamp<n(&job["goal_progress"],"last_observed_at")?;
    let epoch=job["owner_epoch"].as_str().context("goal epoch missing")?.to_owned();
    if job["goal_progress"]["last_receipt"]["epoch"]==epoch {bail!("goal iteration already observed");}
    let current=usage.cloned().unwrap_or_else(|| {let mut u=empty_usage();u["usage_complete"]=json!(false);u["estimated"]=json!(true);u});
    let total=match aggregate(&job["goal_progress"]["usage"],&current) {
        Ok(value)=>value,
        Err(_)=>{let mut value=empty_usage();value["requests"]=json!(u64::MAX);value["tokens"]=json!(u64::MAX);
            value["usage_complete"]=json!(false);value["estimated"]=json!(true);value},
    };
    job["goal_progress"]["usage"]=total.clone();job["usage"]=total;
    job["goal_progress"]["last_observed_at"]=json!(timestamp);
    let revision=claim.map(|c|c.revision).unwrap_or(n(&job["goal_progress"],"revision")?);
    job["goal_progress"]["last_receipt"]=json!({"epoch":epoch,"revision":revision,
        "request_settlement":job["request_settlement"],"token_settlement":job["token_settlement"]});
    if clock_backwards || job["status"]!="returned" || claim.is_none() || current["usage_complete"]!=true || current["estimated"]!=false
        || n(&current,"unaccounted_requests")?!=0 || job["usage"]["usage_complete"]!=true || current["cumulative_token_overflow"]==true {
        job["status"]=json!("unknown");job["effects_may_have_occurred"]=json!(true);
        job["goal_progress"]["status"]=json!("unknown");job["goal_progress"]["reason"]=json!("No complete matching goal/usage receipt; no automatic continuation.");return Ok(());
    }
    goal_notes::acknowledge(job)?;
    let c=claim.unwrap().value();job["goal_progress"]["revision"]=json!(revision);
    job["goal_progress"]["reason"]=c["reason"].clone();
    if goal_notes::pending(job) && c["status"]!="blocked" {
        if job.get("cancel_requested_at").is_some() {stop(job,"cancel requested with pending information",timestamp);return Ok(());}
        job["status"]=json!("queued");job["not_before"]=json!(timestamp);
        job["goal_progress"]["status"]=json!("active");job["goal_progress"]["reason"]=json!("Additional parent information is pending.");
        return Ok(());
    }
    match c["status"].as_str() {
        Some("completed")=>job["goal_progress"]["status"]=json!("claimed_completed"),
        Some("blocked")=>job["goal_progress"]["status"]=json!("blocked"),
        Some("active"|"waiting")=>{
            if job.get("cancel_requested_at").is_some() {stop(job,"cancel requested",timestamp);return Ok(());}
            let deadline=n(&job["goal"],"deadline")?;
            if timestamp>=deadline {stop(job,"goal deadline",timestamp);return Ok(());}
            // A wait is a wake-up preference, not permission to abandon or extend the goal.
            // Earlier parent notes may still wake it within the unchanged original grant.
            let due=if c["status"]=="waiting" {timestamp.checked_add(n(&c,"wait_seconds")?).context("goal wait overflow")?.min(deadline)} else {timestamp};
            job["status"]=json!("queued");job["not_before"]=json!(due);job["goal_progress"]["status"]=c["status"].clone();
        },
        _=>bail!("invalid native goal claim"),
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    fn job()->Value {
        let mut j=json!({"id":"goal","prompt":"Original goal","status":"queued","goal":{
            "max_iterations":3,"max_requests":4,"token_threshold":100,"iteration_seconds":60,"deadline":now()+600}});
        initialize(&mut j);j
    }
    fn usage(requests:u64,tokens:u64)->Value {let mut u=empty_usage();u["requests"]=json!(requests);u["tokens"]=json!(tokens);u}
    fn returned(job:&mut Value) {
        job["status"]=json!("returned");job["owner_epoch"]=json!(owner_epoch().unwrap());
        job["request_settlement"]=json!({"main_calls":1});job["token_settlement"]=json!({"tokens":10});
    }
    fn claim_value(revision:u64,lifecycle:crate::goal::Lifecycle)->crate::goal::Claim {
        crate::goal::Claim {revision,lifecycle,reason:"Observed partial result.".into()}
    }
    #[test]
    fn late_information_prevents_stale_completion_and_preserves_total_budget() {
        let mut j=job();let objective=j["prompt"].clone();let limits=j["goal"].clone();
        claim(&mut j,now()).unwrap();j["status"]=json!("running");
        goal_notes::post(&mut j,&json!({"id":"new-fact","text":"The dependency changed."}),now()).unwrap();
        returned(&mut j);
        settle(&mut j,Some(&claim_value(1,crate::goal::Lifecycle::Completed)),Some(&usage(1,20)),now()).unwrap();
        assert_eq!(j["status"],"queued");assert_eq!(j["goal_notes_delivered"],0);
        claim(&mut j,now()).unwrap();
        assert!(goal_notes::prompt(&j).unwrap().unwrap().contains("The dependency changed."));
        returned(&mut j);
        settle(&mut j,Some(&claim_value(2,crate::goal::Lifecycle::Completed)),Some(&usage(1,30)),now()).unwrap();
        assert_eq!(j["goal_progress"]["status"],"claimed_completed");
        assert_eq!(j["goal_notes_delivered"],1);assert_eq!(j["usage"]["tokens"],50);
        assert_eq!(j["prompt"],objective);assert_eq!(j["goal"],limits);
    }
    #[test]
    fn cancelled_goal_does_not_claim_unread_information_handled() {
        let mut j=job();claim(&mut j,now()).unwrap();j["status"]=json!("running");
        goal_notes::post(&mut j,&json!({"id":"late","text":"Unseen fact"}),now()).unwrap();
        j["cancel_requested_at"]=json!(now());returned(&mut j);
        settle(&mut j,Some(&claim_value(1,crate::goal::Lifecycle::Completed)),Some(&usage(1,20)),now()).unwrap();
        assert_eq!(j["goal_progress"]["status"],"stopped");assert!(goal_notes::pending(&j));
    }
    #[test]
    fn goal_reentry_preserves_original_allowance_and_observes_wait_once() {
        let mut j=job();let mut config=Config::default();config.max_requests=3;config.max_total_tokens=80;
        assert_eq!(grants(&mut j,&config,now()).unwrap(),Some((3,0,80)));
        claim(&mut j,now()).unwrap();returned(&mut j);
        settle(&mut j,Some(&claim_value(1,crate::goal::Lifecycle::Waiting(5))),Some(&usage(2,60)),now()).unwrap();
        assert_eq!(j["status"],"queued");assert!(!due(&j,now()+3));assert!(due(&j,now()+6));
        assert_eq!(j["usage"]["requests"],2);assert_eq!(j["goal_progress"]["revision"],1);
        assert!(settle(&mut j,Some(&claim_value(1,crate::goal::Lifecycle::Active)),Some(&usage(2,60)),now()).is_err());
        assert_eq!(grants(&mut j,&config,now()).unwrap(),Some((2,0,40)));
        claim(&mut j,now()).unwrap();returned(&mut j);
        settle(&mut j,Some(&claim_value(2,crate::goal::Lifecycle::Completed)),Some(&usage(1,20)),now()).unwrap();
        assert_eq!(j["status"],"returned");assert_eq!(j["goal_progress"]["status"],"claimed_completed");
        assert_eq!(j["usage"]["tokens"],80);assert_eq!(j["goal_progress"]["iterations"],2);
    }
    #[test]
    fn unknown_spend_never_admits_another_iteration_and_expiry_never_calls_model() {
        let mut j=job();claim(&mut j,now()).unwrap();returned(&mut j);
        let mut uncertain=usage(1,20);uncertain["estimated"]=json!(true);
        settle(&mut j,Some(&claim_value(1,crate::goal::Lifecycle::Active)),Some(&uncertain),now()).unwrap();
        assert_eq!(j["status"],"unknown");assert_eq!(j["goal_progress"]["status"],"unknown");
        let mut j=job();let expired=j["goal"]["deadline"].as_u64().unwrap();
        assert!(grants(&mut j,&Config::default(),expired).unwrap().is_none());
        assert_eq!(j["goal_progress"]["iterations"],0);assert_eq!(j["goal_progress"]["status"],"stopped");
        let mut j=job();claim(&mut j,now()).unwrap();returned(&mut j);
        let before=j["goal_progress"]["last_observed_at"].as_u64().unwrap()-1;
        settle(&mut j,Some(&claim_value(1,crate::goal::Lifecycle::Active)),Some(&usage(1,20)),before).unwrap();
        assert_eq!(j["status"],"unknown");
    }
    #[test]
    fn long_wait_keeps_deadline_and_can_wake_on_earlier_information() {
        for seconds in [5,600,86400] {
            let mut j=job();let t=j["goal_progress"]["last_observed_at"].as_u64().unwrap();j["goal"]["deadline"]=json!(t+600);
            let limits=j["goal"].clone();let objective=j["prompt"].clone();
            claim(&mut j,t).unwrap();returned(&mut j);
            settle(&mut j,Some(&claim_value(1,crate::goal::Lifecycle::Waiting(seconds))),Some(&usage(1,20)),t).unwrap();
            assert_eq!(j["status"],"queued");assert_eq!(j["goal_progress"]["status"],"waiting");
            assert_eq!(j["not_before"],t+seconds.min(600));
            assert_eq!(j["goal"],limits);assert_eq!(j["prompt"],objective);
            assert!(!due(&j,t+1));
            goal_notes::post(&mut j,&json!({"id":"ready","text":"New work arrived."}),t+2).unwrap();
            assert!(due(&j,t+2));assert_eq!(j["goal_progress"]["status"],"active");
            assert_eq!(grants(&mut j,&Config::default(),t+2).unwrap(),Some((3,0,80)));
            assert_eq!(j["goal"],limits);assert_eq!(j["goal_progress"]["iterations"],1);
        }
    }
    #[test]
    fn long_wait_cannot_extend_expired_grants_or_resume_unknown_or_cancelled_work() {
        let mut j=job();let t=j["goal_progress"]["last_observed_at"].as_u64().unwrap();j["goal"]["deadline"]=json!(t+600);
        claim(&mut j,t).unwrap();returned(&mut j);
        settle(&mut j,Some(&claim_value(1,crate::goal::Lifecycle::Waiting(86400))),Some(&usage(1,20)),t).unwrap();
        assert!(grants(&mut j,&Config::default(),t+600).unwrap().is_none());
        assert_eq!(j["goal_progress"]["status"],"stopped");assert_eq!(j["goal_progress"]["iterations"],1);
        assert_eq!(j["goal_progress"]["reason"],"goal deadline");
        let mut expired=job();let end=expired["goal"]["deadline"].as_u64().unwrap();
        claim(&mut expired,end-600).unwrap();returned(&mut expired);
        settle(&mut expired,Some(&claim_value(1,crate::goal::Lifecycle::Waiting(86400))),Some(&usage(1,20)),end).unwrap();
        assert_eq!(expired["goal_progress"]["status"],"stopped");
        assert_eq!(expired["goal_progress"]["reason"],"goal deadline");
        for cancelled in [false,true] {
            let mut j=job();let t=j["goal_progress"]["last_observed_at"].as_u64().unwrap();claim(&mut j,t).unwrap();returned(&mut j);
            let mut u=usage(1,20);
            if cancelled {j["cancel_requested_at"]=json!(t);} else {u["estimated"]=json!(true);}
            settle(&mut j,Some(&claim_value(1,crate::goal::Lifecycle::Waiting(86400))),Some(&u),t).unwrap();
            assert_eq!(j["goal_progress"]["status"],if cancelled {"stopped"} else {"unknown"});
            assert!(goal_notes::post(&mut j,&json!({"id":"ready","text":"Unseen"}),t+1).is_err());
        }
    }
    #[test]
    fn decision_and_fan_spend_are_within_the_same_goal_request_limit() {
        let mut j=job();let mut config=Config::default();config.max_requests=10;
        config.elastic=json!({"decision":{"max_calls":3}});
        assert_eq!(grants(&mut j,&config,now()).unwrap().unwrap().0,1);
        j["goal_progress"]["usage"]["requests"]=json!(2);
        j["goal_progress"]["usage"]["decision_calls"]=json!(1);
        assert_eq!(grants(&mut j,&config,now()).unwrap().map(|(a,b,_)|(a,b)),Some((1,0)));
        j["goal_progress"]["usage"]["requests"]=json!(3);
        assert!(grants(&mut j,&config,now()).unwrap().is_none());
        assert_eq!(j["goal_progress"]["status"],"stopped");
    }
    #[test]
    fn persisted_goal_fan_usage_must_not_bypass_job_usage_validation() {
        let mut original=job();
        original["goal_progress"]["usage"]=json!({"scope":"worker_process_and_fan","requests":2,"tokens":40,
            "decision_calls":0,"decision_tokens":0,"unaccounted_requests":0,"terminal_token_overshoot":0,
            "estimated":false,"usage_complete":true,"fan_requests":1,"fan_tokens":20,"fan_usage_uncertain":false});
        assert!(validate_record(&original).is_ok());
        for (key,value) in [("fan_requests",json!(3)),("fan_tokens",json!(41)),
            ("fan_requests",Value::Null),("fan_tokens",json!(-1)),
            ("fan_usage_uncertain",Value::Null),("fan_usage_uncertain",json!(true))] {
            let mut damaged=original.clone();damaged["goal_progress"]["usage"][key]=value;
            assert!(validate_record(&damaged).is_err(),"accepted invalid cumulative {key}");
            assert!(grants(&mut damaged,&Config::default(),now()).is_err(),"admitted invalid cumulative {key}");
        }
        let mut uncertain=original.clone();
        uncertain["goal_progress"]["usage"]["estimated"]=json!(true);
        uncertain["goal_progress"]["usage"]["usage_complete"]=json!(false);
        uncertain["goal_progress"]["usage"]["fan_usage_uncertain"]=json!(true);
        assert!(validate_record(&uncertain).is_ok());
        assert!(grants(&mut uncertain,&Config::default(),now()).unwrap().is_none());
        assert_eq!(uncertain["goal_progress"]["reason"],"usage uncertain");
    }
    #[test]
    fn settled_fan_spend_survives_goal_roundtrip_and_later_plain_iteration() {
        let mut j=job();let limits=j["goal"].clone();let objective=j["prompt"].clone();
        let mut scoped=usage(2,40);scoped["scope"]=json!("worker_process_and_fan");
        scoped["fan_requests"]=json!(1);scoped["fan_tokens"]=json!(20);scoped["fan_usage_uncertain"]=json!(false);
        claim(&mut j,now()).unwrap();returned(&mut j);
        settle(&mut j,Some(&claim_value(1,crate::goal::Lifecycle::Waiting(5))),Some(&scoped),now()).unwrap();
        let mut j:Value=serde_json::from_slice(&serde_json::to_vec(&j).unwrap()).unwrap();
        validate_record(&j).unwrap();assert_eq!(grants(&mut j,&Config::default(),now()).unwrap(),Some((2,0,60)));
        claim(&mut j,now()).unwrap();returned(&mut j);
        settle(&mut j,Some(&claim_value(2,crate::goal::Lifecycle::Active)),Some(&usage(1,20)),now()).unwrap();
        validate_record(&j).unwrap();assert_eq!(grants(&mut j,&Config::default(),now()).unwrap(),Some((1,0,40)));
        assert_eq!(j["goal_progress"]["usage"]["fan_requests"],1);assert_eq!(j["goal_progress"]["usage"]["fan_tokens"],20);
        assert_eq!(j["goal_progress"]["usage"]["requests"],3);assert_eq!(j["goal_progress"]["usage"]["tokens"],60);
        assert_eq!(j["goal"],limits);assert_eq!(j["prompt"],objective);
    }

}
