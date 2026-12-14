//! OAuth for remote MCP servers (the MCP authorization spec): `hrns mcp login NAME` finds the
//! server's authorization server (protected resource metadata, then authorization server
//! metadata), registers hrns as a public client when the server allows it (RFC 7591), and signs in
//! with an authorization code and PKCE through the browser and a callback on 127.0.0.1. The tokens
//! stay in `~/.hrns/mcp-oauth/` (0600), are added to that server's requests by hrns, refreshed when
//! they expire, and never reach the model or the tools.
use crate::confined::Confined;
use crate::error::{Context, Result};
use serde_json::{Value, json};
use std::io::{self, ErrorKind, Read, Write};
use std::path::PathBuf;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

const HTTP_TIMEOUT: Duration = Duration::from_secs(30);

fn agent() -> ureq::Agent {
    ureq::Agent::config_builder().timeout_global(Some(HTTP_TIMEOUT)).max_redirects(0)
        .http_status_as_error(false).build().new_agent()
}

fn now() -> u64 { SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs()).unwrap_or(0) }

fn allowed(url: &str) -> bool { url.starts_with("https://") || crate::mcp_client::local_http(url) }

fn form(pairs: &[(&str, &str)]) -> String {
    pairs.iter().map(|(k, v)| format!("{}={}", encode(k), encode(v))).collect::<Vec<_>>().join("&")
}

fn encode(value: &str) -> String {
    value.bytes().map(|b| if b.is_ascii_alphanumeric() || b"-._~".contains(&b) { (b as char).to_string() } else { format!("%{b:02X}") }).collect()
}

fn get_json(url: &str) -> Result<Option<Value>> {
    if !allowed(url) { bail!("MCP OAuth endpoint requires HTTPS or loopback HTTP"); }
    let mut response = agent().get(url).header("Accept", "application/json").call().map_err(|_| err!("cannot fetch MCP OAuth metadata"))?;
    if response.status().as_u16() == 404 { return Ok(None); }
    if !response.status().is_success() { bail!("MCP OAuth metadata endpoint answered HTTP {}", response.status().as_u16()); }
    let mut body = String::new();
    response.body_mut().as_reader().take(1024 * 1024).read_to_string(&mut body)?;
    Ok(Some(serde_json::from_str(&body).context("MCP OAuth metadata endpoint did not answer JSON")?))
}

fn post(url: &str, kind: &str, body: String) -> Result<Value> {
    if !allowed(url) { bail!("MCP OAuth endpoint requires HTTPS or loopback HTTP"); }
    let mut response = agent().post(url).header("Content-Type", kind).header("Accept", "application/json")
        .send(body).map_err(|_| err!("cannot submit MCP OAuth request"))?;
    let status = response.status().as_u16();
    let mut text = String::new();
    response.body_mut().as_reader().take(1024 * 1024).read_to_string(&mut text)?;
    let value: Value = serde_json::from_str(&text).unwrap_or(json!({}));
    if !(200..300).contains(&status) {
        bail!("MCP OAuth endpoint answered HTTP {status}");
    }
    Ok(value)
}

fn origin(url: &str) -> String {
    let rest = url.split_once("://").map(|(scheme, rest)| (scheme, rest.split('/').next().unwrap_or(""))).unwrap_or(("https", ""));
    format!("{}://{}", rest.0, rest.1)
}

/// Where the server's protected resource metadata is: the `resource_metadata` of its 401 answer,
/// else the well-known path on its origin.
fn resource_metadata_url(server: &str) -> Result<String> {
    let probe = json!({"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25","capabilities":{},
        "clientInfo":{"name":"hrns","version":env!("CARGO_PKG_VERSION")}}});
    let response = agent().post(server).header("Content-Type", "application/json")
        .header("Accept", "application/json, text/event-stream").send(probe.to_string()).map_err(|_| err!("cannot contact MCP server for OAuth discovery"))?;
    let challenge = response.headers().get("www-authenticate").and_then(|v| v.to_str().ok()).unwrap_or("").to_owned();
    if let Some(start) = challenge.find("resource_metadata=\"") {
        let rest = &challenge[start + 19..];
        if let Some(end) = rest.find('"') { return Ok(rest[..end].to_owned()); }
    }
    let path = server.split_once("://").and_then(|(_, rest)| rest.find('/').map(|i| rest[i..].trim_end_matches('/').to_owned())).unwrap_or_default();
    Ok(format!("{}/.well-known/oauth-protected-resource{path}", origin(server)))
}

