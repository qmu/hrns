//! Parent-only credentialed HTTPS actions. No credential values enter Lua or child config.
use crate::{
    confined::Confined,
    controller::{encode_form_component as encode, json::parse},
    error::{Context, Result},
    workspace::Workspace,
};
mod command;
#[cfg(test)]
#[path = "secret_broker/tests.rs"]
mod command_tests;

use serde_json::{Value, json};
use sha2::{Digest, Sha256};
use std::{
    cell::RefCell,
    collections::{BTreeMap, BTreeSet},
    io::Read,
    path::{Path, PathBuf},
    rc::Rc,
    sync::atomic::Ordering,
    time::{Duration, Instant},
};
use ureq::{
    http::{Request, Uri},
    tls::{ClientCert, PemItem, RootCerts, TlsConfig},
};

const RESPONSE_LIMIT: usize = 1024 * 1024;
const SECRET_LIMIT: usize = 16384;
const MAX_SENSITIVE: usize = 256;
#[path = "action_observations.rs"]
mod observations;
#[path = "pipeline_s3.rs"]
mod pipeline_s3;

// Only digest-only read_back may consume more than the ordinary response bound.
const DIGEST_LIMIT: usize = 16 * 1024 * 1024;
const DIGEST_BUFFER: usize = 64 * 1024;

fn stream_digest(
    mut reader: impl Read,
    sensitive: &BTreeSet<String>,
    cancelled: impl Fn() -> bool,
) -> Result<(usize, String)> {
    // KMP state detects credentials across arbitrary short reads without retaining
    // response bytes. Patterns (including encoded variants) stay parent-only.
    let mut patterns = Vec::new();
    for secret in sensitive.iter().filter(|s| !s.is_empty()) {
        let bytes = secret.as_bytes();
        let mut prefix = vec![0; bytes.len()];
        let mut matched = 0;
        for i in 1..bytes.len() {
            while matched > 0 && bytes[i] != bytes[matched] {
                matched = prefix[matched - 1];
            }
            if bytes[i] == bytes[matched] {
                matched += 1;
            }
            prefix[i] = matched;
        }
        patterns.push((bytes, prefix, 0usize));
    }
    let mut buffer = [0u8; DIGEST_BUFFER];
    let mut total = 0;
    let mut hash = Sha256::new();
    loop {
        if cancelled() {
            bail!("cancelled during HTTPS read-back; outcome unknown; not retried");
        }
        // At the exact cap, probe just one byte to distinguish EOF from overflow.
        let capacity = buffer.len().min(DIGEST_LIMIT - total + 1);
        let n = reader
            .read(&mut buffer[..capacity])
            .map_err(TransportFailure::read_error)?;
        if cancelled() {
            bail!("cancelled during HTTPS read-back; outcome unknown; not retried");
        }
        if n == 0 {
            break;
        }
        if n > DIGEST_LIMIT - total {
            bail!("HTTPS read-back exceeds 16 MiB; outcome unknown; not retried");
        }
        for (secret, prefix, matched) in &mut patterns {
            for &byte in &buffer[..n] {
                while *matched > 0 && byte != secret[*matched] {
                    *matched = prefix[*matched - 1];
                }
                if byte == secret[*matched] {
                    *matched += 1;
                }
                if *matched == secret.len() {
                    bail!("remote artifact contains a credential; digest not returned");
                }
            }
        }
        hash.update(&buffer[..n]);
        total += n;
    }
    Ok((total, format!("{:x}", hash.finalize())))
}

#[derive(Debug)]
struct TransportFailure {
    timed_out: bool,
}
impl TransportFailure {
    fn read_error(error: std::io::Error) -> Self {
        Self { timed_out: error.kind() == std::io::ErrorKind::TimedOut
            || error.get_ref().and_then(|e| e.downcast_ref::<ureq::Error>())
                .is_some_and(|e| matches!(e, ureq::Error::Timeout(_))) }
    }
}
impl std::fmt::Display for TransportFailure {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(
            f,
            "HTTPS {}; outcome unknown; not retried",
            if self.timed_out {
                "timed out"
            } else {
                "transport failed"
            }
        )
    }
}
impl std::error::Error for TransportFailure {}

pub(crate) struct BrowserFetchPolicy<'a> {
    pub allow_placeholders: bool,
    pub recover: bool,
    /// While the model operates the page, a failed GET of a document is shown as the
    /// browser's error page instead of ending the run, and pages up to 4 MiB load.
    pub model_page: bool,
    pub resource_type: &'a Value,
}

#[derive(Debug)]
pub(crate) enum BrowserFetch {
    Response(Value, Vec<u8>),
    Blocked(String),
    Failed,
}

fn recover_browser_fetch(method: &Value, resource_type: &Value) -> bool {
    matches!(method.as_str(), Some("GET" | "HEAD"))
        && resource_type.as_str().is_some_and(|kind| kind != "Document")
}

fn browser_origin_rejection(
    url: &Value, can_fail: bool, allowed: impl FnOnce(&str) -> bool,
) -> Result<Option<BrowserFetch>> {
    let target = (|| {
        let url = url.as_str().context("URL required")?;
        let (scheme, rest) = url.split_once("://").context("invalid HTTPS URL")?;
        if !matches!(scheme, "http" | "https") {
            bail!("HTTPS required");
        }
        // Inspect the origin independently of path/query validation. The full
        // URL still goes through the strict broker checks if the origin matches.
        let authority = rest.split(['/', '?', '#']).next().unwrap_or("");
        let authority = authority.rsplit('@').next().unwrap_or("");
        parse_origin(&format!("{scheme}://{authority}"), scheme)
    })();
    match target {
        Ok(target) if !allowed(&target) => Ok(Some(BrowserFetch::Blocked(target))),
        Ok(_) => Ok(None),
        Err(_) if can_fail => Ok(Some(BrowserFetch::Failed)),
        Err(error) => Err(error),
    }
}

// These failures stop the parent operation even for a recoverable browser request.
#[derive(Debug)]
struct BrokerGuardFailure(Box<dyn std::error::Error + Send + Sync>);

impl std::fmt::Display for BrokerGuardFailure {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        std::fmt::Display::fmt(&self.0, f)
    }
}
impl std::error::Error for BrokerGuardFailure {}

fn browser_fetch_error_is_recoverable(
    error: &(dyn std::error::Error + 'static), before: Option<u64>,
    after: Option<u64>, current: &Value,
) -> bool {
    if error.is::<TransportFailure>() {
        // A GET can invoke OAuth or a configured login. Preserve any
        // unknown write there with the same strictness as a direct POST.
        current["sequence"].as_u64() != before
            && matches!(current["method"].as_str(), Some("GET" | "HEAD"))
    } else {
        !error.is::<BrokerGuardFailure>() && before == after
    }
}

fn refuses_browser_placeholders(input: &Value, allowed: bool) -> Result<()> {
    if !allowed && input.to_string().contains("{{") {
        bail!("secret placeholders are permitted only during browser login steps");
    }
    Ok(())
}

#[derive(Debug)]
struct CommandTimeout(String);

impl std::fmt::Display for CommandTimeout {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(f, "secret {}: timed out", self.0)
    }
}

impl std::error::Error for CommandTimeout {}

fn fields(value: &Value, allowed: &[&str]) -> Result<()> {
    let object = value.as_object().context("expected broker object")?;
    if object.keys().any(|k| !allowed.contains(&k.as_str())) {
        bail!("unsupported broker field");
    }
    Ok(())
}
fn name(value: &str) -> bool {
    !value.is_empty()
        && value.len() <= 64
        && value
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || b == b'_')
}
fn origin(url: &str) -> Result<String> {
    if url.len() > 4096 || url.contains(['{', '}', '#', '@', '\\']) {
        bail!("invalid HTTPS URL");
    }
    let origin = parse_origin(url, "https")?;
    if origin.len() > 320 {
        bail!("HTTPS authority exceeds bound");
    }
    Ok(origin)
}

fn parse_origin(url: &str, scheme: &str) -> Result<String> {
    let uri: Uri = url.parse().map_err(|_| crate::err!("invalid HTTPS URL"))?;
    if uri.scheme_str() != Some(scheme) || uri.host().is_none() {
        bail!("HTTPS required");
    }
    let authority = uri.authority().context("URL authority required")?.as_str();
    let suffix = if authority.starts_with('[') {
        authority
            .split_once(']')
            .context("invalid IPv6 authority")?
            .1
    } else {
        authority.find(':').map(|i| &authority[i..]).unwrap_or("")
    };
    if !suffix.is_empty()
        && suffix
            .strip_prefix(':')
            .and_then(|s| s.parse::<u16>().ok())
            .is_none_or(|p| p == 0)
    {
        bail!("invalid HTTPS port");
    }
    Ok(format!("{scheme}://{}", authority.to_ascii_lowercase()))
}
pub(crate) fn private_bytes(path: &Path, root: &Path, limit: usize) -> Result<Vec<u8>> {
    if !path.is_absolute() {
        bail!("broker private paths must be absolute");
    }
    let directory = path
        .parent()
        .filter(|p| !p.as_os_str().is_empty())
        .unwrap_or(Path::new("."))
        .canonicalize()?;
    if directory.starts_with(root) {
        bail!("broker policy and secrets must be outside workspace");
    }
    let directory = Confined::open(&directory)?;
    let leaf = path
        .file_name()
        .and_then(|s| s.to_str())
        .context("invalid private filename")?;
    let mut bytes = Vec::new();
    directory
        .private_file(leaf, libc::O_RDONLY)?
        .take(limit as u64 + 1)
        .read_to_end(&mut bytes)?;
    if bytes.len() > limit {
        bail!("broker private file exceeds bound");
    }
    Ok(bytes)
}
fn form_decode(value: &str) -> Result<String> {
    let mut out = Vec::new();
    let bytes = value.as_bytes();
    let mut i = 0;
    while i < bytes.len() {
        match bytes[i] {
            b'+' => out.push(b' '),
            b'%' => {
                let pair = bytes
                    .get(i + 1..i + 3)
                    .context("invalid browser form encoding")?;
                let text = std::str::from_utf8(pair).context("invalid browser form encoding")?;
                out.push(u8::from_str_radix(text, 16).context("invalid browser form encoding")?);
                i += 2;
            }
            b => out.push(b),
        }
        i += 1;
    }
    String::from_utf8(out).context("browser form must be UTF-8")
}

struct RefreshAuth {
    url: String,
    agent: ureq::Agent,
    form: Vec<u8>,
    client_id: String,
    client_secret: Option<String>,
    refresh_token: String,
    seed_digest: String,
    store: Option<crate::controller::store::Store>,
    rotation_blocked: bool,
    cached: Option<(String, Instant)>,
    quota_project: Option<String>,
}

fn oauth_form(client_id: &str, client_secret: Option<&str>, refresh_token: &str) -> Result<Vec<u8>> {
    let mut form = format!("grant_type=refresh_token&client_id={}&refresh_token={}",
        encode(client_id), encode(refresh_token));
    if let Some(secret) = client_secret {
        form.push_str(&format!("&client_secret={}", encode(secret)));
    }
    if form.len() > 65536 { bail!("OAuth refresh form exceeds bound"); }
    Ok(form.into_bytes())
}

