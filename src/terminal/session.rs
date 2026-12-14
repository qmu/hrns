//! Restoring a saved session: queue watches, history, run state and status lines.
use super::*;

pub(super) fn take_auto_ready(ready:&mut Vec<(String,String,Value)>, session:&str, limit:usize)
    -> Vec<(String,String,Value)> {
    let mut selected=Vec::new();
    let mut pending=Vec::new();
    for item in std::mem::take(ready) {
        if item.0==session && selected.len()<limit {selected.push(item)}
        else {pending.push(item)}
    }
    *ready=pending;
    selected
}

pub(super) fn queue_auto_completion(root:&Path,jobs:&mut BTreeMap<String,String>, ready:&mut Vec<(String,String,Value)>,
    id:&str, result:&Value) {
    if let Some(session)=jobs.remove(id) {
        ready.push((session,id.to_owned(),auto_job_summary_with_report(root,id,result)));
    }
}

pub(super) fn queue_submission_tool(name:Option<&str>)->bool {
    matches!(name,Some("queue_job" | "queue_pipeline" | "queue_pipeline_resume"
        | "queue_harness" | "queue_repair_chain" | "queue_repaired_pipeline"))
}

pub(crate) fn saved_auto_watches(root:&Path,session:&str) -> Result<BTreeSet<String>> {
    let state=crate::confined::Confined::private_state(root)?;
    let mut file=match state.private_file(&format!("{session}.jsonl"),libc::O_RDONLY) {
        Ok(file)=>file,
        Err(error) if error.kind()==io::ErrorKind::NotFound=>return Ok(BTreeSet::new()),
        Err(error)=>return Err(error.into()),
    };
    let mut bytes=Vec::new();
    Read::by_ref(&mut file).take(16*1024*1024+1).read_to_end(&mut bytes)?;
    if bytes.len()>16*1024*1024 {bail!("session event log exceeds bound");}
    let end=bytes.iter().rposition(|byte|*byte==b'\n').map_or(0,|index|index+1);
    let mut watched=BTreeSet::new();
    // A start attempt precedes spawn. Only the worker's saved prompt proves
    // that the completed result crossed into the agent conversation.
    let mut starting=BTreeSet::new();
    let mut typed=BTreeSet::new();
    for line in bytes[..end].split(|byte|*byte==b'\n').filter(|line|!line.is_empty()) {
        let event:Value=crate::json_bounds::parse(line)?;
        match event["type"].as_str() {
            Some("tui_queue_watch")=>{
                let id=event["id"].as_str().context("saved queue watch id missing")?;
                if !crate::storage::valid_name(id) || id.len()>40 {bail!("saved queue watch id invalid");}
                watched.insert(id.to_owned());
                if watched.len()>256 {bail!("saved queue watch count exceeds limit");}
            },
            Some("tool_end") if event["is_error"]==false
                && queue_submission_tool(event["name"].as_str())=>{
                // The tool's saved success receipt can survive even if its
                // separate watch append failed or was interrupted.
                let receipt=event["result"].as_str().filter(|text|text.len()<=32768)
                    .and_then(|text|crate::json_bounds::parse(text.as_bytes()).ok());
                if let Some(receipt)=receipt.filter(|value|value["followup_persisted"].is_boolean())
                    && let Some(id)=receipt["id"].as_str() {
                    if !crate::storage::valid_name(id) || id.len()>40 {
                        bail!("saved queue tool result id invalid");
                    }
                    watched.insert(id.to_owned());
                    if watched.len()>256 {bail!("saved queue watch count exceeds limit");}
                }
            },
            Some("tui_queue_followup_start")=>{
                for id in event["ids"].as_array().context("saved followup ids invalid")? {
                    let id=id.as_str().context("saved followup id invalid")?;
                    if !crate::storage::valid_name(id) || id.len()>40 {
                        bail!("saved followup id invalid");
                    }
                    if watched.contains(id) {starting.insert(id.to_owned());}
                    if event["delivery_version"]==1 {typed.insert(id.to_owned());}
                }
            },
            Some("tui_queue_followup_start_failed")=>{
                for id in event["ids"].as_array().context("saved failed followup ids invalid")? {
                    let id=id.as_str().context("saved failed followup id invalid")?;
                    if !crate::storage::valid_name(id) || id.len()>40 {
                        bail!("saved failed followup id invalid");
                    }
                    starting.remove(id);
                    watched.insert(id.to_owned());
                    if watched.len()>256 {bail!("saved queue watch count exceeds limit");}
                }
            },
            Some("user")=>{
                if let Some(ids)=event["queue_followup_ids"].as_array() {
                    if ids.len()>16 {bail!("followup receipt exceeds bound");}
                    for id in ids {
                        let id=id.as_str().context("invalid followup receipt")?;
                        if typed.remove(id) && starting.remove(id) {watched.remove(id);}
                    }
                }
                if event["text"].as_str().is_some_and(|text|
                    text.starts_with("Automatic hrns queue completion, not a new user instruction.")) {
                    for id in starting.clone() {if !typed.contains(&id) {starting.remove(&id);watched.remove(&id);}}
                }
            },
            Some("tui_worker_exit")=>{
                // A failed foreground turn does not cancel a job already
                // accepted by the independent queue parent.
                starting.clear();
            },
            _=>{},
        }
    }
    if let Some(snapshot)=crate::storage::Storage::load_snapshot(root,session)?
        && let Some(received)=snapshot["queue_followup_received"].as_object() {
        if received.len()>256 {bail!("followup receipt count exceeds bound");}
        for (id,digest) in received {
            if !crate::storage::valid_name(id) || id.len()>40 || !digest.as_str().is_some_and(|value|
                value.len()==64 && value.bytes().all(|byte|byte.is_ascii_digit() || (b'a'..=b'f').contains(&byte))) {
                bail!("invalid saved followup receipt");
            }
            if typed.contains(id) {watched.remove(id);}
        }
    }
    Ok(watched)
}