fn authorization_server_metadata(issuer: &str) -> Result<Value> {
    let issuer = issuer.trim_end_matches('/');
    let path = issuer.split_once("://").and_then(|(_, rest)| rest.find('/').map(|i| rest[i..].to_owned())).unwrap_or_default();
    let base = origin(issuer);
    for url in [format!("{base}/.well-known/oauth-authorization-server{path}"), format!("{base}/.well-known/openid-configuration{path}"),
                format!("{issuer}/.well-known/openid-configuration")] {
        if let Some(found) = get_json(&url)? { return Ok(found); }
    }
    bail!("MCP OAuth issuer publishes no authorization server metadata")
}

const STORE: &str = "mcp-oauth";
const RECORD_LIMIT: u64 = 2 * 1024 * 1024;

fn token_dir(create: bool) -> Result<Option<Confined>> {
    use std::os::unix::fs::{DirBuilderExt, MetadataExt};
    let home = PathBuf::from(std::env::var_os("HOME").context("HOME is not set")?);
    let state = home.join(".hrns");
    if create {
        match std::fs::DirBuilder::new().mode(0o700).create(&state) {
            Err(error) if error.kind() == ErrorKind::AlreadyExists => {}
            result => result?,
        }
    }
    let meta = match state.symlink_metadata() {
        Ok(meta) => meta,
        Err(error) if error.kind() == ErrorKind::NotFound => return Ok(None),
        Err(error) => return Err(error.into()),
    };
    // Older sign-ins could create .hrns with the user's default umask.
    if !meta.is_dir() || meta.uid() != unsafe { libc::geteuid() } || meta.mode() & 0o022 != 0 {
        bail!("unsafe MCP OAuth state directory");
    }
    let state = Confined::open(&state)?;
    if create {
        return Ok(Some(state.private_subdirectory(STORE, false)?));
    }
    match state.open_private_subdirectory(STORE) {
        Ok(dir) => Ok(Some(dir)),
        Err(error) if error.kind() == ErrorKind::NotFound => Ok(None),
        Err(error) => Err(error.into()),
    }
}

pub(crate) fn normalized_url(url: &str) -> Result<String> {
    let uri: ureq::http::Uri = url.parse().context("invalid MCP URL")?;
    let scheme = uri.scheme_str().context("MCP URL needs a scheme")?.to_ascii_lowercase();
    let authority = uri.authority().context("MCP URL needs a host")?;
    if authority.as_str().contains('@') || url.contains('#') {
        bail!("MCP URL cannot include user info or a fragment");
    }
    let host = authority.host().to_ascii_lowercase();
    let port = if authority.host().len() == authority.as_str().len() {
        None
    } else {
        Some(authority.port_u16().context("invalid MCP URL port")?)
    };
    let port = port.filter(|port| !matches!((scheme.as_str(), port), ("https", 443) | ("http", 80)));
    let port = port.map(|port| format!(":{port}")).unwrap_or_default();
    let path = if uri.path().is_empty() { "/" } else { uri.path() };
    let query = uri.query().map(|query| format!("?{query}")).unwrap_or_default();
    let normalized = format!("{scheme}://{host}{port}{path}{query}");
    if !allowed(&normalized) { bail!("url must be https:// (or http:// on this machine)"); }
    Ok(normalized)
}

pub(crate) struct Entry {
    key: String,
    server: String,
    normalized: String,
    legacy_files: Vec<String>,
}

