//! Model catalog, picker and local UI preferences.
use super::Conversation;
use crate::{
    config::Config,
    error::{Context, Result},
};
use serde_json::{Value, json};
use std::{
    fs,
    io::{self, Read, Write},
    os::unix::fs::{DirBuilderExt, MetadataExt, OpenOptionsExt},
    path::PathBuf,
    time::{Duration, SystemTime, UNIX_EPOCH},
};

#[derive(Default)]
pub(crate) struct UiPreferences {
    pub model: Option<String>,
    pub effort: Option<String>,
    pub extensions: Option<Vec<String>>,
}

fn ui_preferences_path() -> Result<PathBuf> {
    Ok(
        PathBuf::from(std::env::var_os("HOME").context("HOME is required for UI preferences")?)
            .join(".config/hrns/config.json"),
    )
}

pub(crate) fn valid_model_id(value: &str) -> bool {
    !value.is_empty()
        && value.len() <= 128
        && !value.chars().any(|c| c.is_control() || c.is_whitespace())
}

// Offline model IDs are release data. They confer no provider or broker authority.
/// Whether `hrns control login-gemini` has stored a Gemini key in the root store.
fn gemini_key_stored() -> bool {
    std::env::var_os("HOME").is_some_and(|home| crate::controller::connections::root(std::path::Path::new(&home)).join("gemini.json").is_file())
}

/// Whether a connection kind (`chatgpt`, `anthropic` API key, or `claude-code`) can run `model`,
/// by the same rule `connections::validate_model` enforces when the choice is applied.
pub(crate) fn connection_accepts(provider: &str, model: &str) -> bool {
    match provider {
        "chatgpt" => !model.starts_with("claude-"),
        "anthropic" => model.starts_with("claude-") && model != "claude-default",
        "claude-code" => model.starts_with("claude-"),
        _ => false,
    }
}

#[cfg(test)]
#[test]
fn each_connection_lists_only_the_models_it_can_run() {
    assert!(connection_accepts("chatgpt", "gpt-6.2-sol"));
    assert!(connection_accepts("chatgpt", "gemini-4-neon"));
    assert!(!connection_accepts("chatgpt", "claude-opus-5"));
    assert!(connection_accepts("anthropic", "claude-opus-5"));
    assert!(!connection_accepts("anthropic", "claude-default"));
    assert!(!connection_accepts("anthropic", "gpt-6.2-sol"));
    assert!(connection_accepts("claude-code", "claude-default"));
    assert!(!connection_accepts("claude-code", "gpt-6.2-sol"));
    assert!(!connection_accepts("other", "gpt-6.2-sol"));
}

pub(crate) fn bundled_model_names(provider: &str) -> Vec<String> {
    let catalog: Value = serde_json::from_str(include_str!("../terminal/model_catalog.json"))
        .expect("bundled model catalog must be valid JSON");
    catalog[provider]
        .as_array()
        .into_iter()
        .flatten()
        .filter_map(Value::as_str)
        .map(str::to_owned)
        .collect()
}

fn local_codex_catalog() -> Option<Value> {
    let dir = std::env::var_os("CODEX_HOME")
        .map(PathBuf::from)
        .or_else(|| std::env::var_os("HOME").map(|h| PathBuf::from(h).join(".codex")));
    let Some(file) = dir.and_then(|dir| {
        fs::OpenOptions::new()
            .read(true)
            .custom_flags(libc::O_NONBLOCK)
            .open(dir.join("models_cache.json"))
            .ok()
    }) else {
        return None;
    };
    if !file
        .metadata()
        .is_ok_and(|m| m.is_file() && m.len() <= 4 << 20)
    {
        return None;
    }
    serde_json::from_reader(file.take(4 << 20)).ok()
}

