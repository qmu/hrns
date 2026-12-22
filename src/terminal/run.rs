//! The interactive event loop.
use super::*;
use crate::interactive::{Conversation, Effect, View};
#[path="connections.rs"]
mod connections;
#[cfg(target_os="macos")]
#[path="voice.rs"]
mod voice;
use connections::*;
#[path="models.rs"]
mod models;
use crate::interactive::models::*;
pub(super) use crate::interactive::models::provider_model_label;

pub(crate) fn route_provider(args: &Args, config: &Config) -> &'static str {
    status_route(args, config).provider
}

pub(super) struct AskView {
    pub(super) number:u64,
    pub(super) text:String,
    pub(super) hash:String,
    pub(super) allow_session:bool,
    pub(super) approval: Option<crate::approvals::interactive::Pending>,
    pub(super) shown_at:Instant,
    pub(super) scroll:usize,
}

impl AskView {
    fn from_worker(question: crate::interactive::Question)->Result<Self> {
        let crate::interactive::Question { number, text, hash, allow_session, approval } = question;
        let (w,h)=terminal::size()?;
        let rows=text.lines().map(|line|wrap(line,usize::from(w).saturating_sub(4).max(1)).len()).sum::<usize>();
        let allow_session=allow_session && rows<=usize::from(h.saturating_sub(5));
        Ok(Self{number,text,hash,allow_session,approval,shown_at:Instant::now(),scroll:0})
    }
}

/// The newest assistant message: its `◆ hrns` row and the rows after it.
pub(super) fn last_response(log: &VecDeque<LogLine>) -> Option<String> {
    let start = log.iter().rposition(|line| line.text.starts_with("◆ hrns  ") && matches!(line.tone, Tone::Assistant))?;
    let rows: Vec<&str> = log.iter().skip(start).take_while(|line| matches!(line.tone, Tone::Assistant))
        .map(|line| line.text.strip_prefix("◆ hrns  ").unwrap_or(&line.text)).collect();
    Some(rows.join("\n"))
}

pub(super) fn copy_text(text: &str) -> Result<()> {
    let mut child = Command::new("pbcopy").stdin(Stdio::piped()).spawn()?;
    child.stdin.take().context("clipboard stdin")?.write_all(text.as_bytes())?;
    if !child.wait()?.success() { bail!("pbcopy failed"); }
    Ok(())
}

/// What one handled event asks the loop to do next.
#[derive(PartialEq)]
enum Flow { Next, Quit }

#[derive(Default)]
enum McpRefresh {
    #[default]
    Idle,
    Waiting,
    Ready(DetailView),
}

/// Everything the event loop shares. Fields are listed in the order the former
/// locals were dropped on an early error return, so that order is unchanged.
struct Tui {
    #[cfg(target_os="macos")]
    voice: voice::Voice,
    dirty: bool,
    status_connection: Option<(connections::StatusRoute, String)>,
    frame: usize,
    detail_view: Option<DetailView>,
    tools_view: Option<ToolHistoryView>,
    job_result_errors: BTreeSet<String>,
    watch_error_reported: bool,
    watched_checked: Instant,
    auto_record_error_reported: bool,
    auto_retry_after: Instant,
    auto_start_failures: BTreeMap<String,usize>,
    recovery_checked: BTreeSet<String>,
    auto_hops: BTreeMap<String,usize>,
    auto_ready: Vec<(String,String,Value)>,
    queue_watch_error_reported: bool,
    queue_watch_retry_after: Instant,
    pending_queue_watches: BTreeMap<String,String>,
    current_queued_jobs: BTreeSet<String>,
    auto_jobs: BTreeMap<String,String>,
    running_notified: BTreeSet<String>,
    queue_recovery: QueueParentRecovery,
    pending_queue_parent_start: bool,
    watched_jobs: BTreeSet<String>,
    job_detail_checked: Instant,
    jobs_checked: Instant,
    jobs_view: Option<JobsView>,
    model_view: Option<SessionView>,
    model_routes: Option<(SessionView, Vec<models::ModelRoute>)>,
    model_route: Option<models::ModelRoute>,
    effort_view: Option<(String, SessionView, bool)>,
    session_view: Option<SessionView>,
    usage_view: Option<SessionView>,
    connection_view: Option<SessionView>,
    connection_choices: Vec<ConnectionChoice>,
    connection_resume: bool,
    connection_page: ConnectionPage,
    pending_connection: Option<String>,
    history_limit: usize,
    scroll: usize,
    worker: Option<(Process, Receiver<WorkerMessage>)>,
    ask: Option<AskView>,
    mcp_refresh: McpRefresh,
    status: String,
    preview: String,
    input: Input,
    turn_stats: String,
    turn_started: Instant,
    activity: Option<(String, Instant)>,
    initial_submit: bool,
    /// Enter on an empty composer while notes wait: stop now and send them.
    send_now: bool,
    /// The next request is notes already shown as sent: do not echo them again.
    quiet_echo: bool,
    dropped_text: Option<(String, Vec<String>)>,
    notes_waiting: usize,
    log: VecDeque<LogLine>,
    screen: Option<Screen>,
    recall: PromptRecall,
    conversation: Conversation,
}

pub fn run(args: Args, config: Config) -> Result<()> {
    let mut tui = Tui::start(args, config)?;
    tui.event_loop()?;
    tui.finish();
    Ok(())
}

static TERMINAL_GONE: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);

/// crossterm's reader loops forever on the empty reads of a hung-up terminal, past
/// every hangup and signal check here. On hangup, put an empty non-blocking pipe on
/// stdin so its read reports "would block", and the event loop exits normally.
fn watch_for_hangup() {
    let _ = std::thread::Builder::new().name("terminal-hangup".into()).spawn(|| {
        let mut wait = libc::pollfd { fd: libc::STDIN_FILENO, events: libc::POLLIN, revents: 0 };
        while unsafe { libc::poll(&mut wait, 1, 0) } <= 0 || wait.revents & (libc::POLLHUP | libc::POLLERR | libc::POLLNVAL) == 0 {
            std::thread::sleep(Duration::from_millis(100));
        }
        let mut pipe = [0 as libc::c_int; 2];
        unsafe {
            if libc::pipe(pipe.as_mut_ptr()) == 0 {
                libc::fcntl(pipe[0], libc::F_SETFL, libc::O_NONBLOCK);
                libc::dup2(pipe[0], libc::STDIN_FILENO);
            }
        }
        TERMINAL_GONE.store(true, std::sync::atomic::Ordering::Relaxed);
    });
}

impl Tui {
    fn start(mut args: Args, config: Config) -> Result<Self> {
        if !io::stdin().is_terminal() || !io::stdout().is_terminal() {
            bail!("Full TUI requires a terminal; use -p for automation");
        }
        if args.config_fd.is_some()
            || config.broker_stdio
            || config.executor_stdio
            || config.artifact_stdio
        {
            bail!("TUI requires ordinary file-based configuration");
        }
        args.root = args.root.canonicalize()?;
        crate::task_roots::check(&args.root)?;
        crate::update_check::start();
        crate::storage::event_owner::check_root(&args.root)?;
        let mut conversation = Conversation::open(args, config)?;
        let args = &mut conversation.args;
        let config = &conversation.config;
        let explicit_queue = args.web_queue.is_some();
        let mut queue_error = None;
        let mut queue = match args.web_queue.as_ref().map(|path| crate::daemon::WebQueue::open(path, &args.root,args.queue_workspace_id.as_deref())).transpose() {
            Ok(queue) => queue,
            Err(error) if !explicit_queue => {
                queue_error = Some(error.to_string());
                args.web_queue = None;
                None
            },
            Err(error) => return Err(error),
        };
        if queue.is_some() && let Err(error)=crate::web::prepare_daemon_flow(args) {
            queue_error=Some(format!("既定のフローを準備できませんでした: {error}"));
            args.web_queue=None;
            queue=None;
        }
        let recover_pending = if !explicit_queue && !args.read_only && args.allow_exec {
            match queue.as_ref().map(|queue| crate::daemon::policy_identity(args,config)
                .and_then(|identity| queue.has_queued_for_policy(&identity))).transpose() {
                Ok(value) => value.unwrap_or(false),
                Err(error) => {
                    queue_error = Some(format!("保存済みジョブを読み取れませんでした: {error}"));
                    false
                },
            }
        } else { false };
        let queue_start = if args.queue_autostart && (explicit_queue || recover_pending) {
            queue.as_ref().map(|queue| ensure_queue_parent(args, config, queue)).transpose()
        } else { Ok(None) };
        unsafe {
            let mut action: libc::sigaction = std::mem::zeroed();
            action.sa_sigaction = crate::on_signal as *const () as usize;
            libc::sigemptyset(&mut action.sa_mask);
            for signal in [libc::SIGTERM, libc::SIGHUP] {
                if libc::sigaction(signal, &action, std::ptr::null_mut()) != 0 {
                    return Err(io::Error::last_os_error().into());
                }
            }
        }
        // Like Codex and Claude Code: a plain start is a new conversation;
        // --continue reopens the most recent one, --session NAME a named one.
        let explicit_session = std::env::args().any(|arg| arg == "--session");
        let latest = latest_session(&args.root);
        let mut recall = PromptRecall::default();
        if !explicit_session {
            if args.resume && let Some(latest) = &latest {
                args.session = latest.clone();
            } else if !args.resume {
                if let Some(latest) = &latest {
                    // Prompt recall (↑) still spans sessions.
                    let mut previous = args.clone();
                    previous.session = latest.clone();
                    history(&previous, &mut VecDeque::new(), &mut recall);
                }
                args.session = fresh_session_name()?;
            }
        }
        let screen = Some(Screen::enter()?);
        let mut log = VecDeque::new();
        if args.access==crate::config::Access::Full && config.exec_network_loopback {
            push(&mut log,"full 権限では exec_network の制限は適用されません。");
        }
        history(args, &mut log, &mut recall);
        if let Some(note) = crate::interactive::unread_instructions_note(args) { push(&mut log, note); }

        if let Some(error) = queue_error {
            push(&mut log, format!("既定のジョブキューを準備できませんでした: {error}"));
        }
        match queue_start {
            Ok(Some(true)) => push(&mut log, "常時稼働親を起動し、ジョブキューに接続しました。"),
            Err(error) => push(&mut log, format!("常時稼働親を起動できませんでした: {error}")),
            _ => {},
        }
        let initial_submit = args.prompt.is_some();
        let input = Input::new(args.prompt.take().unwrap_or_default());
        let status = restored_session_status(args);
        // External plugins and skill discovery can take time. Keep the first frame responsive.
        let catalog_args = args.clone();
        let catalog_config = config.clone();
        let mcp_servers = crate::interactive::command_mcp_servers(&catalog_args);
        super::input::LUA_COMMANDS_LOADING.store(true, std::sync::atomic::Ordering::Relaxed);
        std::thread::spawn(move || match load_lua_commands(&catalog_args, &catalog_config, &mcp_servers) {
            Ok(commands) => { let _ = LUA_COMMANDS.set(std::sync::Mutex::new(Some(commands))); }
            Err(error) => { let _ = LUA_COMMAND_ERROR.set(error.to_string()); }
        });
        conversation.queue = queue;
        let mut tui = Self::new(conversation, input, status, log, screen, recall, initial_submit);
        if tui.conversation.queue.is_some() {restore_auto_watches(&tui.conversation.args,&mut tui.watched_jobs,&mut tui.auto_jobs,&mut tui.auto_ready,&mut tui.log);}
        #[cfg(target_os="macos")]
        if tui.conversation.args.voice { tui.toggle_voice(); }
        Ok(tui)
    }

    fn new(
        conversation: Conversation, input: Input, status: String, log: VecDeque<LogLine>,
        screen: Option<Screen>, recall: PromptRecall, initial_submit: bool,
    ) -> Self {
        let now = Instant::now();
        Self {
            #[cfg(target_os="macos")]
            voice: voice::Voice::default(),
            dirty: true, frame: 0, status_connection: None,
            detail_view: None, tools_view: None,
            job_result_errors: BTreeSet::new(), watch_error_reported: false, watched_checked: now,
            auto_record_error_reported: false, auto_retry_after: now,
            auto_start_failures: BTreeMap::new(), recovery_checked: BTreeSet::new(),
            auto_hops: BTreeMap::new(), auto_ready: Vec::new(),
            queue_watch_error_reported: false, queue_watch_retry_after: now,
            pending_queue_watches: BTreeMap::new(), current_queued_jobs: BTreeSet::new(),
            auto_jobs: BTreeMap::new(), running_notified: BTreeSet::new(),
            queue_recovery: QueueParentRecovery::new(), pending_queue_parent_start: false,
            watched_jobs: BTreeSet::new(), job_detail_checked: now, jobs_checked: now,
            jobs_view: None, model_view: None, model_routes: None, model_route: None, effort_view: None, session_view: None,
            usage_view: None, connection_view:None,connection_choices:Vec::new(),connection_resume:false,connection_page:ConnectionPage::Accounts,
            pending_connection:None,
            history_limit: 0, scroll: 0, worker: None, ask:None, mcp_refresh: McpRefresh::Idle,
            status, preview:String::new(), turn_stats:String::new(), turn_started:Instant::now(), activity:None, input, initial_submit, send_now:false, quiet_echo:false, dropped_text:None, notes_waiting:0, log, screen, recall, conversation,
        }
    }