pub(super) fn interrupted_followup(root:&Path,session:&str) -> Result<Option<Vec<String>>> {
    let Some(snapshot)=crate::storage::Storage::load_snapshot(root,session)? else {return Ok(None);};
    if snapshot["completed"]==true || saved_auto_recovery(root,session)?.1 {return Ok(None);}
    let Some(ids)=snapshot["queue_followup_active"].as_array() else {return Ok(None);};
    if ids.is_empty() || ids.len()>16 {bail!("invalid active followup batch");}
    let mut result=Vec::new();
    for id in ids {
        let id=id.as_str().context("invalid active followup id")?;
        if !crate::storage::valid_name(id) || id.len()>40 || result.iter().any(|old|old==id)
            || !snapshot["queue_followup_received"][id].is_string() {bail!("active followup lacks receipt");}
        result.push(id.to_owned());
    }
    Ok(Some(result))
}

pub(super) fn saved_auto_hops(root:&Path,session:&str) -> Result<usize> {
    Ok(saved_auto_recovery(root,session)?.0)
}

pub(super) fn saved_auto_recovery(root:&Path,session:&str) -> Result<(usize,bool)> {
    if !crate::storage::valid_name(session) {bail!("invalid session name");}
    let dir=crate::confined::Confined::private_state(root)?;
    let file=match dir.private_file(&format!("{session}.jsonl"),libc::O_RDONLY) {
        Ok(file)=>file,
        Err(error) if error.kind()==io::ErrorKind::NotFound=>return Ok((0,false)),
        Err(error)=>return Err(error.into()),
    };
    let mut bytes=Vec::new();
    file.take(16*1024*1024+1).read_to_end(&mut bytes)?;
    if bytes.len()>16*1024*1024 {bail!("session event log exceeds bound");}
    let end=bytes.iter().rposition(|byte|*byte==b'\n').map_or(0,|index|index+1);
    let mut hops=0usize;
    let mut cancelled=false;
    for line in bytes[..end].split(|byte|*byte==b'\n').filter(|line|!line.is_empty()) {
        let event:Value=crate::json_bounds::parse(line)?;
        match event["type"].as_str() {
            Some("tui_queue_followup_start" | "tui_queue_followup_resume")=>hops=(hops+1).min(8),
            Some("run_start")=>cancelled=false,
            Some("tui_worker_exit") if event["interrupted"]==true=>cancelled=true,
            Some("user") if event["queue_followup_ids"].is_null()
                && event["text"].as_str().is_some_and(|text|
                    !text.starts_with("Automatic hrns queue completion, not a new user instruction."))=>hops=0,
            _=>{},
        }
    }
    Ok((hops,cancelled))
}