pub(crate) fn codex_catalog_names() -> Vec<String> {
    let Some(data) = local_codex_catalog() else {
        return vec![];
    };
    data["models"]
        .as_array()
        .into_iter()
        .flatten()
        .filter(|m| m["visibility"] == "list")
        .filter_map(|m| m["slug"].as_str())
        .filter(|s| valid_model_id(s))
        .take(100)
        .map(str::to_owned)
        .collect()
}

fn parse_anthropic_models(bytes: &[u8]) -> Result<Vec<String>> {
    let value: Value = crate::json_bounds::parse(bytes)?;
    let rows = value["data"]
        .as_array()
        .context("Anthropic model list missing data")?;
    if rows.len() > 100 {
        bail!("Anthropic model list exceeds bound");
    }
    let mut names = Vec::new();
    for row in rows {
        let name = row["id"]
            .as_str()
            .filter(|value| valid_model_id(value) && value.starts_with("claude-"))
            .context("invalid Anthropic model id")?;
        if !names.iter().any(|existing| existing == name) {
            names.push(name.to_owned());
        }
    }
    Ok(names)
}

#[cfg(test)]
#[test]
fn anthropic_model_catalog_keeps_only_bounded_valid_ids() {
    assert_eq!(
        parse_anthropic_models(
            br#"{"data":[{"id":"claude-a"},{"id":"claude-b"},{"id":"claude-a"}]}"#
        )
        .unwrap(),
        ["claude-a", "claude-b"]
    );
    for bytes in [
        br#"{"data":[{"id":"gpt-other"}]}"#.as_slice(),
        br#"{"data":[{"id":"claude-bad name"}]}"#,
        br#"{"other":[]}"#,
    ] {
        assert!(parse_anthropic_models(bytes).is_err());
    }
}

pub(crate) fn anthropic_model_names(config: &Config) -> Result<Vec<String>> {
    let Some(id) = config.interactive_connection.as_deref() else {
        return Ok(Vec::new());
    };
    if id == "claude-code" || !config.model.starts_with("claude-") {
        return Ok(Vec::new());
    }
    let home = PathBuf::from(std::env::var_os("HOME").context("HOME is required")?);
    let auth = crate::controller::connections::for_id(&home, id)?;
    let store = crate::controller::store::Store::open(&auth)?;
    let Some(credentials) = store.load("anthropic.json")? else {
        return Ok(Vec::new());
    };
    if credentials["reauthentication_required"] == true {
        return Ok(Vec::new());
    }
    let key = credentials["api_key"]
        .as_str()
        .filter(|value| {
            !value.is_empty() && value.len() <= 512 && !value.chars().any(char::is_control)
        })
        .context("invalid Anthropic API credentials")?
        .to_owned();
    drop(store);
    let agent = ureq::Agent::config_builder()
        .proxy(None)
        .max_redirects(0)
        .http_status_as_error(false)
        .timeout_global(Some(Duration::from_secs(5)))
        .build()
        .new_agent();
    let mut response = agent
        .get("https://api.anthropic.com/v1/models?limit=100")
        .header("x-api-key", key)
        .header("anthropic-version", crate::controller::anthropic::VERSION)
        .call()?;
    if !response.status().is_success() {
        bail!("Anthropic model list unavailable");
    }
    let mut bytes = Vec::new();
    response
        .body_mut()
        .as_reader()
        .take(65537)
        .read_to_end(&mut bytes)?;
    if bytes.len() > 65536 {
        bail!("Anthropic model list exceeds bound");
    }
    parse_anthropic_models(&bytes)
}