    fn adopt_command_catalogue(&mut self) {
        if let Some(commands) = LUA_COMMANDS.get()
            && let Some(catalogue) = commands.lock().unwrap_or_else(|error| error.into_inner()).take()
        {
            self.conversation.adopt_catalogue(catalogue);
            self.dirty = true;
        }
    }

    fn event_loop(&mut self) -> Result<()> {
        watch_for_hangup();
        loop {
            if TERMINAL_GONE.load(std::sync::atomic::Ordering::Relaxed) { return Ok(()); }
            if crate::CANCELLED.load(std::sync::atomic::Ordering::Relaxed) {
                return Ok(());
            }
            self.poll_queue_recovery();
            self.poll_worker()?;
            #[cfg(target_os="macos")]
            self.poll_voice();
            self.retry_queue_watches();
            self.poll_watched_jobs();
            if let Some(line) = crate::update_check::take_notice() { push(&mut self.log, line); self.dirty = true; }
            self.refresh_jobs_view();
            self.refresh_job_detail()?;
            self.recover_interrupted()?;
            self.resume_ready_jobs()?;
            self.adopt_command_catalogue();
            self.redraw()?;
            let next_event = if std::mem::take(&mut self.initial_submit) {
                Event::Key(event::KeyEvent::new(KeyCode::Enter, KeyModifiers::NONE))
            } else {
                if !event::poll(Duration::from_millis(100))? {
                    if self.worker.is_some() { self.frame += 1; self.dirty = true; }
                    continue;
                }
                event::read()?
            };
            self.dirty = true;
            if self.handle_event(next_event)? == Flow::Quit { return Ok(()); }
        }
    }

    fn poll_queue_recovery(&mut self) {
        let recovery_was_starting=self.queue_recovery.starting();
        if let Some(result)=self.queue_recovery.poll(&self.conversation.args,&self.conversation.config,self.conversation.queue.as_ref()) {
            match result {
                Ok(())=>push(&mut self.log,"保存済みジョブの親を復帰しました。/jobs で進行状況を確認できます。"),
                Err(error)=>push(&mut self.log,format!("保存済みジョブの親を復帰できませんでした: {error}。待機ジョブは保存済みです。")),
            }
            self.dirty=true;
        }
        if !recovery_was_starting && self.queue_recovery.starting() {
            push(&mut self.log,"保存済みジョブの親を復帰しています。ジョブは保存済みです。");
            self.dirty=true;
        }
    }


    fn poll_worker(&mut self) -> Result<()> {
        if self.ask.as_mut().and_then(|view| view.approval.as_mut())
            .is_some_and(|pending| pending.invalidated(&self.conversation.args.root))
        {
            self.answer_ask("deny")?;
        }
        let mut overflow_denial=false;
        if let Some((process, rx)) = &mut self.worker {
            let drained = loop {
                match rx.try_recv() {
                    #[cfg(target_os="macos")]
                    Ok(WorkerMessage::Desktop(msg)) => {
                        self.voice.event(msg,&mut self.log,&mut self.recall);
                        self.dirty=true;
                    }
                    Ok(WorkerMessage::Activity(phase)) => {self.activity=phase; self.dirty=true;}
                    Ok(WorkerMessage::Line(line) | WorkerMessage::Tool(_, line)) => {
                        #[cfg(target_os="macos")]
                        if let Some(text)=line.strip_prefix("◆ hrns  ") && let Some(s)=&mut self.voice.source {
                            s.say(text);
                        }
                        // A stop the user asked for is not an error: its "cancelled" line is not shown.
                        if !(process.stopping.is_some() && line.trim() == "エラー: cancelled") {push_event(&mut self.log, line);}
                        self.dirty = true;
                    }
                    Ok(WorkerMessage::TurnStats(line)) => {self.turn_stats=line;self.dirty=true;}
                    Ok(WorkerMessage::Agents) => {self.dirty=true;}
                    Ok(WorkerMessage::Detail(text)) => {push_detail(&mut self.log,&text);if expanded() {self.dirty=true;}}
                    Ok(WorkerMessage::Preview(delta)) => {
                        if self.preview.len()<65536 {self.preview.push_str(&delta);}
                        self.dirty=true;
                    }
                    Ok(WorkerMessage::PreviewDone) => {self.preview.clear();self.dirty=true;}
                    Ok(WorkerMessage::QueuedJob(id,persisted)) => {
                        self.watched_jobs.insert(id.clone());
                        self.current_queued_jobs.insert(id.clone());
                        self.auto_jobs.insert(id.clone(),self.conversation.args.session.clone());
                        if !persisted {
                            self.pending_queue_watches.insert(id.clone(),self.conversation.args.session.clone());
                            push(&mut self.log,format!("ジョブ {id} の自動再開記録を保存できませんでした。作業終了後に再保存します。"));
                        }
                    }
                    Ok(WorkerMessage::Ask(value)) => {
                        let mut drained=0;
                        while drained<1024 && event::poll(Duration::ZERO)? {
                            let _=event::read()?;
                            drained+=1;
                        }
                        match crate::interactive::Question::parse(&self.conversation.args.root, &value, self.conversation.args.approval_context()) {
                            Ok(question) if crate::interactive::approval_question_allowed(
                                &question, self.conversation.approval_session.as_ref()) =>
                            {
                                self.ask = Some(AskView::from_worker(question)?);
                            }
                            Ok(_) => {
                                crate::interactive::deny_worker_approval(process, &value)?;
                                continue;
                            }
                            Err(error) if value["kind"] == "approval" => {
                                crate::interactive::deny_worker_approval(process, &value)?;
                                push(&mut self.log, format!("MCP 承認を取り消しました: {error}"));
                                continue;
                            }
                            Err(error) => return Err(error),
                        }
                        #[cfg(target_os="macos")]
                        if let Some(s)=&mut self.voice.source {s.say("承認の質問を確認してください。");}
                        self.status="承認の回答待ち".into();
                        self.dirty=true;
                        overflow_denial=drained==1024;
                    }
                    Ok(WorkerMessage::McpRefreshed(result)) if matches!(self.mcp_refresh, McpRefresh::Waiting)
                        && result.session == self.conversation.args.session =>
                    {
                        let args = &self.conversation.args;
                        if let Ok(view) = crate::interactive::views::mcp(
                            args, &self.conversation.config, false, None, result.inventory(args),
                        ) {
                            self.mcp_refresh = McpRefresh::Ready(DetailView::mcp(&view));
                        }
                    }
                    Ok(WorkerMessage::McpRefreshed(_)) => {},
                    Err(mpsc::TryRecvError::Empty) => break false,
                    Err(mpsc::TryRecvError::Disconnected) => break true,
                }
            };
            // Child exit can precede the reader threads' final messages.
            // Keep receiving until both pipes have reached EOF.
            if let Some(code) = process.poll()?.filter(|_| drained) {
                #[cfg(target_os="macos")]
                {
                    self.voice.desktop=false;
                    if std::mem::take(&mut self.voice.ignored) && code.success() {
                        self.worker=None;
                        self.status="音声入力待ち".into();
                        self.dirty=true;
                        return Ok(());
                    }
                }
                let refresh = std::mem::take(&mut self.mcp_refresh);
                if !matches!(refresh, McpRefresh::Idle) {
                    if let McpRefresh::Ready(view) = refresh && code.success() {
                        self.detail_view = Some(view);
                        push(&mut self.log, "MCP カタログを再取得しました");
                    } else {
                        push(&mut self.log, "MCP カタログを再取得できませんでした");
                    }
                    self.worker = None;
                    self.ask = None;
                    self.status = restored_session_status(&self.conversation.args);
                    self.dirty = true;
                    return Ok(());
                }
                let usage_stopped=process.failure_reason()==Some("provider_usage_limit");
                let auth_stopped=process.failure_reason()==Some("provider_auth");
                let interrupted = process.stopping.is_some();
                let final_state = latest_run_state(&self.conversation.args).ok().flatten();
                let final_event = final_state.map(RunFinal::finished);
                if !code.success() || final_event != Some(true) {
                    for id in &self.current_queued_jobs {self.auto_jobs.remove(id);}
                    self.auto_ready.retain(|(_,id,_)| !self.current_queued_jobs.contains(id));
                    let event = json!({"type":"tui_worker_exit","exit_code":code.code(),
                        "interrupted":interrupted,"final_event":final_event,
                        "final_status":final_state.map(RunFinal::as_str),
                        "reason_code":process.failure_reason()});
                    if !(interrupted && self.send_now) { push(&mut self.log, worker_exit_line(&event)); }
                    let saved = crate::storage::Storage::open(&self.conversation.args.root)
                        .and_then(|storage| storage.append(&self.conversation.args.session, &event));
                    if let Err(error) = saved {
                        push(&mut self.log, format!("作業終了の記録を保存できませんでした: {error}"));
                    }
                    if self.conversation.queue.is_some() {
                        restore_auto_watches(&self.conversation.args,&mut self.watched_jobs,&mut self.auto_jobs,&self.auto_ready,&mut self.log);
                    }
                }
                self.preview.clear();
                self.status = match (code.success(),final_state) {
                    (_,Some(RunFinal::Partial)) => if code.success() {"一部完了".into()}
                        else {format!("一部完了 · 終了 {}",code.code().unwrap_or(-1))},
                    (true,Some(RunFinal::Blocked)) => "作業保留".into(),
                    (true,Some(RunFinal::Failed)) => "作業失敗".into(),
                    (true,Some(RunFinal::Queued)) => "常駐ジョブ待ち".into(),
                    (true,Some(RunFinal::Unknown)) => "結果不明".into(),
                    (_, _) if interrupted => "停止".into(),
                    (true,Some(RunFinal::Answered | RunFinal::Completed)) => completed_status(self.turn_started.elapsed()),
                    (true,None | Some(RunFinal::InProgress)) => "最終結果なし".into(),
                    _ => format!("終了 {}", code.code().unwrap_or(-1)),
                };
                self.dirty = true;
                self.activity = None;
                self.worker = None;
                self.ask=None;
                if usage_stopped {self.show_usage_pause();}
                if auth_stopped {
                    push(&mut self.log,"この接続には認証がありません。/login で接続してください。送信した指示はセッションに保存されています。");
                }

                self.current_queued_jobs.clear();
                if self.pending_queue_parent_start {
                    self.pending_queue_parent_start=false;
                    if let Some(queue)=&self.conversation.queue
                        && let Err(error)=ensure_queue_parent(&self.conversation.args,&self.conversation.config,queue) {
                        push(&mut self.log,format!("保存済みジョブの親を起動できませんでした: {error}。/jobs で状態を確認してください。"));
                    }
                }
                // Notes the run never reached go next, ahead of a reserved /compact.
                let send_now = std::mem::take(&mut self.send_now);
                self.notes_waiting = 0;
                // Stopped (Esc): notes not yet passed come back to the composer to edit or send, as in
                // Claude Code. Sent now (Enter) or finished: they go as the next request.
                if interrupted && !send_now && let Some(notes) = self.conversation.take_leftover_notes() {
                    let draft = self.input.text.trim().to_owned();
                    self.input = Input::new(if draft.is_empty() { notes } else { format!("{notes}\n\n{draft}") });
                    push(&mut self.log, "⎿ まだ渡していない追記を入力欄に戻しました。");
                } else if let Some(notes) = self.conversation.take_leftover_notes() {
                    if self.conversation.pending_submission.as_deref() == Some("/compact") {
                        push(&mut self.log, "追記を先に送るため、予約したセッションの圧縮を取り消しました。");
                    }
                    self.conversation.pending_submission = Some(match self.conversation.pending_submission.take() {
                        Some(text) if text != "/compact" => format!("{text}\n\n{notes}"),
                        _ => notes,
                    });
                    if send_now { self.quiet_echo = true; }
                    else { push(&mut self.log, "作業中に渡せなかった追記を、同じセッションへ次の指示として送ります。"); }
                }
                if let Some(prompt) = self.conversation.pending_submission.take() {
                    if prompt == "/compact" && (interrupted || !code.success()
                        || !matches!(final_state, Some(RunFinal::Answered | RunFinal::Completed))) {
                        push(&mut self.log, "作業が正常に完了しなかったため、予約したセッションの圧縮を取り消しました。");
                    } else if prompt == "/compact" && !self.input.text.is_empty() {
                        push(&mut self.log, "入力中の下書きがあるため、予約したセッションの圧縮を取り消しました。");
                    } else {
                        self.input = Input::new(prompt);
                        self.initial_submit = true;
                    }
                }
            }
        }
        if overflow_denial {self.answer_ask("deny")?;}
        Ok(())
    }