pub(super) fn restore_auto_watches(args:&Args, watched:&mut BTreeSet<String>,
    jobs:&mut BTreeMap<String,String>, ready:&[(String,String,Value)], log:&mut VecDeque<LogLine>) {
    match interrupted_followup(&args.root,&args.session) {
        Ok(Some(ids))=>push(log,format!("受理済みジョブ {} の継続が未完了です。保存状態を確認し、新しいコメントを送信するとセッションを続けられます。",ids.join(", "))),
        Err(error)=>push(log,format!("継続の受理状態を確認できませんでした: {error}")),
        Ok(None)=>{},
    }
    match saved_auto_watches(&args.root,&args.session) {
        Ok(saved)=>for id in saved {
            if !jobs.contains_key(&id) && !ready.iter().any(|(_,queued,_)|queued==&id) {
                watched.insert(id.clone());
                jobs.insert(id,args.session.clone());
            }
        },
        Err(error)=>push(log,format!("保存済みジョブの自動追跡を復元できませんでした: {error}。/jobs で確認してください。")),
    }
}

pub(super) fn persist_queue_watch(root:&Path,session:&str,id:&str) -> Result<()> {
    crate::storage::Storage::open(root)?.append(session,
        &json!({"type":"tui_queue_watch","id":id}))
}

pub(super) fn retry_queue_watch(root:&Path,pending:&mut BTreeMap<String,String>,
    auto_jobs:&mut BTreeMap<String,String>) -> Result<Option<String>> {
    let Some((id,session))=pending.iter().next().map(|(id,session)|(id.clone(),session.clone()))
        else {return Ok(None)};
    persist_queue_watch(root,&session,&id)?;
    pending.remove(&id);
    auto_jobs.insert(id.clone(),session);
    Ok(Some(id))
}

pub(super) fn history(args: &Args, log: &mut VecDeque<LogLine>, recall: &mut PromptRecall) {
    reset_context_meter();
    replay_history(args, log, recall);
}

pub(crate) fn saved_transcript_text(args: &Args) -> Result<String> {
    // Reject a damaged journal instead of silently writing its diagnostic as a transcript.
    crate::interactive::views::journal_tail(&args.root, &args.session)?;
    let mut log = VecDeque::new();
    replay_history(args, &mut log, &mut PromptRecall::default());
    Ok(transcript_text(&log))
}

pub(super) fn transcript_text(log: &VecDeque<LogLine>) -> String {
    log.iter().map(|line| format!("{}\n", line.text)).collect()
}