pub(crate) fn read_ui_preferences() -> Result<UiPreferences> {
    let path = ui_preferences_path()?;
    let metadata = match fs::symlink_metadata(&path) {
        Ok(metadata) => metadata,
        Err(error) if error.kind() == io::ErrorKind::NotFound => {
            return Ok(UiPreferences::default());
        }
        Err(error) => return Err(error.into()),
    };
    if !metadata.file_type().is_file()
        || metadata.uid() != unsafe { libc::geteuid() }
        || metadata.mode() & 0o022 != 0
        || metadata.len() > 4096
    {
        bail!(
            "UI preferences must be an owned regular file, not writable by others, within 4096 bytes"
        );
    }
    let object: Value = serde_json::from_slice(&fs::read(&path)?)?;
    let object = object
        .as_object()
        .context("UI preferences must be a JSON object")?;
    for key in object.keys() {
        if !matches!(key.as_str(), "model" | "effort" | "extensions") {
            bail!("unknown UI preference: {key}");
        }
    }
    let model = object
        .get("model")
        .map(|value| {
            value
                .as_str()
                .filter(|value| valid_model_id(value))
                .map(str::to_owned)
                .context("invalid UI preference: model")
        })
        .transpose()?;
    let effort = object
        .get("effort")
        .map(|value| {
            value
                .as_str()
                .filter(|value| crate::effort::valid(value))
                .map(str::to_owned)
                .context("invalid UI preference: effort")
        })
        .transpose()?;
    let extensions = object
        .get("extensions")
        .map(|value| {
            let rows = value
                .as_array()
                .context("invalid UI preference: extensions")?;
            if rows.len() > 16 {
                bail!("UI extension list exceeds 16 entries");
            }
            rows.iter()
                .map(|row| {
                    row.as_str()
                        .filter(|name| !name.is_empty() && name.len() <= 64)
                        .map(str::to_owned)
                        .context("invalid UI extension name")
                })
                .collect::<Result<Vec<_>>>()
        })
        .transpose()?;
    Ok(UiPreferences {
        model,
        effort,
        extensions,
    })
}

pub(crate) fn save_ui_preferences(model: &str, effort: &str) -> Result<()> {
    if !valid_model_id(model) || !crate::effort::valid(effort) {
        bail!("invalid UI model or effort");
    }
    let existing = read_ui_preferences()?;
    let path = ui_preferences_path()?;
    let parent = path.parent().context("UI preference directory missing")?;
    fs::DirBuilder::new()
        .recursive(true)
        .mode(0o700)
        .create(parent)?;
    let directory = fs::symlink_metadata(parent)?;
    if !directory.file_type().is_dir()
        || directory.uid() != unsafe { libc::geteuid() }
        || directory.mode() & 0o022 != 0
    {
        bail!("UI preference directory must be private and owned");
    }
    let temp = parent.join(format!(
        ".config.json.{}.{}.tmp",
        std::process::id(),
        SystemTime::now().duration_since(UNIX_EPOCH)?.as_nanos()
    ));
    let mut file = fs::OpenOptions::new()
        .write(true)
        .create_new(true)
        .mode(0o600)
        .open(&temp)?;
    let result = (|| -> Result<()> {
        let mut value = json!({"model":model,"effort":effort});
        if let Some(extensions) = existing.extensions {
            value["extensions"] = json!(extensions);
        }
        file.write_all(serde_json::to_string(&value)?.as_bytes())?;
        file.sync_all()?;
        fs::rename(&temp, &path)?;
        Ok(())
    })();
    if result.is_err() {
        let _ = fs::remove_file(&temp);
    }
    result
}

fn model_history_path() -> Result<PathBuf> {
    Ok(ui_preferences_path()?.with_file_name("models.json"))
}

pub(crate) fn read_model_history() -> Result<Vec<String>> {
    let path = model_history_path()?;
    let metadata = match fs::symlink_metadata(&path) {
        Ok(metadata) => metadata,
        Err(error) if error.kind() == io::ErrorKind::NotFound => return Ok(Vec::new()),
        Err(error) => return Err(error.into()),
    };
    if !metadata.file_type().is_file()
        || metadata.uid() != unsafe { libc::geteuid() }
        || metadata.mode() & 0o022 != 0
        || metadata.len() > 4096
    {
        bail!(
            "model history must be an owned regular file, not writable by others, within 4096 bytes"
        );
    }
    let value: Value = serde_json::from_slice(&fs::read(path)?)?;
    let rows = value.as_array().context("model history must be an array")?;
    if rows.len() > 16 {
        bail!("model history exceeds sixteen names");
    }
    let mut names = Vec::new();
    for row in rows {
        let name = row
            .as_str()
            .filter(|value| valid_model_id(value))
            .context("invalid model history name")?;
        if names.iter().any(|existing| existing == name) {
            bail!("duplicate model history name");
        }
        names.push(name.to_owned());
    }
    Ok(names)
}