    fn retry_queue_watches(&mut self) {
        if self.worker.is_none() && !self.pending_queue_watches.is_empty()
            && Instant::now()>=self.queue_watch_retry_after {
            match retry_queue_watch(&self.conversation.args.root,&mut self.pending_queue_watches,&mut self.auto_jobs) {
                Ok(Some(id))=>{
                    self.queue_watch_error_reported=false;
                    push(&mut self.log,format!("ジョブ {id} の自動再開記録を保存しました。"));
                    self.dirty=true;
                },
                Ok(None)=>{},
                Err(error)=>{
                    self.queue_watch_retry_after=Instant::now()+Duration::from_secs(1);
                    if !self.queue_watch_error_reported {
                        push(&mut self.log,format!("ジョブの自動再開記録を再保存できませんでした: {error}。追跡は続けます。"));
                        self.queue_watch_error_reported=true;
                        self.dirty=true;
                    }
                },
            }
        }
    }

    fn poll_watched_jobs(&mut self) {
        if !self.watched_jobs.is_empty() && self.watched_checked.elapsed() >= Duration::from_secs(1) {
            self.watched_checked = Instant::now();
            if let Some(queue) = &self.conversation.queue {
                match queue.status() {
                    Ok(snapshot) => {
                        self.watch_error_reported = false;
                        let rows = snapshot["jobs"].as_array();
                        for id in self.watched_jobs.iter().cloned().collect::<Vec<_>>() {
                            let row = rows.and_then(|rows| rows.iter().find(|row| row["id"] == id));
                            if let Some(row)=row
                                && let Some(message)=running_job_notice(&id,row,snapshot["owner_active"]==true,&mut self.running_notified) {
                                push(&mut self.log,message);
                                self.dirty=true;
                            }
                            let terminal = row.is_none_or(|row| matches!(row["status"].as_str(),
                                Some("returned" | "failed" | "unknown" | "cancelled")));
                            if !terminal { continue; }
                            match queue.result(&id) {
                                Ok(result) => {
                                    self.job_result_errors.remove(&id);
                                    push(&mut self.log, job_notice(&id, &result));
                                    if let Some(origin)=self.auto_jobs.get(&id)
                                        && origin!=&self.conversation.args.session {
                                        push(&mut self.log,format!("ジョブ {id} の続き: /session {origin} で戻ると自動再開します。"));
                                    }
                                    if let Some(origin)=self.auto_jobs.get(&id) {
                                        self.auto_start_failures.remove(origin);
                                    }
                                    queue_auto_completion(&self.conversation.args.root,&mut self.auto_jobs,&mut self.auto_ready,&id,&result);
                                    self.watched_jobs.remove(&id);
                                    self.running_notified.remove(&id);
                                },
                                Err(error) => {
                                    if self.job_result_errors.insert(id.clone()) {
                                        push(&mut self.log, format!(
                                            "ジョブ {id} の結果を取得できませんでした: {error}。追跡を続けます。/jobs でも確認できます。"));
                                    }
                                },
                            }
                            self.dirty = true;
                        }
                    }
                    Err(error) if !self.watch_error_reported => {
                        push(&mut self.log, format!("ジョブの状態を確認できませんでした: {error}"));
                        self.watch_error_reported = true;
                        self.dirty = true;
                    }
                    Err(_) => {},
                }
            }
        }
    }

    fn refresh_jobs_view(&mut self) {
        if self.detail_view.is_none() && self.jobs_view.is_some() && self.jobs_checked.elapsed() >= Duration::from_secs(1) {
            self.jobs_checked = Instant::now();
            if let (Some(view), Some(queue)) = (&mut self.jobs_view, &self.conversation.queue) {
                match view.refresh(queue) {
                    Ok(changed) => self.dirty |= changed,
                    Err(error) => {
                        self.jobs_view = None;
                        push(&mut self.log, format!("ジョブ一覧を更新できませんでした: {error}"));
                        self.dirty = true;
                    }
                }
            }
        }
    }

    fn refresh_job_detail(&mut self) -> Result<()> {
        if self.job_detail_checked.elapsed() >= Duration::from_secs(1) {
            self.job_detail_checked = Instant::now();
            if let Some(view) = self.detail_view.as_mut().filter(|view| view.job_id.is_some() && view.file.is_none()) {
                let (width, height) = terminal::size()?;
                self.dirty |= view.refresh_job(self.conversation.queue.as_ref(), width, height);
            }
        }
        Ok(())
    }

    /// Resume a turn interrupted while waiting on accepted jobs.
    fn recover_interrupted(&mut self) -> Result<()> {
        if self.worker.is_none() && self.conversation.pending_submission.is_none() && !self.initial_submit
            && self.input.text.is_empty() && !self.recovery_checked.contains(&self.conversation.args.session)
            && !event::poll(Duration::ZERO)? {
            self.recovery_checked.insert(self.conversation.args.session.clone());
            match interrupted_followup(&self.conversation.args.root,&self.conversation.args.session) {
                Ok(Some(ids))=>{
                    let recover=(|| -> Result<WorkerStart> {
                        if self.conversation.args.fixture.is_none() && (self.conversation.config.broker_socket.is_some()
                            || self.conversation.config.base_url_explicit || self.conversation.args.base_url.is_some()) {
                            bail!("automatic recovery requires a persisted native broker grant");
                        }
                        let hops=saved_auto_hops(&self.conversation.args.root,&self.conversation.args.session)?;
                        if hops>=8 {bail!("automatic continuation limit reached");}
                        crate::storage::Storage::open(&self.conversation.args.root)?.append(&self.conversation.args.session,
                            &json!({"type":"tui_queue_followup_resume","ids":ids}))?;
                        self.conversation.start("", true, None)
                    })();
                    match recover {
                        Ok(WorkerStart{worker:process,queue_warning,started})=>{
                            self.turn_started=started;
                            self.worker=Some(process);self.status="実行中".into();
                            if let Some(warning)=queue_warning {push(&mut self.log,warning);}
                            push(&mut self.log,"受理済みジョブの保存状態から処理を再開します。未知の操作は再送しません。");
                        },
                        Err(error)=>push(&mut self.log,format!("受理済みジョブを自動再開できませんでした: {error}。状態は保持しています。")),
                    }
                    self.dirty=true;
                },
                Err(error)=>{push(&mut self.log,format!("中断した継続状態を確認できませんでした: {error}"));self.dirty=true;},
                Ok(None)=>{},
            }
        }
        Ok(())
    }

    /// Start a turn from job results that arrived while idle.
    fn resume_ready_jobs(&mut self) -> Result<()> {
        if self.worker.is_none() && self.conversation.pending_submission.is_none() && !self.initial_submit
            && self.input.text.is_empty() && self.auto_ready.iter().any(|(session,_,_)|session==&self.conversation.args.session)
            && Instant::now()>=self.auto_retry_after
            && !event::poll(Duration::ZERO)? {
            let durable_hops=match saved_auto_hops(&self.conversation.args.root,&self.conversation.args.session) {
                Ok(hops)=>hops,
                Err(error)=>{
                    push(&mut self.log,format!("自動再開回数を復元できませんでした: {error}。/jobs で確認してください。"));
                    8
                },
            };
            let observed=self.auto_hops.entry(self.conversation.args.session.clone()).or_default();
            *observed=(*observed).max(durable_hops);
            if *self.auto_start_failures.get(&self.conversation.args.session).unwrap_or(&0)>=3 {
                self.auto_retry_after=Instant::now()+Duration::from_secs(60);
            } else if *self.auto_hops.get(&self.conversation.args.session).unwrap_or(&0)>=8 {
                self.auto_ready.retain(|(session,_,_)|session!=&self.conversation.args.session);
                push(&mut self.log,"自動再開の上限に達しました。/jobs で結果を確認できます。");
            } else {
                let ids=self.auto_ready.iter().filter(|(session,_,_)|session==&self.conversation.args.session)
                    .take(16).map(|(_,id,_)|id.clone()).collect::<Vec<_>>();
                let saved=crate::storage::Storage::open(&self.conversation.args.root).and_then(|storage|
                    storage.append(&self.conversation.args.session,&json!({"type":"tui_queue_followup_start","ids":ids,"delivery_version":1})));
                if let Err(error)=saved {
                    self.auto_retry_after=Instant::now()+Duration::from_secs(1);
                    if !self.auto_record_error_reported {
                        push(&mut self.log,format!("ジョブ結果の自動再開記録を保存できませんでした: {error}。/jobs で確認できます。"));
                        self.auto_record_error_reported=true;
                    }
                } else {
                    self.auto_record_error_reported=false;
                    let batch=take_auto_ready(&mut self.auto_ready,&self.conversation.args.session,16);
                    let ids=batch.iter().map(|(_,id,_)|id.as_str()).collect::<Vec<_>>().join(", ");
                    let summaries=batch.iter().map(|(_,_,result)|result.to_string())
                        .collect::<Vec<_>>().join("\n");
                    let repair_ready=batch.iter().any(|(_,_,result)|repair_ready(result));
                    let prompt=auto_completion_prompt(&summaries,repair_ready);
                    match self.conversation.start(&prompt, false, Some(&batch.iter().map(|(_,id,_)|id.clone()).collect::<Vec<_>>())) {
                        Ok(WorkerStart{worker:process,queue_warning,started}) => {
                            if let Some(warning)=queue_warning {push(&mut self.log,warning);}
                            self.turn_started=started;
                            self.worker=Some(process);
                            self.auto_start_failures.remove(&self.conversation.args.session);
                            *self.auto_hops.entry(self.conversation.args.session.clone()).or_default()+=1;
                            self.current_queued_jobs.clear();
                            self.status="実行中".into();
                            push(&mut self.log,format!("hrns: ジョブ {ids} の結果を受けて作業を自動再開します。"));
                        },
                        Err(error) => {
                            let ids=batch.iter().map(|(_,id,_)|id.clone()).collect::<Vec<_>>();
                            let saved=crate::storage::Storage::open(&self.conversation.args.root).and_then(|storage|
                                storage.append(&self.conversation.args.session,&json!({"type":"tui_queue_followup_start_failed","ids":ids})));
                            if let Err(save_error)=saved {
                                push(&mut self.log,format!("自動再開失敗の記録を保存できませんでした: {save_error}。/jobs で確認できます。"));
                            }
                            self.auto_ready.splice(0..0,batch);
                            let failures=self.auto_start_failures.entry(self.conversation.args.session.clone()).or_default();
                            *failures+=1;
                            self.auto_retry_after=Instant::now()+Duration::from_secs(2*(*failures as u64));
                            if *failures>=3 {
                                push(&mut self.log,format!("ジョブ結果から自動再開できませんでした: {error}。結果は保持しました。/jobs で確認できます。"));
                            } else {
                                push(&mut self.log,format!("ジョブ結果から自動再開できませんでした: {error}。結果を保持して再試行します。"));
                            }
                        },
                    }
                }
            }
            self.dirty=true;
        }
        Ok(())
    }

    fn redraw(&mut self) -> Result<()> {
        if self.dirty {
            // At the live end draw already wraps the history; there is no reading
            // position to preserve. Scrolling up establishes the initial limit.
            if self.scroll > 0 {
                let (width, height) = terminal::size()?;
                let new_limit = history_geometry(&self.log, &self.input, width, height).1;
                self.scroll = preserve_history_scroll(self.scroll, self.history_limit, new_limit);
                self.history_limit = new_limit;
            }
            let activity = self.worker.as_ref().map(|_| self.activity.as_ref()
                .map(|(label, since)| (label.as_str(), *since)).unwrap_or(("処理中", self.turn_started)));
            let route = connections::status_route(&self.conversation.args, &self.conversation.config);
            if self.status_connection.as_ref().is_none_or(|(previous, _)| *previous != route) {
                let label = route.account_label();
                self.status_connection = Some((route, label));
            }
            let (route, label) = self.status_connection.as_ref().expect("status connection resolved");
            draw((route.provider, label), (&self.turn_stats, activity), (&self.log, &self.input), (&self.status, &self.preview), (&self.conversation.args, &self.conversation.config), (self.scroll, self.frame), &self.conversation, Overlays {
                ask:self.ask.as_ref(),
                usage: self.usage_view.as_ref(), connections:self.connection_view.as_ref(), connection_text:(self.connection_page.title(),self.connection_page.hint()), sessions: self.session_view.as_ref(), models: self.model_view.as_ref(), model_routes: self.model_routes.as_ref().map(|(view, _)| view), model_route: self.model_route.as_ref().map(|route| route.label.as_str()), effort:self.effort_view.as_ref(), jobs: self.jobs_view.as_ref(),
                detail: self.detail_view.as_ref(), tools: self.tools_view.as_ref(),
            })?;
            self.dirty = false;
        }
        Ok(())
    }