impl Entry {
    pub(crate) fn new(root: &std::path::Path, name: &str, source: &str, server: &str) -> Result<Self> {
        use std::os::unix::ffi::OsStrExt;
        let normalized = normalized_url(server)?;
        let workspace = source == "workspace";
        let location = if workspace { Some(root.canonicalize()?) } else { None };
        let identity = json!(["hrns.mcp-oauth.v2", source,
            location.as_ref().map(|path| path.as_os_str().as_bytes()), name, normalized]);
        let digest = crate::mcp_security::dispatcher::digest;
        let key = digest(&serde_json::to_vec(&identity)?);
        let mut legacy_files = vec![format!("{}.json", &digest(server.as_bytes())[..32])];
        if normalized != server {
            legacy_files.push(format!("{}.json", &digest(normalized.as_bytes())[..32]));
        }
        Ok(Self { key, server: server.into(), normalized, legacy_files })
    }

    fn file(&self) -> String { format!("{}.json", self.key) }
    fn migration(&self) -> String { format!("{}.migration", self.key) }
    fn signed_out(&self) -> String { format!("{}.signed-out", self.key) }
    fn revision_file(&self) -> String { format!("{}.revision", self.key) }

    // The store lock protects revision changes and credential publication.
    fn advance_revision(&self, dir: &Confined) -> Result<String> {
        let revision = random(16)?;
        dir.write_private(&self.revision_file(), &serde_json::to_vec(&revision)?)?;
        Ok(revision)
    }

    fn verify_revision(&self, dir: &Confined, revision: &str) -> Result<()> {
        if load(dir, &self.revision_file())?.as_ref().and_then(Value::as_str) != Some(revision) {
            bail!("the MCP sign-in changed while this login was in progress");
        }
        Ok(())
    }

    fn lock_refresh(&self, dir: &Confined) -> Result<std::fs::File> {
        let file = crate::mcp_security::dispatcher::open_lock(dir, &format!("{}.refresh-lock", self.key))
            .context("cannot open MCP refresh lock")?;
        let deadline = Instant::now() + HTTP_TIMEOUT;
        loop {
            match file.try_lock() {
                Ok(()) => return Ok(file),
                Err(std::fs::TryLockError::Error(error)) => return Err(error.into()),
                Err(std::fs::TryLockError::WouldBlock) if Instant::now() >= deadline => {
                    bail!("timed out waiting for the MCP sign-in refresh");
                }
                Err(std::fs::TryLockError::WouldBlock) => {
                    std::thread::sleep(Duration::from_millis(25));
                }
            }
        }
    }

    fn legacy_file<'a>(&'a self, dir: &Confined) -> Result<Option<&'a str>> {
        for file in &self.legacy_files {
            if dir.private_leaf_exists(file)? {
                return Ok(Some(file));
            }
        }
        Ok(None)
    }

    fn load(&self, dir: &Confined) -> Result<Option<Value>> {
        let record = load(dir, &self.file())?;
        if record.as_ref().is_some_and(|record| record["version"] != 2
            || record["entry_key"] != self.key || generation(record).is_none()
            || record["server"] != self.normalized || record["access_token"].as_str().is_none())
        {
            bail!("invalid MCP sign-in record; run hrns mcp login again");
        }
        Ok(record)
    }

    fn stamp(&self, record: &mut Value) -> Result<()> {
        let mut bytes = [0; 16];
        getrandom::getrandom(&mut bytes).context("no randomness for the sign-in")?;
        let id: String = bytes.iter().map(|b| format!("{b:02x}")).collect();
        record["version"] = json!(2);
        record["entry_key"] = json!(self.key);
        record["generation_id"] = json!(id);
        record["server"] = json!(self.normalized);
        record["logged_in_unix"] = json!(now());
        Ok(())
    }

    fn save(&self, dir: &Confined, record: &Value) -> Result<()> {
        dir.write_private(&self.file(), &serde_json::to_vec(record)?)
    }

    // The caller holds the store lock. Claim the old file before publishing the
    // new record so another entry cannot adopt it after an interrupted write.
    fn adopt(&self, dir: &Confined, allow_unassigned: bool) -> Result<Option<Value>> {
        let migration = self.migration();
        let mut record = if let Some(record) = load(dir, &migration)? {
            record
        } else {
            if !allow_unassigned { return Ok(None); }
            let Some(file) = self.legacy_file(dir)? else { return Ok(None); };
            let Some(record) = load(dir, file)? else { return Ok(None); };
            let matches = record["server"].as_str().and_then(|url| normalized_url(url).ok())
                .is_some_and(|url| url == self.normalized);
            if !matches || record["version"] == 2 || record["access_token"].as_str().is_none() {
                bail!("invalid legacy MCP sign-in; choose a new sign-in");
            }
            dir.rename_private_leaf(file, &migration)?;
            record
        };
        self.stamp(&mut record)?;
        self.advance_revision(dir)?;
        self.save(dir, &record)?;
        remove(dir, &migration)?;
        remove(dir, &self.signed_out())?;
        Ok(Some(record))
    }
}