pub(crate) fn save_model_history(model: &str) -> Result<()> {
    let mut names = read_model_history()?;
    names.retain(|name| name != model);
    names.insert(0, model.to_owned());
    names.truncate(16);
    let path = model_history_path()?;
    let parent = path.parent().context("model history directory missing")?;
    fs::DirBuilder::new()
        .recursive(true)
        .mode(0o700)
        .create(parent)?;
    let directory = fs::symlink_metadata(parent)?;
    if !directory.file_type().is_dir()
        || directory.uid() != unsafe { libc::geteuid() }
        || directory.mode() & 0o022 != 0
    {
        bail!("model history directory must be private and owned");
    }
    let temp = parent.join(format!(
        ".models.json.{}.{}.tmp",
        std::process::id(),
        SystemTime::now().duration_since(UNIX_EPOCH)?.as_nanos()
    ));
    let mut file = fs::OpenOptions::new()
        .write(true)
        .create_new(true)
        .mode(0o600)
        .open(&temp)?;
    let result = (|| -> Result<()> {
        file.write_all(serde_json::to_string(&names)?.as_bytes())?;
        file.sync_all()?;
        fs::rename(&temp, &path)?;
        Ok(())
    })();
    if result.is_err() {
        let _ = fs::remove_file(&temp);
    }
    result
}

pub(crate) fn provider_model_label(model: &str) -> String {
    if model == "claude-default" {
        return "Claude Code · クライアントの既定モデル".into();
    }
    let provider = if model.starts_with("gpt-") {
        "OpenAI"
    } else if model.starts_with("claude-") {
        "Anthropic"
    } else {
        "設定済み接続"
    };
    format!("{provider} · {model}")
}

pub(crate) fn same_connection_model(primary: &str, candidate: &str) -> bool {
    primary.starts_with("claude-") == candidate.starts_with("claude-")
}

pub(crate) fn preferred_route_model<'a>(
    provider: &str,
    id: &str,
    current: &'a str,
    remembered: Option<&'a str>,
) -> Option<&'a str> {
    std::iter::once(current).chain(remembered).find(|name| {
        !name.is_empty()
            && match provider {
                "anthropic" => {
                    name.starts_with("claude-")
                        && (*name != "claude-default" || id == "claude-code")
                }
                "chatgpt" => !name.starts_with("claude-"),
                _ => false,
            }
    })
}

impl Conversation {
    pub(crate) fn activate_ui_model(&mut self, model: &str, effort: Option<&str>) {
        self.args.model = Some(model.into());
        self.args.model_source = crate::config::ModelSource::Option;
        self.config.model = model.into();
        self.broker_model = model.into();
        if let Some(effort) = effort {
            self.args.effort = Some(effort.into());
            self.config.model_options["reasoning_effort"] = json!(effort);
        }
        self.config.session_models = None;
        drop(self.controller.take());
        self.worker_config = None;
    }

    pub(crate) fn save_preferences(&self) -> Result<()> {
        if self.args.config.is_some() || self.args.config_fd.is_some() {
            return Ok(());
        }
        let effort = self.config.model_options["reasoning_effort"]
            .as_str()
            .unwrap_or(crate::effort::DEFAULT);
        save_ui_preferences(&self.config.model, effort)
    }