    /// Overlays take the event in this order; otherwise it goes to the composer.
    fn handle_event(&mut self, next_event: Event) -> Result<Flow> {
        #[cfg(target_os="macos")]
        if let Event::Key(key)=&next_event && self.voice_key(key) {return Ok(Flow::Next);}
        if self.ask.is_some() {self.ask_event(next_event)?;return Ok(Flow::Next);}
        let overlay=self.detail_view.is_some()||self.connection_view.is_some()
            ||self.usage_view.is_some()||self.effort_view.is_some()||self.model_view.is_some()||self.model_routes.is_some()
            ||self.session_view.is_some()||self.jobs_view.is_some()||self.tools_view.is_some();
        let picker=self.connection_view.is_some()||self.effort_view.is_some()||self.model_view.is_some()||self.model_routes.is_some()
            ||self.session_view.is_some()||self.jobs_view.is_some()||self.tools_view.is_some();
        let next_event=picker_key(next_event,overlay,picker);
        if let Event::Key(key) = &next_event
            && key.kind != KeyEventKind::Release
            && key.code == KeyCode::Char('c')
            && key.modifiers.contains(KeyModifiers::CONTROL) {
            if let Some((p, _)) = &mut self.worker {
                self.conversation.pending_submission = None;
                p.stop();
                self.status = "停止中".into();
            } else if self.input.text.is_empty() {
                return Ok(Flow::Quit);
            } else {
                self.input.discard();
            }
            return Ok(Flow::Next);
        }
        if self.detail_view.is_some() { self.detail_event(next_event)?; return Ok(Flow::Next); }
        if self.connection_view.is_some() { return self.connection_event(next_event); }
        if self.usage_view.is_some() { return self.usage_event(next_event); }
        if self.effort_view.is_some() { self.effort_event(next_event)?; return Ok(Flow::Next); }
        if self.model_view.is_some() { self.model_event(next_event)?; return Ok(Flow::Next); }
        if self.model_routes.is_some() { self.model_routes_event(next_event)?; return Ok(Flow::Next); }
        if self.session_view.is_some() { self.session_event(next_event)?; return Ok(Flow::Next); }
        if self.jobs_view.is_some() { self.jobs_event(next_event)?; return Ok(Flow::Next); }
        if self.tools_view.is_some() { self.tools_event(next_event)?; return Ok(Flow::Next); }
        self.composer_event(next_event)
    }

    fn ask_event(&mut self,next_event:Event)->Result<()> {
        let Some(view)=self.ask.as_mut() else {return Ok(());};
        if view.shown_at.elapsed()<Duration::from_millis(500) {return Ok(());}
        if let Event::Key(key)=next_event {
            if key.kind==KeyEventKind::Release {return Ok(());}
            let choice=match key.code {
                KeyCode::Esc => Some("deny"),
                KeyCode::Char('c') if key.modifiers.contains(KeyModifiers::CONTROL)=>Some("deny"),
                KeyCode::Char('1') if view.approval.is_some() => Some("session"),
                KeyCode::Char('2') if view.approval.is_some() => Some("persistent"),
                KeyCode::Char('1')=>Some("once"),
                KeyCode::Char('2') if view.allow_session=>Some("session"),
                KeyCode::Char('3')=>Some("deny"),
                KeyCode::Up=>{view.scroll=view.scroll.saturating_sub(1);None},
                KeyCode::Down=>{view.scroll=view.scroll.saturating_add(1);None},
                KeyCode::PageUp=>{view.scroll=view.scroll.saturating_sub(10);None},
                KeyCode::PageDown=>{view.scroll=view.scroll.saturating_add(10);None},
                _=>None,
            };
            if let Some(choice)=choice {self.answer_ask(choice)?;}
        }
        Ok(())
    }

    fn answer_ask(&mut self,choice:&str)->Result<()> {
        let Some(view)=self.ask.take() else {return Ok(());};
        let process = self.worker.as_mut().map(|(process, _)| process);
        if let Some(error) = crate::interactive::answer_ask(&self.conversation.args, process, view.number, &view.hash, choice,
            view.approval.as_ref().map(|pending| (pending, self.conversation.approval_session.as_ref(), "tui")))? {
            push(&mut self.log,format!("承認記録を保存できず拒否しました: {error}"));
        }
        self.status = if self.worker.is_some() { "実行中" } else { "待機中" }.into();
        self.dirty=true;
        Ok(())
    }

    fn detail_event(&mut self, next_event: Event) -> Result<()> {
        let Some(view) = &mut self.detail_view else { return Ok(()) };
        let (width, height) = terminal::size()?;
        let (page, limit) = view.geometry(width, height);
        if let Some((query,_)) = &mut view.file_query {
            match next_event {
                Event::Key(key) if key.kind != KeyEventKind::Release => match key.code {
                    KeyCode::Esc => view.file_query = None,
                    KeyCode::Enter if !query.is_empty() => {
                        let (query,reverse) = view.file_query.take().expect("query entry active");
                        let mut pager = view.file.take().expect("file query requires pager");
                        let found=if reverse {pager.find_direction(view,&query,true)}
                            else {pager.find(view,&query)};
                        match found {
                            Ok(true) => {},
                            Ok(false) => view.status = "一致なし（表示位置を保持）".into(),
                            Err(error) => view.status = format!("検索できません: {}", clip(&safe(&error.to_string()), 180)),
                        }
                        view.file = Some(pager);
                    },
                    KeyCode::Backspace => { query.pop(); },
                    KeyCode::Char(c) if !c.is_control() && query.len() + c.len_utf8() <= 1024 => query.push(c),
                    _ => {},
                },
                Event::Paste(text) => {
                    for c in text.chars().filter(|c| !c.is_control()) {
                        if query.len() + c.len_utf8() > 1024 { break; }
                        query.push(c);
                    }
                },
                _ => {},
            }
            return Ok(());
        }
        match next_event {
            Event::Key(key) if key.kind != KeyEventKind::Release => match key.code {
                KeyCode::Char('r') if view.resume_report.is_some() => {
                    let (report,sha)=view.resume_report.as_ref().expect("resume report checked");
                    if let Some(queue)=self.conversation.queue.as_ref() {
                        let id=format!("tui-resume-{}-{}",std::process::id(),
                            SystemTime::now().duration_since(UNIX_EPOCH)?.as_micros());
                        match submit_tui_pipeline_resume(&self.conversation.args,&self.conversation.config,queue,report,&id,Some(sha)) {
                            Ok((200,_)) => {
                                view.status=format!("読み戻しジョブ {id} を投入しました");
                                start_submitted_queue_job(&self.conversation.args,&self.conversation.config,queue,&mut self.log,&id);
                                self.watched_jobs.insert(id);
                            },
                            Ok((_,result)) => view.status=format!("投入できません: {}",
                                result["error"].as_str().unwrap_or("競合")),
                            Err(error) => view.status=format!("投入できません: {}",
                                clip(&safe(&error.to_string()),180)),
                        }
                    } else { view.status="ジョブキューは未接続です".into(); }
                },
                KeyCode::Char('r') if view.job_id.is_some() => { view.refresh_job(self.conversation.queue.as_ref(), width, height); },
                KeyCode::Char('v') if view.job_id.is_some() => view.open_pipeline_summary(&self.conversation.args.root),
                KeyCode::Char('o') if view.job_id.is_some() => view.open_report(&self.conversation.args.root),
                KeyCode::Char('f') if view.file.is_some() => view.file_query = Some((String::new(),false)),
                KeyCode::Char('F') if view.file.is_some() => view.file_query = Some((String::new(),true)),
                KeyCode::Esc => {self.detail_view = view.return_detail.take().map(|saved| *saved);},
                KeyCode::Up => view.scroll = view.scroll.saturating_sub(1),
                KeyCode::Down => view.scroll = view.scroll.saturating_add(1).min(limit),
                KeyCode::PageUp => view.scroll = view.scroll.saturating_sub(page),
                KeyCode::PageDown => view.scroll = view.scroll.saturating_add(page).min(limit),
                KeyCode::Home => view.scroll = 0,
                KeyCode::End => view.scroll = limit,
                KeyCode::Char('n') | KeyCode::Char('p') if view.file.is_some() => {
                    let mut pager = view.file.take().expect("file pager checked");
                    if let Err(error) = pager.advance(view, key.code == KeyCode::Char('n')) {
                        push(&mut self.log, format!("ファイルのページを読めませんでした: {}", clip(&safe(&error.to_string()), 180)));
                    }
                    view.file = Some(pager);
                },
                _ => {},
            },
            Event::Mouse(mouse) => match mouse.kind {
                MouseEventKind::ScrollUp => view.scroll = view.scroll.saturating_sub(3),
                MouseEventKind::ScrollDown => view.scroll = view.scroll.saturating_add(3).min(limit),
                _ => {},
            },
            _ => {},
        }
        Ok(())
    }

    fn show_usage_pause(&mut self) {
        self.usage_view=Some(SessionView{names:vec!["接続アカウントを切り替える・接続し直す".into(),"セッションに戻る".into()],selected:0});
        self.dirty=true;
    }
    fn usage_event(&mut self,event:Event)->Result<Flow> {
        let Some(view)=self.usage_view.as_mut() else {return Ok(Flow::Next)};
        if let Event::Key(key)=&event && key.kind!=KeyEventKind::Release {
            match key.code {
                KeyCode::Esc=>{self.usage_view=None;self.dirty=true;return Ok(Flow::Next);},
                KeyCode::Up=>{view.selected=0;self.dirty=true;return Ok(Flow::Next);},
                KeyCode::Down=>{view.selected=1;self.dirty=true;return Ok(Flow::Next);},
                KeyCode::Enter if self.input.text.trim().is_empty()=>{
                    let selected=view.selected;self.usage_view=None;
                    if selected==0 {
                        self.show_connections(true,false)?;
                    }
                    self.dirty=true;return Ok(Flow::Next);
                },
                KeyCode::Enter=>{self.usage_view=None;return self.idle_command();},
                _=>{},
            }
        }
        self.composer_event(event)
    }

    fn session_event(&mut self, next_event: Event) -> Result<()> {
        let Some(view) = &mut self.session_view else { return Ok(()) };
        match next_event {
            Event::Key(key) if key.kind != KeyEventKind::Release => match key.code {
                KeyCode::Esc => self.session_view = None,
                KeyCode::Up => view.selected = view.selected.saturating_sub(1),
                KeyCode::Down => view.selected = (view.selected + 1).min(view.names.len() - 1),
                KeyCode::Home => view.selected = 0,
                KeyCode::End => view.selected = view.names.len() - 1,
                KeyCode::Enter => {
                    let name = view.names[view.selected].clone();
                    self.session_view = None;
                    if name != self.conversation.args.session {
                        self.conversation.select_session(&name);
                        self.conversation.worker_config = None;
                        self.log.clear(); self.turn_stats.clear();
                        self.recall = PromptRecall::default();
                        history(&self.conversation.args, &mut self.log, &mut self.recall);
                        self.status = restored_session_status(&self.conversation.args);
                        self.scroll = 0;
                        if self.conversation.queue.is_some() {restore_auto_watches(&self.conversation.args,&mut self.watched_jobs,&mut self.auto_jobs,&self.auto_ready,&mut self.log);}
                    }
                }
                _ => {},
            },
            _ => {},
        }
        Ok(())
    }

    fn jobs_event(&mut self, next_event: Event) -> Result<()> {
        let Some(view) = &mut self.jobs_view else { return Ok(()) };
        match next_event {
            Event::Key(key) if key.kind != KeyEventKind::Release => match key.code {
                KeyCode::Esc => self.jobs_view = None,
                KeyCode::Up => view.selected = view.selected.saturating_sub(1),
                KeyCode::Down if !view.rows.is_empty() => view.selected = (view.selected + 1).min(view.rows.len() - 1),
                KeyCode::Char('r') => if let Some(queue) = &self.conversation.queue {
                    match view.refresh(queue) {
                        Ok(_) => self.jobs_checked = Instant::now(),
                        Err(error) => { self.jobs_view = None; push(&mut self.log, format!("ジョブ一覧を更新できませんでした: {error}")); }
                    }
                },
                KeyCode::Char('c') if !view.rows.is_empty() && !view.rows[view.selected].2 => if let Some(queue) = &self.conversation.queue {
                    let id = view.rows[view.selected].0.clone();
                    match queue.cancel(&id) {
                        Ok(result) => {
                            let message = if result["status"] == "stopping" {
                                format!("ジョブ {id} に停止を要求しました。実行済みの効果は取り消されません。")
                            } else { format!("ジョブ {id} を開始前に取り消しました。") };
                            push(&mut self.log, message);
                            match JobsView::open(queue) {
                                Ok(mut updated) => {
                                    updated.selected = updated.rows.iter().position(|row| row.0 == id).unwrap_or(0);
                                    self.jobs_view = Some(updated);
                                },
                                Err(error) => { self.jobs_view = None; push(&mut self.log, format!("ジョブ一覧を更新できませんでした: {error}")); }
                            }
                        },
                        Err(error) => push(&mut self.log, format!("ジョブ {id} を中止できませんでした: {error}")),
                    }
                },
                KeyCode::Enter if !view.rows.is_empty() => if let Some(queue) = &self.conversation.queue {
                    let id = view.rows[view.selected].0.clone();
                    match queue.result(&id) {
                        Ok(result) => self.detail_view = Some(DetailView::job(id, &result)),
                        Err(error) => { self.jobs_view = None; push(&mut self.log, format!("ジョブ結果を取得できませんでした: {error}")); }
                    }
                },
                _ => {},
            },
            _ => {},
        }
        Ok(())
    }