fn load(dir: &Confined, file: &str) -> Result<Option<Value>> {
    let file = match dir.private_file(file, libc::O_RDONLY) {
        Ok(file) => file,
        Err(error) if error.kind() == ErrorKind::NotFound => return Ok(None),
        Err(error) => return Err(error.into()),
    };
    let mut bytes = Vec::new();
    file.take(RECORD_LIMIT + 1).read_to_end(&mut bytes)?;
    if bytes.len() as u64 > RECORD_LIMIT { bail!("MCP sign-in record is too large"); }
    Ok(Some(serde_json::from_slice(&bytes).context("invalid MCP sign-in JSON")?))
}

fn remove(dir: &Confined, file: &str) -> Result<bool> {
    match dir.remove_workspace_entry(file, false) {
        Ok(()) => { dir.sync_directory()?; Ok(true) }
        Err(error) if error.downcast_ref::<io::Error>()
            .is_some_and(|error| error.kind() == ErrorKind::NotFound) => Ok(false),
        Err(error) => Err(error),
    }
}

fn generation(record: &Value) -> Option<&str> {
    record["generation_id"].as_str().filter(|id| id.len() == 32
        && id.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b)))
}

fn safe_label(label: &str, sources: &[&Value]) -> Option<String> {
    let mut cleaned = crate::mcp_security::sanitize::plain_line(label, label.len());
    let contains_secret = sources.iter().flat_map(|source| {
        ["access_token", "refresh_token", "client_secret", "id_token"].into_iter()
            .filter_map(|key| source[key].as_str())
    }).any(|secret| !secret.is_empty() && (label.contains(secret) || cleaned.contains(secret)));
    if contains_secret { return None; }
    cleaned.truncate(cleaned.floor_char_boundary(80));
    (!cleaned.is_empty()).then_some(cleaned)
}

fn login_label(record: &Value) -> String {
    record["account_label"].as_str().and_then(|label| safe_label(label, &[record]))
        .unwrap_or_else(|| format!("logged in ({})", &generation(record).unwrap_or("????????")[..8]))
}

pub(crate) fn login_state(entry: &Entry) -> Result<String> {
    let Some(dir) = token_dir(false)? else { return Ok("logged out".into()) };
    Ok(entry.load(&dir)?.as_ref().map_or_else(|| "logged out".into(), login_label))
}

pub(crate) struct Credential {
    pub(crate) token: String,
    pub(crate) digest: String,
    pub(crate) generation_id: String,
    pub(crate) refresh_due: bool,
}

fn credential(record: &Value) -> Result<Option<Credential>> {
    Ok(record["access_token"].as_str().map(|token| -> Result<_> {
        Ok(Credential {
            token: token.to_owned(),
            generation_id: generation(record).context("missing MCP sign-in generation")?.into(),
            digest: crate::mcp_security::dispatcher::digest(&serde_json::to_vec(record)?),
            refresh_due: record["expires_at"].as_u64().is_some_and(|expires| expires <= now() + 60),
        })
    }).transpose()?)
}