fn stored_refresh(store: &crate::controller::store::Store, seed: &str) -> Result<(String, String)> {
    let digest = format!("{:x}", Sha256::digest(seed.as_bytes()));
    let record = store.load("refresh.json")?;
    if let Some(record) = &record {
        if record.as_object().is_none_or(|object| object.len() != 3)
            || record["version"] != 1
            || record["seed_sha256"].as_str().is_none_or(|value| value.len()!=64 ||
                !value.bytes().all(|byte|byte.is_ascii_digit() || (b'a'..=b'f').contains(&byte))) {
            bail!("invalid saved OAuth refresh credential");
        }
        let token = record["refresh_token"].as_str().context("invalid saved OAuth refresh credential")?;
        if token.is_empty() || token.len() > 8192 || !token.bytes().all(|byte| (33..=126).contains(&byte)) {
            bail!("invalid saved OAuth refresh credential");
        }
        if record["seed_sha256"] == digest { return Ok((token.to_owned(), digest)); }
    }
    store.save("refresh.json", &json!({"version":1,"seed_sha256":digest,"refresh_token":seed}))?;
    Ok((seed.to_owned(), digest))
}
fn parse_client_cert(bytes: &[u8]) -> Result<ClientCert> {
    let mut chain = Vec::new();
    let mut key_material = None;
    for item in ureq::tls::parse_pem(bytes) {
        match item.map_err(|_| crate::err!("invalid client certificate PEM"))? {
            PemItem::Certificate(cert) => chain.push(cert),
            PemItem::PrivateKey(key) => {
                if key_material.replace(key).is_some() {
                    bail!("multiple client keys");
                }
            }
            _ => bail!("unsupported client PEM item"),
        }
    }
    if chain.is_empty() || chain.len() > 8 {
        bail!("client certificate chain required");
    }
    Ok(ClientCert::new_with_certs(
        &chain,
        key_material.context("client key required")?,
    ))
}

fn https_agent(tls: TlsConfig) -> ureq::Agent {
    ureq::Agent::config_builder()
        .tls_config(tls)
        .https_only(true)
        .proxy(None)
        .max_redirects(0)
        .http_status_as_error(false)
        .max_idle_connections(0)
        .max_response_header_size(16384)
        .timeout_global(Some(Duration::from_secs(30)))
        .build()
        .new_agent()
}

struct Action {
    description: String,
    allowed: BTreeSet<String>,
    agents: BTreeMap<String, ureq::Agent>,
    certificate: Option<String>,
    pending_tls: Option<TlsConfig>,
    login: Option<Value>,
    reauth_retry_posts: BTreeSet<String>,
    s3: Option<crate::s3_signing::Credentials>,
    oauth: Option<RefreshAuth>,
}
#[derive(Default)]
pub(crate) struct CommandCache {
    policy: Option<(PathBuf, String)>,
    fetched: BTreeMap<String, (String, Option<ClientCert>)>,
}

pub(crate) type SharedCommandCache = Rc<RefCell<CommandCache>>;

pub struct Broker {
    delegation: Option<Value>,
    observations: Value,
    policy_fingerprint: String,
    secrets: BTreeMap<String, String>,
    command_secrets: BTreeMap<String, command::Source>,
    command_certificates: BTreeMap<String, ClientCert>,
    command_cache: Option<SharedCommandCache>,
    root: PathBuf,
    sensitive: BTreeSet<String>,
    /// Bound on one HTTPS response body; raised only while a model operates a page.
    response_limit: usize,
    actions: BTreeMap<String, Action>,
    journal: Confined,
    record: Value,
}
fn ensure_action_identity(record:&mut Value) -> Result<bool> {
    if let Some(id)=record.get("journal_id") {
        if !id.as_str().is_some_and(|value|value.len()==32 && value.bytes().all(|byte|
            byte.is_ascii_digit() || (b'a'..=b'f').contains(&byte))) {bail!("invalid action journal identity");}
        return Ok(false);
    }
    let mut bytes=[0u8;16];
    getrandom::getrandom(&mut bytes).map_err(|error|crate::err!("action identity randomness failed: {error}"))?;
    record["journal_id"]=json!(bytes.iter().map(|byte|format!("{byte:02x}")).collect::<String>());
    Ok(true)
}

fn validate_unknown_history(record:&Value) -> Result<()> {
    if record["unknown_operations"].is_null() {return Ok(());}
    let rows=record["unknown_operations"].as_array().context("invalid unknown action history")?;
    if rows.len()>32 {bail!("unknown action history exceeds bound");}
    let mut previous=0;
    for row in rows {
        let sequence=row["sequence"].as_u64().context("invalid unknown action sequence")?;
        if sequence<=previous || sequence>record["sequence"].as_u64().unwrap_or(0)
            || row["outcome"]!="unknown" || row["automatic_replay"]!=false
            || !row["action"].as_str().is_some_and(name)
            || !row["method"].as_str().is_some_and(|value|!value.is_empty() && value.len()<=16
                && value.bytes().all(|byte|byte.is_ascii_uppercase())) {
            bail!("invalid unknown action receipt");
        }
        previous=sequence;
    }
    Ok(())
}

fn retain_unknown(record:&mut Value) -> Result<bool> {
    if record["current"]["outcome"]!="unknown" {return Ok(false);}
    let current=record["current"].clone();
    let sequence=current["sequence"].as_u64().context("unknown action sequence missing")?;
    if record["unknown_operations"].is_null() {record["unknown_operations"]=json!([]);}
    let history=record["unknown_operations"].as_array_mut().context("invalid unknown action history")?;
    if history.len()>32 {bail!("unknown action history exceeds bound");}
    if history.iter().any(|row|row["sequence"]==sequence) {return Ok(false);}
    if history.len()==32 {bail!("unknown action history full; unresolved operations preserved");}
    history.push(json!({"sequence":sequence,"action":current["action"],"method":current["method"],
        "phase":current["phase"],"outcome":"unknown","automatic_replay":false}));
    record["last_unknown"]=current;
    Ok(true)
}

// Separate from the compact unknown-operation schema: legacy summaries without
// a retained delegation have no inferred/backfilled invocation identity.
fn delegation_ids(value: &Value) -> Result<(&str, &str)> {
    fields(value, &["kind","task_id","invocation_id"])?;
    if !matches!(value["kind"].as_str(),Some("native_delegation_observation_v1"|"native_pipeline_effect_v1")) {bail!("invalid delegation context");}
    let id=|key:&str| value[key].as_str().filter(|s|!s.is_empty() && s.len()<=64
        && crate::storage::valid_name(s)).context("invalid delegation identifier");
    Ok((id("task_id")?,id("invocation_id")?))
}
fn validate_unknown_delegations(record: &Value) -> Result<()> {
    if record["unknown_delegations"].is_null() {return Ok(());}
    let rows=record["unknown_delegations"].as_array().context("invalid unknown delegation history")?;
    if rows.len()>32 {bail!("unknown delegation history exceeds bound");}
    let mut previous=0;
    for row in rows {
        fields(row,&["sequence","task_id","invocation_id"])?;
        let sequence=row["sequence"].as_u64().context("invalid unknown delegation sequence")?;
        if sequence<=previous || !record["unknown_operations"].as_array().is_some_and(|history|
            history.iter().any(|entry|entry["sequence"]==sequence)) {
            bail!("unknown delegation has no unique retained operation");
        }
        delegation_ids(&json!({"kind":"native_delegation_observation_v1",
            "task_id":row["task_id"],"invocation_id":row["invocation_id"]}))?;
        previous=sequence;
    }
    Ok(())
}
fn retain_unknown_delegation(record: &mut Value) -> Result<bool> {
    let current=&record["current"];
    if current["outcome"]!="unknown" || current["delegation"].is_null() {return Ok(false);}
    let (task,invocation)=delegation_ids(&current["delegation"])?;
    let row=json!({"sequence":current["sequence"],"task_id":task,"invocation_id":invocation});
    if record["unknown_delegations"].is_null() {record["unknown_delegations"]=json!([]);}
    let rows=record["unknown_delegations"].as_array_mut().context("invalid unknown delegation history")?;
    if let Some(existing)=rows.iter().find(|entry|entry["sequence"]==row["sequence"]) {
        if existing!=&row {bail!("conflicting unknown delegation identity");}
        return Ok(false);
    }
    if rows.len()>=32 {bail!("unknown delegation history full; unresolved identities preserved");}
    rows.push(row);
    validate_unknown_delegations(record)?;
    Ok(true)
}

fn validate_write_intents(record: &Value) -> Result<()> {
    if record["write_intents"].is_null() {return Ok(());}
    let rows=record["write_intents"].as_array().context("invalid retained write intents")?;
    if rows.len()>32 {bail!("retained write intents exceed bound");}
    let mut previous=0;
    for row in rows {
        fields(row,&["sequence","action","write_intent","delegation"])?;
        let sequence=row["sequence"].as_u64().context("invalid write intent sequence")?;
        if sequence<=previous || sequence>record["sequence"].as_u64().unwrap_or(0)
            || !row["action"].as_str().is_some_and(name) {bail!("invalid write intent identity");}
        let intent=&row["write_intent"];
        fields(intent,&["kind","target_sha256","payload_sha256","payload_bytes"])?;
        if intent["kind"]!="s3_conditional_create_v1"
            || intent["payload_bytes"].as_u64().is_none_or(|n|n>16*RESPONSE_LIMIT as u64)
            || ["target_sha256","payload_sha256"].iter().any(|key|
                !intent[*key].as_str().is_some_and(|s|s.len()==64 && s.bytes().all(|b|
                    b.is_ascii_digit() || (b'a'..=b'f').contains(&b)))) {
            bail!("invalid retained conditional-write intent");
        }
        if !row["delegation"].is_null() {delegation_ids(&row["delegation"])?;}
        previous=sequence;
    }
    Ok(())
}
fn retain_write_intents(record: &mut Value) -> Result<bool> {
    validate_write_intents(record)?;
    let mut rows=record["write_intents"].as_array().cloned().unwrap_or_default();
    let mut changed=false;
    for source in [&record["last_unknown"],&record["current"]] {
        if source["write_intent"].is_null() {continue;}
        let row=json!({"sequence":source["sequence"],"action":source["action"],
            "write_intent":source["write_intent"],"delegation":source["delegation"]});
        if let Some(existing)=rows.iter().find(|old|old["sequence"]==row["sequence"]) {
            if existing!=&row {bail!("conflicting retained write intent");}
        } else {
            if rows.len()>=32 {bail!("retained write intents full; no intent evicted");}
            rows.push(row);changed=true;
        }
    }
    if changed {
        rows.sort_by_key(|row|row["sequence"].as_u64().unwrap_or(0));
        let mut candidate=record.clone();candidate["write_intents"]=json!(rows);
        validate_write_intents(&candidate)?;
        if serde_json::to_vec(&candidate)?.len()>8192 {bail!("native action journal exceeds bound; write intents preserved");}
        *record=candidate;
    }
    Ok(changed)
}

