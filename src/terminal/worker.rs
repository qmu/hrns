//! The worker process, its output reader and the private inference broker.
use super::*;
use crate::mcp_security::turn_handoff::{DeferredTurn, Handoff};

pub(crate) struct Process {
    pub(super) child: Child,
    pub(super) stopping: Option<Instant>,
    pub(super) escalated: bool,
    pub(super) failure_reason: Arc<Mutex<Option<&'static str>>>,
    pub(super) temporary_directory: Option<PathBuf>,
    pub(super) turn_handoff: Option<Handoff>,
    pub(crate) ask_input: Option<Arc<Mutex<std::process::ChildStdin>>>,
}
impl Process {
    pub(crate) fn id(&self) -> u32 { self.child.id() }
    pub(super) fn failure_reason(&self) -> Option<&'static str> {
        self.failure_reason.lock().ok().and_then(|reason| *reason)
    }
    pub(crate) fn stop(&mut self) {
        if self.stopping.is_none() {
            self.turn_handoff.take();
            if matches!(self.child.try_wait(), Ok(None)) {
                unsafe {
                    libc::kill(-(self.child.id() as i32), libc::SIGTERM);
                }
            }
            self.stopping = Some(Instant::now());
        }
    }
    pub(crate) fn poll(&mut self) -> Result<Option<std::process::ExitStatus>> {
        let status = self.child.try_wait()?;
        if self
            .stopping
            .is_some_and(|t| t.elapsed() > Duration::from_secs(5))
            && status.is_none()
            && !self.escalated
        {
            unsafe {
                libc::kill(-(self.child.id() as i32), libc::SIGKILL);
            }
            self.escalated = true;
        }
        Ok(status)
    }
}
impl Drop for Process {
    fn drop(&mut self) {
        if self.child.try_wait().ok().flatten().is_none() {
            self.stop();
            let until = Instant::now() + Duration::from_secs(5);
            while Instant::now() < until {
                if self.child.try_wait().ok().flatten().is_some() {break;}
                std::thread::sleep(Duration::from_millis(20));
            }
            if matches!(self.child.try_wait(), Ok(None)) {
                unsafe {libc::kill(-(self.child.id() as i32), libc::SIGKILL);}
            }
            let _ = self.child.wait();
        }
        self.turn_handoff.take();
        if let Some(directory)=self.temporary_directory.take() {
            // The broker's last provider-error receipt (protocol vocabulary only)
            // outlives the run directory so a failed request can be explained.
            let receipt=directory.join("broker/provider-error.json");
            if let (true,Some(base))=(receipt.is_file(),directory.parent()) {
                let _=fs::copy(&receipt,base.join("last-provider-error.json"));
            }
            let _=fs::remove_dir_all(directory);
        }
    }
}

pub(super) fn classify_worker_error(detail: &str) -> Option<&'static str> {
    match detail.rsplit(": ").next().unwrap_or(detail).trim() {
        "Provider usage limit reached; automatic retries stopped. Work is incomplete; inspect saved results and provider usage settings before continuing." => Some("provider_usage_limit"),
        "model token budget exhausted" => Some("token_budget"),
        "model request budget exhausted" => Some("request_budget"),
        "agent turn budget exhausted; session saved" => Some("turn_budget"),
        "provider output token limit reached; partial output discarded" => Some("output_limit"),
        "provider credentials unavailable; check sign-in" => Some("provider_auth"),
        "provider stream failed" | "provider stream failed; not retried"
        | "provider transport failure or timeout; request was not retried" => Some("provider_transport"),
        _ => None,
    }
}

