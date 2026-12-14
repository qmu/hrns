//! OAuth for remote MCP servers (the MCP authorization spec): `hrns mcp login NAME` finds the
//! server's authorization server (protected resource metadata, then authorization server
//! metadata), registers hrns as a public client when the server allows it (RFC 7591), and signs in
//! with an authorization code and PKCE through the browser and a callback on 127.0.0.1. The tokens
//! stay in `~/.hrns/mcp-oauth/` (0600), are added to that server's requests by hrns, refreshed when
//! they expire, and never reach the model or the tools.
use crate::error::{Context, Result};
use serde_json::{Value, json};
use std::io::{Read, Write};
use std::path::PathBuf;
use std::time::{Duration, SystemTime, UNIX_EPOCH};

fn agent() -> ureq::Agent {
    ureq::Agent::config_builder().timeout_global(Some(Duration::from_secs(30))).max_redirects(0)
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
    if !allowed(url) { bail!("{url} is not https"); }
    let mut response = agent().get(url).header("Accept", "application/json").call().map_err(|e| err!("{url}: {e}"))?;
    if response.status().as_u16() == 404 { return Ok(None); }
    if !response.status().is_success() { bail!("{url} answered HTTP {}", response.status().as_u16()); }
    let mut body = String::new();
    response.body_mut().as_reader().take(1024 * 1024).read_to_string(&mut body)?;
    Ok(Some(serde_json::from_str(&body).context(&format!("{url} did not answer JSON"))?))
}