impl Broker {
    pub fn policy_fingerprint(&self) -> &str { &self.policy_fingerprint }
    pub(crate) fn action_receipt(&self) -> (Option<u64>, Option<&str>, Option<u64>) {
        let current = &self.record["current"];
        (current["sequence"].as_u64(), current["outcome"].as_str(),
            current["http_status"].as_u64())
    }
    pub fn load(path: &Path, root: &Path) -> Result<Self> {
        let config = parse(&private_bytes(path, root, 65536)?)?;
        fields(&config, &["version", "secrets", "actions"])?;
        if config["version"] != 1 {
            bail!("secret broker version 1 required");
        }
        let entries = config["secrets"]
            .as_object()
            .context("secrets must be an object")?;
        if entries.len() > 32 {
            bail!("at most 32 secrets");
        }
        let mut secrets = BTreeMap::new();
        let mut certificates = BTreeMap::new();
        let mut command_secrets = BTreeMap::new();
        for (key, entry) in entries {
            if !name(key) {
                bail!("invalid secret name");
            }
            if entry.get("command").is_some() {
                fields(entry, &["file", "command", "kind", "timeout_secs", "env"])?;
                if entry.get("file").is_some() {
                    bail!("secret {key}: file and command are exclusive");
                }
                let source = command::Source::parse(entry, root)
                    .map_err(|reason| crate::err!("secret {key}: {reason}"))?;
                command_secrets.insert(key.clone(), source);
                continue;
            }
            fields(entry, &["file", "kind"])?;
            let path = PathBuf::from(entry["file"].as_str().context("secret file required")?);
            if !path.is_absolute() {
                bail!("secret files must be absolute paths");
            }
            let bytes = private_bytes(&path, root, SECRET_LIMIT)?;
            match entry.get("kind").and_then(Value::as_str).unwrap_or("value") {
                "value" => {
                    let value = String::from_utf8(bytes)
                        .map_err(|_| crate::err!("secret must be UTF-8"))?
                        .trim()
                        .to_owned();
                    if value.is_empty() {
                        bail!("empty secret");
                    }
                    secrets.insert(key.clone(), value);
                }
                "client_cert" => {
                    certificates.insert(key.clone(), parse_client_cert(&bytes)?);
                }
                _ => bail!("unknown secret kind"),
            }
        }
        let journal = Confined::private_state(root)?;
        let mut record = match journal.private_file("native-actions.record", libc::O_RDONLY) {
            Ok(file) => {
                let mut bytes = Vec::new();
                file.take(8193).read_to_end(&mut bytes)?;
                if bytes.len() > 8192 {
                    bail!("native action journal exceeds bound");
                }
                let record = parse(&bytes)?;
                if record["version"] != 1 || !record["sequence"].is_u64() {
                    bail!("invalid native action journal");
                }
                record
            }
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => json!({"version":1,"sequence":0}),
            Err(e) => return Err(e.into()),
        };
        validate_unknown_history(&record)?;
        validate_unknown_delegations(&record)?;
        let writes_retained=retain_write_intents(&mut record)?;
        let identity_created=ensure_action_identity(&mut record)?;
        let observations=observations::load(&journal,&record)?;
        if record["current"]["outcome"] == "unknown" {
            record["last_unknown"] = record["current"].clone();
        }
        let mut broker = Self {
            delegation: None,
            observations,
            policy_fingerprint: format!("{:x}",Sha256::digest(serde_json::to_vec(&config)?)),
            secrets,
            command_secrets,
            command_certificates: BTreeMap::new(),
            command_cache: None,
            root: root.to_owned(),
            sensitive: BTreeSet::new(),
            response_limit: RESPONSE_LIMIT,
            actions: BTreeMap::new(),
            journal,
            record,
        };
        for value in broker.secrets.values().cloned().collect::<Vec<_>>() {
            broker.remember(&value)?;
        }
        let actions = config["actions"]
            .as_object()
            .context("actions must be an object")?;
        if actions.is_empty() || actions.len() > 16 {
            bail!("one to sixteen actions required");
        }
        for (key, entry) in actions {
            if !name(key) {
                bail!("invalid action name");
            }
            fields(
                entry,
                &[
                    "origins",
                    "secrets",
                    "client_cert",
                    "ca",
                    "login",
                    "reauth_retry_posts",
                    "description",
                    "s3",
                    "oauth",
                ],
            )?;
            let description = entry
                .get("description")
                .map(|v| v.as_str().context("action description must be text"))
                .transpose()?
                .unwrap_or("");
            if description.len() > 512 {
                bail!("action description exceeds 512 bytes");
            }
            let allowed = entry["secrets"]
                .as_array()
                .context("action secrets list required")?
                .iter()
                .map(|v| {
                    v.as_str()
                        .map(str::to_owned)
                        .context("secret name required")
                })
                .collect::<Result<BTreeSet<_>>>()?;
            if allowed
                .iter()
                .any(|n| !broker.secrets.contains_key(n) && !certificates.contains_key(n)
                    && !broker.command_secrets.contains_key(n))
            {
                bail!("unknown action secret");
            }
            let certificate = entry
                .get("client_cert")
                .map(|v| {
                    v.as_str()
                        .map(str::to_owned)
                        .context("client certificate name required")
                })
                .transpose()?;
            let mut tls = TlsConfig::builder();
            let mut pending_certificate = false;
            if let Some(cert) = &certificate {
                if !allowed.contains(cert) {
                    bail!("client certificate not granted to action");
                }
                if let Some(certificate) = certificates.get(cert) {
                    tls = tls.client_cert(Some(certificate.clone()));
                } else if broker.command_secrets.get(cert).is_some_and(|source| source.certificate) {
                    pending_certificate = true;
                } else {
                    bail!("unknown client certificate");
                }
            }
            if let Some(ca) = entry.get("ca") {
                let path = Path::new(ca.as_str().context("CA path required")?);
                let bytes = private_bytes(path, root, 65536)?;
                let mut roots = Vec::new();
                for item in ureq::tls::parse_pem(&bytes) {
                    match item.map_err(|_| crate::err!("invalid CA PEM"))? {
                        PemItem::Certificate(cert) => roots.push(cert),
                        _ => bail!("CA file must contain only certificates"),
                    }
                }
                if roots.is_empty() || roots.len() > 8 {
                    bail!("one to eight CA certificates required");
                }
                tls = tls.root_certs(RootCerts::Specific(roots.into()));
            }
            let tls = tls.build();
            let origins = entry["origins"]
                .as_array()
                .context("action origins required")?;
            if origins.is_empty() || origins.len() > 4 {
                bail!("one to four origins per action");
            }
            let mut agents = BTreeMap::new();
            for value in origins {
                let url = value.as_str().context("origin must be text")?;
                let canonical = origin(url)?;
                if canonical != url {
                    bail!("origins must be canonical HTTPS scheme/host/port without a path");
                }
                agents.insert(canonical, https_agent(tls.clone()));
            }
            let login = entry.get("login").cloned();
            if let Some(login) = &login {
                fields(login, &["url", "method", "headers", "form", "body"])?;
                let endpoint = login["url"].as_str().context("login URL required")?;
                if !agents.contains_key(&origin(endpoint)?) {
                    bail!("login origin not allowed");
                }
                if login["method"] != "POST" {
                    bail!("login requires explicit POST");
                }
            }
            let mut reauth_retry_posts = BTreeSet::new();
            if let Some(urls)=entry.get("reauth_retry_posts") {
                let urls=urls.as_array().context("reauth retry posts must be an array")?;
                if urls.len()>8 || login.is_none() { bail!("reauth retry posts require a configured login and at most eight URLs"); }
                for url in urls {
                    let url=url.as_str().context("reauth retry POST URL must be text")?;
                    if url.len()>2048 || !agents.contains_key(&origin(url)?)
                        || login.as_ref().is_some_and(|login|login["url"]==url)
                        || !reauth_retry_posts.insert(url.to_owned()) {
                        bail!("invalid or duplicate reauth retry POST URL");
                    }
                }
            }
            let s3 = if let Some(config) = entry.get("s3") {
                fields(config, &["region", "access_key", "secret_key", "session_token"])?;
                if login.is_some() {
                    bail!("S3 signing cannot be combined with automatic login");
                }
                let credential = |field: &str| -> Result<String> {
                    let name = config[field].as_str().context("S3 credential secret name required")?;
                    if allowed.contains(name) {
                        bail!("S3 signing credentials cannot be action placeholders");
                    }
                    if broker.command_secrets.contains_key(name) {
                        bail!("S3 signing credentials require file secrets");
                    }
                    broker.secrets.get(name).cloned().context("unknown S3 credential secret")
                };
                let signing = crate::s3_signing::Credentials {
                    region: config["region"].as_str().context("S3 region required")?.to_owned(),
                    access_key: credential("access_key")?, secret_key: credential("secret_key")?,
                    session_token: config.get("session_token").map(|_| credential("session_token")).transpose()?,
                };
                signing.validate()?;
                Some(signing)
            } else { None };
            let oauth = if let Some(config) = entry.get("oauth") {
                fields(config, &["token_url", "client_id", "client_secret", "refresh_token", "refresh_store", "quota_project"])?;
                if login.is_some() || s3.is_some() {
                    bail!("OAuth refresh cannot be combined with login or S3 signing");
                }
                let credential = |field: &str| -> Result<String> {
                    let name = config[field].as_str().context("OAuth credential secret name required")?;
                    if allowed.contains(name) {
                        bail!("OAuth refresh credentials cannot be action placeholders");
                    }
                    if broker.command_secrets.contains_key(name) {
                        bail!("OAuth refresh credentials require file secrets");
                    }
                    broker.secrets.get(name).cloned().context("unknown OAuth credential secret")
                };
                let url = config.get("token_url").map(|v| v.as_str().context("OAuth token URL must be text"))
                    .transpose()?.unwrap_or("https://oauth2.googleapis.com/token").to_owned();
                origin(&url)?;
                let seed = credential("refresh_token")?;
                let client_id = credential("client_id")?;
                let client_secret = config.get("client_secret").map(|_| credential("client_secret")).transpose()?;
                let store = config.get("refresh_store").map(|value| -> Result<_> {
                    let path = Path::new(value.as_str().context("OAuth refresh store path required")?);
                    if !path.is_absolute() { bail!("OAuth refresh store must be absolute"); }
                    let path = path.canonicalize()?;
                    if path.starts_with(root) { bail!("OAuth refresh store must be outside workspace"); }
                    crate::controller::store::Store::open(&path)
                }).transpose()?;
                let (refresh_token, seed_digest) = if let Some(store) = &store {
                    stored_refresh(store, &seed)?
                } else { (seed.clone(), format!("{:x}",Sha256::digest(seed.as_bytes()))) };
                broker.remember(&refresh_token)?;
                let form = oauth_form(&client_id, client_secret.as_deref(), &refresh_token)?;
                let agent = https_agent(tls.clone());
                let rotation_blocked = ["oauth_rotation_blocked", "oauth_refresh_pending"]
                    .iter().any(|field| broker.record[*field][key].as_str() == Some(seed_digest.as_str()));
                // Google user credentials need an explicit billing/quota project for some APIs.
                let quota_project = config.get("quota_project").map(|v| -> Result<String> {
                    let v = v.as_str().context("OAuth quota project must be text")?;
                    if v.is_empty() || v.len() > 64 || !v.bytes().all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b == b'-') {
                        bail!("invalid OAuth quota project");
                    }
                    Ok(v.to_owned())
                }).transpose()?;
                Some(RefreshAuth { url, agent, form, client_id, client_secret, refresh_token,
                    seed_digest, store, rotation_blocked, cached: None, quota_project })
            } else { None };
            broker.actions.insert(
                key.clone(),
                Action {
                    description: description.to_owned(),
                    allowed,
                    agents,
                    certificate,
                    pending_tls: pending_certificate.then_some(tls),
                    login,
                    reauth_retry_posts,
                    s3,
                    oauth,
                },
            );
        }
        if writes_retained || identity_created {broker.checkpoint()?;}
        Ok(broker)
    }
    pub(crate) fn with_command_cache(mut self, cache: SharedCommandCache) -> Result<Self> {
        {
            let mut cache = cache.borrow_mut();
            let policy = (self.root.clone(), self.policy_fingerprint.clone());
            if cache.policy.as_ref() != Some(&policy) {
                *cache = CommandCache { policy: Some(policy), ..CommandCache::default() };
            }
            for (name, (value, certificate)) in &cache.fetched {
                self.remember(value)?;
                if let Some(certificate) = certificate {
                    self.command_certificates.insert(name.clone(), certificate.clone());
                } else {
                    self.secrets.insert(name.clone(), value.clone());
                }
            }
        }
        self.command_cache = Some(cache);
        Ok(self)
    }

    pub fn recovery(&self) -> Option<Value> {
        self.record.get("last_unknown").filter(|v| !v.is_null()).map(|v|
            json!({"journal_id":self.record["journal_id"],"last_unknown":v,"unknown_operations":self.record["unknown_operations"],"unknown_delegations":self.record["unknown_delegations"],"automatic_replay":false,"instruction":"An earlier HTTPS action may have taken effect. Check remote state before repeating it."}))
    }
    pub(crate) fn deployment_identity(&self)->Result<Value> {
        Ok(json!({"version":1,"policy_sha256":self.policy_fingerprint,"catalog":self.catalog()?}))
    }
    pub(crate) fn catalog(&self) -> Result<Value> {
        let actions: Vec<_> = self
            .actions
            .iter()
            .map(|(name, action)| {
                let placeholders: Vec<_> = action
                    .allowed
                    .iter()
                    .filter(|key| self.secrets.contains_key(*key)
                        || self.command_secrets.get(*key).is_some_and(|source| !source.certificate))
                    .collect();
                let mut entry = json!({"name":name,"description":action.description,
                "origins":action.agents.keys().collect::<Vec<_>>(),"placeholders":placeholders,
                "client_cert":action.certificate,"automatic_login":action.login.is_some()});
                if let Some(s3) = &action.s3 {
                    entry["authentication"] = json!("s3_sigv4");
                    entry["region"] = json!(s3.region);
                }
                if action.oauth.is_some() {
                    entry["authentication"] = json!("oauth_refresh");
                }
                entry
            })
            .collect();
        // Descriptions are operator-provided text. Apply the same known-value
        // redaction as responses, without exposing policy paths or login forms.
        let text = self.redact(&serde_json::to_string(&json!({"actions":actions}))?)?;
        Ok(serde_json::from_str(&text)?)
    }
    fn checkpoint(&self) -> Result<()> {
        let save = || -> Result<()> {
            let bytes = serde_json::to_vec(&self.record)?;
            if bytes.len() > 8192 {
                bail!("native action journal exceeds bound");
            }
            self.journal.write_private("native-actions.record", &bytes)
        };
        save().map_err(|error| BrokerGuardFailure(error).into())
    }
    fn remember(&mut self, value: &str) -> Result<()> {
        if value.is_empty() {
            return Ok(());
        }
        let escaped = serde_json::to_string(value)?;
        for variant in [
            value.to_owned(),
            encode(value),
            encode(value).replace("%20", "+"),
            escaped[1..escaped.len() - 1].to_owned(),
        ] {
            self.sensitive.insert(variant);
        }
        if self.sensitive.len() > MAX_SENSITIVE
            || self.sensitive.iter().map(String::len).sum::<usize>() > 1024 * 1024
        {
            return Err(BrokerGuardFailure(crate::err!("sensitive response state exceeds bound")).into());
        }
        Ok(())
    }
    pub(crate) fn has_command_secrets(&self, action: &str) -> bool {
        self.actions.get(action).is_some_and(|action| {
            action.allowed.iter().any(|name| self.command_secrets.contains_key(name))
        })
    }

    pub(crate) fn prepare_action(
        &mut self,
        action_name: &str,
        workspace: &Workspace,
        deadline: Instant,
        check_owner: &dyn Fn() -> Result<()>,
    ) -> Result<()> {
        let action = self.actions.get(action_name).context("unknown action")?;
        let pending: Vec<_> = action.allowed.iter().filter(|name| {
            self.command_secrets.contains_key(*name) && !self.secrets.contains_key(*name)
                && !self.command_certificates.contains_key(*name)
        }).cloned().collect();
        let check = || {
            if workspace.cancelled.load(Ordering::Relaxed) {
                bail!("cancelled");
            }
            check_owner()
        };
        if !pending.is_empty() {
            if workspace.read_only || !workspace.allow_exec {
                return Err(BrokerGuardFailure(crate::err!("credentialed actions require parent execution capability")).into());
            }
            if workspace.commands.get() >= crate::task::MAX_EFFECTS {
                return Err(BrokerGuardFailure(crate::err!("shared command budget exhausted")).into());
            }
        }
        for name in pending {
            let source = &self.command_secrets[&name];
            let bytes = source.fetch(&self.root, deadline, &check).map_err(|reason| {
                if reason.downcast_ref::<std::io::Error>()
                    .is_some_and(|e| e.kind() == std::io::ErrorKind::TimedOut)
                {
                    Box::new(CommandTimeout(name.clone()))
                } else {
                    crate::err!("secret {name}: {reason}")
                }
            })?;
            let certificate = source.certificate.then(|| parse_client_cert(&bytes)).transpose()
                .map_err(|_| crate::err!("secret {name}: invalid client certificate PEM"))?;
            let value = String::from_utf8(bytes)
                .map_err(|_| crate::err!("secret {name}: output must be UTF-8"))?;
            // A failed registration must leave the existing redaction state usable.
            let previous = self.sensitive.clone();
            if self.remember(&value).is_err() {
                self.sensitive = previous;
                return Err(BrokerGuardFailure(crate::err!("secret {name}: sensitive response state exceeds bound")).into());
            }
            if let Some(cache) = &self.command_cache {
                cache.borrow_mut().fetched.insert(name.clone(), (value.clone(), certificate.clone()));
            }
            if let Some(certificate) = certificate {
                self.command_certificates.insert(name, certificate);
            } else {
                self.secrets.insert(name, value);
            }
        }
        let action = self.actions.get_mut(action_name).unwrap();
        if let Some(base) = action.pending_tls.take() {
            let name = action.certificate.as_ref().unwrap();
            let tls = TlsConfig::builder().root_certs(base.root_certs().clone())
                .client_cert(Some(self.command_certificates[name].clone())).build();
            for agent in action.agents.values_mut() {
                *agent = https_agent(tls.clone());
            }
            if let Some(auth) = &mut action.oauth {
                auth.agent = https_agent(tls);
            }
        }
        Ok(())
    }
    fn fill(
        &self,
        input: &str,
        allowed: &BTreeSet<String>,
        used: &mut BTreeSet<String>,
    ) -> Result<String> {
        let mut rest = input;
        let mut out = String::new();
        while let Some(at) = rest.find("{{") {
            out.push_str(&rest[..at]);
            rest = &rest[at + 2..];
            let end = rest.find("}}").context("unterminated secret placeholder")?;
            let key = &rest[..end];
            if !allowed.contains(key) {
                bail!("secret not granted to action");
            }
            out.push_str(
                self.secrets
                    .get(key)
                    .context("placeholder must name a value secret")?,
            );
            used.insert(key.to_owned());
            rest = &rest[end + 2..];
            if out.len() > RESPONSE_LIMIT {
                bail!("expanded request exceeds bound");
            }
        }
        out.push_str(rest);
        if out.len() > RESPONSE_LIMIT {
            bail!("expanded request exceeds bound");
        }
        Ok(out)
    }
    pub(crate) fn redact(&self, value: &str) -> Result<String> {
        let mut out = value.to_owned();
        // Long values first, so a shorter secret cannot reveal a longer suffix.
        let mut secrets: Vec<_> = self.sensitive.iter().collect();
        secrets.sort_by_key(|v| std::cmp::Reverse(v.len()));
        for secret in secrets {
            out = out.replace(secret, "[redacted]");
            if out.len() > 4 * RESPONSE_LIMIT {
                bail!("redacted response exceeds bound");
            }
        }
        if self.contains_secret(out.as_bytes()) {
            bail!("response could not be completely redacted");
        }
        Ok(out)
    }
    fn contains_secret(&self, bytes: &[u8]) -> bool {
        self.sensitive
            .iter()
            .any(|s| bytes.windows(s.len()).any(|w| w == s.as_bytes()))
    }
    fn oauth_token(&mut self, action_name: &str, workspace: &Workspace, deadline: Instant, allow_refresh: bool,
        check_owner:&dyn Fn() -> Result<()>) -> Result<String> {
        if self.sensitive.len() > MAX_SENSITIVE
            || self.sensitive.iter().map(String::len).sum::<usize>() > RESPONSE_LIMIT {
            return Err(BrokerGuardFailure(crate::err!("broker sensitive state exhausted")).into());
        }
        if self.has_command_secrets(action_name)
            && self.actions[action_name].oauth.is_some()
        {
            self.prepare_action(action_name, workspace, deadline, check_owner)?;
        }
        let auth = self.actions.get_mut(action_name).and_then(|a| a.oauth.as_mut()).context("OAuth action required")?;
        if auth.rotation_blocked {
            bail!("OAuth refresh credential needs operator repair; resource request not sent");
        }
        if let Some((token, expires)) = &auth.cached
            && *expires > Instant::now() {
            return Ok(token.clone());
        }
        auth.cached = None;
        if !allow_refresh { bail!("OAuth token unavailable for GET-only read-back; authenticate action before grading"); }
        let (agent, url, form, refresh_token) = (auth.agent.clone(), auth.url.clone(), auth.form.clone(), auth.refresh_token.clone());
        if workspace.cancelled.load(Ordering::Relaxed) { bail!("cancelled before OAuth refresh"); }
        if workspace.commands.get() >= crate::task::MAX_EFFECTS { return Err(BrokerGuardFailure(crate::err!("shared command budget exhausted before OAuth refresh")).into()); }
        let remaining = deadline.checked_duration_since(Instant::now()).context("OAuth refresh deadline exceeded")?;
        workspace.commands.set(workspace.commands.get() + 1);
        let request = Request::builder().method("POST").uri(&url)
            .header("Content-Type", "application/x-www-form-urlencoded").body(form)?;
        let request = agent.configure_request(request).timeout_global(Some(remaining)).build();
        self.preserve_unknown()?;
        self.record["sequence"] = json!(self.record["sequence"].as_u64().unwrap()
            .checked_add(1).context("native action sequence exhausted")?);
        self.record["current"] = json!({"sequence":self.record["sequence"],"action":action_name,
            "origin":origin(&url)?,"method":"POST","phase":"oauth_refresh","outcome":"unknown","automatic_replay":false});
        self.bind_delegation();
        let seed_digest = self.actions.get(action_name).unwrap().oauth.as_ref().unwrap().seed_digest.clone();
        self.record["oauth_refresh_pending"][action_name] = json!(seed_digest);
        self.checkpoint()?;
        if let Err(error)=check_owner() {
            self.record["current"]["outcome"]=json!("not_sent");
            self.record["oauth_refresh_pending"][action_name] = Value::Null;
            self.checkpoint()?;
            return Err(error);
        }
        self.actions.get_mut(action_name).unwrap().oauth.as_mut().unwrap().rotation_blocked = true;
        let started = Instant::now();
        agent.cookie_jar_lock().clear();
        let mut response = agent.run(request).map_err(|error| TransportFailure {
            timed_out: matches!(error, ureq::Error::Timeout(_)),
        })?;
        agent.cookie_jar_lock().clear();
        let status = response.status().as_u16();
        let mut bytes = Vec::new();
        response.body_mut().as_reader().take(32769).read_to_end(&mut bytes)
            .map_err(TransportFailure::read_error)?;
        self.record["current"]["outcome"] = json!("http_response_received");
        self.record["current"]["status"] = json!(status);
        self.checkpoint()?;
        // Never forward token endpoint bodies/headers/errors to children, even
        // malformed responses with previously unknown credential strings.
        if status != 200 { bail!("OAuth refresh returned HTTP {status}; resource request not sent"); }
        if bytes.len() > 32768 { bail!("OAuth refresh response exceeds bound"); }
        let value = parse(&bytes).map_err(|_| crate::err!("invalid OAuth refresh response"))?;
        for field in ["access_token", "refresh_token", "id_token"] {
            if let Some(token) = value[field].as_str().filter(|s| !s.is_empty()) {
                self.remember(token)?;
            }
        }
        let token = value["access_token"].as_str().context("OAuth refresh missing access token")?;
        if token.is_empty() || token.len() > 8192 || !token.bytes().all(|b| (33..=126).contains(&b)) {
            bail!("invalid OAuth access token");
        }
        if !value["token_type"].as_str().is_some_and(|v| v.eq_ignore_ascii_case("Bearer")) {
            bail!("unsupported OAuth token type");
        }
        if let Some(rotated) = value.get("refresh_token")
            && rotated.as_str() != Some(refresh_token.as_str()) {
            let rotated = rotated.as_str().filter(|token| !token.is_empty() && token.len() <= 8192
                && token.bytes().all(|byte| (33..=126).contains(&byte)))
                .context("invalid rotated OAuth refresh credential; resource request not sent")?;
            self.actions.get_mut(action_name).unwrap().oauth.as_mut().unwrap().rotation_blocked = true;
            self.remember(rotated)?;
            let seed_digest = self.actions.get(action_name).unwrap().oauth.as_ref().unwrap().seed_digest.clone();
            self.record["oauth_rotation_blocked"][action_name] = json!(seed_digest);
            self.checkpoint()?;
            let auth = self.actions.get(action_name).unwrap().oauth.as_ref().unwrap();
            let store = auth.store.as_ref().context("OAuth refresh-token rotation requires a persistent credential store; resource request not sent")?;
            let form = oauth_form(&auth.client_id, auth.client_secret.as_deref(), rotated)?;
            store.save("refresh.json", &json!({"version":1,"seed_sha256":auth.seed_digest,
                "refresh_token":rotated})).map_err(|_| crate::err!("OAuth refresh credential persistence failed; resource request not sent"))?;
            let auth = self.actions.get_mut(action_name).unwrap().oauth.as_mut().unwrap();
            auth.refresh_token = rotated.to_owned();
            auth.form = form;
            auth.rotation_blocked = false;
        }
        let lifetime = value["expires_in"].as_u64().filter(|n| (1..=604800).contains(n))
            .context("invalid OAuth token lifetime")?;
        let expires = started + Duration::from_secs(lifetime - (lifetime / 10).min(30));
        if expires <= Instant::now() { bail!("OAuth token expired before use"); }
        self.actions.get_mut(action_name).unwrap().oauth.as_mut().unwrap().cached = Some((token.to_owned(), expires));
        self.record["oauth_rotation_blocked"][action_name] = Value::Null;
        self.record["oauth_refresh_pending"][action_name] = Value::Null;
        self.checkpoint()?;
        self.actions.get_mut(action_name).unwrap().oauth.as_mut().unwrap().rotation_blocked = false;
        Ok(token.to_owned())
    }
    fn request(
        &mut self,
        action_name: &str,
        input: &Value,
        workspace: &Workspace,
        deadline: Instant,
        browser_bytes: Option<&mut Vec<u8>>,
        check_owner:&dyn Fn() -> Result<()>,
    ) -> Result<Value> {
        if self.sensitive.len() > MAX_SENSITIVE
            || self.sensitive.iter().map(String::len).sum::<usize>() > RESPONSE_LIMIT
        {
            return Err(BrokerGuardFailure(crate::err!("broker sensitive state exhausted")).into());
        }
        if workspace.cancelled.load(Ordering::Relaxed) {
            bail!("cancelled before HTTPS action");
        }
        let action = self.actions.get(action_name).context("unknown action")?;
        let conditional_create=input["operation"]=="s3_create";
        if conditional_create && (action.s3.is_none() || action.oauth.is_some()
            || input["method"]!="PUT" || !input["body_file"].is_string()
            || ["body","form","multipart"].iter().any(|key|input.get(*key).is_some())) {
            bail!("s3_create requires a signed file-only PUT without OAuth");
        }
        if let Some(expected)=input.get("expected_body_sha256")
            && (!conditional_create || !expected.as_str().is_some_and(|s|s.len()==64
                && s.bytes().all(|b|b.is_ascii_digit() || (b'a'..=b'f').contains(&b)))) {
            bail!("expected_body_sha256 requires conditional create and a lowercase digest");
        }
        for field in ["save_as", "body_file"] {
            if let Some(path) = input.get(field) {
                let path = path.as_str().context("artifact path must be text")?;
                if path.is_empty()
                    || path.len() > 512
                    || path.bytes().any(|b| b < 32)
                    || Path::new(path)
                        .components()
                        .any(|p| !matches!(p, std::path::Component::Normal(n) if n != ".hrns"))
                {
                    bail!("artifact path must stay inside workspace");
                }
            }
        }
        if let Some(expected) = input.get("expected_sha256") {
            let expected = expected.as_str().context("expected_sha256 must be text")?;
            if expected.len() != 64
                || !expected
                    .bytes()
                    .all(|byte| byte.is_ascii_hexdigit() && !byte.is_ascii_uppercase())
                || input.get("save_as").is_some()
            {
                bail!("expected_sha256 requires 64 lowercase hex bytes and no save_as");
            }
        }
        let url = input["url"].as_str().context("URL required")?;
        if input["operation"]=="s3_read_back" {
            let operation=input["expected_operation"].as_str().context("expected_operation required")?;
            let expected=input["expected_sha256"].as_str().context("expected_sha256 required")?;
            let target_hash=format!("{:x}",Sha256::digest(url.as_bytes()));
            let retained=self.record["write_intents"].as_array().into_iter().flatten().any(|row| {
                row["write_intent"]["kind"]=="s3_conditional_create_v1"
                    && operation==format!("{}:{}",self.record["journal_id"].as_str().unwrap(),row["sequence"])
                    && row["action"]==action_name
                    && row["write_intent"]["target_sha256"]==target_hash
                    && row["write_intent"]["payload_sha256"]==expected
                    && self.delegation.as_ref().is_none_or(|context|row["delegation"]==*context)
            });
            if !retained {bail!("retained conditional-create intent unavailable or differs; outcome unknown");}
        } else if input.get("expected_operation").is_some() {
            bail!("expected_operation requires s3_read_back");
        }
        if conditional_create || input["operation"]=="s3_read_back" {
            let uri:Uri=url.parse().context("invalid object URL")?;
            if uri.query().is_some() || uri.path().is_empty() || uri.path()=="/" {
                bail!("S3 create/read-back requires an object path without query subresources");
            }
        }
        let target = origin(url)?;
        if !action.agents.contains_key(&target) {
            bail!("origin not allowed for action");
        }
        if let Some(cert) = input.get("client_cert")
            && (cert.as_str().is_none() || cert.as_str() != action.certificate.as_deref())
        {
            bail!("client certificate differs from action policy");
        }
        let method = input
            .get("method")
            .map(|v| v.as_str().context("method must be text"))
            .transpose()?
            .unwrap_or("GET");
        if !matches!(method, "GET" | "POST" | "PUT") {
            bail!("unsupported HTTPS method");
        }
        let bodies = ["body", "form", "body_file"]
            .iter()
            .filter(|k| input.get(**k).is_some())
            .count();
        if bodies > 1 || (method == "GET" && bodies != 0) {
            bail!("select one body source for POST or PUT");
        }
        if input.get("multipart").is_some() && input.get("body_file").is_none() {
            bail!("multipart requires body_file");
        }
        self.prepare_action(action_name, workspace, deadline, check_owner)?;
        let action = &self.actions[action_name];
        let agent = action.agents[&target].clone();
        let mut used = BTreeSet::new();
        let mut request = Request::builder().method(method).uri(url);
        let mut header_bytes = 0;
        if let Some(headers) = input.get("headers") {
            let headers = headers.as_object().context("headers must be an object")?;
            if headers.len() > 32 {
                bail!("too many request headers");
            }
            for (name, value) in headers {
                if name.eq_ignore_ascii_case("x-amz-meta-hrns-operation")
                    || (conditional_create && (matches!(name.to_ascii_lowercase().as_str(),"if-none-match"|"if-match"|"x-amz-metadata-directive")
                        || name.to_ascii_lowercase().starts_with("x-amz-copy-"))) {
                    bail!("broker owns conditional-create operation metadata and preconditions");
                }
                if input.get("multipart").is_some() && name.eq_ignore_ascii_case("content-type") {
                    bail!("broker owns multipart Content-Type");
                }
                if matches!(
                    name.to_ascii_lowercase().as_str(),
                    "host"
                        | "cookie"
                        | "content-length"
                        | "transfer-encoding"
                        | "connection"
                        | "proxy-authorization"
                        | "proxy-connection"
                ) {
                    bail!("broker owns transport and cookie headers");
                }
                let value = self.fill(
                    value.as_str().context("header value must be text")?,
                    &action.allowed,
                    &mut used,
                )?;
                header_bytes += name.len() + value.len();
                if header_bytes > 16384 {
                    bail!("expanded headers exceed bound");
                }
                request = request.header(name, value);
            }
        }
        let body = if let Some(form) = input.get("form") {
            let form = form.as_object().context("form must be an object")?;
            if form.len() > 64 {
                bail!("too many form fields");
            }
            request = request.header("Content-Type", "application/x-www-form-urlencoded");
            let mut body = String::new();
            for (key, value) in form {
                if !body.is_empty() {
                    body.push('&');
                }
                body.push_str(&encode(key));
                body.push('=');
                body.push_str(&encode(&self.fill(
                    value.as_str().context("form value must be text")?,
                    &action.allowed,
                    &mut used,
                )?));
                if body.len() > RESPONSE_LIMIT {
                    bail!("expanded form exceeds bound");
                }
            }
            body.into_bytes()
        } else if let Some(file) = input.get("body_file") {
            let bytes = workspace.confined.read_bytes(
                file.as_str().context("body_file must be a relative path")?,
                workspace.file_limit.min(16 * RESPONSE_LIMIT),
            )?;
            if self.contains_secret(&bytes) {
                bail!("upload artifact contains a credential");
            }
            if input.get("expected_body_sha256").is_some()
                && input["expected_body_sha256"]!=format!("{:x}",Sha256::digest(&bytes)) {
                bail!("conditional-create source changed before send");
            }
            if let Some(multipart) = input.get("multipart") {
                fields(multipart, &["metadata", "content_type"])?;
                let metadata = multipart["metadata"].as_object().context("multipart metadata must be an object")?;
                let metadata = serde_json::to_vec(metadata)?;
                if metadata.len() > 8192 || self.contains_secret(&metadata) {
                    bail!("multipart metadata exceeds bound or contains a credential");
                }
                let mime = multipart["content_type"].as_str().context("multipart content_type required")?;
                let parts: Vec<_> = mime.split('/').collect();
                if mime.len() > 127 || parts.len() != 2 || parts.iter().any(|p| p.is_empty()
                    || !p.bytes().all(|b| b.is_ascii_alphanumeric() || b"!#$&^_.+-".contains(&b))) {
                    bail!("invalid multipart media type");
                }
                // Deterministic boundary, checked against both parts; metadata is literal,
                // never secret-expanded. The broker alone assembles binary wire bytes.
                let mut hash = Sha256::new();
                hash.update(&metadata);
                hash.update(&bytes);
                let boundary = format!("hrns-{:x}", hash.finalize());
                if [&metadata, &bytes].iter().any(|part| part.windows(boundary.len()).any(|w| w == boundary.as_bytes())) {
                    bail!("multipart boundary collision");
                }
                let mut body = format!("--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n").into_bytes();
                body.extend_from_slice(&metadata);
                body.extend_from_slice(format!("\r\n--{boundary}\r\nContent-Type: {mime}\r\n\r\n").as_bytes());
                body.extend_from_slice(&bytes);
                body.extend_from_slice(format!("\r\n--{boundary}--\r\n").as_bytes());
                if body.len() > 5_000_000 {
                    bail!("multipart upload exceeds 5 MB; use a resumable upload");
                }
                request = request.header("Content-Type", format!("multipart/related; boundary={boundary}"));
                body
            } else {
                bytes
            }
        } else if let Some(body) = input.get("body") {
            self.fill(
                body.as_str().context("body must be text")?,
                &action.allowed,
                &mut used,
            )?
            .into_bytes()
        } else {
            Vec::new()
        };
        let mut request = request
            .body(body)
            .map_err(|_| crate::err!("invalid HTTPS request headers"))?;
        if conditional_create {
            let sequence=self.record["sequence"].as_u64().unwrap().checked_add(1)
                .context("native action sequence exhausted")?;
            request.headers_mut().insert("if-none-match","*".parse()?);
            request.headers_mut().insert("x-amz-meta-hrns-operation",
                format!("{}:{sequence}",self.record["journal_id"].as_str().unwrap()).parse()?);
        }
        let create_intent=conditional_create.then(||json!({"kind":"s3_conditional_create_v1",
            "target_sha256":format!("{:x}",Sha256::digest(url.as_bytes())),
            "payload_sha256":format!("{:x}",Sha256::digest(request.body())),
            "payload_bytes":request.body().len()}));
        let oauth = action.oauth.is_some();
        let quota_project = action.oauth.as_ref().and_then(|o| o.quota_project.clone());
        if let Some(s3) = &action.s3 {
            let signature = s3.sign(&mut request)?;
            let authorization = request.headers()["authorization"].to_str()?.to_owned();
            // An endpoint may echo headers or signature diagnostics. These must
            // not turn into replayable authentication material in child output.
            self.remember(&signature)?;
            self.remember(&authorization)?;
        }
        if oauth {
            if request.headers().contains_key("authorization") {
                bail!("OAuth action owns Authorization header");
            }
            let token = self.oauth_token(action_name, workspace, deadline, !matches!(input["operation"].as_str(),Some("read_back"|"s3_read_back")),check_owner)?;
            request.headers_mut().insert("authorization", format!("Bearer {token}").parse()?);
            if request.headers().contains_key("x-goog-user-project") {
                bail!("OAuth action owns X-Goog-User-Project header");
            }
            if let Some(project) = quota_project.as_deref() {
                request.headers_mut().insert("x-goog-user-project", project.parse()?);
            }
        }
        if workspace.cancelled.load(Ordering::Relaxed) { bail!("cancelled before HTTPS action"); }
        if workspace.commands.get() >= crate::task::MAX_EFFECTS {
            return Err(BrokerGuardFailure(crate::err!("shared command budget exhausted")).into());
        }
        workspace.commands.set(workspace.commands.get() + 1);
        let remaining = deadline
            .checked_duration_since(Instant::now())
            .context("HTTPS action deadline exceeded")?;
        let request = agent
            .configure_request(request)
            .timeout_global(Some(remaining))
            .build();
        self.preserve_unknown()?;
        let mut next=self.record.clone();
        next["sequence"] = json!(
            self.record["sequence"]
                .as_u64()
                .unwrap()
                .checked_add(1)
                .context("native action sequence exhausted")?
        );
        next["current"] = json!({"sequence":next["sequence"],"action":action_name,
            "origin":target,"method":method,"outcome":"unknown","automatic_replay":false});
        if let Some(intent)=create_intent {next["current"]["write_intent"]=intent;}
        if let Some(context)=&self.delegation {next["current"]["delegation"]=context.clone();}
        retain_write_intents(&mut next)?;
        self.record=next;
        self.checkpoint()?;
        if let Err(error)=check_owner() {
            self.record["current"]["outcome"]=json!("not_sent");
            self.checkpoint()?;
            return Err(error);
        }
        let mut response = agent.run(request).map_err(|error| TransportFailure {
            timed_out: matches!(error, ureq::Error::Timeout(_)),
        })?;
        let status = response.status().as_u16();
        if oauth && status == 401 {
            self.actions.get_mut(action_name).unwrap().oauth.as_mut().unwrap().cached = None;
        }
        if browser_bytes.is_some()
            && response.headers().get("content-encoding").is_some_and(|v| {
                !v.to_str().is_ok_and(|s| s.eq_ignore_ascii_case("identity"))
            })
        {
            bail!("encoded browser response cannot be inspected; not forwarded");
        }
        // Remember cookie values even if expired/deleted; a response may echo them.
        for value in response.headers().get_all("set-cookie") {
            if let Ok(value) = value.to_str()
                && let Some((_, rest)) = value.split_once('=')
            {
                self.remember(
                    rest.split(';')
                        .next()
                        .unwrap_or("")
                        .trim()
                        .trim_matches('"'),
                )?;
            }
        }
        if agent.cookie_jar_lock().iter().count() > 32 {
            agent.cookie_jar_lock().clear();
            bail!("cookie jar bound exceeded");
        }
        let digest_only = matches!(input["operation"].as_str(),Some("read_back"|"s3_read_back"))
            && input.get("expected_sha256").is_some()
            && input.get("save_as").is_none()
            && browser_bytes.is_none()
            && method == "GET";
        let streamed = if digest_only {
            Some(stream_digest(
                response.body_mut().as_reader(),
                &self.sensitive,
                || workspace.cancelled.load(Ordering::Relaxed),
            )?)
        } else {
            None
        };
        let mut data = Vec::new();
        if !digest_only {
            response
                .body_mut()
                .as_reader()
                .take(self.response_limit as u64 + 1)
                .read_to_end(&mut data)
                .map_err(TransportFailure::read_error)?;
            if data.len() > self.response_limit {
                if self.response_limit > RESPONSE_LIMIT {
                    bail!("HTTPS response exceeds 4 MiB; effect may have occurred");
                }
                bail!("HTTPS response exceeds 1 MiB; effect may have occurred");
            }
        }
        if workspace.cancelled.load(Ordering::Relaxed) {
            bail!("cancelled after HTTPS action; effect may have occurred");
        }
        self.record["current"]["outcome"] = json!("http_response_received");
        self.record["current"]["http_status"] = json!(status);
        self.checkpoint()?;
        let mut headers = serde_json::Map::new();
        for (name, value) in response.headers() {
            if !matches!(
                name.as_str(),
                "content-type" | "content-length" | "location" | "retry-after" | "etag"
                    | "x-amz-meta-hrns-operation" | "x-amz-version-id"
            ) {
                continue;
            }
            if let Ok(value) = value.to_str() {
                headers.insert(name.to_string(), json!(self.redact(value)?));
            }
        }
        if input.get("expected_sha256").is_some() {
            if !(200..300).contains(&status) {
                if input["operation"]=="s3_read_back" {return self.observe_write(input,status,&headers,0,None,check_owner);}
                return Ok(json!({"status":status,"headers":headers,"verified":false,"bytes":0}));
            }
            if self.contains_secret(&data) {
                bail!("remote artifact contains a credential; digest not returned");
            }
            let (bytes, actual) =
                streamed.unwrap_or_else(|| (data.len(), format!("{:x}", Sha256::digest(&data))));
            if input["operation"]=="s3_read_back" {return self.observe_write(input,status,&headers,bytes,Some(&actual),check_owner);}
            return Ok(json!({
                "status": status,
                "headers": headers,
                "bytes": bytes,
                "sha256": actual,
                "verified": input["expected_sha256"].as_str() == Some(actual.as_str())
            }));
        }
        if let Some(path) = input.get("save_as") {
            if !(200..300).contains(&status) {
                return Ok(
                    json!({"status":status,"headers":headers,"body":self.redact(&String::from_utf8_lossy(&data))?,"saved":null}),
                );
            }
            if data.len() > workspace.file_limit || self.contains_secret(&data) {
                bail!("download exceeds file bound or contains a credential; not published");
            }
            let path = path.as_str().context("save_as must be a relative path")?;
            workspace.confined.write(path, &data)?;
            workspace.mutations.set(workspace.mutations.get() + 1);
            return Ok(
                json!({"status":status,"headers":headers,"saved":path,"bytes":data.len(),"sha256":format!("{:x}", Sha256::digest(&data))}),
            );
        }
        if let Some(bytes) = browser_bytes {
            *bytes = if let Ok(text) = std::str::from_utf8(&data) {
                self.redact(text)?.into_bytes()
            } else {
                if self.contains_secret(&data) {
                    bail!("browser binary response contains a credential");
                }
                data
            };
            // Preserve CSP/CORS and duplicate response headers. Cookies and wire
            // framing remain at the parent; redaction may change body length.
            let mut browser_headers = Vec::new();
            for (name, value) in response.headers() {
                if matches!(
                    name.as_str(),
                    "set-cookie"
                        | "set-cookie2"
                        | "content-length"
                        | "content-encoding"
                        | "connection"
                        | "transfer-encoding"
                        | "proxy-authenticate"
                ) {
                    continue;
                }
                if let Ok(value) = value.to_str() {
                    browser_headers.push(json!({"name":name.as_str(),"value":self.redact(value)?}));
                }
            }
            return Ok(json!({"status":status,"headers":browser_headers}));
        }
        Ok(
            json!({"status":status,"headers":headers,"body":self.redact(&String::from_utf8_lossy(&data))?}),
        )
    }
    pub(crate) fn browser_origin(&self,action:&str,url:&str)->Result<()> {
        let policy=self.actions.get(action).context("unknown action")?;
        if !policy.agents.contains_key(&origin(url)?) {bail!("origin not allowed for action");}
        Ok(())
    }

    pub(crate) fn browser_fetch(
        &mut self,
        action: &str,
        request: &Value,
        policy: BrowserFetchPolicy,
        workspace: &Workspace,
        deadline: Instant,
        check_owner:&dyn Fn() -> Result<()>,
    ) -> Result<BrowserFetch> {
        let recover = policy.recover && (recover_browser_fetch(&request["method"], policy.resource_type)
            || (policy.model_page && matches!(request["method"].as_str(), Some("GET" | "HEAD"))));
        let previous_limit = self.response_limit;
        if policy.model_page { self.response_limit = 4 * RESPONSE_LIMIT; }
        let fetched = self.browser_fetch_bounded(action, request, policy, recover, workspace, deadline, check_owner);
        self.response_limit = previous_limit;
        fetched
    }

    #[allow(clippy::too_many_arguments)]
    fn browser_fetch_bounded(
        &mut self,
        action: &str,
        request: &Value,
        policy: BrowserFetchPolicy,
        recover: bool,
        workspace: &Workspace,
        deadline: Instant,
        check_owner:&dyn Fn() -> Result<()>,
    ) -> Result<BrowserFetch> {
        if policy.recover {
            refuses_browser_placeholders(request, policy.allow_placeholders)?;
        }
        let prepared = Self::prepare_browser_request(request);
        if let Ok(input) = &prepared {
            // Decoded form fields can contain braces even if the wire body does not.
            refuses_browser_placeholders(input, policy.allow_placeholders)?;
        }
        if policy.recover {
            let action = self.actions.get(action).context("unknown action")?;
            if let Some(rejection) = browser_origin_rejection(&request["url"], recover, |target| {
                action.agents.contains_key(target)
            })? {
                return Ok(rejection);
            }
        }
        let input = match prepared {
            Ok(input) => input,
            Err(_) if recover => return Ok(BrowserFetch::Failed),
            Err(error) => return Err(error),
        };
        let previous = self.record["sequence"].as_u64();
        let owner_lost = std::cell::Cell::new(false);
        let guarded_owner = || {
            let result = check_owner();
            if result.is_err() {
                owner_lost.set(true);
            }
            result
        };
        let mut bytes = Vec::new();
        let result = self.request_with_get_recovery(action, &input, workspace, deadline,
            Some(&mut bytes), &guarded_owner);
        self.preserve_unknown()?;
        match result {
            Ok(response) => Ok(BrowserFetch::Response(response, bytes)),
            Err(error) if recover && !owner_lost.get() => {
                check_owner()?;
                if browser_fetch_error_is_recoverable(error.as_ref(), previous,
                    self.record["sequence"].as_u64(), &self.record["current"])
                {
                    Ok(BrowserFetch::Failed)
                } else {
                    Err(error)
                }
            }
            Err(error) => Err(error),
        }
    }

    fn prepare_browser_request(request: &Value) -> Result<Value> {
        let mut input = json!({"url":request["url"],"method":request["method"]});
        let mut headers = serde_json::Map::new();
        if let Some(source) = request["headers"].as_object() {
            for (key, value) in source {
                if !matches!(
                    key.to_ascii_lowercase().as_str(),
                    "host"
                        | "cookie"
                        | "content-length"
                        | "transfer-encoding"
                        | "connection"
                        | "proxy-authorization"
                        | "proxy-connection"
                        | "accept-encoding"
                ) {
                    headers.insert(key.to_ascii_lowercase(), value.clone());
                }
            }
        }
        if headers.get("content-type").and_then(Value::as_str)
            .is_some_and(|s| s.to_ascii_lowercase().starts_with("multipart/")) {
            bail!("multipart browser request unsupported; not sent");
        }
        if request["hasPostData"] == true && !request["postData"].is_string() {
            bail!("browser omitted request body; not sent");
        }
        if let Some(body) = request["postData"].as_str() {
            if body.len() > 32768 {
                bail!("browser request body exceeds bound");
            }
            if headers
                .get("content-type")
                .and_then(Value::as_str)
                .is_some_and(|s| s.starts_with("application/x-www-form-urlencoded"))
            {
                let mut form = serde_json::Map::new();
                for pair in body.split('&').filter(|s| !s.is_empty()) {
                    let (key, value) = pair.split_once('=').unwrap_or((pair, ""));
                    if form
                        .insert(form_decode(key)?, json!(form_decode(value)?))
                        .is_some()
                    {
                        bail!("duplicate browser form field unsupported; not sent");
                    }
                }
                headers.remove("content-type");
                input["form"] = Value::Object(form);
            } else {
                input["body"] = json!(body);
            }
        }
        headers.insert("accept-encoding".into(), json!("identity"));
        input["headers"] = Value::Object(headers);
        Ok(input)
    }
    pub(crate) fn browser_download(
        &mut self,
        action: &str,
        url: &str,
        path: &str,
        workspace: &Workspace,
        deadline: Instant,
        check_owner:&dyn Fn() -> Result<()>,
    ) -> Result<Value> {
        let result = self.request_with_get_recovery(
            action,
            &json!({"url":url,"save_as":path}),
            workspace,
            deadline,
            None,
            check_owner,
        );
        self.preserve_unknown()?;
        result
    }
    fn request_with_get_recovery(&mut self, action: &str, input: &Value,
        workspace: &Workspace, deadline: Instant,
        mut body: Option<&mut Vec<u8>>,
        check_owner:&dyn Fn() -> Result<()>) -> Result<Value> {
        fn response_body<'a>(body: &'a mut Option<&mut Vec<u8>>, clear: bool)
            -> Option<&'a mut Vec<u8>> {
            match body {
                Some(bytes) => {
                    if clear { bytes.clear(); }
                    Some(&mut **bytes)
                }
                None => None,
            }
        }
        let readback=matches!(input["operation"].as_str(),Some("read_back"|"s3_read_back"));
        let mut result = self.request(action, input, workspace, deadline,
            response_body(&mut body,false),check_owner)?;
        let method=input.get("method").and_then(Value::as_str).unwrap_or("GET");
        let get = method == "GET";
        let retryable_post=method=="POST" && input["url"].as_str().is_some_and(|url|
            self.actions.get(action).is_some_and(|entry|entry.reauth_retry_posts.contains(url)));
        // A received response is known. An unknown transport outcome never
        // reaches this branch and is never replayed.
        let mut transient_retried = false;
        let mut reauthenticated = false;
        if get && !readback && matches!(result["status"].as_u64(), Some(502..=504)) {
            result = self.request(action, input, workspace, deadline,
                response_body(&mut body,true),check_owner)?;
            transient_retried = true;
        }
        // The parent may replay a GET or an explicitly declared read-only POST
        // only after a known authentication response and configured login.
        // Unknown transport outcomes and other POST/PUT effects are not replayed.
        if !readback && (get || retryable_post)
            && (result["status"] == 401
                || (matches!(result["status"].as_u64(), Some(302 | 303))
                    && (result["headers"]["location"]
                        .as_str()
                        .is_some_and(|s| s.contains("login"))
                        || result["body"].as_str().is_some_and(|s| {
                            let prefix = s.chars().take(4096).collect::<String>().to_ascii_lowercase();
                            prefix.contains("login") || prefix.contains("sign in")
                        }))))
            && let Some(login) = self.actions.get(action).and_then(|a| a.login.clone())
            && input["url"] != login["url"]
            && origin(input["url"].as_str().unwrap())?
                == origin(login["url"].as_str().unwrap())?
        {
            let login_result = self.request(action, &login, workspace, deadline, None, check_owner);
            let authenticated = if body.is_some()
                && !matches!(login["method"].as_str(), None | Some("GET" | "HEAD"))
            {
                login_result.map_err(BrokerGuardFailure)?
            } else {
                login_result?
            };
            if authenticated["status"].as_u64().is_some_and(|s| (200..400).contains(&s)) {
                result = self.request(action, input, workspace, deadline,
                    response_body(&mut body,true),check_owner)?;
                reauthenticated = true;
            }
        }
        if get && !readback && !transient_retried
            && matches!(result["status"].as_u64(), Some(502..=504)) {
            result = self.request(action, input, workspace, deadline,
                response_body(&mut body,true),check_owner)?;
            transient_retried = true;
        }
        if transient_retried { result["transient_get_retry_attempted"] = json!(true); }
        if reauthenticated { result["reauthentication_attempted"] = json!(true); }
        Ok(result)
    }
    fn preserve_unknown(&mut self) -> Result<()> {
        let changed=retain_unknown(&mut self.record).map_err(BrokerGuardFailure)?;
        let context_changed=retain_unknown_delegation(&mut self.record).map_err(BrokerGuardFailure)?;
        if changed || context_changed {self.checkpoint()?;}
        Ok(())
    }
    fn bind_delegation(&mut self) {
        if let Some(context) = &self.delegation {
            self.record["current"]["delegation"] = context.clone();
        }
    }
    fn observe_write(&mut self, input: &Value, status: u16, headers: &serde_json::Map<String,Value>,
        bytes: usize, sha256: Option<&str>, check_owner: &dyn Fn() -> Result<()>) -> Result<Value> {
        let operation=input["expected_operation"].as_str().context("expected operation missing")?;
        let intent=self.record["write_intents"].as_array().and_then(|rows|rows.iter().find(|row|
            operation==format!("{}:{}",self.record["journal_id"].as_str().unwrap(),row["sequence"])))
            .context("observation write intent missing")?;
        let operation_match=headers.get("x-amz-meta-hrns-operation").is_some_and(|id|id==operation);
        let hash_match=sha256.is_some_and(|hash|intent["write_intent"]["payload_sha256"]==hash);
        let bytes_match=intent["write_intent"]["payload_bytes"]==bytes;
        let verified=status==200 && operation_match && hash_match && bytes_match;
        let state=if verified {"observed_applied"} else if status==200
            && (!hash_match || !bytes_match || headers.contains_key("x-amz-meta-hrns-operation")) {"conflict"} else {"unknown"};
        let observation=json!({"sequence":intent["sequence"],"observer_sequence":self.record["sequence"],
            "state":state,"http_status":status,"sha256":sha256,"bytes":bytes,
            "operation_match":operation_match,"policy_fingerprint":self.policy_fingerprint});
        check_owner()?;
        self.observations=observations::commit(&self.journal,&self.observations,&self.record,observation.clone())?;
        Ok(json!({"status":status,"headers":headers,"bytes":bytes,"sha256":sha256,
            "verified":verified,"state":state,"operation_match":operation_match,
            "sha256_match":hash_match,"observation":observation,"automatic_replay":false}))
    }
    pub fn execute_delegated(
        &mut self, workspace: &Workspace, argv: &[String], timeout: u64,
        output_limit: usize, check_owner: &dyn Fn() -> Result<()>, task: &crate::task::Task,
    ) -> Result<Value> {
        self.with_delegation(task, |broker|
            broker.execute(workspace,argv,timeout,output_limit,check_owner))
    }
    pub(crate) fn with_delegation(&mut self, task: &crate::task::Task,
        action: impl FnOnce(&mut Self) -> Result<Value>) -> Result<Value> {
        self.with_scope(json!({"kind":"native_delegation_observation_v1",
            "task_id":task.id,"invocation_id":task.invocation_id}),action)
    }
    fn with_scope(&mut self, scope: Value, action: impl FnOnce(&mut Self) -> Result<Value>) -> Result<Value> {
        // Scope includes all browser fetches/refreshes in one synchronous call.
        // Restore the previous scope on both success and ordinary error.
        let previous=self.delegation.take();
        let sequence_before=self.record["sequence"].as_u64().unwrap();
        self.delegation = Some(scope);
        let result=action(self);
        self.delegation=previous;
        result.map(|mut value| {
            value["action_receipt"]=self.observation_since(sequence_before);
            value
        })
    }
    fn observation_since(&self, sequence_before: u64) -> Value {
        if self.record["sequence"].as_u64().unwrap()<=sequence_before {return Value::Null;}
        json!({"kind":"native_action_observation_v1","journal_id":self.record["journal_id"],
            "policy_fingerprint":self.policy_fingerprint,
            "first_operation":format!("{}:{}",self.record["journal_id"].as_str().unwrap(),sequence_before+1),
            "last_operation":format!("{}:{}",self.record["journal_id"].as_str().unwrap(),self.record["sequence"].as_u64().unwrap()),
            "first_sequence":sequence_before+1,"last_sequence":self.record["sequence"],
            "last_outcome":self.record["current"]["outcome"],
            "http_status":self.record["current"]["http_status"],"automatic_replay":false})
    }
    pub fn execute(
        &mut self,
        workspace: &Workspace,
        argv: &[String],
        timeout: u64,
        output_limit: usize,
        check_owner:&dyn Fn() -> Result<()>,
    ) -> Result<Value> {
        if workspace.read_only || !workspace.allow_exec {
            bail!("credentialed actions require parent execution capability");
        }
        if argv.len() != 2 || argv[0] != "hrns-broker" || argv[1].len() > 32768 {
            bail!("usage: hrns-broker <bounded JSON request>");
        }
        let input = parse(argv[1].as_bytes())?;
        let catalog = input["operation"] == "list_actions";
        let readback = matches!(input["operation"].as_str(),Some("read_back"|"s3_read_back"));
        let signed = matches!(input["operation"].as_str(),Some("s3_request"|"s3_create"|"s3_read_back"));
        let oauth = input["operation"] == "oauth_request";
        let authenticate = input["operation"] == "authenticate";
        let observation_status=input["operation"]=="s3_operation_status";
        if input.get("operation").is_some() && !catalog && !readback && !signed && !oauth && !authenticate && !observation_status {
            bail!("unsupported broker operation");
        }
        if catalog {
            fields(&input, &["operation"])?;
        } else if observation_status {
            fields(&input,&["operation","action","operation_id"])?;
        } else if authenticate {
            fields(&input, &["operation", "action"])?;
        } else if readback {
            fields(
                &input,
                &[
                    "operation",
                    "action",
                    "url",
                    "headers",
                    "client_cert",
                    "save_as",
                    "expected_sha256",
                    "expected_operation",
                ],
            )?;
        } else {
            fields(
                &input,
                &[
                    "operation",
                    "action",
                    "url",
                    "method",
                    "headers",
                    "form",
                    "body",
                    "body_file",
                    "expected_body_sha256",
                    "multipart",
                    "client_cert",
                    "save_as",
                ],
            )?;
        }
        let deadline =
            Instant::now() + Duration::from_secs(timeout.clamp(1, workspace.timeout_secs));
        let started = Instant::now();
        let sequence_before = self.record["sequence"].as_u64().unwrap();
        let result = (|| -> Result<Value> {
            if catalog {
                return self.catalog();
            }
            let action = input["action"].as_str().context("action name required")?;
            if observation_status {
                if self.actions.get(action).is_none_or(|entry|entry.s3.is_none()) {bail!("S3 observation requires a signed action");}
                let operation=input["operation_id"].as_str().context("operation_id required")?;
                let intent=self.record["write_intents"].as_array().and_then(|rows|rows.iter().find(|row|
                    row["action"]==action && operation==format!("{}:{}",self.record["journal_id"].as_str().unwrap(),row["sequence"])
                    && self.delegation.as_ref().is_none_or(|context|row["delegation"]==*context)));
                let observation=intent.and_then(|intent|self.observations["observations"].as_array()
                    .and_then(|rows|rows.iter().find(|row|row["sequence"]==intent["sequence"]))).cloned().unwrap_or(Value::Null);
                return Ok(json!({"operation_id":operation,"state":observation["state"].as_str().unwrap_or("unavailable"),
                    "fresh":false,"policy_matches":observation["policy_fingerprint"]==self.policy_fingerprint,
                    "observation":observation,"automatic_replay":false}));
            }
            if authenticate {
                self.oauth_token(action, workspace, deadline, true,check_owner)?;
                return Ok(json!({"authenticated":true,"authentication":"oauth_refresh"}));
            }
            if signed && self.actions.get(action).is_none_or(|a| a.s3.is_none()) {
                bail!("s3_request requires a configured S3 signing action");
            }
            if oauth && self.actions.get(action).is_none_or(|a| a.oauth.is_none()) {
                bail!("oauth_request requires a configured OAuth refresh action");
            }
            self.request_with_get_recovery(action, &input, workspace, deadline,None,check_owner)
        })();
        let timed_out = result
            .as_ref()
            .err()
            .is_some_and(|e| {
                e.is::<CommandTimeout>()
                    || e.downcast_ref::<TransportFailure>().is_some_and(|e| e.timed_out)
            });
        let outcome_unknown = self.record["sequence"].as_u64().unwrap() > sequence_before
            && self.record["current"]["outcome"] == "unknown";
        let action_receipt=self.observation_since(sequence_before);
        let (mut text, code, error) = match result {
            Ok(mut result) => {
                if !action_receipt.is_null() {result["action_receipt"]=action_receipt.clone();}
                (serde_json::to_string(&result)?, 0, String::new())
            },
            Err(e) => (
                String::new(),
                2,
                self.redact(&e.to_string())
                    .unwrap_or_else(|_| "credentialed action failed".into()),
            ),
        };
        self.preserve_unknown()?;
        let limit = output_limit.min(65536);
        let truncated = text.len() > limit;
        if truncated {
            let mut end = limit;
            while !text.is_char_boundary(end) {
                end -= 1;
            }
            text.truncate(end);
        }
        Ok(
            json!({"exit_code":code,"stdout":text,"stderr":error,"truncated":truncated,"timed_out":timed_out,"outcome_unknown":outcome_unknown,
            "action_receipt":action_receipt,"cleanup_confirmed":true,"wall_seconds":started.elapsed().as_secs_f64(),"container":null}),
        )
    }
}

