//! The log model and how tool events read in the transcript.
use super::*;

#[derive(Clone, Copy, PartialEq)]
pub(super) enum Tone { Info, User, Assistant, ToolStart, ToolOk, ToolPartial, ToolError, Warning, DiffAdd, DiffRemove, DiffHeader, Detail }

/// Ctrl+O: whether finished tools' output (Tone::Detail lines) shows in the conversation.
pub(super) static EXPANDED: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
pub(super) fn expanded() -> bool { EXPANDED.load(std::sync::atomic::Ordering::Relaxed) }

/// Lines of a finished tool's output, kept hidden until Ctrl+O.
pub(super) fn push_detail(log: &mut VecDeque<LogLine>, text: &str) {
    for line in text.lines() { log.push_back(LogLine { text: line.to_owned(), tone: Tone::Detail }); }
}
pub(super) struct LogLine { pub(super) text: String, pub(super) tone: Tone }

impl LogLine {
    pub(super) fn display_text(&self) -> &str {
        match self.tone {
            Tone::User => self.text.strip_prefix("あなた: "),
            Tone::Assistant => self.text.strip_prefix("◆ hrns  "),
            _ => None,
        }.unwrap_or(&self.text)
    }
}

pub(super) fn push(log: &mut VecDeque<LogLine>, text: impl AsRef<str>) {
    let tone = if text.as_ref().starts_with("あなた: ") { Tone::User }
        else if text.as_ref().starts_with("◆ hrns") { Tone::Assistant }
        else if text.as_ref().starts_with("  ✗") || text.as_ref().starts_with("エラー:") { Tone::ToolError }
        else if text.as_ref().starts_with("  ✓") { Tone::ToolOk }
        else if text.as_ref().starts_with("  !") { Tone::ToolPartial }
        else if text.as_ref().starts_with("  ▶") { Tone::ToolStart }
        else if text.as_ref().starts_with('+') && !text.as_ref().starts_with("+++") { Tone::DiffAdd }
        else if text.as_ref().starts_with('-') && !text.as_ref().starts_with("---") { Tone::DiffRemove }
        else if text.as_ref().starts_with("diff --git") || text.as_ref().starts_with("@@") { Tone::DiffHeader }
        else if text.as_ref().starts_with("承認待ち:") || text.as_ref().starts_with("拒否を記録")
            || (text.as_ref().starts_with("ジョブ ") && ["failed", "unknown", "blocked"]
                .iter().any(|word| text.as_ref().contains(word))) { Tone::Warning }
        else { Tone::Info };
    if !log.is_empty() && (text.as_ref().starts_with("あなた: ") || text.as_ref().starts_with("◆ hrns")) {
        log.push_back(LogLine {text:String::new(),tone:Tone::Info});
    }
    let sanitized = safe(text.as_ref());
    let mut chars = sanitized.chars();
    let visible: String = chars.by_ref().take(65536).collect();
    let truncated = chars.next().is_some();
    for (index,line) in visible.lines().enumerate() {
        let line = if index > 0 && matches!(tone,Tone::Assistant|Tone::User) {format!("  {line}")} else {line.into()};
        for segment in wrap(&line,4096) {
            log.push_back(LogLine {text:segment,tone});
            if log.len() > 1000 { log.pop_front(); }
        }
    }
    if truncated {
        log.push_back(LogLine {text:"[表示は 65536 文字で打ち切りました。]".into(),tone:Tone::Warning});
        if log.len() > 1000 { log.pop_front(); }
    }
}