/// Capture the token and binding together. Only the initial capture may refresh.
pub(crate) fn credential_snapshot(entry: &Entry, refresh: bool, sole_entry: bool) -> Result<Option<Credential>> {
    let Some(dir) = token_dir(false)? else { return Ok(None) };
    credential_in(&dir, entry, refresh, sole_entry, |endpoint, body| {
        post(endpoint, "application/x-www-form-urlencoded", body)
    })
}

fn credential_in(dir: &Confined, entry: &Entry, refresh: bool, sole_entry: bool,
    request_refresh: impl FnOnce(&str, String) -> Result<Value>) -> Result<Option<Credential>> {
    let mut record = entry.load(dir)?;
    if record.is_none() && refresh {
        let _lock = crate::mcp_security::dispatcher::lock(dir)?;
        record = entry.load(dir)?;
        if record.is_none() && !dir.private_leaf_exists(&entry.signed_out())? {
            // The binding counted declarations across sources before choosing
            // the entry, including declarations shadowed by a repository.
            record = entry.adopt(dir, sole_entry)?;
        }
    }
    let Some(record) = record else { return Ok(None) };
    snapshot(record, refresh, |record| {
        // Keep the refresh token single-use across processes, without holding
        // the lock needed by logout, login and migration during the HTTP request.
        let _refresh_lock = entry.lock_refresh(dir)?;
        let previous = entry.load(dir)?.context("the MCP sign-in changed before refresh")?;
        if previous != *record && previous["expires_at"].as_u64().is_none_or(|expires| expires > now()) {
            *record = previous;
            return Ok(());
        }
        *record = previous.clone();
        let (Some(refresh), Some(endpoint), Some(client)) = (record["refresh_token"].as_str(),
            record["token_endpoint"].as_str(), record["client_id"].as_str())
            else { bail!("the MCP sign-in has expired; run hrns mcp login again") };
        let mut pairs = vec![("grant_type", "refresh_token"), ("refresh_token", refresh),
            ("client_id", client), ("resource", entry.server.as_str())];
        if let Some(secret) = record["client_secret"].as_str() { pairs.push(("client_secret", secret)); }
        let fresh = request_refresh(endpoint, form(&pairs))
            .map_err(|_| err!("refreshing the MCP sign-in failed; run hrns mcp login again"))?;
        apply_tokens(record, &fresh)?;
        let _lock = crate::mcp_security::dispatcher::lock(dir)?;
        if entry.load(dir)?.as_ref() != Some(&previous) {
            bail!("the MCP sign-in changed during refresh");
        }
        entry.save(dir, record)
    })
}

fn snapshot(mut record: Value, refresh: bool, renew: impl FnOnce(&mut Value) -> Result<()>)
    -> Result<Option<Credential>> {
    let expires = record["expires_at"].as_u64().unwrap_or(u64::MAX);
    if refresh && expires <= now() + 60 {
        renew(&mut record)?;
    } else if expires <= now() {
        bail!("the MCP sign-in expired before sending");
    }
    credential(&record)
}

#[cfg(test)]
#[test]
fn mcp_security_oauth_uses_the_refreshed_snapshot_for_both_token_and_digest() {
    let expired = json!({"access_token":"old","refresh_token":"old-refresh","expires_at":1,
        "generation_id":"0123456789abcdef0123456789abcdef"});
    assert!(snapshot(expired.clone(), false, |_| panic!("send-time check must not refresh")).is_err());

    let mut saved = Value::Null;
    let captured = snapshot(expired, true, |record| {
        apply_tokens(record, &json!({"access_token":"fresh","refresh_token":"fresh-refresh","expires_in":3600}))?;
        saved = record.clone();
        Ok(())
    }).unwrap().unwrap();
    assert_eq!(captured.token, "fresh");
    let live = snapshot(saved.clone(), false, |_| panic!("a valid credential does not refresh")).unwrap().unwrap();
    assert_eq!(captured.digest, live.digest);
    assert_eq!(captured.generation_id, "0123456789abcdef0123456789abcdef");
    saved["access_token"] = json!("changed");
    let changed = snapshot(saved, false, |_| unreachable!()).unwrap().unwrap();
    assert_ne!(captured.digest, changed.digest);
}

