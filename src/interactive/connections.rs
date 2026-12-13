//! Shared account selection. Browser responses use a projection of the controller inventory.
use super::{
    Conversation,
    models::{bundled_model_names, preferred_route_model, same_connection_model},
};
use crate::{
    config::Config,
    controller::connections as store,
    error::{Context, Result},
};
use serde_json::{Value, json};
use std::{
    io::Read,
    path::{Path, PathBuf},
    process::{Command, Stdio},
    sync::mpsc,
    time::{Duration, Instant},
};

pub(crate) fn home() -> Result<PathBuf> {
    Ok(PathBuf::from(
        std::env::var_os("HOME").context("HOME is required")?,
    ))
}

pub(crate) fn connection_id(config: &Config, home: &Path) -> Result<String> {
    match &config.interactive_connection {
        Some(id) => Ok(id.clone()),
        None => Ok(store::selected(home)?.0),
    }
}

pub(crate) fn claude_identity() -> Option<String> {
    let mut child = Command::new("claude")
        .args(["auth", "status", "--json"])
        .current_dir(std::env::temp_dir())
        .env_remove("CLAUDECODE")
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .spawn()
        .ok()?;
    let stdout = child.stdout.take()?;
    let (tx, rx) = mpsc::channel();
    std::thread::spawn(move || {
        let mut data = Vec::new();
        let result = stdout.take(4097).read_to_end(&mut data).map(|_| data);
        let _ = tx.send(result);
    });
    let deadline = Instant::now() + Duration::from_secs(3);
    loop {
        match child.try_wait() {
            Ok(Some(status)) if status.success() => break,
            Ok(Some(_)) => return None,
            Ok(None) if Instant::now() < deadline => std::thread::sleep(Duration::from_millis(20)),
            _ => {
                let _ = child.kill();
                let _ = child.wait();
                return None;
            }
        }
    }
    let data = rx.recv_timeout(Duration::from_millis(200)).ok()?.ok()?;
    if data.len() > 4096 {
        return None;
    }
    let value: Value = serde_json::from_slice(&data).ok()?;
    if value["loggedIn"] != true {
        return None;
    }
    Some(
        value["email"]
            .as_str()
            .filter(|v| v.len() <= 256 && !v.chars().any(char::is_control))
            .unwrap_or("ログイン済み（識別情報なし）")
            .to_owned(),
    )
}

pub(crate) fn login_command(command: &str, path: Option<&Path>) -> Result<Command> {
    let mut process = crate::spawn::control()?;
    process.args(["control", command]);
    if let Some(path) = path {
        process.arg("--auth-dir").arg(path);
    }
    Ok(process)
}

impl Conversation {
    pub(crate) fn connection_fixed(&self) -> bool {
        self.args.fixture.is_some()
            || self.config.broker_socket.is_some()
            || self.config.base_url_explicit
            || self.config.fixed_native_broker_policy()
    }

    pub(crate) fn connection_list(&self) -> Result<Value> {
        if self.connection_fixed() {
            return Ok(json!({"connections":[],"fixed":true}));
        }
        let home = home()?;
        let active = connection_id(&self.config, &home)?;
        let active = if active == "legacy" && self.config.model.starts_with("claude-") {
            "legacy-api"
        } else {
            &active
        };
        let mut rows: Vec<_> = store::accounts(&home)?.into_iter().map(|account| {
            json!({"id":account.id,"label":account.label,"provider":account.provider,"active":account.id==active})
        }).collect();
        if let Some(label) = claude_identity() {
            rows.push(json!({"id":"claude-code","label":label,"provider":"anthropic","active":active=="claude-code"}));
        }
        Ok(json!({"connections":rows,"fixed":false}))
    }

    pub(crate) fn activate_connection(&mut self, id: &str, model: &str) -> Vec<String> {
        self.config.interactive_connection = Some(id.into());
        self.activate_ui_model(model, None);
        self.allowed_models = vec![model.into()];
        for candidate in self.config.elastic["models"]
            .as_array()
            .into_iter()
            .flatten()
            .filter_map(Value::as_str)
        {
            if same_connection_model(model, candidate)
                && !self.allowed_models.iter().any(|m| m == candidate)
                && self.allowed_models.len() < 8
            {
                self.allowed_models.push(candidate.into());
            }
        }
        self.config.session_models = Some(json!(self.allowed_models[1..]));
        let mut notices = Vec::new();
        if let Err(error) = self.save_preferences() {
            notices.push(format!("接続のモデル設定を保存できませんでした: {error}"));
        }
        notices.push(format!(
            "接続アカウントを切り替えました（{id}）。セッションは引き継ぎます。"
        ));
        notices
    }