pub(super) fn tool_line(event: &Value) -> String {
    let name = event["name"].as_str().unwrap_or("tool");
    let raw = event["result"].as_str().map(str::to_owned).unwrap_or_else(|| event["result"].to_string());
    let preview: String = raw.chars().take(160).collect::<String>().replace('\n', " ↵ ");
    let arguments = event["arguments"].as_str().and_then(|text| crate::json_bounds::parse(text.as_bytes()).ok());
    if matches!(name, "mcp_search" | "mcp_call") {
        let detail = crate::mcp_client::view_state::event_label(event);
        let label = format!("{name} · {}", clip(detail.as_deref().unwrap_or("?"), 120));
        if event["is_error"] == true || raw.starts_with("<mcp-tool-error ") {
            return format!("  ✗ {label} · {preview}");
        }
        if name == "mcp_search" {
            let mut counts = raw.lines().next().unwrap_or("").split_ascii_whitespace();
            if counts.next() == Some("<mcp-search-results") {
                let total = counts.next().and_then(|part| part.strip_prefix("total=\""))
                    .and_then(|part| part.strip_suffix('"')).and_then(|n| n.parse::<usize>().ok());
                let returned = counts.next().and_then(|part| part.strip_prefix("returned=\""))
                    .and_then(|part| part.strip_suffix('"')).and_then(|n| n.parse::<usize>().ok());
                if let (Some(total), Some(returned)) = (total, returned) {
                    return format!("  ✓ {label} → {returned}/{total} 件");
                }
            }
            return format!("  ✓ {label} · {preview}");
        }
        return format!("  ✓ {label}");
    }
    if name == "activate_skill" {
        let skill = arguments.as_ref().and_then(|args| args["name"].as_str()).unwrap_or("?");
        let label = format!("スキル {}", clip(&safe(skill).replace('\n', " "), 128));
        return if event["is_error"] == true {
            format!("  ✗ {label} · {preview}")
        } else {
            format!("  ✓ {label}")
        };
    }
    if name == "tool_help" && event["is_error"] != true
        && let Ok(result) = crate::json_bounds::parse(raw.as_bytes())
        && let (Some(target), Some(description)) = (result["name"].as_str(), result["description"].as_str())
    {
        let target: String = safe(target).chars().take(64).collect();
        let description: String = safe(description).chars().take(160).collect::<String>().replace('\n', " ↵ ");
        return format!("  ✓ {name} · {target} · {description}");
    }
    if matches!(name, "delegate" | "delegate_docker") && event["is_error"] != true {
        let result = crate::json_bounds::parse(raw.as_bytes()).ok();
        let status = result.as_ref().and_then(|value| value.pointer("/result/status")).and_then(Value::as_str);
        let published = result.as_ref().and_then(|value| value["artifacts_complete"].as_bool());
        let (mark, label) = match (status, published) {
            (Some("completed"), Some(false)) => ("✗", "子は完了・出力未公開"),
            (Some("completed"), _) => ("✓", "子が完了"),
            (Some("partial"), _) => ("!", "子が一部完了"),
            (Some("blocked"), _) => ("!", "子が保留"),
            (Some("failed"), _) => ("✗", "子が失敗"),
            (Some("cancelled"), _) => ("✗", "子が中止"),
            _ => ("✗", "子の結果を確認できません"),
        };
        let output = if matches!(status, Some("completed")) && published != Some(false) {
            result.as_ref().and_then(|value| value["artifacts"].as_array())
                .map(|files| format!(" · 公開 {} 件", files.len())).unwrap_or_default()
        } else if published == Some(false) && status != Some("completed") { " · 出力未公開".to_owned() }
        else { String::new() };
        return format!("  {mark} {name} · {label}{output}");
    }
    if name == "exec" && let Some(first) = raw.lines().next().filter(|line| line.starts_with("exit_code=")) {
            let exit = first.split_whitespace().find_map(|field| field.strip_prefix("exit_code="));
            let timed_out = first.split_whitespace().any(|field| field == "timed_out=true");
            let truncated = first.split_whitespace().any(|field| field == "truncated=true");
            let failed = event["is_error"] == true || timed_out || exit != Some("0");
            let command = arguments.as_ref().and_then(|args| args["argv"].as_array())
                .map(|argv| argv.iter().filter_map(Value::as_str).collect::<Vec<_>>().join(" "))
                .or_else(|| arguments.as_ref()?.get("command")?.as_str().map(str::to_owned))
                .unwrap_or_else(|| "command".into());
            let command = clip(&safe(&command).replace('\n', " ↵ "), 100);
            let status = if timed_out { "timeout".into() } else { format!("exit {}", exit.unwrap_or("?")) };
            // Success needs no output here; a failure shows its most telling line.
            let lines: Vec<&str> = raw.lines().skip(1).filter(|line| !line.is_empty() && *line != "stdout:" && *line != "stderr:").collect();
            let telling = lines.iter().rev().find(|line| ["error", "FAILED", "panicked", "failed"].iter().any(|w| line.contains(w)))
                .or(lines.first());
            let tail = if failed { telling.map(|line| format!(" · {}", clip(&safe(line.trim()), 100))).unwrap_or_default() } else { String::new() };
            let status = if timed_out { format!(" · {status}") } else if failed { format!(" · 失敗 · {status}") } else { String::new() };
            let truncated = if truncated { " · 出力は一部" } else { "" };
            return format!("  {} {name} · {command}{status}{truncated}{tail}", if failed { "✗" } else { "✓" });
    }
    if event["is_error"] != true && EXPLORATION.contains(&name) {
        // Exploration results are evidence of *what* was looked at; their content
        // went to the model and is noise here (Codex "Explored", opencode rows).
        let targets = arguments.as_ref().map(exploration_targets).unwrap_or_default();
        return if targets.is_empty() { format!("  ✓ {name}") } else { format!("  ✓ {name} · {}", targets.join(", ")) };
    }
    let mark = if event["is_error"] == true { "✗" } else { "✓" };
    if event["is_error"] != true && matches!(name, "edit" | "edit_many" | "apply_patch")
        && let Some(args) = arguments.as_ref() && let Some(summary) = edit_summary(args) {
        return format!("  ✓ {name} · {summary}");
    }
    let path = arguments.as_ref().and_then(|args| args["path"].as_str());
    let detail = if event["is_error"] != true && matches!(name, "write"|"edit"|"append") {
        let receipt = crate::json_bounds::parse(raw.as_bytes()).ok();
        match (path, receipt.as_ref().and_then(|value| value["bytes"].as_u64())) {
            (Some(path),Some(bytes)) => format!("{path} · {bytes} B"),
            (Some(path),None) => format!("{path} · {preview}"),
            _ => preview,
        }
    } else if let Some(path) = path {
        format!("{path} · {preview}")
    } else { preview };
    format!("  {mark} {} · {detail}", name)
}