fn replay_history(args: &Args, log: &mut VecDeque<LogLine>, recall: &mut PromptRecall) {
    let replay = (|| -> Result<bool> {
        let Some(events) = crate::interactive::views::journal_tail(&args.root, &args.session)? else {
            return Ok(false);
        };
        for event in events {
            match event["type"].as_str() {
                Some("user") => if let Some(text) = event["text"].as_str() {
                    push(log, format!("あなた: {text}")); recall.remember(crate::turn_input::original_event(&event));
                },
                Some("user_note") => if let Some(text) = event["text"].as_str() {
                    push(log, format!("あなた: {text}"));
                },
                Some("assistant") => {
                    let line = assistant_line(&event);
                    if !line.is_empty() { push(log, line); }
                },
                Some("compaction") => push(log, compaction_line(&event)),
                Some("tool_start") => push_event(log, tool_start_line(&event)),
                Some("tool_end") => push_event(log, tool_line(&event)),
                // As live: a tool or budget ending has no assistant event to restore it.
                Some("done") if event["source"] != "message" => {
                    if let Some(text) = event["text"].as_str().filter(|text| !text.is_empty()) {
                        push(log, text);
                    }
                },
                Some("queue_yield") => push(log, format!("ジョブ {} を親に渡し、結果待ちに移りました。",
                    event["id"].as_str().unwrap_or("?"))),
                Some("approval_needed") => push(log, format!("承認待ち: {}\n/approve {} または /deny {}",
                    event["summary"], event["code"].as_str().unwrap_or(""), event["code"].as_str().unwrap_or(""))),
                Some("approval_denied") => push(log, format!("拒否を記録しました: {}", event["summary"])),
                Some("tui_worker_exit") => push(log, worker_exit_line(&event)),
                _ => {},
            }
        }
        Ok(true)
    })();
    match replay {
        Ok(true) => return,
        Ok(false) => {},
        Err(error) => push(log, format!("イベント履歴を読み込めませんでした: {error}")),
    }
    let loaded =
        crate::storage::Storage::open(&args.root).and_then(|storage| storage.load(&args.session));
    match loaded {
        Ok(Some(state)) => {
            if let Some(messages) = state["messages"].as_array() {
                for message in messages {
                    let Some(text) = message["content"].as_str() else {
                        continue;
                    };
                    match message["role"].as_str() {
                        Some("user") => { push(log, format!("あなた: {text}")); recall.remember(crate::turn_input::original_message(message)); },
                        Some("assistant") => push(log, format!("◆ hrns  {text}")),
                        _ => {}
                    }
                }
            }
        }
        Ok(None) => {}
        Err(e) => push(log, format!("履歴を読み込めませんでした: {e}")),
    }
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub(crate) enum RunFinal { InProgress, Completed, Answered, Partial, Blocked, Failed, Queued, Unknown }

impl RunFinal {
    pub(crate) fn finished(self) -> bool { !matches!(self, Self::InProgress | Self::Unknown) }
    pub(crate) fn as_str(self) -> &'static str {
        match self {
            Self::InProgress => "in_progress",
            Self::Completed => "completed",
            Self::Answered => "answered",
            Self::Partial => "partial",
            Self::Blocked => "blocked",
            Self::Failed => "failed",
            Self::Queued => "queued",
            Self::Unknown => "unknown",
        }
    }
}

pub(crate) fn latest_run_state(args: &Args) -> Result<Option<RunFinal>> {
    latest_run_state_from(args, 0)
}

pub(crate) fn latest_run_state_from(args: &Args, offset: u64) -> Result<Option<RunFinal>> {
    let dir = crate::confined::Confined::private_state(&args.root)?;
    let mut file = match dir.private_file(&format!("{}.jsonl", args.session), libc::O_RDONLY) {
        Ok(file) => file,
        Err(error) if error.kind() == io::ErrorKind::NotFound => return Ok(None),
        Err(error) => return Err(error.into()),
    };
    file.seek(SeekFrom::Start(offset))?;
    let mut bytes = Vec::new();
    Read::by_ref(&mut file).take(16 * 1024 * 1024 + 1).read_to_end(&mut bytes)?;
    if bytes.len() > 16 * 1024 * 1024 { return Err(crate::err!("session event log exceeds bound")); }
    let end = bytes.iter().rposition(|byte| *byte == b'\n').map_or(0, |index| index + 1);
    if end < bytes.len() { return Ok(None); }
    let mut final_event = None;
    for line in bytes[..end].split(|byte| *byte == b'\n').filter(|line| !line.is_empty()) {
        let event: Value = crate::json_bounds::parse(line)?;
        match event["type"].as_str() {
            Some("run_start") => final_event = Some(RunFinal::InProgress),
            Some("done") if final_event.is_some() => final_event = Some(match event["status"].as_str() {
                None | Some("completed") => RunFinal::Completed,
                Some("answered") => RunFinal::Answered,
                Some("partial") => RunFinal::Partial,
                Some("blocked") => RunFinal::Blocked,
                Some("failed") => RunFinal::Failed,
                _ => RunFinal::Unknown,
            }),
            Some("queue_yield") if final_event.is_some() => final_event = Some(RunFinal::Queued),
            _ => {},
        }
    }
    Ok(final_event)
}

