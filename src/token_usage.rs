use serde_json::Value;

// Usage receipts are provider assertions, not independent billing proof. Keep
// the strongest reported lower bound and withhold measured refunds on conflicts.
pub(crate) fn completion_usage(usage:&Value,fallback:usize,hint:bool)->(usize,bool,Option<usize>) {
    let count=|key:&str|usage.get(key).and_then(Value::as_u64)
        .map(|n|usize::try_from(n).unwrap_or(usize::MAX));
    let total=count("total_tokens");
    let input=count("input_tokens");let prompt=count("prompt_tokens");
    let output=count("output_tokens");let completion=count("completion_tokens");
    let incoming=input.into_iter().chain(prompt).max();
    let outgoing=output.into_iter().chain(completion).max();
    let sum=incoming.zip(outgoing).map(|(a,b)|a.saturating_add(b));
    let malformed=["total_tokens","input_tokens","prompt_tokens","output_tokens","completion_tokens"]
        .iter().any(|key|usage.get(key).is_some_and(|v|!v.is_null() &&
            v.as_u64().is_none_or(|n|usize::try_from(n).is_err())));
    let conflict=input.zip(prompt).is_some_and(|(a,b)|a!=b)
        || output.zip(completion).is_some_and(|(a,b)|a!=b)
        || total.zip(sum).is_some_and(|(a,b)|a!=b)
        || total.zip(incoming).is_some_and(|(a,b)|a<b)
        || total.zip(outgoing).is_some_and(|(a,b)|a<b)
        || incoming.zip(outgoing).is_some_and(|(a,b)|a.checked_add(b).is_none());
    let known=total.or(sum);
    let used=known.unwrap_or(fallback).max(sum.unwrap_or(0))
        .max(incoming.unwrap_or(0)).max(outgoing.unwrap_or(0));
    let estimated=hint || known.is_none() || malformed || conflict;
    (used,estimated,if estimated {None} else {incoming})
}

/// Input-only decision receipts remain estimated, even when no output is expected.
pub(crate) fn decision_usage(reply: &Value, size: usize) -> (usize, bool) {
    let usage = &reply["usage"];
    let fallback = usage["input_tokens"].as_u64()
        .map(|n| usize::try_from(n).unwrap_or(usize::MAX))
        .unwrap_or(size.div_ceil(3).max(1));
    let (used, estimated, _) = completion_usage(usage, fallback, reply["_hrns_estimated_usage"] == true);
    (used, estimated)
}
