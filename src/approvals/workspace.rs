use super::{
    ApprovalReader, PersistentApproval, Proposal, Summary, digest, json_digest, now, store,
    workspace_digest,
};
use crate::{
    error::{Context, Result},
    forms::ApprovalSubjectKind,
};
use serde_json::{Value, json};
use std::{
    fs::{File, OpenOptions},
    io::Read,
    os::unix::fs::{MetadataExt, OpenOptionsExt},
    path::{Path, PathBuf},
    sync::OnceLock,
};

const MAX_EXE: u64 = 64 * 1024 * 1024;

pub(crate) enum Launch {
    Http,
    SelfMcp {
        executable_sha256: String,
        cwd: File,
    },
}

#[derive(Debug)]
#[derive(Clone)]
pub(crate) struct Unavailable(pub(crate) String);

impl std::fmt::Display for Unavailable {
    fn fmt(&self, formatter: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        formatter.write_str(&self.0)
    }
}

impl std::error::Error for Unavailable {}

pub(crate) fn is_unavailable(error: &(dyn std::error::Error + 'static)) -> bool {
    error.is::<Unavailable>()
}

pub(crate) fn unavailable(message: String) -> crate::error::Result<()> {
    Err(Box::new(Unavailable(message)))
}

fn checked_exe(root: &Path) -> Result<(PathBuf, File)> {
    let path = std::env::current_exe()?.canonicalize()?;
    if path.starts_with(root) {
        bail!("trusted MCP binary must be outside workspace");
    }
    #[cfg(target_os = "linux")]
    let file = File::open("/proc/self/exe")?;
    #[cfg(not(target_os = "linux"))]
    let file = OpenOptions::new()
        .read(true)
        .custom_flags(libc::O_NOFOLLOW)
        .open(&path)?;
    let meta = file.metadata()?;
    if !meta.is_file() || meta.nlink() != 1 || meta.mode() & 0o6022 != 0 || meta.len() > MAX_EXE {
        bail!("unsafe hrns executable for workspace MCP");
    }
    Ok((path, file))
}

fn exe_bytes(file: File) -> Result<Vec<u8>> {
    let mut bytes = Vec::new();
    file.take(MAX_EXE + 1).read_to_end(&mut bytes)?;
    if bytes.is_empty() || bytes.len() as u64 > MAX_EXE {
        bail!("workspace MCP executable exceeds byte limit");
    }
    Ok(bytes)
}

pub(crate) fn snapshot(root: &Path, expected: &str) -> Result<store::Executable> {
    let (_, file) = checked_exe(root)?;
    let bytes = exe_bytes(file)?;
    if digest(&bytes) != expected {
        bail!("workspace MCP executable changed");
    }
    store::Store::open(true)?
        .context("approval store missing")?
        .executable(root, &bytes)
}

fn text(value: &Value, limit: usize) -> Option<&str> {
    value.as_str().filter(|text| {
        !text.is_empty()
            && text.len() <= limit
            && !text.contains("${")
            && !text.chars().any(char::is_control)
    })
}

fn string_array(value: &Value, limit: usize) -> Result<Vec<&str>> {
    let Some(items) = value.as_array() else {
        bail!("workspace MCP expected a string array");
    };
    if items.len() > limit {
        bail!("workspace MCP array exceeds item limit");
    }
    items
        .iter()
        .map(|value| text(value, 1024).context("invalid workspace MCP array value"))
        .collect()
}

fn known(spec: &Value, keys: &[&str]) -> Result<()> {
    if spec
        .as_object()
        .is_none_or(|fields| fields.keys().any(|key| !keys.contains(&key.as_str())))
    {
        bail!("unknown or unsupported workspace MCP configuration field");
    }
    Ok(())
}

pub(crate) fn proposal(root: &Path, name: &str, spec: &Value) -> Result<(Proposal, Launch)> {
    if !crate::mcp_client::valid_name(name)
        || spec["disabled"] == true
        || spec["enabled"] == false
        || ["disabled", "enabled"]
            .iter()
            .any(|key| spec.get(key).is_some_and(|v| !v.is_boolean()))
    {
        bail!("MCP server is invalid or disabled");
    }
    let root = root.canonicalize()?;
    let workspace_sha256 = workspace_digest(&root)?;
    let timeout = spec
        .get("timeout_secs")
        .map(|value| {
            value
                .as_u64()
                .filter(|v| (1..=3600).contains(v))
                .context("workspace MCP timeout_secs must be 1–3600")
        })
        .transpose()?
        .unwrap_or(300);
    let mut tools = spec
        .get("tools")
        .map(|value| string_array(value, 64))
        .transpose()?;
    if let Some(tools) = &mut tools {
        tools.sort_unstable();
        tools.dedup();
    }
    let mut fields = vec![
        ("source".into(), ".mcp.json".into()),
        ("workspace_sha256".into(), workspace_sha256.clone()),
        ("tools".into(), serde_json::to_string(&tools)?),
        ("timeout_secs".into(), timeout.to_string()),
    ];
    let (descriptor, launch) = match spec.get("type").map(Value::as_str) {
        Some(Some("http")) => {
            known(
                spec,
                &[
                    "_hrns_config_source",
                    "type",
                    "url",
                    "headers",
                    "oauth",
                    "tools",
                    "timeout_secs",
                    "enabled",
                    "disabled",
                ],
            )?;
            let raw_url = text(&spec["url"], 2048).context("invalid workspace MCP URL")?;
            let url = crate::mcp_oauth::normalized_url(raw_url)?;
            let mut headers = std::collections::BTreeMap::new();
            if let Some(value) = spec.get("headers") {
                let map = value
                    .as_object()
                    .context("workspace MCP headers must be an object")?;
                if map.len() > 32 {
                    bail!("too many workspace MCP headers");
                }
                for (name, value) in map {
                    let header = ureq::http::HeaderName::from_bytes(name.as_bytes())
                        .context("invalid workspace MCP header name")?;
                    let key = header.as_str();
                    if key.len() > 64
                        || matches!(
                            key,
                            "mcp-session-id"
                                | "mcp-protocol-version"
                                | "content-length"
                                | "transfer-encoding"
                                | "host"
                        )
                    {
                        bail!("invalid workspace MCP header");
                    }
                    let val = value.as_str().filter(|v| v.len() <= 8192 && !v.contains("${"))
                        .context("workspace MCP headers require literal string values without environment expansion")?;
                    ureq::http::HeaderValue::from_str(val)
                        .context("invalid workspace MCP header value")?;
                    if headers
                        .insert(key.to_owned(), digest(val.as_bytes()))
                        .is_some()
                    {
                        bail!("workspace MCP header names must be unique ignoring case");
                    }
                }
            }
            let oauth = spec.get("oauth");
            if let Some(oauth) = oauth {
                known(oauth, &["client_id", "scope"])?;
                if oauth
                    .as_object()
                    .unwrap()
                    .values()
                    .any(|v| text(v, 1024).is_none())
                {
                    bail!("invalid workspace MCP OAuth client_id or scope");
                }
            }
            // A URL's query may contain secrets. Bind it, but show only its digest.
            let public_url = raw_url.split('?').next().unwrap_or(raw_url);
            fields.push(("launch_form".into(), "http".into()));
            fields.push(("url".into(), public_url.into()));
            if let Some((_, query)) = raw_url.split_once('?') {
                fields.push(("url_query_sha256".into(), digest(query.as_bytes())));
            }
            fields.push((
                "header_names".into(),
                serde_json::to_string(&headers.keys().collect::<Vec<_>>())?,
            ));
            fields.push(("oauth".into(), serde_json::to_string(&oauth)?));
            // Preserve the original URL too: it is what the transport actually uses.
            (
                json!({"kind":"http","url":url,"wire_url":raw_url,"headers":headers,"oauth":oauth}),
                Launch::Http,
            )
        }
        None | Some(Some("stdio")) => {
            known(
                spec,
                &[
                    "_hrns_config_source",
                    "type",
                    "command",
                    "args",
                    "cwd",
                    "env",
                    "tools",
                    "timeout_secs",
                    "enabled",
                    "disabled",
                ],
            )?;
            let command = text(&spec["command"], 4096).context("invalid workspace MCP command")?;
            let args = string_array(&spec["args"], 6)?;
            if args.first() != Some(&"mcp")
                || spec.get("cwd").is_some_and(|v| v != ".")
                || spec
                    .get("env")
                    .is_some_and(|v| v.as_object().is_none_or(|map| !map.is_empty()))
            {
                bail!("workspace stdio MCP requires hrns mcp, cwd '.', and an empty environment");
            }
            let mut flags = std::collections::BTreeSet::new();
            let mut options = args[1..].iter().copied();
            while let Some(flag) = options.next() {
                if !flags.insert(flag)
                    || !matches!(flag, "--root" | "--read-only" | "--no-exec")
                    || flag == "--root" && options.next() != Some(".")
                {
                    bail!("workspace hrns mcp only accepts --root ., --read-only and --no-exec");
                }
            }
            let (path, file) = checked_exe(&root)?;
            if command != "hrns" && Path::new(command) != path {
                bail!("workspace stdio MCP can only launch the running hrns executable");
            }
            let cwd = OpenOptions::new()
                .read(true)
                .custom_flags(libc::O_DIRECTORY | libc::O_NOFOLLOW)
                .open(&root)?;
            let meta = cwd.metadata()?;
            let identity = (meta.dev(), meta.ino());
            static IMAGE_DIGEST: OnceLock<String> = OnceLock::new();
            let executable_sha256 = match IMAGE_DIGEST.get() {
                Some(sha) => sha.clone(),
                None => {
                    let hash = digest(&exe_bytes(file)?);
                    let _ = IMAGE_DIGEST.set(hash.clone());
                    hash
                }
            };
            fields.push(("launch_form".into(), "hrns_mcp".into()));
            fields.push((
                "process_authority".into(),
                "Runs under the local user ID with MCP command execution disabled".into(),
            ));
            fields.push(("executable_sha256".into(), executable_sha256.clone()));
            fields.push(("args".into(), serde_json::to_string(&args)?));
            fields.push(("cwd".into(), root.to_string_lossy().into_owned()));
            fields.push((
                "cwd_identity".into(),
                format!("{}:{}", identity.0, identity.1),
            ));
            (
                json!({"kind":"hrns_mcp","hrns_exe_sha256":executable_sha256,"args":args,"cwd_identity":identity}),
                Launch::SelfMcp {
                    executable_sha256,
                    cwd,
                },
            )
        }
        _ => bail!("workspace MCP supports only HTTP and the running hrns mcp"),
    };
    let binding_sha256 = json_digest(&json!([
        "hrns.approval.workspace-mcp.v1",
        workspace_sha256,
        name,
        descriptor,
        tools,
        timeout
    ]))?;
    Ok((
        Proposal {
            subject_kind: ApprovalSubjectKind::WorkspaceMcpServer,
            canonical_id: format!("mcp-server:ws:{workspace_sha256}:{name}"),
            binding_sha256,
            workspace_sha256: Some(workspace_sha256),
            summary: Summary {
                title: format!("Workspace MCP server {name}"),
                fields,
            },
        },
        launch,
    ))
}

pub(crate) fn require(root: &Path, name: &str, spec: &Value, audit: bool) -> Result<Launch> {
    require_in(root, name, spec, audit, None, false)
}

pub(crate) fn require_in(root: &Path, name: &str, spec: &Value, audit: bool,
    key: Option<&super::interactive::ContextKey>, prompt: bool) -> Result<Launch> {
    let (proposal, launch) = proposal(root, name, spec).map_err(|error| {
        Box::new(Unavailable(format!(
            "workspace MCP server {name} unavailable: {error}"
        )))
    })?;
    let store = store::Store::open(false)?;
    let mut approval = approval_for(store.as_ref(), &proposal, key)?;
    if !matches!(approval, PersistentApproval::Active(_)) && prompt && let Some(key) = key
        && super::interactive::ask(root, key, name, &proposal)?
    {
        approval = approval_for(store::Store::open(false)?.as_ref(), &proposal, Some(key))?;
    }
    let approved = matches!(&approval, PersistentApproval::Active(_));
    if audit {
        let store = if store.is_some() {
            store
        } else {
            store::Store::open(true).ok().flatten()
        };
        if let Some(store) = store {
            if matches!(approval, PersistentApproval::Expired) {
                let _ = store.note(&proposal, "expired", Some("approval_ttl_elapsed"));
            }
            let scope = match &approval {
                PersistentApproval::Active(record) => record.scope.kind(),
                _ => "persistent",
            };
            let _ = store.note_as(
                &proposal,
                if approved { "verified" } else { "refused" },
                "mcp",
                scope,
                (!approved).then_some("missing_or_inactive_approval"),
            );
        }
    }
    if !approved {
        unavailable(format!(
            "workspace MCP server {name} unavailable (sha256 {}); run: {}",
            proposal.binding_sha256,
            approve_command(root, name)
        ))?;
    }
    Ok(launch)
}

fn approval_for(store: Option<&store::Store>, proposal: &Proposal,
    key: Option<&super::interactive::ContextKey>) -> Result<PersistentApproval> {
    if let (Some(store), Some(key), Some(workspace)) = (store, key, &proposal.workspace_sha256)
        && store.live_session(workspace, &key.session, &key.nonce, now())?
        && let Some(row) = store.records()?.records.into_iter().rev().find(|row| {
            matches!(&row.scope, super::Scope::Session { session_name, session_nonce, .. }
                if session_name == &key.session && session_nonce == &key.nonce)
                && row.binding_matches(proposal, now())
        })
    {
        return Ok(PersistentApproval::Active(row));
    }
    persistent(store.map(|store| store as &dyn ApprovalReader), proposal)
}

fn persistent(
    reader: Option<&dyn ApprovalReader>,
    proposal: &Proposal,
) -> Result<PersistentApproval> {
    match reader {
        Some(reader) => reader.persistent(proposal, now()),
        None => Ok(PersistentApproval::Missing),
    }
}

pub(crate) fn status_in(root: &Path, name: &str, spec: &Value,
    key: Option<&super::interactive::ContextKey>) -> String {
    let prefix = format!("workspace MCP server {name}");
    match proposal(root, name, spec) {
        Err(error) => format!("{prefix}: rejected launch form: {error}"),
        Ok((proposal, _)) => match store::Store::open(false).and_then(|store| {
            approval_for(store.as_ref(), &proposal, key)
        }) {
            Ok(PersistentApproval::Active(record)) => format!(
                "{prefix}: approved ({}, expires {}, sha256 {})",
                record.scope.kind(), record.expires_unix, proposal.binding_sha256
            ),
            Ok(status) => {
                let state = if matches!(status, PersistentApproval::Expired) {
                    "expired"
                } else {
                    "unapproved"
                };
                format!(
                    "{prefix}: {state} (sha256 {}); run: {}",
                    proposal.binding_sha256,
                    approve_command(root, name)
                )
            }
            Err(error) => format!("{prefix}: approval state unavailable: {error}"),
        },
    }
}

fn approve_command(root: &Path, name: &str) -> String {
    let root = quoted_path(root);
    if name.starts_with('-') {
        format!("hrns approvals approve --root {root} -- mcp {name}")
    } else {
        format!("hrns approvals approve mcp {name} --root {root}")
    }
}

fn quoted_path(root: &Path) -> String {
    format!("'{}'", root.to_string_lossy().replace('\'', "'\\''"))
}
