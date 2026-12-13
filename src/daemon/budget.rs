//! Shared request and token accounting.
use super::*;

pub(super) fn request_budget(state: &Value, limit: usize) -> Result<Value> {
    let Some(previous) = state.get("request_budget") else {
        let legacy = state["archived_jobs"].as_u64().unwrap_or(0)>0
            || state["jobs"].as_array().unwrap().iter().any(|job|job["status"]!="queued");
        if legacy && limit!=0 {bail!("cannot bound historical unreserved requests; use a fresh queue");}
        return Ok(json!({"version":2,"limit":limit,"reserved":0,"granted":0,"refunded":0,"settled_calls":0,"legacy_unreserved":legacy,
            "semantics":"whole_invocation_grants_native_returned_unused_refund"}));
    };
    let old = previous["limit"].as_u64().context("invalid persisted daemon request limit")?;
    if !matches!(previous["version"].as_u64(),Some(1|2)) || !previous["reserved"].is_u64() || !previous["legacy_unreserved"].is_boolean() {
        bail!("invalid persisted daemon request budget");
    }
    if old!=0 && (limit==0 || limit as u64>old) {bail!("daemon request ceiling cannot be increased or disabled");}
    if previous["legacy_unreserved"]==true && limit!=0 {bail!("historical unreserved requests cannot acquire a lifetime ceiling");}
    let mut next=previous.clone();next["limit"]=json!(limit);
    if previous["version"]==1 {
        // Old completed/archived jobs have no native settlement receipt. Preserve
        // every old reservation, never infer a refund from their response text.
        next["version"]=json!(2);next["granted"]=previous["reserved"].clone();
        next["refunded"]=json!(0);next["settled_calls"]=json!(0);
        next["semantics"]=json!("whole_invocation_grants_native_returned_unused_refund");
    }
    let reserved=next["reserved"].as_u64().unwrap();
    let granted=next["granted"].as_u64().context("invalid granted count")?;
    let refunded=next["refunded"].as_u64().context("invalid refunded count")?;
    let settled=next["settled_calls"].as_u64().context("invalid settled call count")?;
    if reserved.checked_add(refunded)!=Some(granted) || settled>reserved {bail!("inconsistent daemon request ledger");}
    Ok(next)
}

// This fault is durable queue state, never model or Lua policy state. Once a
// cumulative count cannot be represented, no new claim may infer spare capacity.
pub(super) fn accounting_fault(state:&mut Value,scope:&str) {
    if state.get("accounting_fault").is_none() {
        state["accounting_fault"]=json!({"version":1,"kind":"counter_overflow","scope":scope});
    }
    for key in ["request_budget","token_budget"] {
        if state[key].is_object() {state[key]["status"]=json!("accounting_blocked");}
    }
    if scope=="usage_totals" && state["usage_totals"].is_object() {
        state["usage_totals"]["historical_unknown"]=json!(true);
    }
}
pub(super) fn claim_add(state:&mut Value,a:u64,b:u64,scope:&str)->Option<u64> {
    let total=a.checked_add(b);
    if total.is_none() {accounting_fault(state,scope);}
    total
}
pub(super) fn accounting_step(state:&mut Value,scope:&str,step:impl FnOnce(&mut Value)->Result<()>)->Result<()> {
    // These steps publish their local ledger copies only after all checked
    // arithmetic succeeds. Preserve old counters plus the fault on overflow.
    match step(state) {
        Ok(())=>Ok(()),
        Err(error) if matches!(error.to_string().as_str(),
            "used count overflow"|"grant overflow"|"refund count overflow"|"settled count overflow"|
            "token overshoot overflow"|"token grant overshoot overflow"|"token refund overflow"|
            "settled token count overflow"|"token overshoot count overflow"|"queue usage total overflow")=>{
                accounting_fault(state,scope);Ok(())
            },
        Err(error)=>Err(error),
    }
}