    pub(crate) fn choose_model(
        &mut self,
        selection: &str,
        pending_connection: &mut Option<String>,
    ) -> Result<Vec<String>> {
        let mut notices = Vec::new();
        let (model, effort) = match selection.rsplit_once(':') {
            Some((model, effort)) if crate::effort::valid(effort) => (model, Some(effort)),
            _ => (selection, None),
        };
        if !valid_model_id(model) {
            bail!("モデル名は空白を含まない 128 バイト以内の名前にしてください");
        }
        if self.config.fixed_native_broker_policy() && model != self.config.model {
            bail!("固定された中継のモデルは変更できません");
        }
        if (self.args.fixture.is_none() || (*pending_connection).is_some())
            && !self.config.base_url_explicit
            && self.config.broker_socket.is_none()
            && !self.config.fixed_native_broker_policy()
        {
            let home = PathBuf::from(std::env::var_os("HOME").context("HOME is required")?);
            let id = (*pending_connection)
                .as_deref()
                .or(self.config.interactive_connection.as_deref())
                .map(str::to_owned)
                .unwrap_or(crate::controller::connections::selected(&home)?.0);
            let validate_id = if id == "legacy-api" { "legacy" } else { &id };
            crate::controller::connections::validate_model(&home, validate_id, model)?;
            if (*pending_connection).is_some() {
                crate::controller::connections::select(&home, &id, model)?;
                self.config.interactive_connection = Some(validate_id.to_owned());
                (*pending_connection) = None;
                notices.push(format!("接続アカウントを {validate_id} に切り替えました。"));
            }
        }
        self.activate_ui_model(model, effort);
        self.allowed_models.retain(|name| name != model);
        self.allowed_models.insert(0, model.into());
        self.allowed_models.truncate(17);
        let provider = if model.starts_with("claude-") {
            "anthropic"
        } else {
            "chatgpt"
        };
        self.connection_models.insert(provider.into(), model.into());
        if let Err(error) = self.save_preferences() {
            notices.push(format!("モデル設定を保存できませんでした: {error}"));
        }
        if let Err(error) = save_model_history(model) {
            notices.push(format!("モデル履歴を保存できませんでした: {error}"));
        }
        notices.push(format!(
            "モデルを {model} に切り替えました。次の送信から使います。"
        ));
        Ok(notices)
    }

    pub(crate) fn efforts(&self, model: &str) -> (Vec<String>, bool) {
        let current = self.config.model_options["reasoning_effort"]
            .as_str()
            .unwrap_or(crate::effort::DEFAULT);
        let catalog = local_codex_catalog();
        let local = catalog
            .as_ref()
            .and_then(|data| data["models"].as_array())
            .and_then(|rows| {
                rows.iter()
                    .find(|row| row["visibility"] == "list" && row["slug"] == model)
            })
            .and_then(|row| row["supported_reasoning_levels"].as_array());
        let bundled: Value = serde_json::from_str(include_str!("../terminal/model_efforts.json"))
            .expect("valid effort catalog");
        let known: Vec<&str> = match local {
            Some(rows) => rows
                .iter()
                .filter_map(|row| row["effort"].as_str())
                .collect(),
            None => bundled[model]
                .as_array()
                .into_iter()
                .flatten()
                .filter_map(Value::as_str)
                .collect(),
        };
        let known: Vec<_> = known
            .into_iter()
            .filter(|level| crate::effort::valid(level))
            .take(32)
            .collect();
        let verified = !known.is_empty()
            && !self.config.base_url_explicit
            && self.config.broker_socket.is_none();
        let mut names: Vec<String> = if verified {
            std::iter::once("default")
                .chain(known)
                .map(str::to_owned)
                .collect()
        } else {
            ["default", "low", "medium", "high", "xhigh", "max"]
                .into_iter()
                .map(str::to_owned)
                .collect()
        };
        if !verified && !names.iter().any(|level| level == current) {
            names.push(current.to_owned());
        }
        (names, verified)
    }
    pub(crate) fn model_names(&mut self, refresh_provider: bool) -> Vec<String> {
        if !self.config.fixed_native_broker_policy()
            && self.args.fixture.is_none()
            && !self.config.base_url_explicit
            && self.config.broker_socket.is_none()
        {
            let names = if self.config.model.starts_with("claude-") {
                let names = if refresh_provider {
                    anthropic_model_names(&self.config).unwrap_or_default()
                } else {
                    Vec::new()
                };
                if names.is_empty()
                    && self.config.interactive_connection.as_deref() != Some("claude-code")
                {
                    bundled_model_names("anthropic")
                } else {
                    names
                }
            } else {
                let names = codex_catalog_names();
                if names.is_empty() {
                    bundled_model_names("chatgpt")
                } else {
                    names
                }
            };
            // Gemini runs on its own stored key beside any connection; list it when one is stored.
            let gemini = gemini_key_stored().then(|| bundled_model_names("gemini")).unwrap_or_default();
            for name in names.into_iter().chain(gemini) {
                if !self.allowed_models.contains(&name) && self.allowed_models.len() < 100 {
                    self.allowed_models.push(name);
                }
            }
        }
        if self.config.fixed_native_broker_policy() {
            vec![self.config.model.clone()]
        } else {
            self.allowed_models.clone()
        }
    }