#[cfg(test)]
mod digest_tests {
    #[test]
    fn retained_write_intents_survive_observation_and_reject_conflict_atomically() {
        let intent=json!({"kind":"s3_conditional_create_v1","target_sha256":"a".repeat(64),
            "payload_sha256":"b".repeat(64),"payload_bytes":12});
        let mut record=json!({"version":1,"sequence":2,"last_unknown":{
            "sequence":1,"action":"s3","write_intent":intent},"current":{
            "sequence":2,"action":"s3","write_intent":intent}});
        assert!(retain_write_intents(&mut record).unwrap());
        assert_eq!(record["write_intents"].as_array().unwrap().len(),2);
        record["current"]=json!({"sequence":2,"action":"s3"});
        assert!(!retain_write_intents(&mut record).unwrap());
        for (key,value) in [("payload_sha256",json!("bad")),("payload_bytes",json!(16*RESPONSE_LIMIT+1)),
            ("extra",json!("not permitted"))] {
            let mut corrupt=record.clone();corrupt["write_intents"][0]["write_intent"][key]=value;
            assert!(validate_write_intents(&corrupt).is_err());
        }
        record["current"]=json!({"sequence":2,"action":"other","write_intent":intent});
        let before=record.clone();
        assert!(retain_write_intents(&mut record).is_err());
        assert_eq!(record,before);
        record["sequence"]=json!(3);
        record["current"]=json!({"sequence":3,"action":"s3","write_intent":intent});
        record["legacy_padding"]=json!("x".repeat(8192));
        let before=record.clone();
        assert!(retain_write_intents(&mut record).is_err());
        assert_eq!(record,before);
        let mut full=json!({"sequence":33,"write_intents":[]});
        for sequence in 1..=32 {
            full["write_intents"].as_array_mut().unwrap().push(json!({"sequence":sequence,
                "action":"s3","write_intent":intent,"delegation":null}));
        }
        validate_write_intents(&full).unwrap();
        full["current"]=json!({"sequence":33,"action":"s3","write_intent":intent});
        let before=full.clone();
        assert!(retain_write_intents(&mut full).is_err());
        assert_eq!(full,before);
    }

