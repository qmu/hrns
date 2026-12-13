//! Native parent validation of a candidate's persisted goal claim.
//! A valid claim is not independent task acceptance and grants no new budget.
use crate::error::{Context, Result};
use serde_json::{Value, json};

#[derive(Default)]
pub(crate) struct FinishReceipt {
    count: u8,
    status: Option<String>,
    source: Option<String>,
}
impl FinishReceipt {
    pub(crate) fn record(&mut self, event: &Value) {
        self.count = self.count.saturating_add(1).min(2);
        self.status = event["status"].as_str().filter(|s|s.len() <= 32).map(str::to_owned);
        self.source = event["source"].as_str().filter(|s|s.len() <= 32).map(str::to_owned);
    }
}

#[derive(Debug, Eq, PartialEq)]
pub(crate) enum Lifecycle { Active, Waiting(u64), Completed, Blocked }
#[derive(Debug, Eq, PartialEq)]
pub(crate) struct Claim {
    pub(crate) revision: u64,
    pub(crate) lifecycle: Lifecycle,
    pub(crate) reason: String,
}
impl Claim {
    pub(crate) fn value(&self) -> Value {
        let status = match self.lifecycle {Lifecycle::Active=>"active", Lifecycle::Waiting(_)=>"waiting",
            Lifecycle::Completed=>"completed", Lifecycle::Blocked=>"blocked"};
        let mut value=json!({"revision":self.revision,"status":status,"reason":self.reason});
        if let Lifecycle::Waiting(seconds)=self.lifecycle {value["wait_seconds"]=json!(seconds);}
        value
    }
}

pub(crate) fn validate(state: &Value, session: &str, objective: &str, after: u64,
    receipt: &FinishReceipt) -> Result<Claim> {
    if !crate::storage::valid_name(session) || objective.is_empty() || objective.len()>65536
        || state["id"]!=session {bail!("native goal session or objective mismatch");}
    let goal=state["goal_v1"].as_object().context("native goal missing")?;
    if goal.keys().any(|key| !matches!(key.as_str(), "version"|"goal_id"|"objective"|"revision"|"status"|
        "outcome_status"|"outcome_source"|"reason"|"wait_seconds")) {
        bail!("unsupported native goal version-one field");
    }
    let revision=goal.get("revision").and_then(Value::as_u64).context("native goal revision missing")?;
    if goal.get("version").and_then(Value::as_u64)!=Some(1) || goal.get("goal_id")!=Some(&json!(session))
        || goal.get("objective")!=Some(&json!(objective)) || revision<=after || revision>1_000_000_000 {
        bail!("native goal identity, objective or revision changed");
    }
    let outcome=state["last_outcome"].as_object().context("native goal has no canonical outcome")?;
    if outcome.len()!=3 {bail!("invalid canonical goal outcome");}
    let status=outcome.get("status").and_then(Value::as_str).context("goal outcome status missing")?;
    let source=outcome.get("source").and_then(Value::as_str).context("goal outcome source missing")?;
    let summary=outcome.get("summary").and_then(Value::as_str).context("goal outcome summary missing")?;
    if summary.len()>4096 || !matches!(source,"message"|"tool"|"budget"|"yield"|"context")
        || matches!(source,"budget"|"yield"|"context") && status!="partial"
        || goal.get("outcome_status").and_then(Value::as_str)!=Some(status)
        || goal.get("outcome_source").and_then(Value::as_str)!=Some(source)
        || receipt.count!=1 || receipt.status.as_deref()!=Some(status) || receipt.source.as_deref()!=Some(source) {
        bail!("native goal lacks a matching single finish receipt");
    }
    let reason=goal.get("reason").and_then(Value::as_str).context("goal continuation reason missing")?;
    let selected=goal.get("status").and_then(Value::as_str).context("goal lifecycle missing")?;
    if reason.len()>4096 || matches!(selected,"waiting"|"blocked") && reason.trim().is_empty() {
        bail!("goal continuation reason outside bounds");
    }
    let lifecycle=match (selected,status,source) {
        ("blocked","partial","budget"|"context")=>Lifecycle::Blocked,
        ("blocked","blocked"|"failed"|"cancelled",_)=>Lifecycle::Blocked,
        ("completed","completed",_)=>Lifecycle::Completed,
        ("active","partial"|"answered",s) if !matches!(s,"budget"|"context")=>Lifecycle::Active,
        ("waiting","partial",s) if !matches!(s,"budget"|"context")=>{
            let seconds=goal.get("wait_seconds").and_then(Value::as_u64)
                .filter(|s|(1..=86400).contains(s)).context("goal wait outside bounds")?;
            Lifecycle::Waiting(seconds)
        },
        _=>bail!("native lifecycle contradicts canonical outcome"),
    };
    if !matches!(lifecycle,Lifecycle::Waiting(_)) && goal.contains_key("wait_seconds") {
        bail!("unexpected goal wait");
    }
    Ok(Claim {revision,lifecycle,reason:reason.to_owned()})
}