    /// Models for the connection chosen first in `/model`, kept to what that connection accepts.
    /// The current connection keeps its live list; another connection uses its offline catalog
    /// and the models already used with it.
    pub(crate) fn connection_model_names(&mut self, provider: &str, current: bool) -> Vec<String> {
        let mut candidates = if current {
            self.model_names(true)
        } else {
            let remembered = self
                .connection_models
                .get(if provider == "chatgpt" { "chatgpt" } else { "anthropic" })
                .cloned();
            let catalog = match provider {
                "chatgpt" => {
                    let names = codex_catalog_names();
                    let names = if names.is_empty() { bundled_model_names("chatgpt") } else { names };
                    let gemini = gemini_key_stored().then(|| bundled_model_names("gemini")).unwrap_or_default();
                    names.into_iter().chain(gemini).collect()
                }
                "anthropic" => bundled_model_names("anthropic"),
                _ => vec!["claude-default".to_owned()],
            };
            remembered
                .into_iter()
                .chain(self.allowed_models.iter().cloned())
                .chain(catalog)
                .collect()
        };
        candidates.retain(|name| connection_accepts(provider, name));
        let mut names = Vec::new();
        for name in candidates {
            if !names.contains(&name) && names.len() < 100 {
                names.push(name);
            }
        }
        names
    }

    pub(crate) fn model_info(&mut self) -> Value {
        let models = self.model_names(false);
        let (names, verified) = self.efforts(&self.config.model);
        json!({"current":{"model":self.config.model,"effort":self.current_effort()},
            "models":models,"efforts":{"names":names,"verified":verified},
            "fixed":self.config.fixed_native_broker_policy()})
    }

    pub(crate) fn current_effort(&self) -> &str {
        self.config.model_options["reasoning_effort"]
            .as_str()
            .unwrap_or(crate::effort::DEFAULT)
    }

    pub(crate) fn set_effort(&mut self, value: &str) -> Vec<String> {
        if !crate::effort::valid(value) {
            return vec![format!(
                "エフォートは {} から選んでください。",
                crate::effort::CHOICES
            )];
        }
        self.args.effort = Some(value.into());
        self.config.model_options["reasoning_effort"] = json!(value);
        drop(self.controller.take());
        self.worker_config = None;
        let mut notices = Vec::new();
        if let Err(error) = self.save_preferences() {
            notices.push(format!("エフォート設定を保存できませんでした: {error}"));
        }
        notices.push(format!(
            "エフォートを {value} に切り替えました。次の送信から使います。"
        ));
        notices
    }

    pub(crate) fn resolve_model_selection<'a>(&'a self, selection: &'a str) -> &'a str {
        self.allowed_models
            .get(selection.parse::<usize>().unwrap_or(0).wrapping_sub(1))
            .map(String::as_str)
            .unwrap_or(selection)
    }
}