    fn tools_event(&mut self, next_event: Event) -> Result<()> {
        let Some(view) = &mut self.tools_view else { return Ok(()) };
        match next_event {
            Event::Key(key) if key.kind != KeyEventKind::Release => match key.code {
                KeyCode::Esc => self.tools_view = None,
                KeyCode::Up => view.selected = view.selected.saturating_sub(1),
                KeyCode::Down if !view.entries.is_empty() => view.selected = (view.selected + 1).min(view.entries.len() - 1),
                KeyCode::Enter if !view.entries.is_empty() => {
                    let (summary, result, status) = &view.entries[view.selected];
                    self.detail_view = Some(DetailView::new(summary.clone(), status.clone(), result));
                }
                _ => {},
            },
            _ => {},
        }
        Ok(())
    }

    fn composer_event(&mut self, next_event: Event) -> Result<Flow> {
        if !self.input.slash_hidden && let Event::Key(key) = &next_event
            && key.kind != KeyEventKind::Release && key.modifiers.is_empty() {
            let names = slash_menu(&self.input, self.worker.is_some(), &self.conversation);
            if !names.is_empty() {
                let index = self.input.slash_index.min(names.len()-1);
                match key.code {
                    KeyCode::Up => { self.input.slash_index=index.saturating_sub(1); return Ok(Flow::Next); }
                    KeyCode::Down => { self.input.slash_index=(index+1).min(names.len()-1); return Ok(Flow::Next); }
                    KeyCode::Esc => { self.input.slash_hidden=true; return Ok(Flow::Next); }
                    KeyCode::Enter => {
                        self.input=Input::new(names[index].clone());
                    }
                    _ => {}
                }
            }
        }
        if matches!(&next_event, Event::Paste(_) | Event::Key(event::KeyEvent {code:KeyCode::Char(_) | KeyCode::Backspace | KeyCode::Delete, ..})) {
            self.input.slash_index=0;
            self.input.slash_hidden=false;
        }
        match next_event {
            // A file dropped on the terminal arrives as a pasted path: attach it instead.
            Event::Paste(text) if dropped_paths(&text).is_some() => {
                for path in dropped_paths(&text).unwrap_or_default() {
                    match attach_dropped_path(&self.conversation.args.root, &path) {
                        Ok(crate::prompt_images::DroppedFile::Reference(insert)) => { self.input.paste(&insert); },
                        Ok(crate::prompt_images::DroppedFile::Text(attachment)) => {
                            let session = &self.conversation.args.session;
                            if self.dropped_text.as_ref().is_some_and(|(name, _)| name != session) {
                                self.dropped_text = None;
                            }
                            let (_, files) = self.dropped_text.get_or_insert_with(|| (session.clone(), Vec::new()));
                            if files.len() >= 4 || files.iter().map(String::len).sum::<usize>() + attachment.len() > 16384 {
                                push(&mut self.log, "添付できませんでした。テキスト添付は合計 16 KiB、4 件までです。");
                            } else {
                                files.push(attachment);
                                push(&mut self.log, format!("テキストを {} 件添付しました。Esc で取り消せます。", files.len()));
                            }
                        },
                        Err(error) => push(&mut self.log, format!("添付できませんでした: {error}")),
                    }
                }
            }
            Event::Paste(text) => {
                if !self.input.paste(&text) {
                    push(&mut self.log, "貼り付けは上限で切り詰めました。内容を確認してから送信してください。");
                }
            }
            Event::Mouse(mouse) => match mouse.kind {
                MouseEventKind::ScrollUp => {
                    let (width,height)=terminal::size()?;
                    let (_,limit)=history_geometry(&self.log,&self.input,width,height);
                    if self.scroll == 0 { self.history_limit = limit; }
                    self.scroll=self.scroll.saturating_add(3).min(limit);
                }
                MouseEventKind::ScrollDown => self.scroll=self.scroll.saturating_sub(3),
                _ => {},
            },
            Event::Key(key) if key.kind != KeyEventKind::Release => match key.code {
                KeyCode::Esc => {
                    if self.worker.is_none() && self.dropped_text.take().is_some() {
                        push(&mut self.log, "テキスト添付を取り消しました。");
                        return Ok(Flow::Next);
                    }
                    // Esc twice on an empty composer while idle puts the previous request back to edit
                    // and resend, as in Codex; /undo puts files back.
                    static LAST_ESC: std::sync::Mutex<Option<std::time::Instant>> = std::sync::Mutex::new(None);
                    let idle = self.worker.is_none() && self.conversation.pending_submission.is_none() && self.input.text.is_empty();
                    if self.conversation.pending_submission.take().is_some() {
                        push(&mut self.log, "送信待ちの入力を取り消しました。");
                    }
                    if let Some((p, _)) = &mut self.worker {
                        p.stop();
                        self.status = "停止中".into();
                    }
                    if !idle && let Ok(mut last) = LAST_ESC.lock() { *last = None; }
                    if idle && let Ok(mut last) = LAST_ESC.lock() {
                        if last.is_some_and(|at| at.elapsed() < std::time::Duration::from_millis(600)) {
                            *last = None;
                            self.recall.reset_navigation();
                            self.recall.up(&mut self.input);
                            if !self.input.text.is_empty() {
                                push(&mut self.log, "直前の依頼を入力欄に戻しました。直して送れます（ファイルの変更も戻すには /undo）。");
                            }
                        } else { *last = Some(std::time::Instant::now()); }
                    }
                }
                KeyCode::PageUp => {
                    let (width, height) = terminal::size()?;
                    let (page, limit) = history_geometry(&self.log, &self.input, width, height);
                    if self.scroll == 0 { self.history_limit = limit; }
                    self.scroll = self.scroll.saturating_add(page.max(1)).min(limit);
                }
                KeyCode::PageDown => {
                    let (width, height) = terminal::size()?;
                    let (page, limit) = history_geometry(&self.log, &self.input, width, height);
                    self.scroll = self.scroll.min(limit).saturating_sub(page.max(1));
                }
                KeyCode::Tab => {
                    if self.input.text.starts_with('/') {
                        wait_for_command_catalog();
                        self.adopt_command_catalogue();
                    }
                    let message = match complete_mention(&mut self.input, &self.conversation.args.root) {
                        Some(message) => message,
                        None => complete_slash(&mut self.input, self.worker.is_some(), &self.conversation),
                    };
                    if let Some(message) = message { push(&mut self.log, message); }
                }
                code if composer_direction(code, key.modifiers).is_some() => {
                    let (width,height)=terminal::size()?;
                    let width=if width<38 || height<14 {usize::from(width).saturating_sub(2).max(1)}
                        else {usize::from(width).saturating_sub(5).max(1)};
                    let direction = composer_direction(code, key.modifiers).unwrap();
                    self.recall.navigate(&mut self.input, direction, width);
                },
                KeyCode::Backspace => {
                    self.input.backspace();
                }
                KeyCode::Delete => self.input.delete(),
                KeyCode::Char('d') if key.modifiers.contains(KeyModifiers::CONTROL) => {
                    // Forward delete inside the text; past its end, as in a shell, it ends things.
                    if self.input.cursor < self.input.text.len() { self.input.delete(); }
                    else if !self.input.text.is_empty() { self.input.discard(); }
                    else if self.worker.is_none() { return Ok(Flow::Quit); }
                },
                KeyCode::Left if key.modifiers.contains(KeyModifiers::CONTROL) => self.input.word_left(),
                KeyCode::Right if key.modifiers.contains(KeyModifiers::CONTROL) => self.input.word_right(),
                KeyCode::Left => self.input.left(),
                KeyCode::Right => self.input.right(),
                // Ctrl+V, as in Claude Code: an image on the clipboard goes into the request as
                // `@pasted-….png` (kept in private state); text still pastes through the terminal.
                KeyCode::Char('v') if key.modifiers.contains(KeyModifiers::CONTROL) => {
                    match clipboard_image().and_then(|bytes| crate::prompt_images::keep_pasted(&self.conversation.args.root, &bytes)) {
                        Ok(name) => {self.input.insert(&format!("@{name} "));},
                        Err(error) => self.status = format!("画像を貼り付けられませんでした: {error}"),
                    }
                }
                // Shift+Tab, in Claude Code's place for modes: only the narrowing direction, to
                // read-only (/exec off). Widening starts a new conversation, so it stays a command.
                KeyCode::BackTab if self.worker.is_none() => {
                    if self.conversation.args.allow_exec {
                        for effect in self.conversation.set_exec(false)? {
                            if let Effect::Notice(text) = effect { push(&mut self.log, text); }
                        }
                        push(&mut self.log, "⎿ 戻すには /exec on（新しい会話になります）");
                    } else {
                        push(&mut self.log, "⎿ いまは読むだけのモードです。戻すには /exec on（新しい会話になります）");
                    }
                }
                KeyCode::Char('r') if key.modifiers.contains(KeyModifiers::CONTROL) => {
                    if !self.recall.search(&mut self.input) {
                        self.status = "履歴に一致する依頼はこれ以上ありません".into();
                    }
                }
                // Ctrl+O, as in Claude Code: finished tools' output opens and closes in place.
                // /tools still opens the whole history.
                KeyCode::Char('o') if key.modifiers.contains(KeyModifiers::CONTROL) => {
                    let now = !expanded();
                    EXPANDED.store(now, std::sync::atomic::Ordering::Relaxed);
                    self.status = if now {"ツールの出力を表示中（Ctrl+O で閉じる）".into()} else {"ツールの出力を閉じました".into()};
                    self.scroll = 0;
                }
                KeyCode::Char('w') if key.modifiers.contains(KeyModifiers::CONTROL) => self.input.delete_word_left(),
                KeyCode::Char('u') if key.modifiers.contains(KeyModifiers::CONTROL) => self.input.delete_line_left(),
                KeyCode::Char('k') if key.modifiers.contains(KeyModifiers::CONTROL) => self.input.delete_line_right(),
                KeyCode::Char('y') if key.modifiers.contains(KeyModifiers::CONTROL) => {self.input.yank();},
                KeyCode::Char('g') if key.modifiers.contains(KeyModifiers::CONTROL) => {
                    // Compose in the user's editor, as in Codex and Claude Code.
                    let path = std::env::temp_dir().join(format!("hrns-edit-{}.md", std::process::id()));
                    fs::write(&path, &self.input.text)?;
                    let editor = std::env::var("VISUAL").or_else(|_| std::env::var("EDITOR")).unwrap_or_else(|_| "vi".into());
                    drop(self.screen.take());
                    let done = Command::new("/bin/sh").args(["-c", "exec $0 \"$1\""]).arg(&editor).arg(&path).status();
                    self.screen = Some(Screen::enter()?);
                    match (done, fs::read_to_string(&path)) {
                        (Ok(status), Ok(text)) if status.success() => self.input = Input::new(text.trim_end().to_owned()),
                        _ => push(&mut self.log, "エディタの内容を取り込めませんでした。"),
                    }
                    let _ = fs::remove_file(&path);
                },
                KeyCode::Home => self.input.line_start(),
                KeyCode::End => self.input.line_end(),
                KeyCode::Char('a') if key.modifiers.contains(KeyModifiers::CONTROL) => self.input.line_start(),
                KeyCode::Char('e') if key.modifiers.contains(KeyModifiers::CONTROL) => self.input.line_end(),
                KeyCode::Char('j') if key.modifiers.contains(KeyModifiers::CONTROL) => {self.input.insert("\n");},
                KeyCode::Enter if key.modifiers.intersects(KeyModifiers::ALT|KeyModifiers::SHIFT) => {self.input.insert("\n");},
                KeyCode::Char(c)
                    if !key
                        .modifiers
                        .intersects(KeyModifiers::CONTROL | KeyModifiers::ALT) =>
                {
                    self.input.insert(&c.to_string());
                }
                KeyCode::Enter if self.input.text.trim()=="/voice" => {
                    self.input.take();
                    #[cfg(target_os="macos")]
                    self.toggle_voice();
                    #[cfg(not(target_os="macos"))]
                    push(&mut self.log,"音声入力には macOS の Full TUI が必要です。");
                }
                KeyCode::Enter if exits_tui(&self.input.text) => return Ok(Flow::Quit),
                KeyCode::Enter if self.worker.is_some() => return self.busy_command(),
                KeyCode::Enter if self.worker.is_none() => return self.idle_command(),
                _ => {}
            },
            _ => {}
        }
        Ok(Flow::Next)
    }