/// `path (+A −R)` per edited file from the tool arguments: lines shared at the
/// start and end of old/new are not counted, so a one-line fix reads +1 −1.
pub(super) fn edit_summary(args: &Value) -> Option<String> {
    fn changed(old: &str, new: &str) -> (usize, usize) {
        let (o, n): (Vec<&str>, Vec<&str>) = (old.lines().collect(), new.lines().collect());
        let head = o.iter().zip(&n).take_while(|(a, b)| a == b).count();
        let tail = o[head..].iter().rev().zip(n[head..].iter().rev()).take_while(|(a, b)| a == b).count();
        (n.len() - head - tail, o.len() - head - tail)
    }
    let mut files: Vec<(String, usize, usize)> = Vec::new();
    let mut add = |path: &str, (plus, minus): (usize, usize)| {
        match files.iter_mut().find(|file| file.0 == path) {
            Some(file) => { file.1 += plus; file.2 += minus; }
            None => files.push((path.to_owned(), plus, minus)),
        }
    };
    fn single(item: &Value) -> Option<(&str, &str, &str)> {
        Some((item["path"].as_str()?, item["old"].as_str().unwrap_or(""), item["new"].as_str()?))
    }
    if let Some(patch) = args["patch"].as_str() {
        let lines = patch.lines().filter(|line| !line.starts_with("+++") && !line.starts_with("---"));
        let (plus, minus) = lines.fold((0, 0), |(p, m), line| match line.as_bytes().first() {
            Some(b'+') => (p + 1, m), Some(b'-') => (p, m + 1), _ => (p, m) });
        add(args["path"].as_str().unwrap_or("patch"), (plus, minus));
    } else if let Some(changes) = args["changes"].as_array() {
        for (path, old, new) in changes.iter().filter_map(single) { add(path, changed(old, new)); }
    } else if let Some((path, old, new)) = single(args) { add(path, changed(old, new)); }
    if files.is_empty() { return None; }
    let shown: Vec<String> = files.iter().take(3).map(|(path, plus, minus)| format!("{} (+{plus} −{minus})", clip(&safe(path), 60))).collect();
    let more = if files.len() > 3 { format!(", +{} 件", files.len() - 3) } else { String::new() };
    Some(format!("{}{more}", shown.join(", ")))
}