    pub(crate) fn chatgpt_needs_login(&self, id: &str) -> Result<bool> {
        if id == "claude-code" {
            return Ok(false);
        }
        Ok(store::accounts(&home()?)?.iter().any(|account| {
            account.id == id && account.provider == "chatgpt" && account.reauthentication_required
        }))
    }

    pub(crate) fn use_connection(&mut self, id: &str) -> Result<Vec<String>> {
        let home = home()?;
        if id == "claude-code" {
            if claude_identity().is_none() {
                return Ok(vec!["端末で claude auth login を実行してください。".into()]);
            }
            store::select_claude(&home)?;
            return Ok(self.activate_connection(id, "claude-default"));
        }
        let account = store::accounts(&home)?
            .into_iter()
            .find(|account| account.id == id)
            .context("接続情報がありません。")?;
        if account.reauthentication_required {
            return Ok(vec![
                if account.provider == "anthropic" {
                    "端末で hrns control login-anthropic を実行してください。"
                } else {
                    "/login で ChatGPT に再接続してください。"
                }
                .into(),
            ]);
        }
        let model = preferred_route_model(
            &account.provider,
            id,
            &self.config.model,
            self.connection_models
                .get(&account.provider)
                .map(String::as_str),
        )
        .map(str::to_owned)
        .or_else(|| bundled_model_names(&account.provider).into_iter().next())
        .context("この接続に使うモデルがありません。")?;
        store::select(&home, id, &model)?;
        Ok(self.activate_connection(if id == "legacy-api" { "legacy" } else { id }, &model))
    }

    pub(crate) fn logout(&mut self) -> Result<String> {
        let home = home()?;
        let id = connection_id(&self.config, &home)?;
        drop(self.controller.take());
        self.worker_config = None;
        let done = if id == "claude-code" {
            Command::new("claude")
                .args(["auth", "logout"])
                .stdin(Stdio::null())
                .stdout(Stdio::null())
                .status()
                .is_ok_and(|status| status.success())
        } else {
            store::logout(&home, &id, &self.config.model).is_ok()
        };
        Ok(if done {
            "現在の接続をログアウトしました。他の保存済みアカウントは保持しています。"
        } else {
            "ログアウトできませんでした。"
        }
        .into())
    }
}

pub(crate) struct Login {
    process: super::shell::Shell,
    home: PathBuf,
    id: String,
    path: PathBuf,
    pending: String,
    announced: bool,
    created: bool,
}

impl Login {
    pub fn start(reconnect: Option<&str>) -> Result<Self> {
        let home = home()?;
        let created = reconnect.is_none();
        let (id, path) = if let Some(id) = reconnect {
            let account = store::accounts(&home)?
                .into_iter()
                .find(|account| account.id == id && account.provider == "chatgpt")
                .context("保存済みの ChatGPT 接続がありません。")?;
            (account.id, store::for_id(&home, id)?)
        } else {
            store::create(&home)?
        };
        let process = login_command("login", Some(&path))
            .and_then(|command| super::shell::Shell::spawn(command, Duration::from_secs(610)));
        match process {
            Ok(process) => Ok(Self {
                process,
                home,
                id,
                path,
                pending: String::new(),
                announced: false,
                created,
            }),
            Err(error) => {
                if created {
                    let _ = store::discard_uncredentialed_attempt(&path);
                }
                Err(error)
            }
        }
    }

    pub fn poll(
        &mut self,
        conversation: &mut Conversation,
    ) -> Result<(Option<String>, Option<bool>)> {
        let (output, finished) = self.process.poll()?;
        let mut url = None;
        if !self.announced
            && let Some(output) = output
        {
            self.pending.push_str(&output);
            while let Some(end) = self.pending.find('\n') {
                let line = self.pending[..end].trim_end_matches('\r');
                if (line.starts_with("https://auth.openai.com/oauth/authorize?")
                    || line.starts_with("https://auth.openai.com/api/accounts/authorize?"))
                    && line.len() <= 8192
                    && !line.contains(char::is_whitespace)
                {
                    url = Some(line.to_owned());
                    self.announced = true;
                }
                self.pending.drain(..=end);
                if self.announced {
                    self.pending.clear();
                    break;
                }
            }
            if self.pending.len() > 8192 {
                self.pending.clear();
            }
        }
        let done = if let Some(result) = finished {
            Some(if result["exit_status"] == 0 {
                if self.created {
                    store::register(&self.home, &self.id)?;
                }
                conversation.use_connection(&self.id)?;
                true
            } else {
                if self.created {
                    store::discard_uncredentialed_attempt(&self.path)?;
                }
                false
            })
        } else {
            None
        };
        Ok((url, done))
    }
}
