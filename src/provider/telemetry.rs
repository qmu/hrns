//! Per-request and cumulative prompt-cache and latency receipts. Every value is
//! what a provider or transport reported; a value nobody reported stays null.
use serde_json::{Value, json};
use std::collections::VecDeque;

// A delegated result is limited to 128 KiB; these rows must leave room for its report.
const PER_REQUEST_ROWS: usize = 64;
const FIELDS: [&str; 4] = ["input_tokens", "cached_tokens", "cache_write_tokens", "uncached_tokens"];

fn count(usage: &Value, path: &str) -> Option<u64> { usage.pointer(path).and_then(Value::as_u64) }

fn first(usage: &Value, paths: &[&str]) -> Option<u64> {
    paths.iter().find_map(|path| count(usage, path))
}

/// One provider `usage` object, on any route, in common terms. `input_tokens`
/// always includes cached and written tokens, whichever way the route counts them.
pub(super) fn normalize(usage: &Value) -> Value {
    let cached = first(usage, &["/input_tokens_details/cached_tokens", "/prompt_tokens_details/cached_tokens",
        "/prompt_cache_hit_tokens", "/cache_read_input_tokens"]);
    let written = first(usage, &["/input_tokens_details/cache_write_tokens", "/prompt_tokens_details/cache_write_tokens",
        "/cache_creation_input_tokens"]);
    let reported = first(usage, &["/input_tokens", "/prompt_tokens"]);
    // Raw Anthropic counting: `input_tokens` is only what follows the last breakpoint.
    let exclusive = usage.get("cache_read_input_tokens").is_some() || usage.get("cache_creation_input_tokens").is_some();
    let input = if exclusive {
        reported.map(|n| n.saturating_add(cached.unwrap_or(0)).saturating_add(written.unwrap_or(0)))
    } else { reported };
    let uncached = count(usage, "/prompt_cache_miss_tokens").or(if exclusive { reported } else {
        input.zip(cached).map(|(all, hit)| all.saturating_sub(hit).saturating_sub(written.unwrap_or(0)))
    });
    let mut row = json!({"input_tokens":input, "cached_tokens":cached, "cache_write_tokens":written, "uncached_tokens":uncached,
        "output_tokens":first(usage, &["/output_tokens", "/completion_tokens"]),
        "reasoning_tokens":first(usage, &["/output_tokens_details/reasoning_tokens", "/completion_tokens_details/reasoning_tokens"]),
        "headers_ms":count(usage, "/latency_ms/headers"), "first_token_ms":count(usage, "/latency_ms/first_token"),
        "total_ms":count(usage, "/latency_ms/total")});
    // Output throughput: reported output tokens over generation time. A streamed
    // reply measures from the first token to the end; otherwise the whole request.
    let output = row["output_tokens"].as_u64();
    let total = row["total_ms"].as_u64();
    let first_token = row["first_token_ms"].as_u64();
    if let Some(total) = total {
        let (generation, basis) = match first_token {
            Some(first) if first <= total => (total - first, "after_first_token"),
            _ => (total, "whole_request"),
        };
        row["generation_ms"] = json!(generation);
        if let Some(tps) = output.and_then(|n| tps(n, generation)) {
            row["output_tps"] = json!(tps);
            row["tps_basis"] = json!(basis);
        }
    }
    // Unreported values are absent, which also keeps long runs small.
    if let Some(fields) = row.as_object_mut() { fields.retain(|_, value| !value.is_null()); }
    row
}

/// Output tokens per second to one decimal place; none for a zero-length window.
pub(crate) fn tps(tokens: u64, ms: u64) -> Option<f64> {
    (ms > 0 && tokens > 0).then(|| (tokens as f64 * 10_000.0 / ms as f64).round() / 10.0)
}

#[derive(Default)]
pub(super) struct Telemetry {
    rows: VecDeque<Value>,
    dropped: u64,
    /// Sum and number of reporting requests for each of `FIELDS`.
    sums: [(u64, u64); 4],
    headers_ms: (u64, u64),
    first_token_ms: (u64, u64),
    total_ms: (u64, u64),
    output_tokens: (u64, u64),
    reasoning_tokens: (u64, u64),
    /// Output tokens and generation milliseconds of the requests that have a rate.
    rated: (u64, u64),
}

impl Telemetry {
    pub(super) fn last(&self) -> Option<Value> { self.rows.back().cloned() }

    pub(super) fn record(&mut self, row: Value) {
        for (slot, field) in self.sums.iter_mut().zip(FIELDS) { add(slot, &row[field]); }
        add(&mut self.headers_ms, &row["headers_ms"]);
        add(&mut self.first_token_ms, &row["first_token_ms"]);
        add(&mut self.total_ms, &row["total_ms"]);
        add(&mut self.output_tokens, &row["output_tokens"]);
        add(&mut self.reasoning_tokens, &row["reasoning_tokens"]);
        if row["output_tps"].is_number()
            && let (Some(tokens), Some(ms)) = (row["output_tokens"].as_u64(), row["generation_ms"].as_u64()) {
            self.rated = (self.rated.0.saturating_add(tokens), self.rated.1.saturating_add(ms));
        }
        if self.rows.len() == PER_REQUEST_ROWS { self.rows.pop_front(); self.dropped += 1; }
        self.rows.push_back(row);
    }