    /// Enter while a worker runs: read-only views, or steer the worker.
    fn busy_command(&mut self) -> Result<Flow> {
        let text = self.input.text.trim();
        if text.is_empty() {
            // Send now: stop at once and send the waiting notes as the next request.
            if self.notes_waiting > 0 && !self.send_now
                && crate::steer::waiting(&self.conversation.args.root, &self.conversation.args.session) > 0
                && let Some((process, _)) = &mut self.worker {
                process.stop();
                self.send_now = true;
                self.status = "追記を送るため停止中".into();
            }
            return Ok(Flow::Next);
        }
        let name = text.split_whitespace().next().unwrap_or_default();
        if name == "/mcp" {
            let text = self.input.take();
            self.recall.reset_navigation();
            return self.mcp_command(&text, true);
        }
        if matches!(name, "/skills" | "/skill") {
            let text = self.input.take();
            return self.skill_command(&text, true);
        }
        if text == "/tools" {
            self.input.take();
            self.recall.reset_navigation();
            match ToolHistoryView::open(&self.conversation.args.root, &self.conversation.args.session) {
                Ok(view) => self.tools_view = Some(view),
                Err(error) => push(&mut self.log, format!("ツール履歴を取得できませんでした: {error}")),
            }
            return Ok(Flow::Next);
        }
        if begin_job(text, self.conversation.queue.as_ref(), &mut self.detail_view, &mut self.log) {
            self.input.take();self.recall.reset_navigation();return Ok(Flow::Next);
        }
        if text == "/jobs" {
            self.input.take();
            self.recall.reset_navigation();
            if let Some(queue) = &self.conversation.queue {
                match JobsView::open(queue) {
                    Ok(view) => self.jobs_view = Some(view),
                    Err(error) => push(&mut self.log, format!("ジョブ一覧を取得できませんでした: {error}")),
                }
            } else { push(&mut self.log, "ジョブキューは未接続です。--queue DIR で起動してください。"); }
            return Ok(Flow::Next);
        }
        if text == "/help" {
            self.input.take();
            self.recall.reset_navigation();
            push(&mut self.log, "実行中も /status、/plan、/tools、/jobs、/job ID を開き、/queue [--in 10m] PROMPT で常駐ジョブを投入・予約できます。通常の文章を送ると現在の処理を停止し、同じセッションで新しい指示を実行します。Esc は停止のみ。");
            push(&mut self.log, "/plan で保存済み計画を開けます。/pipeline --report REPORT_PATH で工程を表示し、未検証の外部作用は r で読み戻せます。Esc で戻ります。");
            return Ok(Flow::Next);
        }
        if text == "/status" {
            self.input.take();
            self.recall.reset_navigation();
            match status_line(&self.conversation.args, &self.conversation.config, true) {
                Ok(line) => push(&mut self.log, line),
                Err(error) => push(&mut self.log, format!("実行状況を取得できませんでした: {error}")),
            }
            if self.conversation.args.access == crate::config::Access::Full {
                push(&mut self.log, "full の背景プロセスは指示の終わりに停止します。独自にセッションを作ったものと hrns が SIGKILL された場合は停止できません。");
            }
            return Ok(Flow::Next);
        }
        if text == "/plan" {
            self.input.take();
            self.recall.reset_navigation();
            match saved_plan_view(&self.conversation.args.root, &self.conversation.args.session) {
                Ok(view) => self.detail_view = Some(view),
                Err(error) => push(&mut self.log, format!("作業計画を取得できませんでした: {error}")),
            }
            return Ok(Flow::Next);
        }
        if text.starts_with("/queue-note ") {
            if submit_goal_note(text,self.conversation.queue.as_ref(),&mut self.log) {
                self.input.take();self.recall.reset_navigation();
            }
            return Ok(Flow::Next);
        }
        if text.starts_with("/queue ") {
            if submit_queue_command(text,&self.conversation.args,&self.conversation.config,self.conversation.queue.as_ref(),&mut self.log,
                &mut self.watched_jobs,false) {
                self.input.take();
                self.recall.reset_navigation();
                self.pending_queue_parent_start |= self.conversation.args.queue_autostart;
            }
            return Ok(Flow::Next);
        }
        if text == "/compact" && self.conversation.pending_submission.is_none() {
            self.conversation.submit(text, true)?;
            self.input.take();
            self.recall.reset_navigation();
            push(&mut self.log, "現在の作業が完了したらセッションを圧縮します。");
            return Ok(Flow::Next);
        }
        if text.starts_with('/') {
            push(&mut self.log, "この TUI コマンドは実行中に使えません。/status、/plan、/tools、/jobs、/job ID、/queue [--in 10m] PROMPT、/help は使用できます。");
            return Ok(Flow::Next);
        }
        let correction = self.input.take();
        let effect = self.conversation.steer(&correction);
        self.recall.reset_navigation();
        match effect {
            Effect::Noted(waiting) => {
                self.notes_waiting = waiting;
                push(&mut self.log, format!("あなた: {}", correction.trim()));
                push(&mut self.log, "  ⎿ 次の区切りで渡します · 今すぐ送る: 空のまま Enter · 止める: Esc");
            }
            Effect::Notice(text) => {
                self.input = Input::new(correction);
                push(&mut self.log, text);
            }
            _ => {
                if let Some((process, _)) = &mut self.worker { process.stop(); }
                self.status = "指示変更のため停止中".into();
                push(&mut self.log, "現在の処理を停止し、同じセッションへ新しい指示を送ります。中断した操作の結果は不明として扱います。");
            }
        }
        Ok(Flow::Next)
    }

    /// Enter while idle: slash commands, shell escapes, or a new turn.
    fn idle_command(&mut self) -> Result<Flow> {
        let text = self.input.take();
        self.recall.reset_navigation();
        let command = text.trim();
        self.scroll = 0;
        if let Some((session, files)) = &self.dropped_text
            && session == &self.conversation.args.session && !files.is_empty()
            && !command.starts_with(['/', '!'])
        {
            use crate::mcp_security::turn_handoff::{DeferredInput, DeferredTurn};
            let turn = DeferredTurn {
                original: Some(text.clone()),
                input: DeferredInput::Text { user: text.clone(), attachments: files.clone() },
            };
            let started = self.conversation.start_deferred(turn);
            if started.is_ok() { self.dropped_text = None; }
            self.accept_prompt(started, &text);
            return Ok(Flow::Next);
        }
        if command.is_empty() {
            return Ok(Flow::Next);
        }
        if command.split_whitespace().next() == Some("/mcp") {
            return self.mcp_command(command, false);
        }
        if (command == "/init" || command == "/review")
            && !self.conversation.args.selected_extensions().contains(&"project") {
            push(&mut self.log,"/init と /review は --extensions +project を指定して新しいセッションを始めると使えます。");
            return Ok(Flow::Next);
        }
        if exits_tui(command) {
            return Ok(Flow::Quit);
        }
        if let Some(shell) = command.strip_prefix('!') {
            // The user's own command, like Codex and Claude Code: it runs in
            // the real terminal, outside the model's task boundary.
            drop(self.screen.take());
            let done = crate::interactive::shell::command(&self.conversation.args.root, shell).status();
            eprint!("\n[Enter で hrns に戻る] ");
            let _ = io::stdin().read_line(&mut String::new());
            self.screen = Some(Screen::enter()?);
            push(&mut self.log, format!("  ! {} · {}", clip(&safe(shell), 100),
                done.map_or_else(|error| error.to_string(), |status| status.to_string())));
            return Ok(Flow::Next);
        }
        if command == "/copy" {
            let outcome = match last_response(&self.log) {
                Some(reply) => match copy_text(&reply) {
                    Ok(()) => "最後の応答をコピーしました。".to_owned(),
                    Err(error) => format!("コピーできませんでした: {error}"),
                },
                None => "コピーする応答がありません。".to_owned(),
            };
            push(&mut self.log, outcome);
            return Ok(Flow::Next);
        }
        if command == "/export" || command.starts_with("/export ") {
            let name = command.strip_prefix("/export").unwrap().trim();
            let body = transcript_text(&self.log);
            push(&mut self.log, match crate::interactive::views::export_terminal(
                &self.conversation.args.root, &self.conversation.args.session, name, &body
            ) {
                Ok(path) => format!("セッションを書き出しました: {}", path.display()),
                Err(error) => format!("書き出せませんでした: {error}"),
            });
            return Ok(Flow::Next);
        }
        if command == "/logout" {
            let notice = self.conversation.logout()?;
            self.status_connection = None;
            push(&mut self.log, notice);
            return Ok(Flow::Next);
        }
        let name = command.split_whitespace().next().unwrap_or_default();
        if name.starts_with('/') && !IDLE_COMMANDS.contains(&name) {
            wait_for_command_catalog();
            self.adopt_command_catalogue();
        }
        if matches!(name, "/skills" | "/skill") || self.conversation.skill_shorthand(name) {
            return self.skill_command(&text, false);
        }
        match self.conversation.deferred_mcp_prompt(&text) {
            Ok(Some(turn)) => {
                let started = self.conversation.start_deferred(turn);
                self.accept_prompt(started, &text);
                return Ok(Flow::Next);
            }
            Err(error) => {
                push(&mut self.log, error.to_string());
                return Ok(Flow::Next);
            }
            Ok(None) => {}
        }
        if self.conversation.skill_shorthand(name) {
            return self.skill_command(&text, false);
        }
        let known = IDLE_COMMANDS.iter().any(|name| command == *name || command.strip_prefix(name).is_some_and(|rest| rest.starts_with(' ')));
        let known = known || crate::interactive::lua_prompt(self.conversation.lua_commands(), command).is_some();
        if command.starts_with('/') && !known {
            push(&mut self.log, crate::interactive::unknown(command));
            return Ok(Flow::Next);
        }
        let usage_alias = command == "/usage" || command == "/cost";
        let command = if usage_alias { "/status" } else { command };
        if command == "/help" {
            if let Some(Effect::View(View::Help)) = self.conversation.submit(command, false)?.first() {
                self.push_help();
            }
            return Ok(Flow::Next);
        }
        if command == "/status" {
            match status_line(&self.conversation.args, &self.conversation.config, false) {
                Ok(line) => push(&mut self.log, line),
                Err(error) => push(&mut self.log, format!("実行状況を取得できませんでした: {error}")),
            }
            if self.conversation.args.access == crate::config::Access::Full {
                push(&mut self.log, "full の背景プロセスは指示の終わりに停止します。独自にセッションを作ったものと hrns が SIGKILL された場合は停止できません。");
            }
            return Ok(Flow::Next);
        }
        if command == "/plan" {
            match saved_plan_view(&self.conversation.args.root, &self.conversation.args.session) {
                Ok(view) => self.detail_view = Some(view),
                Err(error) => push(&mut self.log, format!("作業計画を取得できませんでした: {error}")),
            }
            return Ok(Flow::Next);
        }
        if command == "/memory" || command.starts_with("/memory ") {
            if !self.conversation.config.recoverable_compaction {
                push(&mut self.log, "記憶の地図は recoverable_compaction=true で有効になります。");
            } else {
                match saved_memory_view(&self.conversation.args.root,&self.conversation.args.session,command) {
                    Ok(view) => self.detail_view=Some(view),
                    Err(error) => push(&mut self.log,format!("記憶を取得できませんでした: {error}")),
                }
            }
            return Ok(Flow::Next);
        }
        if command == "/model" {
            if !self.model_connection_fixed() {
                match self.open_model_routes() {
                    Ok(true) => return Ok(Flow::Next),
                    Ok(false) => {}
                    Err(error) => push(&mut self.log, format!("接続の一覧を取得できませんでした: {}", safe(&error.to_string()))),
                }
            }
            let mut names = self.conversation.model_names(true);
            let current = self.conversation.args.model.clone().unwrap_or_else(|| self.conversation.broker_model.clone());
            let selected = self.conversation.allowed_models.iter().position(|model| *model == current).unwrap_or(0);
            self.conversation.config.model = current;
            if !self.conversation.config.fixed_native_broker_policy() { names.push(String::new()); }
            self.model_view = Some(SessionView { selected:selected.min(names.len()-1), names });
            return Ok(Flow::Next);
        }
        if let Some(selected) = command.strip_prefix("/model ") {
            let selected = self.conversation.resolve_model_selection(selected.trim()).to_owned();
            // A named model switches at once and keeps the current effort, as in Claude Code;
            // the effort list opens only when that effort does not apply to the new model.
            let current=self.conversation.current_effort().to_owned();
            let selected=if selected.rsplit_once(':').is_some_and(|(_,level)|crate::effort::valid(level))
                || !self.conversation.efforts(&selected).0.contains(&current) {selected} else {format!("{selected}:{current}")};
            if !selected.rsplit_once(':').is_some_and(|(_,level)|crate::effort::valid(level)) {
                self.select_effort(selected);
            } else if let Err(error)=self.choose_model(&selected) {
                push(&mut self.log,error.to_string());
                self.input = Input::new(text.to_owned());
            }
            return Ok(Flow::Next);
        }
        if command=="/effort" {
            let current=self.conversation.config.model_options["reasoning_effort"].as_str()
                .unwrap_or(crate::effort::DEFAULT);
            push(&mut self.log,format!("現在のエフォート: {current}。選択肢: {}",crate::effort::CHOICES));
            return Ok(Flow::Next);
        }
        if let Some(value)=command.strip_prefix("/effort ") {
            let value=value.trim();
            if !crate::effort::valid(value) { self.input = Input::new(text.to_owned()); }
            for notice in self.conversation.set_effort(value) { push(&mut self.log, notice); }
            return Ok(Flow::Next);
        }
        if matches!(command, "/sessions" | "/resume")
            && matches!(self.conversation.submit(command, false)?.first(), Some(Effect::View(View::Sessions))) {
            match SessionView::open(&self.conversation.args.root, &self.conversation.args.session) {
                Ok(view) => self.session_view = Some(view),
                Err(error) => push(&mut self.log, format!("セッション一覧を取得できませんでした: {error}")),
            }
            return Ok(Flow::Next);
        }
        if command == "/tools" {
            match ToolHistoryView::open(&self.conversation.args.root, &self.conversation.args.session) {
                Ok(view) => self.tools_view = Some(view),
                Err(error) => push(&mut self.log, format!("ツール履歴を取得できませんでした: {error}")),
            }
            return Ok(Flow::Next);
        }
        if begin_job(command, self.conversation.queue.as_ref(), &mut self.detail_view, &mut self.log) { return Ok(Flow::Next); }
        if command == "/jobs" {
            if let Some(queue) = &self.conversation.queue {
                match JobsView::open(queue) {
                    Ok(view) => self.jobs_view = Some(view),
                    Err(error) => push(&mut self.log, format!("ジョブ一覧を取得できませんでした: {error}")),
                }
            } else { push(&mut self.log, "ジョブキューは未接続です。--queue DIR で起動してください。"); }
            return Ok(Flow::Next);
        }
        if command == "/harness" || command.starts_with("/harness ") {
            self.harness_command(command, &text)?;
            return Ok(Flow::Next);
        }
        if command == "/pipeline" || command.starts_with("/pipeline ") {
            self.pipeline_command(command, &text)?;
            return Ok(Flow::Next);
        }
        if command.starts_with("/queue-note ") {
            if !submit_goal_note(command,self.conversation.queue.as_ref(),&mut self.log) {self.input=Input::new(text.to_owned());}
            return Ok(Flow::Next);
        }
        if command.starts_with("/queue ") {
            if !submit_queue_command(command,&self.conversation.args,&self.conversation.config,self.conversation.queue.as_ref(),&mut self.log,
                &mut self.watched_jobs,true) {self.input=Input::new(text.to_owned());}
            return Ok(Flow::Next);
        }
        if command == "/approvals" || command.starts_with("/approvals ") {
            match self.conversation.submit(command, self.worker.is_some()) {
                Ok(effects) => for effect in effects {
                    match effect {
                        Effect::View(View::Approvals(data)) => self.detail_view = Some(DetailView::approvals(&data)),
                        Effect::Notice(text) => push(&mut self.log, text),
                        _ => {}
                    }
                },
                Err(error) => push(&mut self.log, error.to_string()),
            }
            return Ok(Flow::Next);
        }
        if command == "/rewind" {
            // The conversation on screen is read again, without the request just taken off; that
            // request goes back into the composer, as in Claude Code.
            match crate::rewind::rewind(&self.conversation.args.root, &self.conversation.args.session) {
                Ok(prompt) => {
                    reset_context_meter();
                    self.log.clear(); self.turn_stats.clear(); self.scroll = 0;
                    history(&self.conversation.args, &mut self.log, &mut self.recall);
                    push(&mut self.log, "最後の依頼をセッションから取り除き、入力欄に戻しました。ファイルも戻すには /undo。".to_owned());
                    self.input = Input::new(prompt);
                }
                Err(error) => push(&mut self.log, format!("巻き戻せませんでした: {error}")),
            }
            return Ok(Flow::Next);
        }
        if command == "/exec on" || command == "/exec off" {
            for effect in self.conversation.set_exec(command == "/exec on")? {
                match effect {
                    Effect::SessionChanged(_) => {
                        reset_context_meter();
                        self.log.clear(); self.turn_stats.clear(); self.scroll = 0;
                        self.status = restored_session_status(&self.conversation.args);
                    }
                    Effect::Notice(text) => push(&mut self.log, text),
                    _ => {}
                }
            }
            return Ok(Flow::Next);
        }
        if matches!(command, "/new" | "/clear")
            && let Some(Effect::SessionChanged(name)) = self.conversation.submit(command, false)?.first() {
            self.conversation.select_session(name);
            reset_context_meter();
            self.log.clear(); self.turn_stats.clear();
            self.scroll = 0;
            self.status = restored_session_status(&self.conversation.args);
            push(&mut self.log, "◆ hrns  新しいセッションを始めました。前のセッションは /resume で開けます。");
            return Ok(Flow::Next);
        }
        if let Some(name) = command.strip_prefix("/session ") {
            if let Some(Effect::SessionChanged(name)) = self.conversation.submit(command, false)?.first()
                .filter(|effect| matches!(effect, Effect::SessionChanged(trimmed) if trimmed == name)) {
                self.conversation.reset_broker();
                self.conversation.select_session(name);
                self.log.clear(); self.turn_stats.clear();
                self.scroll = 0;
                self.recall = PromptRecall::default();
                history(&self.conversation.args, &mut self.log, &mut self.recall);
                self.status = restored_session_status(&self.conversation.args);
                push(&mut self.log, format!("セッション: {name}"));
                if self.conversation.queue.is_some() {restore_auto_watches(&self.conversation.args,&mut self.watched_jobs,&mut self.auto_jobs,&self.auto_ready,&mut self.log);}
            } else {
                push(&mut self.log, "無効なセッション名");
            }
            return Ok(Flow::Next);
        }
        if command == "/login" || command == "/accounts" {
            self.show_connections(false,command == "/login")?;return Ok(Flow::Next);
        }
        self.start_prompt(command, &text);
        Ok(Flow::Next)
    }