    #[test]
    fn unknown_delegation_history_is_bounded_linked_and_not_overwritten() {
        let mut record=json!({"version":1,"sequence":0});
        for sequence in 1..=32 {
            record["sequence"]=json!(sequence);
            record["current"]=json!({"sequence":sequence,"action":"upload","method":"POST",
                "outcome":"unknown","automatic_replay":false,"delegation":{
                    "kind":"native_delegation_observation_v1","task_id":"one",
                    "invocation_id":format!("inv-{sequence}")}});
            assert!(retain_unknown(&mut record).unwrap());
            assert!(retain_unknown_delegation(&mut record).unwrap());
            assert!(!retain_unknown_delegation(&mut record).unwrap());
        }
        validate_unknown_delegations(&record).unwrap();
        let history=record["unknown_delegations"].clone();
        record["current"]["delegation"]["task_id"]=json!("different");
        assert!(retain_unknown_delegation(&mut record).is_err());
        assert_eq!(record["unknown_delegations"],history);
        record["current"]["sequence"]=json!(33);
        assert!(retain_unknown_delegation(&mut record).is_err());
        assert_eq!(record["unknown_delegations"],history);
        for (key,value) in [("sequence",json!(0)),("sequence",json!(33)),
            ("task_id",json!("../private")),("invocation_id",json!("")),("extra",json!("secret"))] {
            let mut corrupt=record.clone();corrupt["unknown_delegations"][0][key]=value;
            assert!(validate_unknown_delegations(&corrupt).is_err(),"{key}");
        }
        let mut duplicate=record.clone();
        duplicate["unknown_delegations"][1]=duplicate["unknown_delegations"][0].clone();
        assert!(validate_unknown_delegations(&duplicate).is_err());
        let mut legacy=json!({"version":1,"sequence":1,"current":{
            "sequence":1,"action":"upload","method":"POST","outcome":"unknown"}});
        retain_unknown(&mut legacy).unwrap();
        assert!(!retain_unknown_delegation(&mut legacy).unwrap());
        assert!(legacy["unknown_delegations"].is_null());
        validate_unknown_delegations(&legacy).unwrap();
    }