pub(super) fn restored_session_status(args: &Args) -> String {
    match latest_run_state(args).ok().flatten() {
        Some(RunFinal::Partial) => "一部完了 · コメントを送信".into(),
        Some(RunFinal::Blocked) => "作業保留 · コメントを送信".into(),
        Some(RunFinal::Failed) => "作業失敗 · コメントを送信".into(),
        Some(RunFinal::InProgress) => "前回中断 · コメントを送信".into(),
        Some(RunFinal::Unknown) => "前回結果不明 · コメントを送信".into(),
        Some(RunFinal::Queued) => "常駐ジョブ待ち · /jobs で確認".into(),
        None | Some(RunFinal::Completed | RunFinal::Answered) => "待機".into(),
    }
}

pub(super) use crate::interactive::views::session_usage;

pub(super) fn status_line(args: &Args, config: &Config, running: bool) -> Result<String> {
    let usage = session_usage(args)?.map_or("確認できません".to_owned(), |(requests, tokens, estimated)|
        format!("{requests} 回 · {tokens} tokens{}", if estimated { "（推定）" } else { "" }));
    let state = if running { "実行中".to_owned() } else { restored_session_status(args) };
    let direct_exec = args.allow_exec && !args.read_only;
    let child_exec = child_exec_mode(args, config);
    let queue_status = if let Some(path) = &args.web_queue {
        match crate::daemon::WebQueue::open(path, &args.root, args.queue_workspace_id.as_deref())
            .and_then(|queue| queue.status()) {
            Ok(snapshot) => queue_status_line(&snapshot),
            Err(error) => format!(" · ジョブ状態を取得できませんでした: {error}"),
        }
    } else { " · ジョブキュー未接続".to_owned() };
    Ok(format!("実行状況{queue_status} · セッション {} · 作業 {} · モデル累計 {usage} · 1回の作業上限 {} requests / {} tokens（送信前判定） · 直接 exec {} · 子ワーカー exec {}",
        args.session, state, config.max_requests, config.max_total_tokens,
        if direct_exec { "有効" } else { "無効" },
        match child_exec {
            ChildExecMode::External => "有効（隔離 executor）",
            ChildExecMode::Docker => "有効（宣言ファイル + Docker）",
            ChildExecMode::NoBudget => "不可（委譲予算 0）",
            ChildExecMode::Unavailable => "不可（隔離 executor 未設定）",
            ChildExecMode::Disabled => "無効",
        }))
}

pub(super) fn queue_status_line(snapshot: &Value) -> String {
    let mut queued = 0usize;
    let mut policy_waiting = 0usize;
    let mut running = 0usize;
    let mut unknown = 0usize;
    if let Some(jobs) = snapshot["jobs"].as_array() {
        for job in jobs {
            match job["status"].as_str() {
                Some("queued") => {
                    queued += 1;
                    if job["waiting_for_parent_policy"] == true {
                        policy_waiting += 1;
                    }
                },
                Some("running") if snapshot["owner_active"] == true => running += 1,
                Some("running" | "unknown") => unknown += 1,
                _ => {},
            }
        }
    }
    let parent = if snapshot["owner_active"] == true { "稼働中" }
        else if snapshot["owner_lease_active"] == true { "旧リースの期限待ち" }
        else { "停止中" };
    let policy_note = if policy_waiting > 0 {
        format!("（うち親設定待ち {policy_waiting}）")
    } else { String::new() };
    format!(" · 常時稼働親 {parent} · ジョブ 待機 {queued}{policy_note} / 実行 {running} / 未確定 {unknown}")
}