    fn mcp_command(&mut self, text: &str, running: bool) -> Result<Flow> {
        match self.conversation.submit(text, running) {
            Ok(effects) => for effect in effects {
                match effect {
                    Effect::View(View::Mcp(data)) => self.detail_view = Some(DetailView::mcp(&data)),
                    Effect::RefreshMcp => match self.conversation.start_mcp_refresh() {
                        Ok(worker) => {
                            self.worker = Some(worker);
                            self.mcp_refresh = McpRefresh::Waiting;
                            self.status = "MCP カタログを再取得中".into();
                        }
                        Err(error) => push(&mut self.log, error.to_string()),
                    },
                    Effect::SessionChanged(_) => {
                        reset_context_meter();
                        self.log.clear();
                        self.turn_stats.clear();
                        self.recall = PromptRecall::default();
                        self.scroll = 0;
                        self.status = restored_session_status(&self.conversation.args);
                    }
                    Effect::Notice(text) => push(&mut self.log, text),
                    _ => {}
                }
            },
            Err(error) => push(&mut self.log, format!("{error}")),
        }
        Ok(Flow::Next)
    }

    fn skill_command(&mut self, text: &str, running: bool) -> Result<Flow> {
        for effect in self.conversation.submit(text, running)? {
            match effect {
                Effect::Notice(message) => {
                    self.input = Input::new(text.to_owned());
                    push(&mut self.log, message);
                }
                Effect::View(View::Skills(data)) => {
                    self.detail_view = Some(DetailView::skills(&data, self.conversation.skills().len()));
                }
                Effect::SkillApproval(question) => {
                    self.ask = Some(AskView::from_worker(question)?);
                    self.status = "承認の回答待ち".into();
                    self.dirty = true;
                }
                Effect::TurnStarted { prompt, .. } => self.start_skill_prompt(&prompt, text),
                _ => {}
            }
        }
        Ok(Flow::Next)
    }

    fn push_help(&mut self) {
        push(&mut self.log, "操作");
        push(&mut self.log, "  /voice 音声入力オン・オフ（macOS） · Ctrl+T 録音開始・終了 · Esc 2回で停止");
        push(&mut self.log, "  Enter 送信 · Ctrl+J / Shift+Enter 改行 · ↑↓ または Ctrl+P/N 入力履歴 · Tab コマンド補完・@ファイル補完");
        push(&mut self.log, "  Ctrl+A/E 行頭/行末 · Ctrl+W 単語削除 · Ctrl+U/K 行頭/行末まで削除 · Ctrl+Y 貼り戻し · Ctrl+G エディタで書く");
        push(&mut self.log, "  PgUp/PgDn・ホイール セッションをスクロール · Shift ドラッグ（iTerm2/ターミナルは Option）で選択・コピー");
        push(&mut self.log, "  Esc 停止 · Ctrl+C 中断・入力を破棄（空なら終了）");
        push(&mut self.log, "作業");
        push(&mut self.log, "  /memory [NODE_ID|-] [OFFSET] 記憶の地図 · /memory source|summary ID [OFFSET] 原文・要約 · /memory search ID OFFSET QUERY 原文検索\n  /compact セッションを圧縮 · /copy 最後の応答をコピー · /export [パス] 書き出し · !コマンド シェル実行");
        push(&mut self.log, "  /status 使用量 · /model [名前] モデル切替 · /effort [名前] 推論エフォート · /plan 計画 · /tools 操作履歴");
        if let Some(error) = LUA_COMMAND_ERROR.get() {
            push(&mut self.log, format!("  Lua コマンドを読み込めませんでした: {error}"));
        }
        push(&mut self.log, "  /approvals [revoke RECORD_ID]");
        push(&mut self.log, "  /mcp [status | tools [SERVER] | refresh | mode [adaptive|eager|deferred]]");
        push(&mut self.log, "  /skills [ページ] スキル一覧 · /skill 名前 [依頼] スキルを有効にする");
        for (name, description, _) in self.conversation.lua_commands() {
            push(&mut self.log, format!("  {name} {description}"));
        }
        push(&mut self.log, "セッションとジョブ");
        push(&mut self.log, "  /new（/clear） 新しいセッション · /resume 過去のセッションを選ぶ · /session 名前 切替");
        push(&mut self.log, "  /jobs 一覧 · /job ID 結果");
        push(&mut self.log, "  /queue-note JOB 追加情報  元の目的と予算を保って継続goalへ渡す");
        push(&mut self.log, "  /queue --goal --requests N --tokens N --iterations N --for 14d --slice 5m 指示 継続goal");
        push(&mut self.log, "  /queue [--id 名前] [--in 10m] 指示 予約 · /harness [--id 名前] パス 構築と採点");
        push(&mut self.log, "  /pipeline [--id 名前] パス 実行 · /pipeline --repair ジョブID 修復 · /pipeline --resume 報告パス 再開");
        push(&mut self.log, "その他");
        push(&mut self.log, "  /login 接続先を選んで認証 · /accounts 保存済みアカウントを切替 · /logout 現在の接続をログアウト · /exec on|off コマンド実行 · /approve・/deny コード Lua 承認 · /quit・/exit 終了");
    }

    fn harness_command(&mut self, command: &str, text: &str) -> Result<()> {
        let Some(queue)=&self.conversation.queue else {
            push(&mut self.log,"ジョブキューは未接続です。--queue DIR で起動してください。");
            self.input=Input::new(text.to_owned());return Ok(());
        };
        let rest=command.strip_prefix("/harness ").unwrap_or("").trim();
        let (id, path) = crate::interactive::queue::job_path(rest, "build")?;
        if id.is_empty() || path.is_empty() {
            push(&mut self.log,"使用法: /harness [--id NAME] PATH");
            self.input=Input::new(text.to_owned());return Ok(());
        }
        let submitted = crate::interactive::queue::enqueue_harness(&self.conversation.args, &self.conversation.config, queue, &id, path);
        match submitted {
            Ok(result)=>{
                push(&mut self.log,format!("ハーネス生成 {id} を投入しました。固定仕様: {}。/jobs で状態を確認できます。",result["snapshot"].as_str().unwrap_or("?")));
                start_submitted_queue_job(&self.conversation.args,&self.conversation.config,queue,&mut self.log,&id);
                self.watched_jobs.insert(id);
            }
            Err(error)=>{
                push(&mut self.log,format!("ハーネス生成を投入できませんでした: {error}"));
                self.input=Input::new(text.to_owned());
            }
        }
        Ok(())
    }