    #[test]
    fn action_identity_is_stable_and_malformed_identity_is_not_replaced() {
        let mut record=json!({"version":1,"sequence":4});
        assert!(ensure_action_identity(&mut record).unwrap());
        let id=record["journal_id"].clone();
        assert_eq!(id.as_str().unwrap().len(),32);
        assert!(!ensure_action_identity(&mut record).unwrap());
        assert_eq!(record["journal_id"],id);
        record["journal_id"]=json!("invalid");
        assert!(ensure_action_identity(&mut record).is_err());
        assert_eq!(record["journal_id"],"invalid");
    }

    #[test]
    fn unknown_history_retains_distinct_operations_and_refuses_overflow() {
        let mut record=json!({"version":1,"sequence":0});
        for sequence in 1..=32 {
            record["sequence"]=json!(sequence);
            record["current"]=json!({"sequence":sequence,"action":"upload","method":"POST","outcome":"unknown"});
            assert!(retain_unknown(&mut record).unwrap());
            assert!(!retain_unknown(&mut record).unwrap());
        }
        let retained=record["unknown_operations"].clone();
        record["sequence"]=json!(33);
        record["current"]=json!({"sequence":33,"action":"upload","method":"POST","outcome":"unknown"});
        assert!(retain_unknown(&mut record).is_err());
        assert_eq!(record["unknown_operations"],retained);
        assert_eq!(record["current"]["sequence"],33);
    }