pub(super) const EXPLORATION: [&str; 9] = ["read", "read_many", "search", "search_many", "list", "find_paths", "inspect_project", "git_diff", "result_read"];

pub(super) fn exploration_targets(args: &Value) -> Vec<String> {
    let mut targets = Vec::new();
    let mut add = |value: &Value| if let Some(text) = value.as_str().filter(|t| !t.is_empty()) {
        let text = clip(&safe(text).replace('\n', " "), 60);
        if !targets.contains(&text) { targets.push(text); }
    };
    // Queries first and quoted, then the places they were looked for.
    let quoted = |value: &Value| value.as_str().map(|q| Value::String(format!("「{q}」")));
    for key in ["query", "pattern"] { if let Some(q) = quoted(&args[key]) { add(&q); } }
    for item in args["queries"].as_array().into_iter().flatten() {
        if let Some(q) = quoted(if item.is_string() { item } else { &item["query"] }) { add(&q); }
    }
    for key in ["path", "id"] { add(&args[key]); }
    for list in ["ranges", "queries", "paths"] {
        for item in args[list].as_array().into_iter().flatten() {
            if item.is_string() { if list != "queries" { add(item); } } else { add(&item["path"]); }
        }
    }
    targets
}

/// Push a worker line, folding tool rows: a result replaces its own start row,
/// and consecutive successful explorations of one kind share a single row.
fn kib(bytes: u64) -> String { format!("{}K", bytes / 1024) }

pub(super) fn compaction_line(event: &Value) -> String {
    let mut line = format!("  セッションを圧縮しました（{} → {}）", kib(event["before_bytes"].as_u64().unwrap_or(0)), kib(event["after_bytes"].as_u64().unwrap_or(0)));
    if event["native_memory_transition"]["signed_continuity"] == false {
        line.push_str(" · 署名付き履歴を原文保存し、新しいセッション文脈へ移行しました");
    }
    line
}

pub(super) fn push_event(log: &mut VecDeque<LogLine>, text: String) {
    let is_result = ["  ✓ ", "  ✗ ", "  ! "].iter().any(|mark| text.starts_with(mark));
    if is_result {
        let body = ["  ✓ ", "  ✗ ", "  ! "].iter().find_map(|mark| text.strip_prefix(mark)).unwrap_or("");
        let name = body.split(" · ").next().unwrap_or("").to_owned();
        let start = format!("  ▶ {name}");
        let from = log.len().saturating_sub(40);
        if let Some(index) = (from..log.len()).rev().find(|&i| log[i].tone == Tone::ToolStart
            && (log[i].text == start || log[i].text.starts_with(&format!("{start} · ")))) {
            log.remove(index);
            // Live output previews were progress, not evidence; the result row replaces them.
            while index < log.len() && log[index].text.starts_with("  · ") { log.remove(index); }
        }
        if text.starts_with("  ✓ ") && EXPLORATION.contains(&name.as_str())
            && let Some(last) = log.back_mut()
            && last.tone == Tone::ToolOk
            && (last.text == format!("  ✓ {name}") || last.text.starts_with(&format!("  ✓ {name} · "))) {
            let added = text.split_once(" · ").map(|(_, t)| t).unwrap_or("");
            if !added.is_empty() {
                let mut items: Vec<String> = last.text.split_once(" · ").map(|(_, t)| t.split(", ").map(str::to_owned).collect()).unwrap_or_default();
                items.retain(|item| !item.starts_with('+'));
                let hidden: usize = last.text.rsplit(", +").next().filter(|_| last.text.contains(", +"))
                    .and_then(|t| t.trim_end_matches(" 件").parse().ok()).unwrap_or(0);
                let mut more = hidden;
                for item in added.split(", ") {
                    if items.iter().any(|i| i == item) { continue; }
                    if items.len() < 4 { items.push(item.to_owned()); } else { more += 1; }
                }
                let tail = if more > 0 { format!(", +{more} 件") } else { String::new() };
                last.text = format!("  ✓ {name} · {}{tail}", items.join(", "));
            }
            return;
        }
    }
    push(log, text);
}