fn post(url: &str, kind: &str, body: String) -> Result<Value> {
    if !allowed(url) { bail!("{url} is not https"); }
    let mut response = agent().post(url).header("Content-Type", kind).header("Accept", "application/json")
        .send(body).map_err(|e| err!("{url}: {e}"))?;
    let status = response.status().as_u16();
    let mut text = String::new();
    response.body_mut().as_reader().take(1024 * 1024).read_to_string(&mut text)?;
    let value: Value = serde_json::from_str(&text).unwrap_or(json!({}));
    if !(200..300).contains(&status) {
        bail!("{url} answered HTTP {status}{}", value["error"].as_str().map(|e| format!(": {e}")).unwrap_or_default());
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
        .header("Accept", "application/json, text/event-stream").send(probe.to_string()).map_err(|e| err!("{server}: {e}"))?;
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
    bail!("{issuer} publishes no authorization server metadata")
}

fn token_dir() -> Result<PathBuf> {
    let home = std::env::var_os("HOME").context("HOME is not set")?;
    let dir = PathBuf::from(home).join(".hrns/mcp-oauth");
    std::fs::create_dir_all(&dir)?;
    use std::os::unix::fs::PermissionsExt;
    std::fs::set_permissions(&dir, std::fs::Permissions::from_mode(0o700))?;
    Ok(dir)
}

fn token_file(server_url: &str) -> Result<PathBuf> {
    use sha2::{Digest, Sha256};
    let digest: String = Sha256::digest(server_url.as_bytes()).iter().take(16).map(|b| format!("{b:02x}")).collect();
    Ok(token_dir()?.join(format!("{digest}.json")))
}

fn save(server_url: &str, record: &Value) -> Result<()> {
    use std::os::unix::fs::OpenOptionsExt;
    let path = token_file(server_url)?;
    let temporary = path.with_extension("tmp");
    let mut file = std::fs::OpenOptions::new().write(true).create(true).truncate(true).mode(0o600).open(&temporary)?;
    file.write_all(serde_json::to_string(record)?.as_bytes())?;
    file.sync_all()?;
    std::fs::rename(&temporary, &path)?;
    Ok(())
}

fn load(server_url: &str) -> Option<Value> {
    serde_json::from_str(&std::fs::read_to_string(token_file(server_url).ok()?).ok()?).ok()
}

pub(crate) struct Credential {
    pub(crate) token: String,
    pub(crate) digest: String,
    pub(crate) refresh_due: bool,
}

fn credential(record: &Value) -> Result<Option<Credential>> {
    Ok(record["access_token"].as_str().map(|token| -> Result<_> {
        Ok(Credential {
            token: token.to_owned(),
            digest: crate::mcp_security::dispatcher::digest(&serde_json::to_vec(record)?),
            refresh_due: record["expires_at"].as_u64().is_some_and(|expires| expires <= now() + 60),
        })
    }).transpose()?)
}

/// Capture the token and binding together. Only the initial capture may refresh.
pub(crate) fn credential_snapshot(server_url: &str, refresh: bool) -> Result<Option<Credential>> {
    let Some(record) = load(server_url) else { return Ok(None) };
    snapshot(record, refresh, |record| {
        let (Some(refresh), Some(endpoint), Some(client)) = (record["refresh_token"].as_str(),
            record["token_endpoint"].as_str(), record["client_id"].as_str())
            else { bail!("the MCP sign-in has expired; run hrns mcp login again") };
        let mut pairs = vec![("grant_type", "refresh_token"), ("refresh_token", refresh),
            ("client_id", client), ("resource", server_url)];
        if let Some(secret) = record["client_secret"].as_str() { pairs.push(("client_secret", secret)); }
        let fresh = post(endpoint, "application/x-www-form-urlencoded", form(&pairs))
            .map_err(|_| err!("refreshing the MCP sign-in failed; run hrns mcp login again"))?;
        apply_tokens(record, &fresh)?;
        save(server_url, record)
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
    let expired = json!({"access_token":"old","refresh_token":"old-refresh","expires_at":1});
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
    saved["access_token"] = json!("changed");
    let changed = snapshot(saved, false, |_| unreachable!()).unwrap().unwrap();
    assert_ne!(captured.digest, changed.digest);
}

fn apply_tokens(record: &mut Value, tokens: &Value) -> Result<()> {
    record["access_token"] = json!(tokens["access_token"].as_str().context("the token answer has no access_token")?);
    if let Some(refresh) = tokens["refresh_token"].as_str() { record["refresh_token"] = json!(refresh); }
    record["expires_at"] = match tokens["expires_in"].as_u64() { Some(seconds) => json!(now() + seconds), None => Value::Null };
    Ok(())
}

/// Forgets the sign-in for a server.
pub(crate) fn logout(server_url: &str) -> Result<bool> {
    match std::fs::remove_file(token_file(server_url)?) {
        Ok(()) => Ok(true),
        Err(error) if error.kind() == std::io::ErrorKind::NotFound => Ok(false),
        Err(error) => Err(error.into()),
    }
}

fn random(bytes: usize) -> Result<String> {
    use base64::Engine;
    let mut buffer = vec![0; bytes];
    getrandom::getrandom(&mut buffer).context("no randomness for the sign-in")?;
    Ok(base64::engine::general_purpose::URL_SAFE_NO_PAD.encode(buffer))
}

/// Signs in to one declared HTTP server. `open_browser` false only prints the address (tests, SSH).
pub(crate) fn login(name: &str, spec: &Value, open_browser: bool) -> Result<()> {
    use base64::Engine;
    use sha2::{Digest, Sha256};
    let server = spec["url"].as_str().filter(|u| allowed(u)).context("the server needs an https:// url")?;
    let metadata_url = resource_metadata_url(server)?;
    let resource = get_json(&metadata_url)?.context(&format!("{server} publishes no OAuth metadata ({metadata_url})"))?;
    let issuer = resource["authorization_servers"].as_array().and_then(|a| a.first()).and_then(Value::as_str)
        .context(&format!("{metadata_url} names no authorization server"))?;
    let authorization = authorization_server_metadata(issuer)?;
    let authorize = authorization["authorization_endpoint"].as_str().filter(|u| allowed(u)).context("no authorization_endpoint")?;
    let token_endpoint = authorization["token_endpoint"].as_str().filter(|u| allowed(u)).context("no token_endpoint")?;
    if authorization["code_challenge_methods_supported"].as_array().is_some_and(|m| !m.iter().any(|v| v == "S256")) {
        bail!("{issuer} does not support PKCE S256");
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
    let tokens = post(token_endpoint, "application/x-www-form-urlencoded", form(&pairs))?;
    let mut record = json!({"server":server,"token_endpoint":token_endpoint,"client_id":client_id,"client_secret":client_secret});
    apply_tokens(&mut record, &tokens)?;
    save(server, &record)?;
    println!("Signed in to {name}. hrns keeps the token in ~/.hrns/mcp-oauth/ and adds it to this server's requests.");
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