#[derive(Clone, Copy, PartialEq, Eq)]
pub(super) enum ChildExecMode { External, Docker, NoBudget, Unavailable, Disabled }

pub(super) fn child_exec_mode(args: &Args, config: &Config) -> ChildExecMode {
    if !args.allow_exec || args.read_only { return ChildExecMode::Disabled; }
    if config.max_subagents == 0 { return ChildExecMode::NoBudget; }
    if config.executor_stdio || config.executor_socket.is_some() { return ChildExecMode::External; }
    if config.docker["images"].as_array().is_some_and(|images| !images.is_empty()) {
        return ChildExecMode::Docker;
    }
    ChildExecMode::Unavailable
}

pub(super) fn saved_plan_view(root: &Path, session: &str) -> Result<DetailView> {
    let items = crate::interactive::views::plan(root, session)?;
    if items.is_empty() {
        return Ok(DetailView::new(format!("作業計画 · {session}"), "計画なし".into(),
            "このセッションには保存済みの作業計画がありません。"));
    }
    let mut lines = Vec::with_capacity(items.len());
    for (index, item) in items.iter().enumerate() {
        let id = item["id"].as_str().unwrap_or_default();
        let description = item["description"].as_str().unwrap_or_default();
        let status = item["status"].as_str().unwrap_or_default();
        let evidence = item["evidence"].as_str().unwrap_or_default();
        let label = match status {"pending"=>"未着手","in_progress"=>"進行中","done"=>"完了",_=>"保留"};
        lines.push(format!("{}. [{label}] {description} ({id}){}",index+1,
            if evidence.is_empty() {String::new()} else {format!("\n   根拠: {evidence}")}));
    }
    Ok(DetailView::new(format!("作業計画 · {session}"),format!("{} 件 · 保存済み",items.len()),&lines.join("\n")))
}

/// Most recently written conversation journal under `.hrns/`, if any.
pub(super) fn latest_session(root: &Path) -> Option<String> {
    let state=crate::confined::Confined::private_state(root).ok()?;
    state.names(1024).ok()?.into_iter().filter_map(|entry| {
            let name=entry.to_str()?;
            let stem=name.strip_suffix(".jsonl")?;
            if !crate::storage::valid_name(stem) || stem.len()>48 || stem=="memory" {return None;}
            let file=state.private_file(name,libc::O_RDONLY).ok()?;
            let modified=file.metadata().ok()?.modified().ok()?;
            crate::storage::session_has_conversation(&file).then_some((modified,stem.to_owned()))
        })
        .max().map(|(_, stem)| stem)
}

pub(super) fn completed_status(elapsed: Duration) -> String {
    let seconds = elapsed.as_secs();
    let mut status = format!("終了 0 · 完了 {}分{:02}秒", seconds / 60, seconds % 60);
    let now = unsafe { libc::time(std::ptr::null_mut()) };
    let mut local = std::mem::MaybeUninit::<libc::tm>::uninit();
    if !unsafe { libc::localtime_r(&now, local.as_mut_ptr()) }.is_null() {
        let local = unsafe { local.assume_init() };
        status.push_str(&format!(" ({:02}:{:02})", local.tm_hour, local.tm_min));
    }
    status
}

/// A readable local timestamp plus a unique suffix for simultaneous starts.
pub(crate) fn fresh_session_name() -> Result<String> {
    let mut bytes = [0; 16];
    getrandom::getrandom(&mut bytes).context("new conversation identity unavailable")?;
    let suffix = u128::from_be_bytes(bytes);
    let now = unsafe { libc::time(std::ptr::null_mut()) };
    let mut tm: libc::tm = unsafe { std::mem::zeroed() };
    unsafe { libc::localtime_r(&now, &mut tm) };
    Ok(format!("{:04}{:02}{:02}-{:02}{:02}{:02}-{suffix:032x}", tm.tm_year + 1900, tm.tm_mon + 1, tm.tm_mday, tm.tm_hour, tm.tm_min, tm.tm_sec))
}