pub(super) fn tool_start_line(event: &Value) -> String {
    let name=event["name"].as_str().unwrap_or("tool");
    let display = if matches!(name, "mcp_search" | "mcp_call") {
        crate::mcp_client::view_state::event_label(event)
    } else {
        event["display"].as_str().map(|text| safe(text).replace('\n', " ↵ "))
    };
    let detail = display.as_deref().filter(|text| !text.is_empty())
        .map(|text| format!(" · {}", clip(text, 100))).unwrap_or_default();
    let name = if name == "activate_skill" { "スキル" } else { name };
    format!("  ▶ {}{detail}", name)
}

pub(super) fn harness_round_line(event: &Value) -> String {
    let stage = event["report"].as_str().and_then(|path| path.split('/').next())
        .filter(|name| !name.is_empty()).map(|name| clip(&safe(name), 48))
        .unwrap_or_else(|| "ビルダー".into());
    let passed = event["passed"].as_u64().unwrap_or(0);
    let total = event["total"].as_u64().unwrap_or(0);
    let phase = match event["status"].as_str() {
        Some("generating") => "生成中",
        Some("evaluating") => "子で検証中",
        Some("evaluated") if total > 0 && passed == total => "合格",
        Some("evaluated") => "不合格",
        Some("generation_failed") => "生成失敗",
        _ => "状態更新",
    };
    format!("{stage} · Lua候補 {}: {phase} ({passed}/{total})", event["round"])
}

pub(super) fn worker_exit_line(event: &Value) -> String {
    // Stopped by the user: one quiet line, as Claude Code's "Interrupted by user", not a failure.
    if event["interrupted"] == true && event["reason_code"].is_null() {
        let kept = if event["final_status"] == "partial" { "一部完了の記録と、" } else { "" };
        return format!("⎿ 止めました。{kept}ここまでの変更とセッションは残っています。");
    }
    let code = event["exit_code"].as_i64().map_or("信号または不明".to_owned(), |code| code.to_string());
    let ending = if event["interrupted"] == true { "中断" } else { "終了" };
    let reason = match event["reason_code"].as_str() {
        Some("provider_usage_limit") => "利用上限の通知または保存済みの利用停止により送信を止めています。現在の残量は未確認です。自動再試行は行っていません。",
        Some("token_budget") => "モデルのトークン予算に達しました。",
        Some("request_budget") => "モデル呼び出し回数の上限に達しました。",
        Some("turn_budget") => "作業ターン数の上限に達しました。",
        Some("output_limit") => "モデル応答が生成上限で未完了でした。部分的な出力は実行していません。",
        Some("provider_invalid_request") => "モデルが要求を拒否しました。モデルと送信設定を確認してください。",
        Some("provider_transport") => "推論の通信に失敗しました。要求は再送していません。",
        _ => "",
    };
    let final_record = if event["final_status"] == "partial" { "一部完了の記録は保存済みです。" }
        else if event["final_status"] == "failed" { "失敗の記録は保存済みです。" }
        else if event["final_event"] == true { "最終回答は保存済みです。" }
        else if event["final_event"] == false { "この作業の最終回答は記録されていません。" }
        else { "最終回答の記録を確認できません。" };
    format!("作業プロセスが{ending}しました（終了コード {code}）。{reason}{final_record} セッションと変更は保持しています。続きは新しいコメントを送信してください。")
}
pub(super) fn assistant_line(event: &Value) -> String {
    // Usage is shown live (activity row), not appended to history.
    if let (Some(requests), Some(tokens)) = (event["requests"].as_u64(), event["tokens"].as_u64())
        && let Ok(mut usage) = USAGE.lock() {
        *usage = Some((requests, tokens));
    }
    if let Some(tps) = event["telemetry"]["output_tps"].as_f64()
        && let Ok(mut last) = LAST_TPS.lock() { *last = Some(tps); }
    if let Ok(mut meters) = METERS.lock() {
        if let (Some(used), Some(limit)) = (event["context"]["bytes"].as_u64(), event["context"]["limit"].as_u64())
            && limit > 0 {
            meters.0 = Some(100u64.saturating_sub(used.saturating_mul(100) / limit));
        }
        if let Some(used) = event["usage"]["weekly_used_percent"].as_f64() {
            meters.1 = Some((100.0 - used).clamp(0.0, 100.0).round() as u64);
        }
    }
    event["message"]["content"].as_str()
        .or_else(|| event["message"]["refusal"].as_str())
        .filter(|text| !text.is_empty())
        .map(|text| format!("◆ hrns  {text}"))
        .unwrap_or_default()
}