    fn pipeline_command(&mut self, command: &str, text: &str) -> Result<()> {
        let rest = command.strip_prefix("/pipeline ").unwrap_or("").trim();
        if let Some(report)=rest.strip_prefix("--report ") {
            let report=report.trim();
            if report.is_empty() || report.split_whitespace().count()!=1 {
                push(&mut self.log,"使用法: /pipeline --report REPORT_PATH");
                self.input=Input::new(text.to_owned());return Ok(());
            }
            match pipeline_summary(&self.conversation.args.root,report) {
                Ok(view)=>self.detail_view=Some(view),
                Err(error)=>{
                    push(&mut self.log,format!("レポートを開けませんでした: {}",
                        clip(&safe(&error.to_string()),180)));
                    self.input=Input::new(text.to_owned());
                },
            }
            return Ok(());
        }
        let Some(queue) = &self.conversation.queue else {
            push(&mut self.log, "ジョブキューは未接続です。--queue DIR で起動してください。");
            self.input = Input::new(text.to_owned());
            return Ok(());
        };
        if let Some(report) = rest.strip_prefix("--resume ") {
            let report = report.trim();
            if report.is_empty() || report.split_whitespace().count()!=1 {
                push(&mut self.log,"使用法: /pipeline --resume REPORT_PATH");
                self.input=Input::new(text.to_owned());return Ok(());
            }
            let id=format!("tui-resume-{}-{}",std::process::id(),
                SystemTime::now().duration_since(UNIX_EPOCH)?.as_micros());
            let submitted=submit_tui_pipeline_resume(&self.conversation.args,&self.conversation.config,queue,report,&id,None);
            match submitted {
                Ok((200,_))=>{
                    push(&mut self.log,format!("保存済みパイプラインの読み戻しと後続 {id} を投入しました。/jobs で状態を確認できます。"));
                    start_submitted_queue_job(&self.conversation.args,&self.conversation.config,queue,&mut self.log,&id);
                    self.watched_jobs.insert(id);
                },
                Ok((_,result))=>{
                    push(&mut self.log,format!("再開を投入できませんでした: {}",result["error"].as_str().unwrap_or("競合")));
                    self.input=Input::new(text.to_owned());
                },
                Err(error)=>{
                    push(&mut self.log,format!("再開を投入できませんでした: {error}"));
                    self.input=Input::new(text.to_owned());
                },
            }
            return Ok(());
        }
        let (id, path) = crate::interactive::queue::job_path(rest, "pipe")?;
        if id.is_empty() || path.is_empty() {
            push(&mut self.log, "使用法: /pipeline [--id NAME] PATH、/pipeline --repair JOB_ID、/pipeline --report REPORT_PATH、/pipeline --resume REPORT_PATH");
            self.input = Input::new(text.to_owned());
            return Ok(());
        }
        let submitted = crate::interactive::queue::enqueue_pipeline(&self.conversation.args, &self.conversation.config, queue, &id, path);
        match submitted {
            Ok((200, result)) => {
                push(&mut self.log, format!("パイプライン {id} を投入しました。固定仕様: {}。/jobs で状態を確認できます。", result["snapshot"].as_str().unwrap_or("?")));
                start_submitted_queue_job(&self.conversation.args,&self.conversation.config,queue,&mut self.log,&id);
                self.watched_jobs.insert(id);
            }
            Ok((_, result)) => {
                push(&mut self.log, format!("パイプラインを投入できませんでした: {}", result["error"].as_str().unwrap_or("競合")));
                self.input = Input::new(text.to_owned());
            }
            Err(error) => {
                push(&mut self.log, format!("パイプラインを投入できませんでした: {error}"));
                self.input = Input::new(text.to_owned());
            }
        }
        Ok(())
    }

    fn start_prompt(&mut self, command: &str, text: &str) {
        if command == "/compact" {
            let started = self.conversation.start_compaction();
            self.accept_prompt(started, text);
            return;
        }
        let started = match crate::interactive::lua_prompt(self.conversation.lua_commands(), command)
            .or_else(|| crate::interactive::approval_prompt(command))
        {
            Some(prompt) => self.conversation.start_deferred(
                crate::mcp_security::turn_handoff::DeferredTurn::external(Some(text.to_owned()), prompt)),
            None => self.conversation.start(text, false, None),
        };
        self.accept_prompt(started, text);
    }

    fn start_skill_prompt(&mut self, prompt: &str, text: &str) {
        use crate::mcp_security::turn_handoff::{DeferredInput, DeferredTurn};
        let started = if prompt == text {
            self.conversation.start(prompt, false, None)
        } else {
            let turn = DeferredTurn {
                original: Some(text.to_owned()),
                input: DeferredInput::Text { user: prompt.to_owned(), attachments: Vec::new() },
            };
            self.conversation.start_deferred(turn)
        };
        self.accept_prompt(started, text);
    }

    fn accept_prompt(&mut self, started: Result<WorkerStart>, text: &str) {
        match started {
            Ok(WorkerStart{worker:p,queue_warning,started}) => {
                if let Some(warning)=queue_warning {push(&mut self.log,warning);}
                self.turn_started=started;
                self.worker = Some(p);
                self.auto_hops.remove(&self.conversation.args.session);
                self.auto_jobs.retain(|_,session|session!=&self.conversation.args.session);
                self.auto_ready.retain(|(session,_,_)|session!=&self.conversation.args.session);
                self.current_queued_jobs.clear();
                self.status = "実行中".into();
                if !std::mem::take(&mut self.quiet_echo) && !text.trim().is_empty() { push(&mut self.log, format!("あなた: {text}")); }
                self.recall.remember(text);
            }
            Err(e) => {
                push(&mut self.log, e.to_string());
                self.input = Input::new(text.to_owned());
            }
        }
    }

    /// Leave the screen, then write the transcript to the normal scrollback.
    fn finish(mut self) {
        #[cfg(target_os="macos")]
        {self.voice.source=None;}
        self.worker = None;
        self.conversation.controller = None;
        self.screen = None;
        // The fullscreen view leaves nothing behind; write the transcript to the
        // normal scrollback so the session stays auditable, searchable and
        // copyable after exit (the top complaint about fullscreen agent UIs).
        let mut out = io::stdout().lock();
        let _ = writeln!(out, "── hrns · {} ──", self.conversation.args.session);
        for line in &self.log {
            let _ = writeln!(out, "{}", line.text.trim_end());
        }
        let _ = out.flush();
    }
}

/// The clipboard's image as PNG bytes (macOS: AppleScript writes it to a private temporary file).
fn clipboard_image() -> Result<Vec<u8>> {
    if !cfg!(target_os = "macos") { bail!("画像の貼り付けは macOS だけです。@path.png で添付できます"); }
    let directory = std::env::temp_dir().join(format!("hrns-paste-{}", std::process::id()));
    std::fs::create_dir_all(&directory)?;
    let file = directory.join("clipboard.png");
    let _ = std::fs::remove_file(&file);
    let script = format!("set f to open for access POSIX file \"{}\" with write permission\nwrite (the clipboard as «class PNGf») to f\nclose access f", file.display());
    let status = std::process::Command::new("osascript").arg("-e").arg(script)
        .stdout(std::process::Stdio::null()).stderr(std::process::Stdio::null()).status()?;
    let bytes = std::fs::read(&file).unwrap_or_default();
    let _ = std::fs::remove_dir_all(&directory);
    if !status.success() || bytes.is_empty() { bail!("クリップボードに画像がありません"); }
    Ok(bytes)
}


/// The paths of files dropped on the terminal, which pastes them as text: one or more absolute paths
/// separated by spaces, each possibly quoted or with backslash-escaped spaces. `None` unless every
/// one names an existing file, so pasted prose stays prose.
pub(crate) fn dropped_paths(text: &str) -> Option<Vec<std::path::PathBuf>> {
    let text = text.trim();
    if text.is_empty() || text.contains('\n') { return None; }
    let mut paths = Vec::new();
    let mut current = String::new();
    let mut quote: Option<char> = None;
    let mut chars = text.chars();
    while let Some(c) = chars.next() {
        match (quote, c) {
            (None, '\\') => current.push(chars.next()?),
            (None, '\'' | '"') if current.is_empty() => quote = Some(c),
            (Some(q), c) if c == q => quote = None,
            (None, ' ') => if !current.is_empty() { paths.push(std::mem::take(&mut current)); },
            (_, c) => current.push(c),
        }
    }
    if quote.is_some() { return None; }
    if !current.is_empty() { paths.push(current); }
    let home = std::env::var_os("HOME").map(std::path::PathBuf::from);
    let paths: Vec<std::path::PathBuf> = paths.into_iter().map(|p| match (p.strip_prefix("~/"), &home) {
        (Some(rest), Some(home)) => home.join(rest),
        _ => std::path::PathBuf::from(p),
    }).collect();
    (!paths.is_empty() && paths.iter().all(|p| p.is_absolute() && p.is_file())).then_some(paths)
}

/// A dropped file inside the workspace is named as `@path`; one outside it is attached by content
/// (an image kept privately, a text file as a block).
pub(crate) fn attach_dropped_path(root: &std::path::Path, path: &std::path::Path) -> crate::error::Result<crate::prompt_images::DroppedFile> {
    let name = path.file_name().map(|n| n.to_string_lossy().into_owned()).unwrap_or_default();
    if let (Ok(file), Ok(root)) = (path.canonicalize(), root.canonicalize()) {
        if let Ok(relative) = file.strip_prefix(&root) {
            let relative = relative.to_string_lossy();
            return Ok(crate::prompt_images::DroppedFile::Reference(crate::prompt_images::path_reference(&relative)));
        }
    }
    let size = std::fs::metadata(path)?.len();
    if size > 5 * 1024 * 1024 { crate::bail!("{name}: 5 MiB を超えるファイルは添付できません"); }
    let bytes = std::fs::read(path)?;
    crate::prompt_images::attach_dropped(root, &name, &bytes)
}


#[cfg(test)]
#[test]
fn unknown_skill_keeps_tui_input_without_starting_a_worker() {
    let root = crate::supervisor::scoped::Directory::new().unwrap();
    let args = Args::parse_from([
        "--preset", "full", "--root", &root.0.to_string_lossy(), "--fixture", "offline.json",
    ].map(str::to_owned).into_iter()).unwrap().unwrap();
    let mut conversation = Conversation::for_test(args);
    conversation.add_test_skills(&[("known", false)]);
    let mut tui = Tui::new(conversation, Input::new("/skill unknown".into()), String::new(),
        VecDeque::new(), None, PromptRecall::default(), false);
    tui.idle_command().unwrap();
    assert!(tui.worker.is_none());
    assert_eq!(tui.input.text, "/skill unknown");
    assert!(tui.log.back().unwrap().text.contains("見つかりません"));
}

#[cfg(test)]
#[test]
fn model_picker_asks_connection_then_model_then_effort() {
    let root = crate::supervisor::scoped::Directory::new().unwrap();
    let args = Args::parse_from([
        "--preset", "full", "--root", &root.0.to_string_lossy(), "--fixture", "offline.json",
    ].map(str::to_owned).into_iter()).unwrap().unwrap();
    let mut tui = Tui::new(Conversation::for_test(args), Input::default(), String::new(),
        VecDeque::new(), None, PromptRecall::default(), false);
    // A fixture has no connection to pick, so `/model` keeps opening the model list directly.
    assert!(tui.model_connection_fixed());
    let key = |code| Event::Key(crossterm::event::KeyEvent::new(code, KeyModifiers::NONE));
    let chatgpt = crate::controller::connections::Account {id: "legacy".into(), label: "ChatGPT · a@example.com".into(),
        provider: "chatgpt".into(), reauthentication_required: false};
    let row = |provider, name: &str, current| connections::AccountRow {provider, name: name.into(), current, relogin: false};
    tui.show_model_routes(vec![
        (row("ChatGPT", "a@example.com", false), ConnectionChoice::Account(chatgpt)),
        (row("Claude Code", "b@example.com", true), ConnectionChoice::Claude),
    ]);
    let (view, _) = tui.model_routes.as_ref().unwrap();
    assert_eq!(view.names, ["ChatGPT     · a@example.com", "Claude Code · b@example.com  ● 現在"]);
    assert_eq!(view.selected, 1, "the current connection is preselected");

    tui.handle_event(key(KeyCode::Up)).unwrap();
    tui.handle_event(key(KeyCode::Enter)).unwrap();
    let names = &tui.model_view.as_ref().unwrap().names;
    assert!(names.iter().all(|name| name.is_empty() || !name.starts_with("claude-")), "{names:?}");
    assert_eq!(names.last().map(String::as_str), Some(""), "a typed name stays possible");
    assert_eq!(tui.model_route.as_ref().unwrap().label, "ChatGPT · a@example.com");

    // Esc on the model step returns to the connection step.
    tui.handle_event(key(KeyCode::Esc)).unwrap();
    assert!(tui.model_view.is_none() && tui.model_route.is_none() && tui.model_routes.is_some());

    tui.handle_event(key(KeyCode::Down)).unwrap();
    tui.handle_event(key(KeyCode::Enter)).unwrap();
    let names = &tui.model_view.as_ref().unwrap().names;
    assert_eq!(names[0], "claude-default");
    assert!(names.iter().all(|name| name.starts_with("claude-")), "{names:?}");

    // Enter on a model opens the effort step for it; Esc there returns to the models.
    tui.handle_event(key(KeyCode::Enter)).unwrap();
    assert_eq!(tui.effort_view.as_ref().unwrap().0, "claude-default");
    tui.handle_event(key(KeyCode::Esc)).unwrap();
    assert!(tui.effort_view.is_none() && tui.model_view.is_some());
    assert!(tui.input.text.is_empty());
    tui.handle_event(key(KeyCode::Esc)).unwrap();
    tui.handle_event(key(KeyCode::Esc)).unwrap();
    assert!(tui.model_routes.is_none() && tui.model_view.is_none() && tui.effort_view.is_none());
}