    use super::*;
    use std::io::{self, Cursor};

    #[test]
    fn browser_recovery_distinguishes_denial_from_request_failure() {
        let allowed = |origin: &str| origin == "https://portal.test:8443";
        for method in ["GET", "HEAD", "POST", "PUT"] {
            for resource in ["Document", "Image", "Fetch"] {
                let can_fail = recover_browser_fetch(&json!(method), &json!(resource));
                assert_eq!(can_fail, matches!(method, "GET" | "HEAD") && resource != "Document");
                assert!(browser_origin_rejection(&json!("https://portal.test:8443/page"), can_fail, allowed)
                    .unwrap().is_none());
                for url in ["https://user@Other.test:8443/path?token=@private", "http://other.test:8443/path"] {
                    let blocked = browser_origin_rejection(&json!(url), can_fail, allowed).unwrap();
                    let (scheme, _) = url.split_once("://").unwrap();
                    assert!(matches!(blocked, Some(BrowserFetch::Blocked(origin))
                        if origin == format!("{scheme}://other.test:8443")));
                }
                let invalid = browser_origin_rejection(&json!("missing scheme"), can_fail, allowed);
                assert_eq!(matches!(invalid, Ok(Some(BrowserFetch::Failed))), can_fail);
            }
        }
        assert!(!recover_browser_fetch(&json!("GET"), &Value::Null));
    }

