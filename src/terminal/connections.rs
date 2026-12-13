//! Account recovery UI; models are configuration, never a fabricated inventory.
use super::*;
#[derive(Clone)]
pub(super) enum ConnectionChoice {Account(crate::controller::connections::Account),Claude,NewChatGpt,NewApi,ClaudeLogin,Reconnect,Back}
use crate::interactive::connections::{claude_identity, home, login_command};
#[derive(PartialEq, Eq)]
pub(super) struct StatusRoute {
    pub(super) provider: &'static str,
    id: Option<String>,
}

pub(super) fn status_route(args: &Args, config: &Config) -> StatusRoute {
    let (provider, id) = if args.fixture.is_some() {
        ("fixture", None)
    } else if config.broker_socket.is_some() || config.fixed_native_broker_policy() {
        ("中継", None)
    } else if config.base_url_explicit {
        ("カスタム接続", None)
    } else {
        let id = config.interactive_connection.as_deref();
        let provider = if id == Some("claude-code") { "Claude Code" }
            else if config.model.starts_with("claude-") { "Anthropic" }
            // Gemini models go to Google with the user's own Gemini API key, never the ChatGPT account.
            else if config.model.starts_with("gemini-") { "Google" }
            else { "OpenAI" };
        (provider, id.map(str::to_owned))
    };
    StatusRoute { provider, id }
}

impl StatusRoute {
    pub(super) fn account_label(&self) -> String {
        if self.provider == "Google" { return "Gemini APIキー".into(); }
        let Some(id) = self.id.as_deref() else { return "不明".into() };
        if self.provider == "Claude Code" {
            return claude_identity().unwrap_or_else(|| "不明".into());
        }
        let (provider, id) = if self.provider == "Anthropic" {
            ("anthropic", if id == "legacy" { "legacy-api" } else { id })
        } else { ("chatgpt", id) };
        let account = home().and_then(|home| crate::controller::connections::accounts(&home)).ok()
            .and_then(|accounts| accounts.into_iter().find(|a| a.id == id && a.provider == provider));
        match account {
            Some(account) if provider == "chatgpt" => account.label.trim_start_matches("ChatGPT · ").to_owned(),
            Some(_) => id.to_owned(),
            None => "不明".into(),
        }
    }
}