pub(super) fn token_budget(state: &Value, limit: usize) -> Result<Value> {
    let Some(previous) = state.get("token_budget") else {
        let legacy = state["archived_jobs"].as_u64().unwrap_or(0)>0
            || state["jobs"].as_array().unwrap().iter().any(|job|job["status"]!="queued");
        if legacy && limit!=0 {bail!("cannot bound historical unreserved tokens; use a fresh queue");}
        return Ok(json!({"version":1,"limit":limit,"reserved":0,"granted":0,
            "refunded":0,"settled_tokens":0,"overshoot":0,"legacy_unreserved":legacy,
            "semantics":"whole_invocation_token_threshold_grants"}));
    };
    let old=previous["limit"].as_u64().context("invalid persisted daemon token limit")?;
    if previous["version"]!=1 || !previous["reserved"].is_u64()
        || !previous["legacy_unreserved"].is_boolean() {bail!("invalid persisted daemon token budget");}
    if old!=0 && (limit==0 || limit as u64>old) {bail!("daemon token ceiling cannot be increased or disabled");}
    if previous["legacy_unreserved"]==true && limit!=0 {bail!("historical unreserved tokens cannot acquire a lifetime ceiling");}
    let mut next=previous.clone();next["limit"]=json!(limit);
    let reserved=next["reserved"].as_u64().unwrap();
    let granted=next["granted"].as_u64().context("invalid token granted count")?;
    let refunded=next["refunded"].as_u64().context("invalid token refunded count")?;
    let settled=next["settled_tokens"].as_u64().context("invalid settled token count")?;
    let overshoot=next["overshoot"].as_u64().context("invalid token overshoot count")?;
    if reserved.checked_add(refunded)!=Some(granted) || settled>reserved
        || overshoot>granted {bail!("inconsistent daemon token ledger");}
    Ok(next)
}

pub(super) fn record_queue_usage(state:&mut Value,current_id:&str,usage:Option<&Value>) -> Result<()> {
    let mut totals=state.get("usage_totals").cloned().unwrap_or_else(||json!({
        "version":1,"recorded_jobs":0,"unreported_jobs":0,"incomplete_jobs":0,
        "requests":0,"tokens":0,"unaccounted_requests":0,"estimated":false,
        "historical_unknown":state["archived_jobs"].as_u64().unwrap_or(0)>0
            || state["jobs"].as_array().is_some_and(|jobs|jobs.iter().any(|job|
                job["id"]!=current_id && job["status"]!="queued"))
    }));
    let increment=|key:&str,by:u64,totals:&mut Value| -> Result<()> {
        totals[key]=json!(totals[key].as_u64().context("invalid queue usage total")?
            .checked_add(by).context("queue usage total overflow")?);
        Ok(())
    };
    match usage {
        Some(usage) => {
            increment("recorded_jobs",1,&mut totals)?;
            for key in ["requests","tokens","unaccounted_requests"] {
                increment(key,usage[key].as_u64().context("invalid worker usage")?,&mut totals)?;
            }
            if usage["estimated"]==true {totals["estimated"]=json!(true);}
            if usage["usage_complete"]!=true || usage["unaccounted_requests"]!=0 {
                increment("incomplete_jobs",1,&mut totals)?;
            }
        }
        None => increment("unreported_jobs",1,&mut totals)?,
    }
    state["usage_totals"]=totals;
    Ok(())
}