#[cfg(test)]
#[test]
fn mcp_oauth_refresh_label_excludes_old_and_new_secrets() {
    let previous = json!({"access_token":"fixture-old-access","refresh_token":"fixture-old-refresh",
        "generation_id":"0123456789abcdef0123456789abcdef","account_label":"Previous workspace"});
    for (label, expected) in [
        ("New workspace", "New workspace"),
        ("Workspace fixture-old-access", "logged in (01234567)"),
        ("Workspace fixture-old-refresh", "logged in (01234567)"),
        ("Workspace fixture-identity", "logged in (01234567)"),
        ("Workspace fixture-\u{200e}identity", "logged in (01234567)"),
    ] {
        let mut record = previous.clone();
        apply_tokens(&mut record, &json!({"access_token":"fixture-new-access",
            "refresh_token":"fixture-new-refresh","id_token":"fixture-identity","userinfo":{"name":label}})).unwrap();
        assert_eq!(login_label(&record), expected);
        if expected.starts_with("logged in") {
            assert!(record["account_label"].is_null());
        }
    }
}

fn apply_tokens(record: &mut Value, tokens: &Value) -> Result<()> {
    let access = tokens["access_token"].as_str().context("the token answer has no access_token")?;
    let label = [&tokens["userinfo"], &tokens["user_info"], tokens].into_iter().find_map(|profile| {
        ["workspace_name", "team_name", "account_name", "workspace", "team", "account", "name", "preferred_username", "email"]
            .into_iter().find_map(|key| profile[key].as_str().or_else(|| profile[key]["name"].as_str()))
    }).or_else(|| record["account_label"].as_str())
        .and_then(|label| safe_label(label, &[record, tokens]));
    if let Some(label) = label {
        record["account_label"] = json!(label);
    } else if let Some(fields) = record.as_object_mut() {
        fields.remove("account_label");
    }
    record["access_token"] = json!(access);
    if let Some(refresh) = tokens["refresh_token"].as_str() { record["refresh_token"] = json!(refresh); }
    record["expires_at"] = match tokens["expires_in"].as_u64() { Some(seconds) => json!(now().saturating_add(seconds)), None => Value::Null };
    if let Some(scope) = tokens["scope"].as_str() { record["scope"] = json!(scope); }
    Ok(())
}

/// Forgets the sign-in for a server.
pub(crate) fn logout(entry: &Entry) -> Result<bool> {
    let Some(dir) = token_dir(false)? else { return Ok(false) };
    logout_in(&dir, entry)
}

fn logout_in(dir: &Confined, entry: &Entry) -> Result<bool> {
    let _lock = crate::mcp_security::dispatcher::lock(dir)?;
    entry.advance_revision(dir)?;
    // Keep a logout from falling back to an older URL-keyed sign-in.
    dir.write_private(&entry.signed_out(), b"")?;
    let removed = remove(dir, &entry.file())?;
    Ok(remove(dir, &entry.migration())? || removed)
}

fn random(bytes: usize) -> Result<String> {
    use base64::Engine;
    let mut buffer = vec![0; bytes];
    getrandom::getrandom(&mut buffer).context("no randomness for the sign-in")?;
    Ok(base64::engine::general_purpose::URL_SAFE_NO_PAD.encode(buffer))
}

fn begin_login(dir: &Confined, entry: &Entry) -> Result<String> {
    let _lock = crate::mcp_security::dispatcher::lock(dir)?;
    entry.advance_revision(dir)
}

fn finish_login(dir: &Confined, entry: &Entry, revision: &str, record: &Value) -> Result<()> {
    let _lock = crate::mcp_security::dispatcher::lock(dir)?;
    entry.verify_revision(dir, revision)?;
    entry.save(dir, record)?;
    remove(dir, &entry.migration())?;
    remove(dir, &entry.signed_out())?;
    Ok(())
}