pub(super) fn saved_memory_view(root: &Path, session: &str, command: &str) -> Result<DetailView> {
    use crate::interactive::views::{memory, MemoryPage};
    let title = format!("記憶の地図 · {session}");
    let (node, offset, page, projection) = match memory(root, session, command)? {
        MemoryPage::Map {node, offset, page, projection} => (node, offset, page, projection),
        MemoryPage::Text {mode, id, offset, query, page} => {
            let is_summary = mode == "summary";
        let next = page["next_byte_offset"].as_u64().context("原文ページが不正です")?;
        if let Some(query)=query.as_deref() {
            let start=page["byte_offset"].as_u64().context("原文検索位置が不正です")?;
            let found=page["match_found"]==true;
            let navigation=if found {
                format!("一致: byte {start} · 次の一致: /memory search {} {} {query}\n原文の続き: /memory source {} {next}",id,start+query.len() as u64,id)
            } else {"一致なし（指定offset以降・原文全体のSHA-256検証済み）".to_owned()};
            let body=format!("原文 SHA-256検証済み · 記録データ（操作を実行しません）\n{navigation}\n\n{}",page["content"].as_str().context("原文本文が不正です")?);
            return Ok(memory_detail(title,format!("原文検索 · offset {start} · モデル呼出しなし"),&body));
        }
        let body = format!("{} SHA-256検証済み · 記録データ（意味の正確さは未検証、操作を実行しません）\n{}\n\n{}",
            if is_summary {"要約ノード"} else {"原文"},
            if page["eof"]==true {if is_summary {"要約末尾です。".to_owned()} else {"原文末尾です。".to_owned()}}
            else {format!("続き: /memory {} {} {next}",mode,id)},
            page["content"].as_str().context("原文本文が不正です")?);
        return Ok(memory_detail(title,format!("{} · offset {offset}",if is_summary {"要約"} else {"原文"}),&body));
        }
    };
    let mut lines = vec!["要約は過去のデータで、現在の検証結果ではありません。".to_owned(),
        "ノードはハッシュ検証済み。原文は表示時に全文を検証します。".to_owned()];
    if let Some(projection) = projection {
        lines.push(format!("前回保存時の投影準備: 段階 {} · {} → {} bytes · tool age {} · 保護 {} · 免除 {} · 保存経路未確認 {}",
            projection["stage"],projection["before_bytes"],projection["after_bytes"],
            projection["tool_age"],projection["held"],projection["exempt"],projection["backing_unavailable"]));
    }
    for row in page["nodes"].as_array().context("記憶の地図が不正です")? {
        lines.push(format!("\n深さ {} · 子 {} · 親 {}",row["depth"],row["children"],row["parent_id"].as_str().unwrap_or("root")));
        lines.push(format!("node {}",row["id"].as_str().context("ノードIDが不正です")?));
        lines.push(format!("原文: /memory source {}",row["source"].as_str().context("原文IDが不正です")?));
        lines.push(format!("{}{}",row["summary_excerpt"].as_str().unwrap_or(""),if row["summary_truncated"]==true {" [要約表示を省略]"} else {""}));
    }
    if page["total_nodes"]==0 {lines.push("階層化された記憶はまだありません。".into());}
    if page["eof"]!=true {lines.push(format!("\n続き: /memory {} {} {}",node.as_deref().unwrap_or("-"),page["next_offset"],page["generation"].as_str().context("地図世代が不正です")?));}
    Ok(memory_detail(title,format!("{}ノード · offset {offset} · モデル呼出しなし",page["total_nodes"]),&lines.join("\n")))
}

// These pages have their own byte bounds. Preserve every display line so the next
// source offset never skips a tail clipped by the generic text preview's limits.
fn memory_detail(title: String, status: String, body: &str) -> DetailView {
    let mut view = DetailView::new(title,status,"");
    view.lines = safe(body).lines().map(str::to_owned).collect();
    view
}