pub(crate) enum WorkerMessage {
    #[cfg(target_os = "macos")]
    Desktop(Value),
    Activity(Option<(String, Instant)>), Line(String), Tool(&'static str, String), TurnStats(String), Preview(String), PreviewDone, QueuedJob(String,bool), Ask(Value), McpRefreshed(crate::interactive::views::McpRefresh),
    /// A finished tool's output, shown in the conversation only while Ctrl+O expands it.
    Detail(String),
    /// A team member's state changed; the live board needs a redraw.
    Agents }

pub(super) fn output(reader: impl Read + Send + 'static, tx: mpsc::SyncSender<WorkerMessage>, stderr: bool,
    failure_reason: Option<Arc<Mutex<Option<&'static str>>>>,
    mut queue_start: Option<Box<dyn FnMut() -> Result<()> + Send>>) {
    std::thread::spawn(move || {
        let mut reader = io::BufReader::new(reader);
        let mut started = std::collections::HashMap::<String, (String, Instant)>::new();
        loop {
            let mut bytes = Vec::new();
            let n = reader
                .by_ref()
                .take(1024 * 1024 + 1)
                .read_until(b'\n', &mut bytes);
            if !matches!(n, Ok(n) if n>0) {
                break;
            }
            if bytes.len() > 1024 * 1024 {
                let _ = tx.send(WorkerMessage::Line("出力が上限を超えました".into()));
                break;
            }
            let parsed = (!stderr).then(|| crate::json_bounds::parse(&bytes).ok()).flatten();
            match parsed.as_ref().and_then(|value| value["type"].as_str()) {
                #[cfg(target_os = "macos")]
                Some("tui_desktop") => {
                    if tx.send(WorkerMessage::Desktop(parsed.unwrap())).is_err() { break; }
                    continue;
                }
                Some("tui_queue_start") => {
                    if let Some(start) = &mut queue_start && let Err(error) = start() {
                        let _ = tx.send(WorkerMessage::Line(format!("常駐ジョブキューを起動できませんでした: {error}")));
                    }
                    continue;
                }
                Some("tui_ask") => {
                    if tx.send(WorkerMessage::Ask(parsed.unwrap())).is_err() { break; }
                    continue;
                }
                Some("tui_mcp_refreshed") => {
                    if let Ok(result) = serde_json::from_value(parsed.unwrap()["result"].clone())
                        && tx.send(WorkerMessage::McpRefreshed(result)).is_err() { break; }
                    continue;
                }
                _ => {}
            }
            let text = String::from_utf8_lossy(&bytes);
            let queued_job = parsed.as_ref().and_then(|value| {
                let event = value.get("event").unwrap_or(value);
                if event["type"] != "tool_end" || !queue_submission_tool(event["name"].as_str()) || event["is_error"] == true {
                    return None;
                }
                let result = crate::json_bounds::parse(event["result"].as_str()?.as_bytes()).ok()?;
                result["id"].as_str().map(|id| (id.to_owned(), result["followup_persisted"] == true))
            });
            let mut after = None;
            // A finished tool's output follows its result row.
            let mut pending_detail = None;
            let mut tool_kind = None;
            let message = if stderr {
                let line = text.trim_end();
                if line == "stack traceback:" || line.starts_with('\t') { String::new() }
                else if let Some(detail) = line.strip_prefix("hrns:") {
                    let detail=detail.trim_start();
                    let detail=detail.strip_prefix("runtime error:").unwrap_or(detail);
                    if let Some(reason) = classify_worker_error(detail)
                        && let Some(slot) = &failure_reason
                        && let Ok(mut slot) = slot.lock() { *slot = Some(reason); }
                    format!("エラー: {}", detail.rsplit(": ").next().unwrap_or(detail).trim())
                } else { text.into_owned() }
            } else {
                match parsed {
                    Some(v) => {
                        let e = v.get("event").unwrap_or(&v);
                        match e["type"].as_str().unwrap_or("") {
                            "model_preview" => {
                                if let Some(delta)=e["delta"].as_str().filter(|delta|delta.len()<=4096)
                                    && tx.send(WorkerMessage::Preview(delta.to_owned())).is_err() {break;}
                                String::new()
                            }
                            "assistant" => {
                                after = assistant_usage_line(e);
                                assistant_line(e)
                            }
                            "skill_diagnostic" if e["code"] == "mcp_pin_invalidated" =>
                                e["text"].as_str().unwrap_or_default().to_owned(),
                            "compaction" => compaction_line(e),
                            "user_note" => "  ✎ 追記をモデルへ渡しました".to_owned(),
                            "memory_projection" => format!("  記憶の投影準備 · 段階 {} · {} → {} bytes{}{}{}",
                                e["stage"],e["before_bytes"],e["after_bytes"],
                                if e["held"]==true {" · 未検証状態を保護"} else {""},
                                if e["exempt"]==true {" · 親Luaで減衰免除"} else {""},
                                if e["backing_unavailable"]==true {" · 保存経路未確認、全文維持"} else {""}),
                            "model_activity" => match e["phase"].as_str() {
                                // Waiting is shown live on the composer rule, not as history.
                                Some("started") => { if tx.send(WorkerMessage::Activity(Some(("応答待ち".into(), Instant::now())))).is_err() {break;} String::new() }
                                Some("finished") => {
                                    if tx.send(WorkerMessage::PreviewDone).is_err() {break;}
                                    if tx.send(WorkerMessage::Activity(None)).is_err() {break;}
                                    let seconds = e["elapsed_ms"].as_u64().unwrap_or(0) / 1000;
                                    if e["ok"] == true { String::new() }
                                    else { format!("◇ モデル呼び出し失敗 · {seconds}秒") }
                                }
                                _ => String::new(),
                            },
                            // User input is rendered at submission. Final model
                            // text is already present in the assistant event.
                            "done" if e["source"] != "message" => {
                                if e["source"] == "provider" && e["status"] == "failed"
                                    && e["reason_code"] == "provider_invalid_request"
                                    && let Some(slot) = &failure_reason && let Ok(mut slot) = slot.lock() {
                                    *slot = Some("provider_invalid_request");
                                }
                                e["text"].as_str().unwrap_or("").to_owned()
                            }
                            "agent" => {
                                let route = [e["harness"].as_str(), e["model"].as_str(), e["effort"].as_str(), e["service_tier"].as_str()]
                                    .into_iter().flatten().filter(|s| !s.is_empty()).collect::<Vec<_>>().join(" ");
                                let row = super::render::AgentRow { run: e["run"].as_u64().unwrap_or(0), index: e["index"].as_u64().unwrap_or(0),
                                    member: e["member"].as_str().unwrap_or("").to_owned(), route: route.clone(),
                                    title: e["title"].as_str().unwrap_or("").to_owned(), status: e["status"].as_str().unwrap_or("").to_owned(),
                                    line: e["line"].as_str().unwrap_or("").to_owned(), elapsed_ms: e["elapsed_ms"].as_u64().unwrap_or(0),
                                    at: Instant::now() };
                                let finished = row.status != "running";
                                let line = finished.then(|| {
                                    let mark = if row.status == "completed" { "✓" } else { "✗" };
                                    let verdict = match e["verdict"].as_str() { Some("pass") => " · 合格", Some("fail") => " · 不合格", Some(_) => " · 判定なし", None => "" };
                                    let reason = e["reason"].as_str().map(|r| format!(" · {r}")).unwrap_or_default();
                                    format!("  {mark} {} · {} · {} · {}{verdict}{reason}", row.member, route, row.title,
                                        super::render::compact_elapsed(row.elapsed_ms / 1000))
                                });
                                if let Ok(mut rows) = super::render::AGENTS.lock() {
                                    rows.retain(|r| r.run == row.run && r.index != row.index);
                                    rows.push(row);
                                    rows.sort_by_key(|r| r.index);
                                }
                                if finished && let Some(answer) = e["answer"].as_str().filter(|a| !a.trim().is_empty()) {
                                    pending_detail = Some(answer.lines().take(30).collect::<Vec<_>>().join("\n"));
                                }
                                if tx.send(WorkerMessage::Agents).is_err() {break;}
                                line.unwrap_or_default()
                            }
                            "tool_start" => {
                                tool_kind = Some("tool_start");
                                let line = tool_start_line(e);
                                let activity = (line.trim_start_matches("  ▶ ").to_owned(), Instant::now());
                                if let Some(id) = e["call_id"].as_str() { started.insert(id.to_owned(), activity.clone()); }
                                if tx.send(WorkerMessage::Activity(Some(activity))).is_err() {break;}
                                // The todo list itself is the record; its start row adds nothing.
                                if e["name"] == "todo" { String::new() } else { line }
                            }
                            // Live output stays off the history, as in Claude Code: the running row shows
                            // its latest line, and the finished tool keeps only its result. /tools has it all.
                            "tool_output" => {
                                let text = safe(e["text"].as_str().unwrap_or(""));
                                if let Some(last) = text.lines().map(str::trim).rfind(|line| !line.is_empty())
                                    && let Some((phase, since)) = started.values().max_by_key(|(_, since)| *since).cloned()
                                    && tx.send(WorkerMessage::Activity(Some((format!("{} ⎿ {}", phase.split(" · ").next().unwrap_or(&phase), clip(last, 120)), since)))).is_err() {break;}
                                String::new()
                            }
                            "tool_output_limit" => String::new(),
                            "queue_yield" => format!("ジョブ {} を親に渡し、結果待ちに移りました。",
                                e["id"].as_str().unwrap_or("?")),
                            "executor_recovery" => "中断した工程のコンテナーを回収しました。実行結果は不明です。自動再実行はしていません。".to_owned(),
                            "ssh_recovery" => "中断したSSH配備を回収しました。前の仕事の結果は不明です。自動再実行はしていません。".to_owned(),
                            "scratch_recovery" => "中断した工程の作業領域を回収しました。結果は不明のまま、自動再実行はしていません。".to_owned(),
                            "secret_recovery" => "前回の HTTPS 操作は結果不明です。自動再送はしていません。".to_owned(),
                            "pipeline_step" => format!(
                                "工程 {}: {}",
                                e["step"].as_str().unwrap_or("?"),
                                e["status"].as_str().unwrap_or("unknown")
                            ),
                            "harness_round" => harness_round_line(e),
                            "tool_end" => {
                                tool_kind = Some("tool_end");
                                // The todo extension's list shows as a checklist, as in Claude Code.
                                let line = match (e["name"].as_str(), e["result"].as_str()) {
                                    (Some("todo"), Some(list)) if e["is_error"] != true =>
                                        list.lines().take(20).map(|item| format!("    {}", safe(item))).collect::<Vec<_>>().join("\n"),
                                    _ => tool_line(e),
                                };
                                if e["name"] != "todo" && let Some(result) = e["result"].as_str().filter(|r| !r.trim().is_empty()) {
                                    let lines: Vec<&str> = result.lines().collect();
                                    let mut detail = lines.iter().take(30).map(|l| format!("      │ {}", safe(&clip(l, 300)))).collect::<Vec<_>>().join("\n");
                                    if lines.len() > 30 { detail.push_str(&format!("\n      │ … ほか {} 行（/tools で全文）", lines.len() - 30)); }
                                    pending_detail = Some(detail);
                                }
                                // Shown only when it is long enough to matter.
                                let took = e["call_id"].as_str().and_then(|id| started.remove(id)).map(|(_, at)| at.elapsed());
                                let active = started.values().max_by_key(|(_, since)| *since).cloned();
                                if tx.send(WorkerMessage::Activity(active)).is_err() {break;}
                                match took { Some(d) if d.as_millis() >= 1000 && !line.is_empty() => format!("{line} · {:.1}秒", d.as_secs_f64()), _ => line }
                            }
                            "approval_needed" => format!(
                                "承認待ち: {}\n/approve {} または /deny {}",
                                e["summary"],
                                e["code"].as_str().unwrap_or(""),
                                e["code"].as_str().unwrap_or("")
                            ),
                            "approval_denied" => format!("拒否を記録しました: {}", e["summary"]),
                            _ if v.get("error").is_some() => format!("エラー: {}", v["error"]),
                            _ => String::new(),
                        }
                    }
                    None => text.into_owned(),
                }
            };
            if !message.is_empty() {
                let message = match tool_kind {
                    Some(kind) => WorkerMessage::Tool(kind, message),
                    None => WorkerMessage::Line(message),
                };
                if tx.send(message).is_err() { break; }
            }
            if let Some(detail) = pending_detail.take() && tx.send(WorkerMessage::Detail(detail)).is_err() { break; }
            if let Some(line) = after && tx.send(WorkerMessage::TurnStats(line)).is_err() { break; }
            if let Some((id,persisted))=queued_job && tx.send(WorkerMessage::QueuedJob(id,persisted)).is_err() {break;}
        }
    });
}

#[derive(Clone, Copy)]
pub(crate) enum TurnMode {
    Prompt,
    Resume,
    Compact,
    McpRefresh,
}

#[cfg(target_os="macos")]
fn needs_voice_key(args: &Args, compact: bool, plugins: &[String]) -> bool {
    args.voice && args.preset == "full" && !args.web && !compact && plugins.iter().any(|s| s == "desktop_use")
}

#[cfg(target_os="macos")]
#[test]
fn edges_voice_key_requires_active_source() {
    let mut args = Args::parse_from(["--preset".to_owned(), "full".to_owned()].into_iter()).unwrap().unwrap();
    let plugins = ["desktop_use".to_owned()];
    assert!(!needs_voice_key(&args, false, &plugins));
    args.voice = true;
    assert!(needs_voice_key(&args, false, &plugins));
    assert!(!needs_voice_key(&args, true, &plugins));
    assert!(!needs_voice_key(&args, false, &[]));
    args.web = true;
    assert!(!needs_voice_key(&args, false, &plugins));
}

pub(super) fn start_with_queue_delivery(args:&Args,parent_config:&Config,config:Option<&PathBuf>,prompt:&str,mode:TurnMode,
    queue_config:Option<&Config>,delivery:Option<&[String]>,deferred:Option<DeferredTurn>,
    #[cfg(target_os="macos")] desktop: Option<crate::desktop::WebGrant>) -> Result<(Process,Receiver<WorkerMessage>)> {
    let mut cmd = crate::spawn::agent(args.access,args.access)?;
    cmd.env_remove("HRNS_EXTENSIONS").env_remove("HRNS_BUNDLE").env("HRNS_WORKER_PIPE","1");
    // Every turn is a new process; it keeps the plugins this session started with.
    if let Some((key,value))=crate::plugin_lock::worker_environment() {cmd.env(key,value);}


    let compact = matches!(mode, TurnMode::Compact);
    cmd.args(["--preset", args.preset.as_str()]);
    if !compact { cmd.arg("-p"); }
    cmd.args(["--json", "--session"])
        .arg(&args.session)
        .arg("--root")
        .arg(&args.root);
    if !compact && let Some(nonce) = &args.tui_approval_session {
        cmd.arg("--tui-approval-session").arg(nonce);
    }
    // Compaction is not queue work: it takes no queue context or control pipe.
    let queue_config = if compact || matches!(mode, TurnMode::McpRefresh) { None } else { queue_config };
    if let (Some(path),Some(policy))=(&args.tui_queue_worker,&args.tui_queue_policy)
        && !compact && !matches!(mode, TurnMode::McpRefresh) {
        cmd.arg("--tui-queue-worker").arg(path).arg("--tui-queue-policy").arg(policy);
        if let Some(id)=&args.queue_workspace_id {cmd.arg("--queue-workspace-id").arg(id);}
    }
    if let Some(path) = config {
        cmd.arg("--config").arg(path);
    }
    if let Some(mode) = &args.mcp_disclosure { cmd.arg("--mcp-disclosure").arg(mode); }
    if let Some(path) = &args.fixture {
        cmd.arg("--fixture").arg(path);
    }
    if let Some(model) = &args.model {
        cmd.arg("--model").arg(model);
    }
    if let Some(effort) = &args.effort {
        cmd.arg("--effort").arg(effort);
    }
    if let Some(base) = &args.base_url {
        cmd.arg("--base-url").arg(base);
    }
    if args.read_only {
        cmd.arg("--read-only");
    }
    if args.allow_exec {
        cmd.arg("--allow-exec");
    } else {
        cmd.arg("--no-exec");
    }

    for p in &args.plugin {
        cmd.arg("--plugin").arg(p);
    }
    if let Some(path) = &args.flow {
        cmd.arg("--flow").arg(path);
    }
    if let Some(p) = &args.lua_dir {
        cmd.arg("--lua-dir").arg(p);
    }
    if let Some(p) = &args.candidate_validator {
        cmd.arg("--candidate-validator").arg(p);
    }
    if let Some(p) = &args.live_plugin {
        cmd.arg("--live-plugin").arg(p);
    }
    if let Some(policy)=&args.policy {cmd.arg("--policy").arg(policy);}
    #[cfg(target_os="macos")]
    let voice = args.voice_turn.then(||(prompt.to_owned(),args.voice_frame.as_ref().map_or(0,|v|v.len()),args.voice_times));
    #[cfg(target_os="macos")]
    let prompt = if voice.is_some() {"[voice]"} else {prompt};
    let handoff = deferred.map(|turn| Handoff::create(&args.root, &args.session, turn)).transpose()?;
    if let Some(handoff) = &handoff {
        cmd.arg("--mcp-turn-input").arg(&handoff.nonce);
    } else if matches!(mode, TurnMode::Resume) {
        cmd.arg("--continue");
    } else if matches!(mode, TurnMode::McpRefresh) {
        cmd.arg("--tui-mcp-refresh");
    } else if compact {
        cmd.arg("--compact");
    } else {
        cmd.arg("--").arg(prompt);
    }
    // Only this TUI-owned pipe can request a start; the worker receives no
    // daemon credentials or authority. Clear inherited negotiation for Web.
    cmd.env_remove("HRNS_TUI_QUEUE_CONTROL");
    if queue_config.is_some() { cmd.env("HRNS_TUI_QUEUE_CONTROL", "1"); }
    // Pass only the selectable part of the freshly resolved parent plan.
    // Host overlays, locked code and MCP approvals are checked again at startup.
    let plan=crate::forms::bundle_store::interactive_plan(args,parent_config)?;
    let extensions=plan.plugins.iter().filter(|name|Args::known_extension(name)).cloned().collect();
    let context=crate::mcp_security::turn_handoff::WorkerContext{
        #[cfg(target_os="macos")]
        desktop,
        #[cfg(target_os="macos")]
        voice,
        #[cfg(target_os="macos")]
        voice_key: needs_voice_key(args, compact, &plan.plugins)
            .then(crate::desktop::voice::spool::start).transpose()?,
        session:args.session.clone(),operation:match mode{TurnMode::Prompt=>"prompt",TurnMode::Resume=>"resume",TurnMode::Compact=>"compact",TurnMode::McpRefresh=>"refresh"}.into(),
        surface:if args.web{"web"}else{"tui"}.into(),nonce:handoff.as_ref().map(|h|h.nonce.clone()),
        approval_session: if compact { None } else { args.tui_approval_session.clone() },
        preset:args.preset.clone(),bundle:plan.profile_name,layers:args.bundle.layers.clone(),
        extensions,standard_explicit:args.standard_tools_explicit(),skills:plan.plugins.iter().any(|name|name=="skills"),
        access:args.access.as_str().into(),read_only:args.read_only,allow_exec:args.allow_exec,followup_ids:delivery.unwrap_or_default().to_vec()
    };
    let bytes=serde_json::to_vec(&context)?;
    if bytes.len()>128*1024{bail!("worker plan too large")}
    let plan_size=bytes.len() as u32;
    #[cfg(target_os="macos")]
    let bytes = {
        let mut bytes=bytes;
        if context.voice.is_some() && let Some(data)=&args.voice_frame {bytes.extend_from_slice(data);}
        bytes
    };
    let mut child = cmd
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .process_group(0)
        .spawn()?;
    let (tx, rx) = mpsc::sync_channel(128);
    let failure_reason = Arc::new(Mutex::new(None));
    let mut pipe=child.stdin.take().context("missing worker input")?;
    if let Err(error)=pipe.write_all(&plan_size.to_be_bytes()).and_then(|_|pipe.write_all(&bytes)){
        let _=child.kill();let _=child.wait();return Err(error.into())
    }
    let ask_input=Arc::new(Mutex::new(pipe));
    let queue_start = queue_config.map(|config| {
        let config = config.clone();
        let args = args.clone();
        let reply = ask_input.clone();
        let mut requests = 0usize;
        Box::new(move || {
            requests += 1;
            let result = (|| -> Result<()> {
                if requests > 16 { bail!("queue startup request limit exceeded"); }
                let path = args.web_queue.as_ref().ok_or_else(|| crate::err!("no TUI queue"))?;
                let queue = crate::daemon::WebQueue::open(path, &args.root,args.queue_workspace_id.as_deref())?;
                // The foreground worker owns the workspace lock until this
                // tool returns. A matching parent may report "waiting" here;
                // it becomes fully ready after the worker releases that lock.
                ensure_queue_parent_with_workspace(&args, &config, &queue, true)?;
                Ok(())
            })();
            let mut reply=reply.lock().map_err(|_|crate::err!("TUI worker input poisoned"))?;
            reply.write_all(if result.is_ok() { b"1" } else { b"0" })?;
            reply.flush()?;
            result
        }) as Box<dyn FnMut() -> Result<()> + Send>
    });
    output(child.stdout.take().unwrap(), tx.clone(), false, Some(failure_reason.clone()), queue_start);
    output(child.stderr.take().unwrap(), tx, true, Some(failure_reason.clone()), None);
    Ok((
        Process {
            child,
            stopping: None,
            escalated: false,
            failure_reason,
            temporary_directory:None,
            turn_handoff:handoff,
            ask_input:Some(ask_input),
        },
        rx,
    ))
}

pub(super) use crate::interactive::connections::connection_id;

pub(crate) struct WorkerStart {
    pub(crate) started: Instant,
    pub(crate) worker: (Process,Receiver<WorkerMessage>),
    pub(crate) queue_warning: Option<String>,
}

pub(super) fn ensure_controller(args:&Args, config:&Config, broker_model:&str,
    controller:&mut Option<Process>, worker_config:&mut Option<PathBuf>, fresh:bool, warming:bool) -> Result<()> {
    if config.broker_socket.is_none() && !config.base_url_explicit
        && args.fixture.is_none() && args.base_url.is_none() {
        // A fresh instruction in the same conversation keeps its broker and
        // budget grant. Session/model/effort changes drop the controller in Tui.
        let new_task=fresh && controller.is_none();
        if new_task && !warming {drop(controller.take());*worker_config=None;}
        let home=PathBuf::from(std::env::var_os("HOME").context("HOME is required for budget grants")?);
        let mut policy=json!({"model":broker_model,"options":config.model_options,"models":config.session_models.as_ref().or(config.elastic.get("models")),
            "requests":config.max_requests,"tokens":config.max_total_tokens,
            "output_tokens":config.max_output_tokens,"timeout":config.http_timeout_secs});
        if let Some(total) = broker_total_timeout()? { policy["total_timeout"] = json!(total); }
        if let Some(efforts)=config.elastic.get("efforts").filter(|v|v.as_array().is_some_and(|v|!v.is_empty())) {
            policy["efforts"]=efforts.clone();
        }
        if let Some(grant) = decision_grant(config) { policy["decision"] = grant; }
        config.add_native_broker_policy(&mut policy);
        policy["connection_id"]=json!(if config.fixed_native_broker_policy(){"legacy".to_owned()}else{connection_id(config,&home)?});
        if !config.fixed_native_broker_policy() && !broker_model.starts_with("claude-") {policy["usage_probe_once"]=json!(true);}
        let designer = config.designer_enabled(args);
        let computer=config.computer_enabled(args);
        if computer {
            policy["computer"] = json!([config.computer_model, config.computer_max_requests]);
            if config.computer_timeout_secs != 300 {
                policy["computer_timeout"] = json!(config.computer_timeout_secs);
            }
        }
        if designer {policy["designer"]=json!([config.designer_model,config.designer_max_requests]);}
        let grant=budget_grant(&home,&args.root,&args.session,&policy,new_task,warming)?;
        let matching=if let Some(path)=worker_config.as_ref().filter(|_|controller.is_some()) {
            let dir=path.parent().context("worker config directory missing")?;
            let store=crate::controller::store::Store::open(dir)?;
            store.load("budget-grant.json")?==Some(json!({"budget_directory":grant}))
        } else {false};
        let stopped=if let Some(process)=controller.as_mut() {process.poll()?.is_some()} else {false};
        if new_task || !matching || stopped {drop(controller.take());*worker_config=None;}
        if controller.is_none() {
        let (process,path)=broker_with_budget(config,broker_model,Some(&grant),designer,computer)?;
        *controller=Some(process);
        *worker_config=Some(path);
        }
    }
    Ok(())
}

pub(crate) fn start_tui_worker(args:&mut Args,config:&Config,broker_model:&str,controller:&mut Option<Process>,
    worker_config:&mut Option<PathBuf>,turn:(&str,TurnMode,Option<&[String]>,Option<DeferredTurn>),
    #[cfg(target_os="macos")] desktop: Option<crate::desktop::WebGrant>) -> Result<WorkerStart> {
    let started=Instant::now();
    let (prompt,mode,delivery,deferred)=turn;
    ensure_controller(args,config,broker_model,controller,worker_config,
        !matches!(mode, TurnMode::Resume) && delivery.is_none(),false)?;
    let mut queue_warning = None;
    args.tui_queue_worker = None;
    args.tui_queue_policy = None;
    if let Some(path)=args.web_queue.clone() {
        let selected = (|| -> Result<Option<(PathBuf,String)>> {
            let expected = crate::daemon::policy_identity(args,config)?;
            let queue = crate::daemon::WebQueue::open(&path,&args.root,args.queue_workspace_id.as_deref())?;
            if (args.queue_autostart && !args.read_only && args.allow_exec)
                || queue_parent_ready(&queue.status()?, &expected)? {
                return Ok(Some((path.canonicalize()?,expected)));
            }
            Ok(None)
        })();
        match selected {
            Ok(Some((path,expected))) => {
                args.tui_queue_worker=Some(path);
                args.tui_queue_policy=Some(expected);
            }
            Err(error) => queue_warning=Some(format!("常駐ジョブキューを利用できませんでした: {error}")),
            Ok(None) => {},
        }
    }
    let queue_config = (args.tui_queue_worker.is_some() && args.queue_autostart
        && !args.read_only && args.allow_exec).then_some(config);
    Ok(WorkerStart {started,worker:start_with_queue_delivery(args,config,worker_config.as_ref(),prompt,mode,queue_config,delivery,deferred,
        #[cfg(target_os="macos")] desktop)?,queue_warning})
}

pub(super) fn broker_directory(home: &std::path::Path) -> Result<PathBuf> {
    use std::os::unix::ffi::OsStrExt;
    let base=home.canonicalize()?.join(".hrns");
    private_queue_dir(&base)?;
    let name=format!("b-{:x}-{:012x}",std::process::id(),
        SystemTime::now().duration_since(UNIX_EPOCH)?.as_nanos() & 0xffffffffffff);
    let dir=base.join(name);
    let address: libc::sockaddr_un = unsafe { std::mem::zeroed() };
    if dir
        .join("broker/inference.sock")
        .as_os_str()
        .as_bytes()
        .len()
        >= address.sun_path.len()
    {
        bail!("HOME path is too long for a private broker socket under ~/.hrns");
    }
    fs::DirBuilder::new().mode(0o700).create(&dir)?;
    Ok(dir)
}

#[cfg(test)]
pub(super) fn tui_budget_grant(home:&Path,root:&Path,session:&str,policy:&Value,new_task:bool) -> Result<PathBuf> {
    budget_grant(home,root,session,policy,new_task,false)
}

fn budget_grant(home:&Path,root:&Path,session:&str,policy:&Value,new_task:bool,warming:bool) -> Result<PathBuf> {
    if !crate::storage::valid_name(session) {bail!("invalid budget session");}
    let root=root.canonicalize()?;
    let base=home.canonicalize()?.join(".hrns");
    let grants=base.join("budget-grants");
    if grants.starts_with(&root) {bail!("budget grants must be outside the candidate workspace");}
    private_queue_dir(&base)?; private_queue_dir(&grants)?;
    let key=format!("{:x}",Sha256::digest(serde_json::to_vec(&json!([root,session]))?));
    let directory=grants.join(&key); private_queue_dir(&directory)?;
    let index=crate::controller::store::Store::open(&directory)?;
    let saved=index.load("active.json")?;
    // A partial utterance must never replace an existing continuation grant.
    if warming && saved.is_some() {bail!("defer controller startup until the final transcript");}
    let record=if new_task {
        let mut grants=0usize;
        let active=saved.as_ref().and_then(|value|value["id"].as_str());
        let mut oldest:Option<(SystemTime,PathBuf)>=None;
        for (index,entry) in fs::read_dir(&directory)?.enumerate() {
            if index>=130 {bail!("budget grant retention limit reached; existing grants preserved");}
            let entry=entry?;let kind=entry.file_type()?;
            if kind.is_symlink() {bail!("budget grant entry must not be a symlink");}
            if kind.is_dir() {
                let name=entry.file_name();let name=name.to_str().context("invalid budget grant name")?;
                if name.len()!=32 || !name.bytes().all(|byte|byte.is_ascii_digit() || (b'a'..=b'f').contains(&byte)) {
                    bail!("unexpected budget grant directory");
                }
                grants+=1;
                if Some(name)!=active {
                    let modified=entry.metadata()?.modified()?;
                    if oldest.as_ref().is_none_or(|(time,_)|modified<*time) {
                        oldest=Some((modified,entry.path()));
                    }
                }
            }
        }
        if grants>=128 {
            let (_,source)=oldest.context("budget grant retention limit reached; all grants remain active")?;
            let old_id=source.file_name().context("budget grant name missing")?;
            let archive=base.join("budget-grants-archive").join(&key);
            private_queue_dir(&base.join("budget-grants-archive"))?;
            private_queue_dir(&archive)?;
            let destination=archive.join(old_id);
            if destination.exists(){bail!("archived budget grant already exists");}
            let held=crate::controller::store::Store::open(&source)?;
            fs::rename(&source,&destination)?;
            drop(held);
        }
        let mut random=[0u8;16];getrandom::getrandom(&mut random).map_err(|error|crate::err!("budget grant randomness failed: {error}"))?;
        let id=random.iter().map(|byte|format!("{byte:02x}")).collect::<String>();
        let record=json!({"version":1,"id":id,"policy":policy});
        private_queue_dir(&directory.join(&id))?;
        index.save("active.json",&record)?;
        record
    } else {saved.context("no persisted budget grant for this continuation")?};
    let id=record["id"].as_str().context("invalid budget grant")?;
    if record["version"]!=1 || record["policy"]!=*policy || id.len()!=32
        || !id.bytes().all(|byte|byte.is_ascii_digit() || (b'a'..=b'f').contains(&byte)) {
        bail!("saved budget grant or policy differs");
    }
    let path=directory.join(id);
    if !path.is_dir() {bail!("saved budget grant directory is missing");}
    private_queue_dir(&path)?;
    Ok(path)
}

pub(crate) fn broker(config: &Config, model: &str) -> Result<(Process, PathBuf)> {
    broker_with_budget(config,model,None,false,false)
}

fn broker_auth_directory(config: &Config, home: &Path) -> Result<PathBuf> {
    if config.fixed_native_broker_policy() {
        return Ok(crate::controller::connections::root(home));
    }
    match config.interactive_connection.as_deref() {
        Some(id) => crate::controller::connections::for_id(home, id),
        None => Ok(crate::controller::connections::selected(home)?.1),
    }
}

fn automatic_broker_timeouts(config:&Config)->(u64,u64) {
    let broker=if config.http_timeout_secs==180 {600}else{config.http_timeout_secs};
    (broker,broker.saturating_add(5).min(1800))
}

fn broker_total_timeout() -> Result<Option<u64>> {
    let Some(value) = std::env::var_os("HRNS_BROKER_TOTAL_TIMEOUT_SECS") else { return Ok(None) };
    let value = value.to_str().context("invalid HRNS_BROKER_TOTAL_TIMEOUT_SECS")?;
    let seconds: u64 = value.parse().context("invalid HRNS_BROKER_TOTAL_TIMEOUT_SECS")?;
    if !(1..=1800).contains(&seconds) { bail!("HRNS_BROKER_TOTAL_TIMEOUT_SECS must be 1..1800"); }
    Ok(Some(seconds))
}

// Only names and allowance cross the control boundary. Direct endpoint URLs
// must never appear in argv or the durable broker grant.
fn decision_grant(config: &Config) -> Option<Value> {
    let decision = config.elastic.get("decision")?;
    let limit = decision["max_calls"].as_u64()?;
    let models: Vec<_> = decision["models"].as_object()?.keys()
        .filter(|name| crate::decision::backend(name).is_some() && config.decision_route(name)).collect();
    (limit > 0 && !models.is_empty()).then(|| json!({"models":models,"max_calls":limit}))
}

/// `options` is the reasoning effort, the verbosity and the reasoning summary setting.
fn broker_command(config: &Config, model: &str, budget: Option<&Path>, run: &Path,
    errors: fs::File, options: (&str, &str, Option<&Value>), auth: &Path) -> Result<Command> {
    let (effort, verbosity, summary) = options;
    let timeout=automatic_broker_timeouts(config).0;
    let mut command = crate::spawn::control()?;
    command.args(["control", "serve", "--run-dir"]).arg(run)
        .args(["--parent-pid", &std::process::id().to_string()])
        .args(["--model", model]).arg("--auth-dir").arg(auth);
    if !config.fixed_native_broker_policy() {
        command.args(["--models", &serde_json::to_string(config.session_models.as_ref()
            .or(config.elastic.get("models")).unwrap_or(&json!([])))?]);
    }
    if let Some(grant) = decision_grant(config) {
        command.args(["--decision", &serde_json::to_string(&grant)?]);
    }
    command.args(["--efforts", &serde_json::to_string(config.elastic.get("efforts").unwrap_or(&json!([])))?,
        "--effort", effort, "--verbosity", verbosity,
        "--max-requests", &config.max_requests.to_string(),
        "--max-tokens", &config.max_total_tokens.to_string(),
        "--max-output-tokens", &config.max_output_tokens.to_string(),
        "--timeout", &timeout.to_string()])
        .stdin(Stdio::null()).stdout(Stdio::null()).stderr(errors).process_group(0);
    if let Some(total) = broker_total_timeout()? { command.args(["--total-timeout", &total.to_string()]); }
    if summary.is_some() { command.args(["--reasoning-summary", "auto"]); }
    if let Some(mode) = &config.broker_anthropic_thinking { command.args(["--anthropic-thinking", mode]); }
    if let Some(bound) = config.broker_input_token_bound { command.args(["--input-token-bound", &bound.to_string()]); }
    if let Some(path) = budget {
        command.arg("--budget-dir").arg(path);
        if !config.fixed_native_broker_policy() && !model.starts_with("claude-") { command.arg("--usage-probe-once"); }
    }
    Ok(command)
}

pub(crate) fn broker_with_budget(config:&Config,model:&str,budget:Option<&Path>,designer:bool,computer:bool) -> Result<(Process,PathBuf)> {
    if config.fixed_native_broker_policy() {
        config.validate()?;
        if model!=config.model {bail!("native broker policy model differs from selected model");}
    }
    let options = config
        .model_options
        .as_object()
        .ok_or_else(|| crate::err!("model_options must be an object"))?;
    if options
        .keys()
        .any(|key| key != "reasoning_effort" && key != "verbosity" && key != "reasoning_summary")
    {
        bail!("automatic broker supports only reasoning_effort, reasoning_summary and verbosity model options");
    }
    let option = |key: &str| -> Result<&str> {
        match options.get(key) {
            None => Ok(crate::effort::DEFAULT),
            Some(Value::String(value)) if key=="reasoning_effort" && crate::effort::valid(value) => {
                Ok(value)
            }
            Some(Value::String(value)) if matches!(value.as_str(), "low" | "medium" | "high") => {
                Ok(value)
            }
            _ if key=="verbosity" => bail!("automatic broker verbosity must be low, medium or high"),
            _ => bail!("automatic broker {key} must be {}",crate::effort::CHOICES),
        }
    };
    let effort = option("reasoning_effort")?;
    let verbosity = option("verbosity")?;
    let summary = options.get("reasoning_summary");
    if summary.is_some_and(|value| value != "auto") { bail!("automatic broker reasoning_summary must be auto"); }
    let home=PathBuf::from(std::env::var_os("HOME").context("HOME が設定されていません")?);
    let auth=broker_auth_directory(config,&home)?;
    if let Some(id)=config.interactive_connection.as_deref() {crate::controller::connections::validate_model(&home,id,model)?;}
    if !auth.is_dir() {
        bail!("認証ディレクトリがありません。TUI の /login または hrns control login を実行してください。");
    }
    let home=PathBuf::from(std::env::var_os("HOME").context("HOME required for TUI broker")?);
    let dir = broker_directory(&home)?;
    let run = dir.join("broker");
    let errors = fs::OpenOptions::new()
        .write(true)
        .create_new(true)
        .mode(0o600)
        .open(dir.join("controller.log"))?;
    let mut command=broker_command(config,model,budget,&run,errors,(effort,verbosity,summary),&auth)?;
    if computer {
        if model.starts_with("claude-") {command.args(["--computer-connection","registered"]);}
        command.args(["--computer-model",&config.computer_model,"--computer-max-requests",&config.computer_max_requests.to_string(),
            "--computer-timeout",&config.computer_timeout_secs.to_string()]);
    }
    if designer {
        command.args(["--designer-model",&config.designer_model,"--designer-max-requests",&config.designer_max_requests.to_string()]);
        if let Some(key)=super::GEMINI_BROKER_KEY.get(){command.env("GEMINI_API_KEY",key);}
    }
    let child=command.spawn()?;
    let mut process = Process {
        child,
        stopping: None,
        escalated: false,
        failure_reason: Arc::new(Mutex::new(None)),
        temporary_directory:Some(dir.clone()),
        turn_handoff:None,
        ask_input:None,
    };
    let socket = run.join("inference.sock");
    let until = Instant::now() + Duration::from_secs(5);
    while !socket.exists() {
        if process.poll()?.is_some() {
            process.temporary_directory.take(); // keep the startup log named below
            bail!(
                "推論ブローカーを起動できませんでした。詳細: {}",
                dir.join("controller.log").display()
            );
        }
        if Instant::now() > until {
            process.temporary_directory.take(); // preserve diagnostics on startup timeout
            bail!("認証中継の起動がタイムアウトしました");
        }
        std::thread::sleep(Duration::from_millis(25));
    }
    let path = dir.join("worker.json");
    let mut value = config.broker_worker_json();
    value["model"] = json!(model);
    value["model_options"] = json!({"reasoning_effort":effort, "verbosity":verbosity});
    if let Some(summary) = summary { value["model_options"]["reasoning_summary"] = summary.clone(); }
    if let Some(socket) = &config.executor_socket {
        value["executor_socket"] = json!(socket);
    }
    value["broker_socket"] = json!(socket);
    value["http_timeout_secs"] = json!(automatic_broker_timeouts(config).1);
    let mut file = fs::OpenOptions::new()
        .write(true)
        .create_new(true)
        .mode(0o600)
        .open(&path)?;
    file.write_all(serde_json::to_string(&value)?.as_bytes())?;
    if let Some(budget)=budget {
        crate::controller::store::Store::open(&dir)?.save("budget-grant.json",
            &json!({"budget_directory":budget}))?;
    }
    Ok((process, path))
}

#[cfg(test)]
mod broker_route_tests {
    use super::*;
    use std::sync::atomic::{AtomicU64, Ordering};

    #[test]
    fn selected_account_is_passed_to_broker_command() {
        static NEXT: AtomicU64 = AtomicU64::new(0);
        let base=std::env::temp_dir().join(format!("hrns-broker-route-{}-{}",
            std::process::id(),NEXT.fetch_add(1,Ordering::Relaxed)));
        let home=base.join("home");
        fs::create_dir_all(&home).unwrap();
        let id="0123456789abcdef0123456789abcdef";
        let index=crate::controller::store::Store::open(&crate::controller::connections::root(&home)).unwrap();
        index.save("selected-connection.json",&json!({"id":id,"model":"gpt-6.1-sol"})).unwrap();
        drop(index);
        let selected=home.join(".local/share/hrns-control/connections").join(id);
        drop(crate::controller::store::Store::open(&selected).unwrap());
        let config=Config { elastic:json!({"decision":{"models":{"clef-2":"https://example.invalid/private-route"},
            "max_calls":3}}),..Config::default() };
        let auth=broker_auth_directory(&config,&home).unwrap();
        assert_eq!(auth,selected);
        let errors=fs::File::create(base.join("errors.log")).unwrap();
        let command=broker_command(&config,"gpt-6.1-sol",None,&base.join("run"),errors,
            ("low","low",None),&auth).unwrap();
        let args:Vec<_>=command.get_args().map(|arg|arg.to_string_lossy().into_owned()).collect();
        let position=args.iter().position(|arg|arg=="--auth-dir").expect("auth directory argument");
        assert_eq!(args.get(position+1).map(String::as_str),Some(auth.to_str().unwrap()));
        let grant=args.iter().position(|arg|arg=="--decision").unwrap();
        assert_eq!(serde_json::from_str::<Value>(&args[grant+1]).unwrap(), json!({"models":["clef-2"],"max_calls":3}));
        assert!(!args.join(" ").contains("private-route"));
        assert_eq!(config.broker_worker_json()["elastic"]["decision"]["models"]["clef-2"], "cloudflare");
        fs::remove_dir_all(base).unwrap();
    }

    #[test]
    fn default_broker_timeouts_allow_high_effort_without_changing_config_default() {
        let args=crate::config::Args::parse_from(["--preset","full"].into_iter().map(str::to_owned)).unwrap().unwrap();
        let config=Config::load(&args).unwrap();
        assert_eq!(config.http_timeout_secs,180);
        assert_eq!(automatic_broker_timeouts(&config),(600,605));
        let directory=crate::supervisor::scoped::Directory::new().unwrap();
        let mut worker=config.broker_worker_json();
        worker["broker_socket"]=json!(directory.0.join("inference.sock"));
        worker["http_timeout_secs"]=json!(automatic_broker_timeouts(&config).1);
        let path=directory.0.join("worker.json");
        fs::write(&path,serde_json::to_vec(&worker).unwrap()).unwrap();
        let worker_args=crate::config::Args::parse_from(["--preset".to_owned(),"full".to_owned(),
            "--config".to_owned(),path.display().to_string()].into_iter()).unwrap().unwrap();
        assert_eq!(Config::load(&worker_args).unwrap().http_timeout_secs,605);
        let mut explicit=config.clone();explicit.http_timeout_secs=1800;
        assert!(explicit.validate().is_ok());
        assert_eq!(automatic_broker_timeouts(&explicit),(1800,1800));
        explicit.http_timeout_secs=1801;
        assert!(explicit.validate().is_err());
    }
    #[test]
    fn voice_warming_cannot_replace_an_existing_grant() {
        let base=crate::supervisor::scoped::Directory::new().unwrap();
        let home=base.0.join("home");let root=base.0.join("workspace");
        fs::create_dir(&home).unwrap();fs::create_dir(&root).unwrap();
        let policy=json!({"model":"fixture"});
        let path=budget_grant(&home,&root,"voice",&policy,true,true).unwrap();
        assert!(budget_grant(&home,&root,"voice",&policy,true,true).is_err());
        assert_eq!(tui_budget_grant(&home,&root,"voice",&policy,false).unwrap(),path);
    }

    #[test]
    fn budget_grants_rotate_after_128_tasks_without_deleting_records() {
        let base=crate::supervisor::scoped::Directory::new().unwrap();
        let home=base.0.join("home");let root=base.0.join("workspace");
        fs::create_dir(&home).unwrap();fs::create_dir(&root).unwrap();
        let mut first=None;
        for turn in 0..129 {
            let path=tui_budget_grant(&home,&root,"conversation",&json!({"model":"fixture"}),true).unwrap();
            if turn==0 {first=Some(path);}
        }
        let first=first.unwrap();
        let active_parent=first.parent().unwrap();
        assert_eq!(fs::read_dir(active_parent).unwrap().filter_map(|entry|entry.ok())
            .filter(|entry|entry.file_type().unwrap().is_dir()).count(),128);
        let archived=home.join(".hrns/budget-grants-archive")
            .join(active_parent.file_name().unwrap()).join(first.file_name().unwrap());
        assert!(archived.is_dir());
        assert!(archived.join("lock").is_file());
    }
}
