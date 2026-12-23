use super::*;
use crate::desktop::voice::{Action, Session};

#[derive(Default)]
pub(super) struct Voice {
    pub source: Option<Session>,
    pub desktop: bool,
    pub ignored: bool,
    pending: VecDeque<String>,
    warmed: Option<Instant>,
}

impl Voice {
    fn off(&mut self, args: &mut Args) {
        args.voice = false;
        self.source = None;
        self.pending.clear();
    }

    pub fn event(&mut self, msg: Value, log: &mut VecDeque<LogLine>, recall: &mut PromptRecall) {
        if let Some(active) = msg["active"].as_bool() {
            self.desktop = active;
        }
        if msg["ignored"] == true {
            self.ignored = true;
        }
        if let Some(text) = msg["accepted"].as_str() {
            push(log, format!("あなた: {text}"));
            recall.remember(text);
        }
        if let Some(source) = &mut self.source {
            if let Some(text) = msg["say"].as_str() {
                source.say(text);
            }
            if msg["confirm"] == true {
                source.say("画面で操作を確認してください。");
            }
        }
    }
}

impl Tui {
    pub(super) fn toggle_voice(&mut self) {
        if self.voice.source.is_some() {
            self.voice.off(&mut self.conversation.args);
            push(&mut self.log, "音声入力をオフにしました。");
        } else {
            let c = &mut self.conversation;
            match Session::new(&c.args, &c.config) {
                Ok(source) => {
                    self.voice.source = Some(source);
                    c.args.voice = true;
                    push(
                        &mut self.log,
                        if c.config.voice_open {
                            "音声入力オン · 連続認識 · 確定した発話を判定モデルに送信します。/voice でオフ"
                        } else {
                            "音声入力オン · Ctrl+T で録音開始・終了 · /voice でオフ"
                        },
                    );
                }
                Err(e) => self.voice_error(e.to_string()),
            }
        }
        self.dirty = true;
    }

    fn voice_error(&mut self, reason: String) {
        self.voice.off(&mut self.conversation.args);
        push(
            &mut self.log,
            format!("音声入力を停止しました。{reason} テキスト入力は引き続き使えます。"),
        );
        self.dirty = true;
    }

    fn voice_stop(&mut self) {
        self.voice.off(&mut self.conversation.args);
        self.conversation.pending_submission = None;
        self.send_now = false;
        if let Some((process, _)) = &mut self.worker {
            process.stop();
        }
        push(&mut self.log, "音声入力と実行を停止しました。");
        self.dirty = true;
    }

    pub(super) fn voice_key(&mut self, key: &event::KeyEvent) -> bool {
        let Some(source) = &mut self.voice.source else {
            return false;
        };
        if key.kind != KeyEventKind::Press {
            return false;
        }
        if key.code == KeyCode::Esc && source.escape() {
            self.voice_stop();
            return true;
        }
        if key.code == KeyCode::Char('t') && key.modifiers == KeyModifiers::CONTROL {
            if let Err(e) = source.press() {
                self.voice_error(e.to_string());
            }
            return true;
        }
        false
    }

    fn warm_desktop(&mut self) {
        let c = &mut self.conversation;
        if self.voice.desktop
            || self.worker.is_some()
            || !crate::desktop::enabled(&c.args, &c.config)
            || c.args.fixture.is_some()
            || c.args.base_url.is_some()
            || c.config.base_url_explicit
            || c.config.broker_socket.is_some()
            || c.config.broker_stdio
            || c.config.desktop_decider() != "chat"
            || self
                .voice
                .warmed
                .is_some_and(|at| at.elapsed() < Duration::from_secs(20))
        {
            return;
        }
        if c.controller.is_none()
            && worker::ensure_controller(
                &c.args,
                &c.config,
                &c.broker_model,
                &mut c.controller,
                &mut c.worker_config,
                true,
                true,
            )
            .is_err()
        {
            return;
        }
        let Some(dir) = c
            .controller
            .as_ref()
            .and_then(|p| p.temporary_directory.as_ref())
        else {
            return;
        };
        let socket = dir.join("broker/inference.sock");
        let model = c
            .config
            .desktop_decider_model
            .as_ref()
            .unwrap_or(&c.broker_model);
        let request = json!({"hrns_control":"desktop_warm","model":model,"prefix":crate::desktop::PLAN_PREFIX});
        self.voice.warmed = Some(Instant::now());
        let _ = std::thread::Builder::new()
            .name("desktop-warm".into())
            .spawn(move || {
                let _ = crate::responses::broker_complete(&socket, &request, 3);
            });
    }

    pub(super) fn poll_voice(&mut self) {
        if self
            .voice
            .source
            .as_mut()
            .is_some_and(|s| std::mem::take(&mut s.warm_requested))
            && self
                .voice
                .source
                .as_ref()
                .is_some_and(|s| s.session == self.conversation.args.session)
        {
            self.warm_desktop();
        }
        let Some(source) = &mut self.voice.source else {
            return;
        };
        let args = &self.conversation.args;
        if source.session != args.session {
            self.voice.off(&mut self.conversation.args);
            push(
                &mut self.log,
                "セッション切り替えのため音声入力を停止しました。",
            );
            return;
        }
        let mut frame = None;
        match source.poll(self.voice.desktop) {
            Err(e) => return self.voice_error(e.to_string()),
            Ok(Some(Action::Stop)) => return self.voice_stop(),
            Ok(Some(Action::Observe(text))) => {
                if !self.voice.desktop && crate::desktop::enabled(args, &self.conversation.config) {
                    source.observe(text, &self.conversation.config);
                }
            }
            Ok(Some(Action::Steer(text))) => {
                source.take_frame();
                match crate::steer::voice(&args.root, &args.session, &text) {
                    Ok(count) => self.notes_waiting = count,
                    Err(_) => push(&mut self.log, "音声での追記を渡せませんでした。"),
                }
                self.dirty = true;
            }
            Ok(Some(Action::Turn(text))) => {
                let observed = source.take_frame();
                if self.voice.pending.is_empty() {
                    frame = observed;
                }
                if self.voice.pending.len() >= crate::steer::MAX_NOTES {
                    push(
                        &mut self.log,
                        "音声の送信待ちが上限に達しました。今回の発話は破棄しました。",
                    );
                } else {
                    self.voice.pending.push_back(text);
                }
                self.dirty = true;
            }
            _ => {}
        }
        if self.worker.is_some()
            || self.initial_submit
            || self.usage_view.is_some()
            || self.session_view.is_some()
            || self.connection_view.is_some()
            || self.route_view.is_some()
        {
            return;
        }
        let Some(text) = self.voice.pending.pop_front() else {
            return;
        };
        // Bypass slash commands, shell escapes, prompt history expansion and
        // argv. The verified worker pipe carries only a final utterance.
        self.conversation.args.voice_times = source.times.take();
        self.conversation.args.voice_turn = true;
        self.conversation.args.voice_frame = frame.map(Arc::new);
        let started = self.conversation.start(&text, false, None);
        self.conversation.args.voice_times = None;
        self.conversation.args.voice_turn = false;
        self.conversation.args.voice_frame = None;
        self.accept_prompt(started, "");
        self.dirty = true;
    }
}
