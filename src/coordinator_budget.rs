//! Recompute finite lifetime obligations from retained authenticated job history.
//! Provider receipt provenance still depends on the trusted native parent wiring.
use crate::error::{Context,Result};
use serde_json::Value;
use super::super::super::fields;

#[derive(Default)]
struct Totals {granted:u64,refunded:u64,settled:u64,overshoot:u64}
fn add(total:&mut u64,value:u64)->Result<()> {
    *total=total.checked_add(value).context("authority budget arithmetic overflow")?;Ok(())
}
fn number(value:&Value,key:&str)->Result<u64> {value[key].as_u64().context("invalid authority budget integer")}
fn request_receipt(job:&Value,main:u64,decision:u64,totals:&mut Totals)->Result<()> {
    let Some(receipt)=job.get("request_settlement") else {return Ok(())};
    fields(receipt,&["main_calls","decision_calls","unused_refunded","source"])?;
    if job["status"]!="returned" || receipt["source"]!="native_provider_counters" {bail!("request refund requires native returned counters");}
    let used_main=number(receipt,"main_calls")?;let used_decision=number(receipt,"decision_calls")?;
    if used_main>main || used_decision>decision {bail!("request counts exceed claim");}
    let used=used_main.checked_add(used_decision).context("request count overflow")?;
    let refund=(main-used_main).checked_add(decision-used_decision).context("request refund overflow")?;
    if receipt["unused_refunded"]!=refund {bail!("request refund differs from counts");}
    add(&mut totals.refunded,refund)?;add(&mut totals.settled,used)
}
fn token_receipt(job:&Value,grant:u64,totals:&mut Totals)->Result<()> {
    let Some(receipt)=job.get("token_settlement") else {return Ok(())};
    fields(receipt,&["measured_tokens","unused_refunded","refund_allowed","terminal_overshoot","source"])?;
    if job["status"]=="running" || receipt["source"]!="native_provider_usage"
        || receipt["refund_allowed"]!=(job["status"]=="returned") {bail!("invalid token settlement authority");}
    let usage=&job["usage"];
    let measured=if usage["usage_complete"]==true && usage["estimated"]==false {
        Some(number(usage,"tokens")?)
    } else {None};
    let (refund,overshoot)=match measured {
        Some(used)=>(if job["status"]=="returned" {grant.saturating_sub(used)} else {0},used.saturating_sub(grant)),
        None=>(0,0),
    };
    let expected=measured.map(Value::from).unwrap_or(Value::Null);
    if receipt["measured_tokens"]!=expected || receipt["unused_refunded"]!=refund
        || receipt["terminal_overshoot"]!=overshoot {bail!("token receipt differs from native usage");}
    add(&mut totals.refunded,refund)?;add(&mut totals.overshoot,overshoot)?;
    add(&mut totals.granted,overshoot)?;
    if let Some(used)=measured {add(&mut totals.settled,used)?;}
    Ok(())
}
fn ledger(value:&Value,totals:&Totals,tokens:bool)->Result<()> {
    let settled=if tokens {"settled_tokens"} else {"settled_calls"};
    let allowed=if tokens {
        vec!["version","limit","reserved","granted","refunded",settled,"overshoot","legacy_unreserved","semantics","status","next_grant"]
    } else {
        vec!["version","limit","reserved","granted","refunded",settled,"legacy_unreserved","semantics","status","next_grant"]
    };
    if value.as_object().is_none_or(|object|object.keys().any(|k|!allowed.contains(&k.as_str()))) {bail!("invalid authority budget fields");}
    let limit=number(value,"limit")?;
    if limit==0 || limit>if tokens {1_000_000_000_000} else {1_000_000_000}
        || value["version"]!=if tokens {1} else {2} || value["legacy_unreserved"]!=false
        || value["semantics"]!=if tokens {"whole_invocation_token_threshold_grants"} else {"whole_invocation_grants_native_returned_unused_refund"} {
        bail!("authority budgets require finite declared lifetime ceilings");
    }
    let reserved=totals.granted.checked_sub(totals.refunded).context("refund exceeds grant history")?;
    if value["granted"]!=totals.granted || value["refunded"]!=totals.refunded
        || value["reserved"]!=reserved || value[settled]!=totals.settled
        || totals.settled>reserved || tokens && value["overshoot"]!=totals.overshoot {bail!("budget differs from retained job obligations");}
    if value.get("status").is_some_and(|v|!matches!(v.as_str(),Some("available"|"exhausted")))
        || value.get("next_grant").is_some_and(|v|!v.is_u64()) {bail!("invalid authority budget observation");}
    Ok(())
}
pub(super) fn validate(state:&Value)->Result<()> {
    if state["archived_jobs"].as_u64().unwrap_or(0)!=0 {bail!("authority history requires an explicit archive checkpoint");}
    let mut requests=Totals::default();let mut tokens=Totals::default();
    for job in state["jobs"].as_array().unwrap() {
        if job.get("invocation_id").is_none() {
            if job.get("request_settlement").is_some() || job.get("token_settlement").is_some() {bail!("unclaimed job cannot refund budget");}
            continue;
        }
        let main=number(&job["request_grant"],"main")?;let decision=number(&job["request_grant"],"decision")?;
        let grant=job["token_grant"].as_u64().context("token grant missing")?;
        if main==0 || main>1000 || grant==0 {bail!("claim requires bounded nonzero native allowances");}
        add(&mut requests.granted,main)?;add(&mut requests.granted,decision)?;add(&mut tokens.granted,grant)?;
        request_receipt(job,main,decision,&mut requests)?;token_receipt(job,grant,&mut tokens)?;
    }
    ledger(&state["request_budget"],&requests,false)?;ledger(&state["token_budget"],&tokens,true)
}
pub(super) fn transition(old:&Value,next:&Value)->Result<()> {
    for key in ["request_budget","token_budget"] {
        if !old.is_null() && number(&next[key],"limit")?>number(&old[key],"limit")? {bail!("authority lifetime ceiling cannot increase");}
    }
    let new_claim=next["jobs"].as_array().unwrap().iter().any(|job|job.get("invocation_id").is_some()
        && old["jobs"].as_array().is_none_or(|jobs|!jobs.iter().any(|previous|previous["id"]==job["id"] && previous.get("invocation_id").is_some())));
    if new_claim {
        for key in ["request_budget","token_budget"] {
            if number(&next[key],"reserved")?>number(&next[key],"limit")? {bail!("new claim exceeds authority lifetime reservations");}
        }
    }
    Ok(())
}