pub(super) fn settle_requests(state:&mut Value,key:&str,epoch:&str,calls:(usize,usize),limit:usize) -> Result<()> {
    let generation=state["owner_generation"].as_u64().unwrap_or(0);
    let job=state["jobs"].as_array().unwrap().iter().find(|job|job["id"]==key).context("settlement job missing")?;
    if !owned(job,epoch,generation) || job.get("request_settlement").is_some() {
        bail!("settlement requires this owner's unsettled running job");
    }
    let main=job["request_grant"]["main"].as_u64().context("main grant missing")?;
    let decision=job["request_grant"]["decision"].as_u64().context("decision grant missing")?;
    if calls.0 as u64>main || calls.1 as u64>decision {bail!("native counts exceed reserved grant");}
    let used=(calls.0 as u64).checked_add(calls.1 as u64).context("used count overflow")?;
    let refund=main.checked_add(decision).context("grant overflow")?.checked_sub(used).context("invalid refund")?;
    let mut budget=request_budget(state,limit)?;
    budget["reserved"]=json!(budget["reserved"].as_u64().unwrap().checked_sub(refund).context("refund exceeds reservations")?);
    budget["refunded"]=json!(budget["refunded"].as_u64().unwrap().checked_add(refund).context("refund count overflow")?);
    budget["settled_calls"]=json!(budget["settled_calls"].as_u64().unwrap().checked_add(used).context("settled count overflow")?);
    if budget["settled_calls"].as_u64().unwrap()>budget["reserved"].as_u64().unwrap() {bail!("settlement exceeds retained call obligations");}
    state["request_budget"]=budget;
    let job=state["jobs"].as_array_mut().unwrap().iter_mut().find(|job|job["id"]==key).unwrap();
    job["request_settlement"]=json!({"main_calls":calls.0,"decision_calls":calls.1,"unused_refunded":refund,"source":"native_provider_counters"});
    Ok(())
}
pub(super) fn settle_tokens(state:&mut Value,key:&str,epoch:&str,usage:Option<&Value>,limit:usize,
    refund_allowed:bool) -> Result<()> {
    let generation=state["owner_generation"].as_u64().unwrap_or(0);
    let job=state["jobs"].as_array().unwrap().iter().find(|job|job["id"]==key).context("token settlement job missing")?;
    if !owned(job,epoch,generation) || job.get("token_settlement").is_some() {
        bail!("token settlement requires this owner's unsettled running job");
    }
    let grant=job["token_grant"].as_u64().context("token grant missing")?;
    let mut budget=token_budget(state,limit)?;
    let measured=usage.filter(|usage|usage["usage_complete"]==true && usage["estimated"]==false)
        .and_then(|usage|usage["tokens"].as_u64());
    // Uncertain receipts cannot refund a reservation, but an observed native
    // count above the grant must still increase the conservative obligation.
    let accounted=usage.and_then(|usage|usage["tokens"].as_u64());
    let refund=if refund_allowed {measured.map_or(0,|used|grant.saturating_sub(used))} else {0};
    let overshoot=accounted.map_or(0,|used|used.saturating_sub(grant));
    if accounted.is_some() {
        budget["reserved"]=json!(budget["reserved"].as_u64().unwrap()
            .checked_sub(refund).context("token refund exceeds reservations")?
            .checked_add(overshoot).context("token overshoot overflow")?);
        budget["granted"]=json!(budget["granted"].as_u64().unwrap()
            .checked_add(overshoot).context("token grant overshoot overflow")?);
        budget["refunded"]=json!(budget["refunded"].as_u64().unwrap()
            .checked_add(refund).context("token refund overflow")?);
        budget["settled_tokens"]=json!(budget["settled_tokens"].as_u64().unwrap()
            .checked_add(measured.unwrap_or(0)).context("settled token count overflow")?);
        budget["overshoot"]=json!(budget["overshoot"].as_u64().unwrap()
            .checked_add(overshoot).context("token overshoot count overflow")?);
    }
    state["token_budget"]=budget;
    let job=state["jobs"].as_array_mut().unwrap().iter_mut().find(|job|job["id"]==key).unwrap();
    job["token_settlement"]=json!({"measured_tokens":measured,"accounted_tokens":accounted,"unused_refunded":refund,
        "refund_allowed":refund_allowed,
        "terminal_overshoot":overshoot,"source":"native_provider_usage"});
    Ok(())
}