    /// Totals are null until a request reports the value; `*_reported` says how
    /// many requests a total covers, because a partial sum is only a lower bound.
    pub(super) fn aggregate(&self) -> Value {
        let mut out = json!({});
        for ((sum, seen), field) in self.sums.iter().zip(FIELDS) {
            out[field] = if *seen == 0 { Value::Null } else { json!(sum) };
            out[format!("{field}_reported")] = json!(seen);
        }
        for (name, (sum, seen)) in [("headers_ms", self.headers_ms), ("first_token_ms", self.first_token_ms), ("total_ms", self.total_ms),
            ("output_tokens", self.output_tokens), ("reasoning_tokens", self.reasoning_tokens)] {
            out[name] = if seen == 0 { Value::Null } else { json!(sum) };
            out[format!("{name}_reported")] = json!(seen);
        }
        // Session rate: all rated output tokens over all their generation time.
        out["output_tps"] = tps(self.rated.0, self.rated.1).map_or(Value::Null, |n| json!(n));
        out
    }

    pub(super) fn summary(&self) -> Value {
        let mut out = self.aggregate();
        out["per_request"] = json!(self.rows);
        out["per_request_dropped"] = json!(self.dropped);
        out
    }
}

fn add(slot: &mut (u64, u64), value: &Value) {
    if let Some(value) = value.as_u64() { slot.0 = slot.0.saturating_add(value); slot.1 += 1; }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn every_route_shape_normalizes_and_missing_stays_null() {
        let responses = normalize(&json!({"input_tokens":100,"input_tokens_details":{"cached_tokens":60,"cache_write_tokens":10}}));
        assert_eq!((&responses["input_tokens"], &responses["cached_tokens"]), (&json!(100), &json!(60)));
        assert_eq!((&responses["cache_write_tokens"], &responses["uncached_tokens"]), (&json!(10), &json!(30)));
        let anthropic = normalize(&json!({"input_tokens":5,"cache_read_input_tokens":90,"cache_creation_input_tokens":5}));
        assert_eq!((&anthropic["input_tokens"], &anthropic["uncached_tokens"]), (&json!(100), &json!(5)));
        let deepseek = normalize(&json!({"prompt_tokens":100,"prompt_cache_hit_tokens":70,"prompt_cache_miss_tokens":30}));
        assert_eq!((&deepseek["cached_tokens"], &deepseek["uncached_tokens"]), (&json!(70), &json!(30)));
        let chat = normalize(&json!({"prompt_tokens":100,"prompt_tokens_details":{"cached_tokens":40},"latency_ms":{"headers":7,"total":9}}));
        assert_eq!((&chat["cached_tokens"], &chat["headers_ms"], &chat["total_ms"]), (&json!(40), &json!(7), &json!(9)));
        assert!(chat["first_token_ms"].is_null() && chat["cache_write_tokens"].is_null());
        let bare = normalize(&json!({"prompt_tokens":100,"total_tokens":120}));
        assert!(bare["cached_tokens"].is_null() && bare["uncached_tokens"].is_null());
        assert!(normalize(&Value::Null)["input_tokens"].is_null());
    }

    #[test]
    fn output_rate_uses_generation_time_after_the_first_token() {
        let streamed = normalize(&json!({"output_tokens":200,"output_tokens_details":{"reasoning_tokens":50},
            "latency_ms":{"headers":100,"first_token":500,"total":4500}}));
        assert_eq!((&streamed["generation_ms"], &streamed["output_tps"]), (&json!(4000), &json!(50.0)));
        assert_eq!((&streamed["tps_basis"], &streamed["reasoning_tokens"]), (&json!("after_first_token"), &json!(50)));
        let whole = normalize(&json!({"completion_tokens":30,"latency_ms":{"headers":900,"total":3000}}));
        assert_eq!((&whole["output_tps"], &whole["tps_basis"]), (&json!(10.0), &json!("whole_request")));
        // Unreported output or time gives no rate, never a guessed one.
        assert!(normalize(&json!({"latency_ms":{"total":3000}}))["output_tps"].is_null());
        assert!(normalize(&json!({"output_tokens":5}))["output_tps"].is_null());
        assert!(normalize(&json!({"output_tokens":5,"latency_ms":{"first_token":7,"total":7}}))["output_tps"].is_null());
        let mut telemetry = Telemetry::default();
        telemetry.record(streamed);
        telemetry.record(whole);
        telemetry.record(normalize(&json!({"output_tokens":9})));
        let total = telemetry.aggregate();
        assert_eq!((&total["output_tokens"], &total["output_tokens_reported"]), (&json!(239), &json!(3)));
        assert_eq!(total["output_tps"], json!(32.9)); // 230 tokens / 7 s
        assert_eq!(tps(1, 3), Some(333.3));
    }

    #[test]
    fn aggregate_is_null_until_reported_and_counts_coverage() {
        let mut telemetry = Telemetry::default();
        assert!(telemetry.aggregate()["cached_tokens"].is_null());
        telemetry.record(normalize(&json!({"prompt_tokens":10})));
        assert!(telemetry.aggregate()["cached_tokens"].is_null());
        telemetry.record(normalize(&json!({"prompt_tokens":10,"prompt_tokens_details":{"cached_tokens":0}})));
        let total = telemetry.aggregate();
        assert_eq!(total["cached_tokens"], 0);
        assert_eq!(total["cached_tokens_reported"], 1);
        assert_eq!(total["input_tokens"], 20);
        for _ in 0..PER_REQUEST_ROWS { telemetry.record(normalize(&Value::Null)); }
        let summary = telemetry.summary();
        assert_eq!(summary["per_request"].as_array().unwrap().len(), PER_REQUEST_ROWS);
        assert_eq!(summary["per_request_dropped"], 2);
    }
}