#[cfg(test)]
mod tests {
    use super::*;
    fn fixture(status:&str,source:&str,selected:&str)->(Value,FinishReceipt) {
        let state=json!({"id":"goal","goal_v1":{"version":1,"goal_id":"goal","objective":"Build and verify.",
            "revision":1,"status":selected,"reason":"Observed result.","outcome_status":status,"outcome_source":source},
            "last_outcome":{"status":status,"source":source,"summary":"Observed result."}});
        let mut receipt=FinishReceipt::default();receipt.record(&json!({"status":status,"source":source}));
        (state,receipt)
    }
    #[test]
    fn admits_only_new_matching_claims_and_keeps_budget_stop_terminal() {
        for (status,source,selected,expected) in [("partial","yield","active",Lifecycle::Active),
            ("answered","message","active",Lifecycle::Active),("completed","tool","completed",Lifecycle::Completed),
            ("partial","budget","blocked",Lifecycle::Blocked),("partial","context","blocked",Lifecycle::Blocked)] {
            let (state,receipt)=fixture(status,source,selected);
            assert_eq!(validate(&state,"goal","Build and verify.",0,&receipt).unwrap().lifecycle,expected);
            assert!(validate(&state,"goal","Build and verify.",1,&receipt).is_err());
            assert!(validate(&state,"goal","Another objective.",0,&receipt).is_err());
        }
        for (status,source,selected) in [("partial","context","active"),("completed","context","completed"),("completed","budget","completed"),("partial","budget","active"),
            ("partial","yield","completed"),("failed","tool","active")] {
            let (state,receipt)=fixture(status,source,selected);
            assert!(validate(&state,"goal","Build and verify.",0,&receipt).is_err());
        }
    }
    #[test]
    fn version_one_claim_rejects_unsupported_fields_instead_of_ignoring_them() {
        for key in ["authority", "max_requests", "wait_until", "objective_summary", "notes"] {
            let (mut state,receipt)=fixture("partial","tool","active");
            state["goal_v1"][key]=json!({"unrecognized":true});
            assert!(validate(&state,"goal","Build and verify.",0,&receipt).is_err(),
                "unsupported native goal field accepted: {key}");
        }
        let (mut state,receipt)=fixture("partial","tool","active");
        state["notes"]=json!({"parent_selected_metadata":true});
        assert!(validate(&state,"goal","Build and verify.",0,&receipt).is_ok(),
            "unrelated session annotations remain outside the bounded goal claim");
    }

    #[test]
    fn waiting_and_receipt_evidence_are_bounded_and_not_forged_by_state_alone() {
        let (mut state,mut receipt)=fixture("partial","tool","waiting");
        for seconds in [json!(null),json!(0),json!(86401),json!(true),json!(1.5)] {
            state["goal_v1"]["wait_seconds"]=seconds;
            assert!(validate(&state,"goal","Build and verify.",0,&receipt).is_err());
        }
        state["goal_v1"]["wait_seconds"]=json!(60);
        assert_eq!(validate(&state,"goal","Build and verify.",0,&receipt).unwrap().lifecycle,Lifecycle::Waiting(60));
        assert!(validate(&state,"goal","Build and verify.",0,&FinishReceipt::default()).is_err());
        receipt.record(&json!({"status":"partial","source":"tool"}));
        assert!(validate(&state,"goal","Build and verify.",0,&receipt).is_err());
    }
}