#[cfg(test)]
mod tests;

/// Signs in to one declared HTTP server. `open_browser` false only prints the address (tests, SSH).
pub(crate) fn login(name: &str, entry: &Entry, spec: &Value, open_browser: bool,
    verify: impl Fn() -> Result<()>) -> Result<()> {
    let dir = token_dir(true)?.context("MCP OAuth token directory is unavailable")?;
    let revision = begin_login(&dir, entry)?;
    if entry.load(&dir)?.is_none() && (entry.legacy_file(&dir)?.is_some()
        || dir.private_leaf_exists(&entry.migration())?)
    {
        println!("Use the previous URL-wide sign-in for {name}? [y/N]");
        std::io::stdout().flush()?;
        let mut answer = String::new();
        io::stdin().read_line(&mut answer)?;
        if matches!(answer.trim(), "y" | "Y" | "yes" | "YES") {
            verify()?;
            let _lock = crate::mcp_security::dispatcher::lock(&dir)?;
            entry.verify_revision(&dir, &revision)?;
            if entry.load(&dir)?.is_none() && let Some(record) = entry.adopt(&dir, true)? {
                println!("Signed in to {name} ({})", login_label(&record));
                return Ok(());
            }
            bail!("the legacy MCP sign-in changed before confirmation; run the login again");
        }
    }
    use base64::Engine;
    use sha2::{Digest, Sha256};
    verify()?;
    let server = entry.server.as_str();
    let metadata_url = resource_metadata_url(server)?;
    let resource = get_json(&metadata_url)?.context("MCP server publishes no OAuth resource metadata")?;
    let issuer = resource["authorization_servers"].as_array().and_then(|a| a.first()).and_then(Value::as_str)
        .context("MCP OAuth resource metadata names no authorization server")?;
    let authorization = authorization_server_metadata(issuer)?;
    let authorize = authorization["authorization_endpoint"].as_str().filter(|u| allowed(u)).context("no authorization_endpoint")?;
    let token_endpoint = authorization["token_endpoint"].as_str().filter(|u| allowed(u)).context("no token_endpoint")?;
    if authorization["code_challenge_methods_supported"].as_array().is_some_and(|m| !m.iter().any(|v| v == "S256")) {
        bail!("MCP OAuth issuer does not support PKCE S256");
    }
    let listener = std::net::TcpListener::bind("127.0.0.1:0")?;
    let redirect = format!("http://127.0.0.1:{}/callback", listener.local_addr()?.port());
    // A configured client (`oauth.client_id`) is used as is; otherwise hrns registers itself.
    let (client_id, client_secret) = match spec["oauth"]["client_id"].as_str() {
        Some(id) => (id.to_owned(), spec["oauth"]["client_secret"].as_str().map(str::to_owned)),
        None => {
            let endpoint = authorization["registration_endpoint"].as_str().filter(|u| allowed(u))
                .context("the server allows no client registration; set oauth.client_id in the server's entry")?;
            let registered = post(endpoint, "application/json", json!({"client_name":"hrns","redirect_uris":[redirect],
                "grant_types":["authorization_code","refresh_token"],"response_types":["code"],"token_endpoint_auth_method":"none"}).to_string())?;
            (registered["client_id"].as_str().context("registration gave no client_id")?.to_owned(),
             registered["client_secret"].as_str().map(str::to_owned))
        }
    };
    let verifier = random(48)?;
    let challenge = base64::engine::general_purpose::URL_SAFE_NO_PAD.encode(Sha256::digest(verifier.as_bytes()));
    let state = random(24)?;
    let scope = spec["oauth"]["scope"].as_str().map(str::to_owned).or_else(|| resource["scopes_supported"].as_array()
        .map(|s| s.iter().filter_map(Value::as_str).collect::<Vec<_>>().join(" "))).unwrap_or_default();
    let mut query = vec![("response_type", "code"), ("client_id", client_id.as_str()), ("redirect_uri", redirect.as_str()),
        ("code_challenge", challenge.as_str()), ("code_challenge_method", "S256"), ("state", state.as_str()), ("resource", server)];
    if !scope.is_empty() { query.push(("scope", scope.as_str())); }
    let address = format!("{authorize}{}{}", if authorize.contains('?') { "&" } else { "?" }, form(&query));
    println!("Sign in to MCP server {name} in your browser:\n{address}");
    std::io::stdout().flush()?;
    if open_browser {
        let opener = if cfg!(target_os = "macos") { "open" } else { "xdg-open" };
        let _ = std::process::Command::new(opener).arg(&address).stdout(std::process::Stdio::null()).stderr(std::process::Stdio::null()).spawn();
    }
    let code = wait_for_code(&listener, &state)?;
    let mut pairs = vec![("grant_type", "authorization_code"), ("code", code.as_str()), ("redirect_uri", redirect.as_str()),
        ("client_id", client_id.as_str()), ("code_verifier", verifier.as_str()), ("resource", server)];
    if let Some(secret) = &client_secret { pairs.push(("client_secret", secret)); }
    verify()?;
    let tokens = post(token_endpoint, "application/x-www-form-urlencoded", form(&pairs))?;
    let mut record = json!({"issuer":issuer,"token_endpoint":token_endpoint,"client_id":client_id,
        "client_secret":client_secret,"scope":scope});
    entry.stamp(&mut record)?;
    apply_tokens(&mut record, &tokens)?;
    verify()?;
    finish_login(&dir, entry, &revision, &record)?;
    println!("Signed in to {name} ({})", login_label(&record));
    Ok(())
}