pub(super) fn assistant_usage_line(event:&Value)->Option<String> {
    let message=&event["message"];
    if message["tool_calls"].as_array().is_some_and(|calls|!calls.is_empty())
        || message["content"].as_str().is_none_or(|text|text.is_empty())
            && message["refusal"].as_str().is_none_or(|text|text.is_empty()) {
        return None;
    }
    let telemetry=&event["telemetry_total"];
    let amount = |key: &str| {
        let Some(value) = telemetry[key].as_u64() else { return "未報告".to_owned() };
        match (telemetry[format!("{key}_reported")].as_u64(), event["requests"].as_u64()) {
            (Some(seen), Some(total)) if seen < total => format!("{value}（{seen}/{total}件報告）"),
            _ => value.to_string(),
        }
    };
    let requests=event["requests"].as_u64().map(|n|n.to_string()).unwrap_or_else(||"未報告".into());
    Some(format!("使用量: 入力 {} · キャッシュ読込 {} · キャッシュ書込 {} · 出力 {} · 推論 {} · 要求 {}",
        amount("input_tokens"),amount("cached_tokens"),amount("cache_write_tokens"),
        amount("output_tokens"),amount("reasoning_tokens"),requests))
}

#[cfg(test)]
mod usage_tests {
    use super::*;
    #[test]
    fn final_answer_shows_reported_token_parts_without_inventing_missing_values() {
        let event=json!({"message":{"content":"done"},"requests":2,"telemetry_total":{
            "input_tokens":40,"cached_tokens":10,"cache_write_tokens":2,
            "output_tokens":7,"reasoning_tokens":3}});
        assert_eq!(assistant_usage_line(&event).unwrap(),
            "使用量: 入力 40 · キャッシュ読込 10 · キャッシュ書込 2 · 出力 7 · 推論 3 · 要求 2");
        let partial=json!({"message":{"content":"done"},"requests":2,"telemetry_total":{
            "cached_tokens":0,"cached_tokens_reported":1,"input_tokens":40,"input_tokens_reported":2}});
        let line=assistant_usage_line(&partial).unwrap();
        assert!(line.contains("キャッシュ読込 0（1/2件報告）"));
        assert!(line.contains("入力 40 ·"));
        let unknown=json!({"message":{"content":"done"},"requests":1});
        assert!(assistant_usage_line(&unknown).unwrap().contains("入力 未報告"));
        let tools=json!({"message":{"content":"thinking","tool_calls":[{"id":"x"}]}});
        assert!(assistant_usage_line(&tools).is_none());
    }
}

#[cfg(test)]
#[test]
fn mcp_transcript_shows_search_counts_and_call_target() {
    let search = serde_json::json!({"name":"mcp_search","arguments":"{\"query\":\"issue\",\"server\":\"github\"}",
        "result":"<mcp-search-results total=\"14\" returned=\"3\" untrusted=\"true\">\n</mcp-search-results>"});
    assert_eq!(tool_line(&search), "  ✓ mcp_search · github: issue → 3/14 件");
    let call = serde_json::json!({"name":"mcp_call","display":"github/create_issue","result":"fixture"});
    assert_eq!(tool_start_line(&call), "  ▶ mcp_call · github/create_issue");
    assert_eq!(tool_line(&call), "  ✓ mcp_call · github/create_issue");
}

#[cfg(test)]
#[test]
fn mcp_review_old_events_sanitize_bidi_and_preserve_japanese() {
    let search = serde_json::json!({"name":"mcp_search",
        "arguments":serde_json::json!({"query":"日\u{202e}本語","server":"a\u{2067}lpha"}).to_string(),
        "result":"<mcp-search-results total=\"1\" returned=\"1\" untrusted=\"true\">"});
    assert_eq!(tool_line(&search), "  ✓ mcp_search · alpha: 日本語 → 1/1 件");
    let call = serde_json::json!({"name":"mcp_call","display":"未\u{202e}解決","result":"fixture"});
    assert_eq!(tool_start_line(&call), "  ▶ mcp_call · 未解決");
    assert_eq!(tool_line(&call), "  ✓ mcp_call · 未解決");
}
