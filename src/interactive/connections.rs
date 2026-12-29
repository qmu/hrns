//! Shared account selection. Browser responses use a projection of the controller inventory.
use super::{
    Conversation,
    models::{
        anthropic_model_names, bundled_model_names, codex_catalog_names, gemini_key_stored, xai_key_stored,
        preferred_route_model, read_model_history, same_connection_model,
    },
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

/// One connection `/model` offers first. Selecting it changes nothing until a model and effort follow.
#[derive(Clone, Debug, PartialEq, Eq)]
pub(crate) struct ModelRoute {
    pub id: String,
    pub provider: &'static str,
    pub name: String,
    pub current: bool,
    pub relogin: bool,
    /// The saved connection to switch to on confirmation; `None` keeps the current one.
    pub switch_to: Option<String>,
}

impl ModelRoute {
    pub fn label(&self) -> String {
        format!("{} · {}", self.provider, self.name)
    }

    pub fn view(&self) -> Value {
        json!({"id":self.id,"label":self.label(),"active":self.current,"relogin":self.relogin})
    }

    fn offers(&self, model: &str) -> bool {
        match self.provider {
            "Claude Code" => model.starts_with("claude-"),
            "Anthropic API" => model.starts_with("claude-") && model != "claude-default",
            "Google" => model.starts_with("gemini-"),
            "xAI" => model.starts_with("grok-"),
            _ => !model.starts_with("claude-") && !model.starts_with("gemini-") && !model.starts_with("grok-"),
        }
    }
}

pub(crate) fn anthropic_name(id: &str) -> String {
    if id == "legacy-api" {
        return "API キー · legacy-api".into();
    }
    format!(
        "API キー · {}",
        id.get(..8).map_or(id.to_owned(), |head| format!("{head}…"))
    )
}

fn model_routes_at(
    home: &Path,
    selected: &str,
    model: &str,
    claude: Option<String>,
    gemini: bool,
    xai: bool,
) -> Result<Vec<ModelRoute>> {
    // The legacy store holds a ChatGPT and an API account; the model says which one is in use.
    let account = if selected == "legacy" && model.starts_with("claude-") {
        "legacy-api"
    } else {
        selected
    };
    // Gemini and Grok run on their own stored keys, so no account row is in use for them.
    let on_direct = model.starts_with("gemini-") || model.starts_with("grok-");
    let accounts = store::accounts(home)?;
    let mut routes: Vec<_> = accounts
        .iter()
        .map(|row| {
            let api = row.provider == "anthropic";
            ModelRoute {
                id: row.id.clone(),
                provider: if api { "Anthropic API" } else { "ChatGPT" },
                name: if api {
                    anthropic_name(&row.id)
                } else {
                    row.label.trim_start_matches("ChatGPT · ").to_owned()
                },
                current: row.id == account && !on_direct,
                relogin: row.reauthentication_required,
                switch_to: (row.id != account).then(|| row.id.clone()),
            }
        })
        .collect();
    if let Some(name) = claude {
        routes.push(ModelRoute {
            id: "claude-code".into(),
            provider: "Claude Code",
            name,
            current: account == "claude-code" && !on_direct,
            relogin: false,
            switch_to: (account != "claude-code").then(|| "claude-code".into()),
        });
    }
    // A Gemini or Grok request uses its own key, but only a ChatGPT connection or the legacy store carries it.
    for (stored, id, provider, name, prefix) in [
        (gemini, "gemini", "Google", "Gemini API キー", "gemini-"),
        (xai, "xai", "xAI", "xAI API キー", "grok-"),
    ] {
        if !stored {
            continue;
        }
        let carries = |id: &str| store::validate_model(home, id, prefix).is_ok();
        let switch_to = if carries(selected) {
            Some(None)
        } else {
            accounts
                .iter()
                .find(|row| row.provider == "chatgpt" && carries(&row.id))
                .map(|row| Some(row.id.clone()))
        };
        if let Some(switch_to) = switch_to {
            routes.push(ModelRoute {
                id: id.into(),
                provider,
                name: name.into(),
                current: model.starts_with(prefix),
                relogin: false,
                switch_to,
            });
        }
    }
    let order = ["ChatGPT", "Claude Code", "Anthropic API", "Google", "xAI"];
    routes.sort_by_cached_key(|route| {
        (
            order.iter().position(|name| *name == route.provider),
            route.name.to_lowercase(),
        )
    });
    Ok(routes)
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

    /// The connections `/model` starts from; empty when this run's connection is fixed.
    pub(crate) fn model_routes(&self) -> Result<Vec<ModelRoute>> {
        if self.connection_fixed() {
            return Ok(Vec::new());
        }
        let home = home()?;
        let selected = connection_id(&self.config, &home)?;
        model_routes_at(
            &home,
            &selected,
            &self.config.model,
            claude_identity(),
            gemini_key_stored(),
            xai_key_stored(),
        )
    }

    /// A read-only Web cannot switch accounts, as with `/accounts`.
    pub(crate) fn web_model_routes(&self) -> Result<Vec<ModelRoute>> {
        let mut routes = self.model_routes()?;
        if self.args.read_only {
            routes.retain(|route| route.switch_to.is_none());
        }
        Ok(routes)
    }

    fn web_route(&self, id: &str) -> Result<ModelRoute> {
        self.web_model_routes()?
            .into_iter()
            .find(|route| route.id == id && !route.relogin)
            .context("この接続は選べません。")
    }

    /// The Web picker's second stage, or its third when a model is named.
    pub(crate) fn route_info(&mut self, id: &str, model: Option<&str>) -> Result<Value> {
        if let Some(model) = model {
            let (names, verified) = self.efforts(model);
            return Ok(json!({"names":names,"verified":verified,"current":self.current_effort()}));
        }
        let route = self.web_route(id)?;
        let models = self.route_models(&route);
        Ok(json!({"models":models,"current":route.current.then_some(&self.config.model)}))
    }

    pub(crate) fn choose_route_model(&mut self, id: &str, model: &str, effort: &str) -> Result<Vec<String>> {
        if !crate::effort::valid(effort) {
            bail!("invalid effort");
        }
        let mut pending = self.web_route(id)?.switch_to;
        self.choose_model(&format!("{model}:{effort}"), &mut pending)
    }

    /// Models of one connection: the current one, used and configured names, then its catalogue.
    pub(crate) fn route_models(&mut self, route: &ModelRoute) -> Vec<String> {
        let catalogue = match route.provider {
            "Claude Code" => vec!["claude-default".into()],
            "Google" => bundled_model_names("gemini"),
            "xAI" => bundled_model_names("xai"),
            "Anthropic API" => {
                let names = anthropic_model_names(&route.id).unwrap_or_default();
                if names.is_empty() { bundled_model_names("anthropic") } else { names }
            }
            _ => {
                let names = codex_catalog_names();
                if names.is_empty() { bundled_model_names("chatgpt") } else { names }
            }
        };
        let configured = self.config.elastic["models"]
            .as_array()
            .into_iter()
            .flatten()
            .filter_map(Value::as_str)
            .map(str::to_owned);
        let mut names: Vec<String> = Vec::new();
        for name in std::iter::once(self.config.model.clone())
            .chain(self.allowed_models.iter().cloned())
            .chain(read_model_history().unwrap_or_default())
            .chain(configured)
            .chain(catalogue)
        {
            if names.len() < 100 && route.offers(&name) && !names.contains(&name) {
                names.push(name);
            }
        }
        if route.current {
            // `/model N` counts in the list last shown for the connection in use.
            self.allowed_models = names.clone();
        }
        names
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

#[cfg(test)]
mod tests {
    use super::*;

    struct Home(PathBuf);
    impl Drop for Home {
        fn drop(&mut self) {
            let _ = std::fs::remove_dir_all(&self.0);
        }
    }

    fn home(name: &str, files: &[(&str, Value)]) -> Home {
        let home = std::env::temp_dir().join(format!("hrns-routes-{}-{name}", std::process::id()));
        std::fs::create_dir(&home).unwrap();
        let auth = crate::controller::store::Store::open(&store::root(&home)).unwrap();
        for (file, value) in files {
            auth.save(file, value).unwrap();
        }
        Home(home)
    }

    fn rows(home: &Home, selected: &str, model: &str, claude: Option<&str>) -> Vec<(String, bool, Option<String>)> {
        model_routes_at(&home.0, selected, model, claude.map(str::to_owned), true, false)
            .unwrap()
            .into_iter()
            .map(|route| (route.id, route.current, route.switch_to))
            .collect()
    }

    #[test]
    fn model_routes_mark_the_connection_in_use_and_switch_only_to_another() {
        let home = home("both", &[
            ("account.json", json!({"subject":"s","display_name":"a@example.invalid"})),
            ("anthropic.json", json!({"api_key":"synthetic"})),
        ]);
        let row = |id: &str, current, to: Option<&str>| (id.to_owned(), current, to.map(str::to_owned));
        assert_eq!(rows(&home, "legacy", "gpt-x", Some("c")), [
            row("legacy", true, None),
            row("claude-code", false, Some("claude-code")),
            row("legacy-api", false, Some("legacy-api")),
            row("gemini", false, None),
        ]);
        assert_eq!(rows(&home, "legacy", "claude-x", None), [
            row("legacy", false, Some("legacy")),
            row("legacy-api", true, None),
            row("gemini", false, None),
        ]);
        assert_eq!(rows(&home, "legacy", "gemini-x", None), [
            row("legacy", false, None),
            row("legacy-api", false, Some("legacy-api")),
            row("gemini", true, None),
        ]);
        // Claude Code cannot carry a Gemini request, so that row brings the ChatGPT account along.
        store::select_claude(&home.0).unwrap();
        assert_eq!(rows(&home, "claude-code", "claude-default", Some("c")), [
            row("legacy", false, Some("legacy")),
            row("claude-code", true, None),
            row("legacy-api", false, Some("legacy-api")),
            row("gemini", false, Some("legacy")),
        ]);
    }

    #[test]
    fn each_route_offers_only_its_own_models() {
        let route = |provider| ModelRoute {
            id: "x".into(), provider, name: "n".into(), current: false, relogin: false, switch_to: None,
        };
        let models = ["gpt-a", "custom", "claude-default", "claude-a", "gemini-a", "grok-a"];
        let offered = |provider| models.into_iter().filter(|name| route(provider).offers(name)).collect::<Vec<_>>();
        assert_eq!(offered("ChatGPT"), ["gpt-a", "custom"]);
        assert_eq!(offered("Claude Code"), ["claude-default", "claude-a"]);
        assert_eq!(offered("Anthropic API"), ["claude-a"]);
        assert_eq!(offered("Google"), ["gemini-a"]);
        assert_eq!(offered("xAI"), ["grok-a"]);
    }

    #[test]
    fn a_stored_xai_key_adds_a_grok_route_beside_the_chatgpt_account() {
        let home = home("xai", &[("account.json", json!({"subject":"s","display_name":"a@example.invalid"}))]);
        let routes = |model| model_routes_at(&home.0, "legacy", model, None, false, true).unwrap()
            .into_iter().map(|route| (route.id, route.provider, route.current, route.switch_to)).collect::<Vec<_>>();
        assert_eq!(routes("gpt-x"), [("legacy".into(), "ChatGPT", true, None), ("xai".into(), "xAI", false, None)]);
        assert_eq!(routes("grok-x"), [("legacy".into(), "ChatGPT", false, None), ("xai".into(), "xAI", true, None)]);
        assert!(model_routes_at(&home.0, "legacy", "gpt-x", None, false, false).unwrap().iter().all(|route| route.id != "xai"));
    }
}