/// The one callback from the browser, within five minutes: its `state` must match.
fn wait_for_code(listener: &std::net::TcpListener, state: &str) -> Result<String> {
    listener.set_nonblocking(true)?;
    let deadline = std::time::Instant::now() + Duration::from_secs(300);
    while std::time::Instant::now() < deadline {
        let Ok((mut stream, _)) = listener.accept() else { std::thread::sleep(Duration::from_millis(50)); continue };
        stream.set_nonblocking(false)?;
        stream.set_read_timeout(Some(Duration::from_secs(10)))?;
        let mut buffer = [0u8; 8192];
        let read = stream.read(&mut buffer).unwrap_or(0);
        let head = String::from_utf8_lossy(&buffer[..read]);
        let target = head.lines().next().and_then(|line| line.split_whitespace().nth(1)).unwrap_or("");
        let Some(query) = target.strip_prefix("/callback?") else {
            let _ = stream.write_all(b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\nConnection: close\r\n\r\n");
            continue;
        };
        let field = |key: &str| query.split('&').find_map(|pair| pair.strip_prefix(&format!("{key}="))).map(decode);
        let (said, page) = match (field("code"), field("state"), field("error")) {
            (_, _, Some(error)) => (Err(err!("the sign-in was refused: {error}")), "The sign-in was refused. You can close this tab."),
            (Some(code), Some(given), None) if given == state => (Ok(code), "Signed in to the MCP server. You can close this tab and return to hrns."),
            _ => (Err(err!("the sign-in answer did not match this request")), "The sign-in answer did not match. Try hrns mcp login again."),
        };
        let _ = write!(stream, "HTTP/1.1 200 OK\r\nContent-Type: text/plain; charset=utf-8\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{page}", page.len());
        return said;
    }
    bail!("no sign-in arrived within five minutes")
}

fn decode(value: &str) -> String {
    let bytes = value.as_bytes();
    let mut out = Vec::new();
    let mut i = 0;
    while i < bytes.len() {
        let hex = bytes.get(i + 1..i + 3).and_then(|h| std::str::from_utf8(h).ok()).and_then(|h| u8::from_str_radix(h, 16).ok());
        match (bytes[i], hex) {
            (b'%', Some(byte)) => { out.push(byte); i += 3; }
            (b'+', _) => { out.push(b' '); i += 1; }
            (other, _) => { out.push(other); i += 1; }
        }
    }
    String::from_utf8_lossy(&out).into_owned()
}