impl Tui {
    pub(super) fn show_connections(&mut self,resume:bool,login:bool)->Result<()> {
        if self.conversation.config.broker_socket.is_some() || self.conversation.config.base_url_explicit || self.conversation.config.fixed_native_broker_policy() {
            push(&mut self.log,"この実行の接続は親または設定で固定されています。接続元の認証を変更してください。");return Ok(());
        }
        if login {
            let methods = [
                ("OpenAI · ChatGPT アカウントでログイン", ConnectionChoice::NewChatGpt),
                ("Anthropic · Claude アカウントでログイン（Claude Code）", ConnectionChoice::ClaudeLogin),
                ("Anthropic · API キーを入力", ConnectionChoice::NewApi),
                ("セッションに戻る", ConnectionChoice::Back),
            ];
            let (names, choices) = methods.into_iter().map(|(label, choice)| (label.to_owned(), choice)).unzip();
            self.connection_view = Some(SessionView { names, selected: 0 });
            self.connection_choices = choices;
            self.connection_resume = resume;
            self.dirty = true;
            return Ok(());
        }
        let home=home()?;let selected=connection_id(&self.conversation.config,&home)?;
        let mut names=Vec::new();let mut choices=Vec::new();
        for account in crate::controller::connections::accounts(&home)? {
            let active=if selected=="legacy" {(account.id=="legacy" && self.conversation.config.model.starts_with("gpt-")) || (account.id=="legacy-api" && self.conversation.config.model.starts_with("claude-"))}else{account.id==selected};
            names.push(format!("{}{}{}{}",account.label,if account.reauthentication_required {"（再ログインが必要）"}else{""},if account.provider=="anthropic" {format!(" · {}",account.id)}else{String::new()},if active {"（現在）"}else{""}));choices.push(ConnectionChoice::Account(account));
        }
        if let Some(identity)=claude_identity() {names.push(format!("Claude Code · {identity}{}",if selected=="claude-code" {"（現在）"}else{""}));choices.push(ConnectionChoice::Claude);}
        for (name,choice) in [("ChatGPT · 別のアカウントを追加",ConnectionChoice::NewChatGpt),("Claude Code · 接続し直す（同クライアントと共有）",ConnectionChoice::ClaudeLogin),("Anthropic API · 接続を追加",ConnectionChoice::NewApi),("現在の接続を認証し直す",ConnectionChoice::Reconnect),("セッションに戻る",ConnectionChoice::Back)] {names.push(name.into());choices.push(choice);}
        self.connection_choices=choices;self.connection_resume=resume;self.connection_view=Some(SessionView{names,selected:0});self.dirty=true;Ok(())
    }
    fn stop_connection_broker(&mut self) {drop(self.conversation.controller.take());self.conversation.worker_config=None;}
    fn login_connection(&mut self,command:&str,path:Option<&Path>)->Result<bool> {
        self.stop_connection_broker();drop(self.screen.take());
        let mut process=if command=="claude" {let mut p=Command::new("claude");p.args(["auth","login"]);p.env_remove("CLAUDECODE");p}
            else {login_command(command,path)?};
        let result=process.status();self.status_connection=None;self.screen=Some(Screen::enter()?);
        Ok(result.is_ok_and(|s|s.success()))
    }
    fn login_claude_connection(&mut self)->Result<bool> {
        if self.login_connection("claude",None)? && claude_identity().is_some() {
            return self.use_connection(ConnectionChoice::Claude);
        }
        push(&mut self.log,"Claude Code のログインを確認できませんでした。/login から再試行できます。");
        Ok(false)
    }
    fn use_connection(&mut self,choice:ConnectionChoice)->Result<bool> {
        let home=home()?;
        let (model,id)=match choice {
            ConnectionChoice::Account(account)=>{
                if account.reauthentication_required {
                    let id=if account.id=="legacy-api" {"legacy"}else{&account.id};
                    let path=crate::controller::connections::for_id(&home,id)?;
                    if !self.login_connection(if account.provider=="anthropic"{"login-anthropic"}else{"login"},Some(&path))? {push(&mut self.log,"認証は完了していません。");return Ok(false);}
                }
                let model=preferred_route_model(&account.provider,&account.id,&self.conversation.config.model,
                    self.conversation.connection_models.get(&account.provider).map(String::as_str)).map(str::to_owned);
                let Some(model)=model else {
                    self.pending_connection=Some(account.id.clone());
                    self.input=Input::new("/model ".into());
                    push(&mut self.log,"この接続に使うモデル名を /model 名前 で入力してください。");
                    return Ok(false);
                };
                self.stop_connection_broker();crate::controller::connections::select(&home,&account.id,&model)?;(model,if account.id=="legacy-api" {"legacy".into()}else{account.id})
            },
            ConnectionChoice::Claude=>{self.stop_connection_broker();crate::controller::connections::select_claude(&home)?;("claude-default".into(),"claude-code".into())},
            _=>return Ok(false),
        };
        self.pending_connection=None;
        for notice in self.conversation.activate_connection(&id, &model) { push(&mut self.log, notice); }
        Ok(true)
    }
    pub(super) fn connection_event(&mut self,event:Event)->Result<Flow> {
        let Some(view)=&mut self.connection_view else{return Ok(Flow::Next)};
        let Event::Key(key)=event else{return Ok(Flow::Next)};if key.kind==KeyEventKind::Release{return Ok(Flow::Next);}
        if matches!(key.code,KeyCode::Char(_)|KeyCode::Backspace) {
            if let KeyCode::Char(c)=key.code
                && !"exit".starts_with(&format!("{}{}",self.input.text.to_ascii_lowercase(),c.to_ascii_lowercase())) {return Ok(Flow::Next);}
            return self.composer_event(Event::Key(key));
        }
        if key.code==KeyCode::Enter && self.input.text.eq_ignore_ascii_case("exit") {return Ok(Flow::Quit);}
        if key.code==KeyCode::Enter && !self.input.text.is_empty() {return Ok(Flow::Next);}
        let choice=match key.code {
            KeyCode::Esc=>{self.input=Input::default();self.connection_view=None;if self.connection_resume {self.show_usage_pause();}self.dirty=true;return Ok(Flow::Next);},
            KeyCode::Up=>{view.selected=view.selected.saturating_sub(1);self.dirty=true;return Ok(Flow::Next);},
            KeyCode::Down=>{view.selected=(view.selected+1).min(view.names.len()-1);self.dirty=true;return Ok(Flow::Next);},
            KeyCode::Enter=>self.connection_choices[view.selected].clone(),_=>return Ok(Flow::Next),
        };
        self.connection_view=None;
        let resume=self.connection_resume;
        let result=(||->Result<bool>{match choice {
            ConnectionChoice::NewChatGpt|ConnectionChoice::NewApi=>{
                let api=matches!(choice,ConnectionChoice::NewApi);let home=home()?;let (id,path)=crate::controller::connections::create(&home)?;
                let login = self.login_connection(if api {"login-anthropic"}else{"login"}, Some(&path));
                if !matches!(login, Ok(true)) {
                    crate::controller::connections::discard_uncredentialed_attempt(&path)?;
                    login?;
                    push(&mut self.log,"接続は完了していません。以前のアカウントは保持しています。/login から再試行できます。");
                    return Ok(false);
                }
                crate::controller::connections::register(&home,&id)?;
                let account=crate::controller::connections::accounts(&home)?.into_iter().find(|a|a.id==id).context("new connection unavailable")?;
                self.use_connection(ConnectionChoice::Account(account))
            },
            ConnectionChoice::ClaudeLogin=>self.login_claude_connection(),
            ConnectionChoice::Reconnect=>{
                let home=home()?;let id=connection_id(&self.conversation.config,&home)?;
                if id=="claude-code" {return self.login_claude_connection();}
                let mut account=crate::controller::connections::accounts(&home)?.into_iter().find(|a|a.id==if id=="legacy" && self.conversation.config.model.starts_with("claude-"){"legacy-api"}else{&id}).context("接続情報がありません。アカウントを追加してログインしてください。")?;
                account.reauthentication_required=true;
                self.use_connection(ConnectionChoice::Account(account))
            },
            ConnectionChoice::Back=>Ok(false),other=>self.use_connection(other),
        }})();
        match result {Ok(true) if resume=>self.start_prompt("","選択した接続アカウントで現在のセッションを続けてください。保存済みの結果を確認し、不明な操作を繰り返さないでください。"),Ok(_)=>(),Err(error)=>push(&mut self.log,format!("接続アカウントを変更できませんでした: {}",safe(&error.to_string())))}
        self.dirty=true;Ok(Flow::Next)
    }
}

#[cfg(test)]
#[test]
fn a_gemini_model_is_shown_as_google_with_its_api_key_not_the_chatgpt_account() {
    let args = Args::parse_from(std::iter::empty()).unwrap().unwrap();
    let mut config = Config::default();
    config.model = "gemini-4-neon".into();
    config.interactive_connection = Some("7e208b8a0117342e8748de7aa321aa61".into());
    let route = status_route(&args, &config);
    assert_eq!(route.provider, "Google");
    assert_eq!(route.account_label(), "Gemini APIキー");
}