    #[test]
    fn browser_recovery_keeps_guards_response_failures_and_unknown_writes_fatal() {
        let ordinary = crate::err!("invalid request headers");
        let transport = TransportFailure { timed_out: false };
        let guard = BrokerGuardFailure(crate::err!("shared command budget exhausted"));
        let get = json!({"sequence":2,"method":"GET","outcome":"unknown"});
        let post = json!({"sequence":2,"method":"POST","outcome":"unknown"});
        assert!(browser_fetch_error_is_recoverable(ordinary.as_ref(), Some(1), Some(1), &get));
        assert!(!browser_fetch_error_is_recoverable(ordinary.as_ref(), Some(1), Some(2), &get));
        assert!(!browser_fetch_error_is_recoverable(&guard, Some(1), Some(1), &get));
        assert!(browser_fetch_error_is_recoverable(&transport, Some(1), Some(2), &get));
        assert!(!browser_fetch_error_is_recoverable(&transport, Some(1), Some(2), &post));

        let encoded = json!({"postData":"field=%7B%7Bpassword%7D%7D",
            "headers":{"content-type":"application/x-www-form-urlencoded"}});
        let prepared = Broker::prepare_browser_request(&encoded).unwrap();
        let error = refuses_browser_placeholders(&prepared, false).unwrap_err();
        assert_eq!(error.to_string(), "secret placeholders are permitted only during browser login steps");
        assert!(refuses_browser_placeholders(&prepared, true).is_ok());
    }

    struct ShortReads<R>(R, usize);
    impl<R: Read> Read for ShortReads<R> {
        fn read(&mut self, out: &mut [u8]) -> io::Result<usize> {
            let n = out.len().min(self.1);
            self.0.read(&mut out[..n])
        }
    }

    #[test]
    fn digest_empty_large_and_exact_cap() {
        for size in [0, RESPONSE_LIMIT + 1, DIGEST_LIMIT] {
            let data = vec![0x83; size];
            let (bytes, digest) =
                stream_digest(Cursor::new(&data), &BTreeSet::new(), || false).unwrap();
            assert_eq!(bytes, size);
            assert_eq!(digest, format!("{:x}", Sha256::digest(&data)));
        }
    }

    #[test]
    fn digest_over_cap_and_read_failure() {
        let error = stream_digest(
            io::repeat(7).take(DIGEST_LIMIT as u64 + 1),
            &BTreeSet::new(),
            || false,
        )
        .unwrap_err();
        assert!(error.to_string().contains("16 MiB"));
        struct Broken;
        impl Read for Broken {
            fn read(&mut self, _: &mut [u8]) -> io::Result<usize> {
                Err(io::Error::new(
                    io::ErrorKind::TimedOut,
                    "private transport detail",
                ))
            }
        }
        let error = stream_digest(Broken, &BTreeSet::new(), || false)
            .unwrap_err()
            .to_string();
        assert!(error.contains("outcome unknown; not retried"));
        assert!(!error.contains("private transport detail"));
    }

    #[test]
    fn digest_rejects_secret_across_boundaries_and_long_patterns() {
        for (secret, chunk) in [
            ("abababac".to_owned(), 3),
            ("canary-credential".to_owned(), DIGEST_BUFFER),
            ("x".repeat(DIGEST_BUFFER + 7), 101),
        ] {
            let mut data = vec![b'!'; DIGEST_BUFFER - 3];
            data.extend_from_slice(secret.as_bytes());
            data.extend_from_slice(b"tail");
            let error = stream_digest(
                ShortReads(Cursor::new(data), chunk),
                &BTreeSet::from([secret]),
                || false,
            )
            .unwrap_err();
            assert!(
                error
                    .to_string()
                    .contains("credential; digest not returned")
            );
        }
    }

    #[test]
    fn digest_cancellation_before_and_during_read() {
        use std::cell::Cell;
        let calls = Cell::new(0);
        for after in [0, 2] {
            calls.set(0);
            let result = stream_digest(io::repeat(0), &BTreeSet::new(), || {
                calls.set(calls.get() + 1);
                calls.get() > after
            });
            assert!(result.unwrap_err().to_string().contains("cancelled"));
        }
    }
}
