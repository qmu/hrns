//! `hrns mcp --http ADDR`: the same confined tools over Streamable HTTP, guarded by OAuth (the MCP
//! authorization spec). The server is its own authorization server: protected resource metadata,
//! authorization server metadata, dynamic client registration (public clients with loopback
//! redirects), an authorization code with PKCE S256, and refreshable bearer tokens. Approving a
//! client needs the owner's sign-in code, printed once on stderr at start; a page or process that
//! only reaches the port cannot approve itself. Clients, codes and tokens live in memory only, so a
//! restart signs everyone out. Loopback addresses only.
use super::{Audit, LIMIT, Server, error};
use crate::error::{Context, Result};
use serde_json::{Value, json};
use std::collections::HashMap;
use std::io::{Read, Write};
use std::net::{TcpListener, TcpStream};
use std::sync::atomic::Ordering;
use std::time::{Duration, Instant};

const ACCESS_SECONDS: u64 = 3600;
const MAX_ENTRIES: usize = 256;

fn random(bytes: usize) -> Result<String> {
    use base64::Engine;
    let mut buffer = vec![0; bytes];
    getrandom::getrandom(&mut buffer).context("no randomness for the server")?;
    Ok(base64::engine::general_purpose::URL_SAFE_NO_PAD.encode(buffer))
}

fn same(a: &str, b: &str) -> bool {
    a.len() == b.len() && a.bytes().zip(b.bytes()).fold(0u8, |acc, (x, y)| acc | (x ^ y)) == 0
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

fn encode(value: &str) -> String {
    value.bytes().map(|b| if b.is_ascii_alphanumeric() || b"-._~".contains(&b) { (b as char).to_string() } else { format!("%{b:02X}") }).collect()
}

fn fields(text: &str) -> HashMap<String, String> {
    text.split('&').filter(|p| !p.is_empty()).filter_map(|p| p.split_once('=').map(|(k, v)| (decode(k), decode(v)))).collect()
}

fn escape(text: &str) -> String {
    text.chars().map(|c| match c { '<' => "&lt;".into(), '>' => "&gt;".into(), '&' => "&amp;".into(), '"' => "&quot;".into(), '\'' => "&#39;".into(), c => c.to_string() }).collect()
}

fn loopback_redirect(uri: &str) -> bool {
    crate::mcp_client::local_http(uri) && !uri.contains('#')
}

struct Request {
    method: String,
    path: String,
    query: String,
    headers: HashMap<String, String>,
    body: Vec<u8>,
}

fn read_request(stream: &mut TcpStream) -> Result<Request> {
    stream.set_read_timeout(Some(Duration::from_secs(10)))?;
    let mut data = Vec::new();
    let mut buffer = [0u8; 8192];
    let end = loop {
        if let Some(at) = data.windows(4).position(|w| w == b"\r\n\r\n") { break at; }
        if data.len() > 16384 { bail!("request head too large"); }
        let read = stream.read(&mut buffer)?;
        if read == 0 { bail!("connection closed"); }
        data.extend_from_slice(&buffer[..read]);
    };
    let head = String::from_utf8_lossy(&data[..end]).into_owned();
    let mut lines = head.split("\r\n");
    let mut first = lines.next().unwrap_or("").split_whitespace();
    let method = first.next().unwrap_or("").to_owned();
    let target = first.next().unwrap_or("").to_owned();
    let headers: HashMap<String, String> = lines.filter_map(|l| l.split_once(':')).map(|(k, v)| (k.trim().to_ascii_lowercase(), v.trim().to_owned())).collect();
    let length: usize = headers.get("content-length").and_then(|v| v.parse().ok()).unwrap_or(0);
    if length > LIMIT { bail!("request body too large"); }
    let mut body = data[end + 4..].to_vec();
    while body.len() < length {
        let read = stream.read(&mut buffer)?;
        if read == 0 { bail!("connection closed"); }
        body.extend_from_slice(&buffer[..read]);
    }
    body.truncate(length);
    let (path, query) = target.split_once('?').map(|(p, q)| (p.to_owned(), q.to_owned())).unwrap_or((target, String::new()));
    Ok(Request { method, path, query, headers, body })
}

struct Reply {
    status: u16,
    kind: &'static str,
    headers: Vec<(String, String)>,
    body: Vec<u8>,
}

impl Reply {
    fn json(status: u16, value: Value) -> Self {
        Reply { status, kind: "application/json", headers: vec![], body: value.to_string().into_bytes() }
    }
    fn page(status: u16, html: String) -> Self {
        Reply { status, kind: "text/html; charset=utf-8", headers: vec![
            ("Content-Security-Policy".into(), "default-src 'none'; style-src 'unsafe-inline'; form-action 'self' http://127.0.0.1:* http://localhost:*; frame-ancestors 'none'".into()),
            ("X-Frame-Options".into(), "DENY".into())], body: html.into_bytes() }
    }
    fn redirect(location: String) -> Self {
        Reply { status: 302, kind: "text/plain", headers: vec![("Location".into(), location)], body: vec![] }
    }
    fn empty(status: u16) -> Self { Reply { status, kind: "text/plain", headers: vec![], body: vec![] } }
    fn send(self, stream: &mut TcpStream) -> Result<()> {
        let reason = match self.status { 200 => "OK", 201 => "Created", 202 => "Accepted", 302 => "Found", 400 => "Bad Request",
            401 => "Unauthorized", 403 => "Forbidden", 404 => "Not Found", 405 => "Method Not Allowed", _ => "Error" };
        let mut head = format!("HTTP/1.1 {} {reason}\r\nContent-Type: {}\r\nContent-Length: {}\r\nCache-Control: no-store\r\nConnection: close\r\n",
            self.status, self.kind, self.body.len());
        for (k, v) in &self.headers { head.push_str(&format!("{k}: {v}\r\n")); }
        head.push_str("\r\n");
        stream.write_all(head.as_bytes())?;
        stream.write_all(&self.body)?;
        Ok(stream.flush()?)
    }
}

struct Client { redirects: Vec<String>, name: String }
struct Pending { client: String, redirect: String, challenge: String, state: String, tries: u8, made: Instant }
struct Code { client: String, redirect: String, challenge: String, made: Instant }
struct Token { client: String, until: Instant }

struct Authority {
    base: String,
    owner_code: String,
    clients: HashMap<String, Client>,
    pending: HashMap<String, Pending>,
    codes: HashMap<String, Code>,
    access: HashMap<String, Token>,
    refresh: HashMap<String, String>,
}

impl Authority {
    fn resource(&self) -> String { format!("{}/mcp", self.base) }

    fn metadata(&self, path: &str) -> Option<Reply> {
        match path {
            "/.well-known/oauth-protected-resource" | "/.well-known/oauth-protected-resource/mcp" =>
                Some(Reply::json(200, json!({"resource":self.resource(),"authorization_servers":[self.base],"bearer_methods_supported":["header"]}))),
            "/.well-known/oauth-authorization-server" => Some(Reply::json(200, json!({
                "issuer":self.base,"authorization_endpoint":format!("{}/authorize",self.base),"token_endpoint":format!("{}/token",self.base),
                "registration_endpoint":format!("{}/register",self.base),"response_types_supported":["code"],
                "grant_types_supported":["authorization_code","refresh_token"],"code_challenge_methods_supported":["S256"],
                "token_endpoint_auth_methods_supported":["none"]}))),
            _ => None,
        }
    }

    fn register(&mut self, body: &[u8]) -> Result<Reply> {
        let asked: Value = serde_json::from_slice(body).unwrap_or(Value::Null);
        let redirects: Vec<String> = asked["redirect_uris"].as_array().into_iter().flatten().filter_map(Value::as_str).map(str::to_owned).collect();
        if redirects.is_empty() || redirects.len() > 4 || !redirects.iter().all(|r| loopback_redirect(r)) {
            return Ok(Reply::json(400, json!({"error":"invalid_redirect_uri","error_description":"only loopback http redirects are allowed"})));
        }
        if self.clients.len() >= MAX_ENTRIES { return Ok(Reply::json(400, json!({"error":"invalid_client_metadata","error_description":"too many clients"}))); }
        let name: String = asked["client_name"].as_str().unwrap_or("MCP client").chars().take(80).collect();
        let id = random(18)?;
        self.clients.insert(id.clone(), Client { redirects: redirects.clone(), name: name.clone() });
        Ok(Reply::json(201, json!({"client_id":id,"client_name":name,"redirect_uris":redirects,"grant_types":["authorization_code","refresh_token"],
            "response_types":["code"],"token_endpoint_auth_method":"none"})))
    }

    fn consent(&self, id: &str, note: &str) -> Reply {
        let pending = &self.pending[id];
        let name = self.clients.get(&pending.client).map(|c| c.name.as_str()).unwrap_or("");
        Reply::page(200, format!(r#"<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>hrns MCP サインイン</title><style>body{{font-family:system-ui,sans-serif;max-width:28rem;margin:3rem auto;padding:0 1rem;color:#222;background:#fafafa}}
input{{font-size:1.1rem;padding:.4rem;width:100%;box-sizing:border-box}}button{{font-size:1rem;padding:.5rem 1.2rem;margin:.8rem .5rem 0 0}}.note{{color:#b00}}</style></head>
<body><h1>MCP サーバーへのアクセス</h1><p><strong>{}</strong> が、このサーバー（{}）の道具を使う許可を求めています。</p>
<form method="post" action="/authorize"><input type="hidden" name="request" value="{}">
<label>サインインコード（サーバーの起動時に表示）<br><input name="code" autocomplete="off" autofocus></label>
<p class="note">{}</p><button name="decision" value="allow">許可</button><button name="decision" value="deny">拒否</button></form></body></html>"#,
            escape(name), escape(&self.base), escape(id), escape(note)))
    }

    fn authorize_get(&mut self, query: &str) -> Result<Reply> {
        let q = fields(query);
        let get = |k: &str| q.get(k).map(String::as_str).unwrap_or("");
        let Some(client) = self.clients.get(get("client_id")) else { return Ok(Reply::page(400, "<p>不明なクライアントです。</p>".into())) };
        let redirect = get("redirect_uri");
        if !client.redirects.iter().any(|r| r == redirect) { return Ok(Reply::page(400, "<p>登録されていない戻り先です。</p>".into())); }
        let back = |error: &str| Reply::redirect(format!("{redirect}{}error={error}&state={}", if redirect.contains('?') { "&" } else { "?" }, encode(get("state"))));
        if get("response_type") != "code" { return Ok(back("unsupported_response_type")); }
        if get("code_challenge_method") != "S256" || get("code_challenge").len() < 43 { return Ok(back("invalid_request")); }
        if !get("resource").is_empty() && get("resource") != self.resource() { return Ok(back("invalid_target")); }
        self.pending.retain(|_, p| p.made.elapsed() < Duration::from_secs(600));
        if self.pending.len() >= MAX_ENTRIES { return Ok(back("temporarily_unavailable")); }
        let id = random(18)?;
        self.pending.insert(id.clone(), Pending { client: get("client_id").into(), redirect: redirect.into(), challenge: get("code_challenge").into(),
            state: get("state").into(), tries: 0, made: Instant::now() });
        Ok(self.consent(&id, ""))
    }

    fn authorize_post(&mut self, body: &[u8], headers: &HashMap<String, String>) -> Result<Reply> {
        // A form posted from another site is refused before anything else.
        if let Some(origin) = headers.get("origin") && origin != "null" && origin != &self.base {
            return Ok(Reply::page(403, "<p>別のサイトからの送信は受け付けません。</p>".into()));
        }
        let f = fields(&String::from_utf8_lossy(body));
        let get = |k: &str| f.get(k).map(String::as_str).unwrap_or("");
        let id = get("request").to_owned();
        let Some(pending) = self.pending.get_mut(&id) else { return Ok(Reply::page(400, "<p>この依頼は期限切れです。もう一度サインインを始めてください。</p>".into())) };
        let join = if pending.redirect.contains('?') { "&" } else { "?" };
        if get("decision") != "allow" {
            let p = self.pending.remove(&id).unwrap();
            return Ok(Reply::redirect(format!("{}{join}error=access_denied&state={}", p.redirect, encode(&p.state))));
        }
        if !same(get("code").trim(), &self.owner_code) {
            pending.tries += 1;
            if pending.tries >= 5 {
                let p = self.pending.remove(&id).unwrap();
                return Ok(Reply::redirect(format!("{}{join}error=access_denied&state={}", p.redirect, encode(&p.state))));
            }
            return Ok(self.consent(&id, "サインインコードが違います。"));
        }
        let p = self.pending.remove(&id).unwrap();
        self.codes.retain(|_, c| c.made.elapsed() < Duration::from_secs(60));
        let code = random(24)?;
        self.codes.insert(code.clone(), Code { client: p.client, redirect: p.redirect.clone(), challenge: p.challenge, made: Instant::now() });
        Ok(Reply::redirect(format!("{}{join}code={}&state={}", p.redirect, encode(&code), encode(&p.state))))
    }

    fn issue(&mut self, client: String) -> Result<Value> {
        self.access.retain(|_, t| t.until > Instant::now());
        if self.access.len() >= MAX_ENTRIES || self.refresh.len() >= MAX_ENTRIES { bail!("too many tokens"); }
        let access = random(32)?;
        let refresh = random(32)?;
        self.access.insert(access.clone(), Token { client: client.clone(), until: Instant::now() + Duration::from_secs(ACCESS_SECONDS) });
        self.refresh.insert(refresh.clone(), client);
        Ok(json!({"access_token":access,"token_type":"Bearer","expires_in":ACCESS_SECONDS,"refresh_token":refresh}))
    }

    fn token(&mut self, body: &[u8]) -> Result<Reply> {
        use base64::Engine;
        use sha2::{Digest, Sha256};
        let f = fields(&String::from_utf8_lossy(body));
        let get = |k: &str| f.get(k).map(String::as_str).unwrap_or("");
        let bad = |what: &str| Ok(Reply::json(400, json!({"error":what})));
        if !get("resource").is_empty() && get("resource") != self.resource() { return bad("invalid_target"); }
        match get("grant_type") {
            "authorization_code" => {
                let Some(code) = self.codes.remove(get("code")) else { return bad("invalid_grant") };
                let expected = base64::engine::general_purpose::URL_SAFE_NO_PAD.encode(Sha256::digest(get("code_verifier").as_bytes()));
                if code.made.elapsed() > Duration::from_secs(60) || code.client != get("client_id") || code.redirect != get("redirect_uri")
                    || !same(&expected, &code.challenge) { return bad("invalid_grant"); }
                Ok(Reply::json(200, self.issue(code.client)?))
            }
            "refresh_token" => {
                let client = get("client_id");
                match self.refresh.get(get("refresh_token")) {
                    Some(owner) if owner == client => {}
                    _ => return bad("invalid_grant"),
                }
                self.refresh.remove(get("refresh_token"));
                // The old access tokens of this client stay valid until they expire.
                Ok(Reply::json(200, self.issue(client.to_owned())?))
            }
            _ => bad("unsupported_grant_type"),
        }
    }

    fn allowed(&self, headers: &HashMap<String, String>) -> bool {
        headers.get("authorization").and_then(|v| v.strip_prefix("Bearer ")).and_then(|t| self.access.get(t.trim()))
            .is_some_and(|t| t.until > Instant::now() && self.clients.contains_key(&t.client))
    }
}

pub(super) fn serve<'a>(listen: &str, make: impl Fn() -> Server<'a>, audit: &mut Audit) -> Result<()> {
    let listener = TcpListener::bind(listen).context(&format!("cannot listen on {listen}"))?;
    let address = listener.local_addr()?;
    if !address.ip().is_loopback() { bail!("hrns mcp --http listens on loopback addresses only"); }
    let base = format!("http://{address}");
    let mut authority = Authority { base: base.clone(), owner_code: random(9)?, clients: HashMap::new(), pending: HashMap::new(),
        codes: HashMap::new(), access: HashMap::new(), refresh: HashMap::new() };
    eprintln!("hrns MCP server: {base}/mcp\nsign-in code: {}", authority.owner_code);
    let mut sessions: HashMap<String, Server<'a>> = HashMap::new();
    // Each connection is read on its own thread, so a silent connection (a browser's preconnect)
    // never holds up the others; requests are handled one at a time here.
    let (sender, requests) = std::sync::mpsc::channel::<(TcpStream, Result<Request>)>();
    let readers = std::sync::Arc::new(std::sync::atomic::AtomicUsize::new(0));
    {
        let readers = readers.clone();
        std::thread::spawn(move || {
            for stream in listener.incoming() {
                let Ok(mut stream) = stream else { continue };
                if readers.load(Ordering::Relaxed) >= 32 { continue; }
                readers.fetch_add(1, Ordering::Relaxed);
                let (sender, readers) = (sender.clone(), readers.clone());
                std::thread::spawn(move || {
                    let request = read_request(&mut stream);
                    readers.fetch_sub(1, Ordering::Relaxed);
                    let _ = sender.send((stream, request));
                });
            }
        });
    }
    while !crate::CANCELLED.load(Ordering::Relaxed) {
        let (mut stream, request) = match requests.recv_timeout(Duration::from_millis(100)) {
            Ok(pair) => pair,
            Err(std::sync::mpsc::RecvTimeoutError::Timeout) => continue,
            Err(_) => break,
        };
        let Ok(request) = request else { let _ = Reply::empty(400).send(&mut stream); continue };
        let reply = match (request.method.as_str(), request.path.as_str()) {
            ("GET", path) if authority.metadata(path).is_some() => authority.metadata(path).unwrap(),
            ("POST", "/register") => authority.register(&request.body)?,
            ("GET", "/authorize") => authority.authorize_get(&request.query)?,
            ("POST", "/authorize") => authority.authorize_post(&request.body, &request.headers)?,
            ("POST", "/token") => authority.token(&request.body)?,
            (_, "/mcp") if !authority.allowed(&request.headers) => {
                let mut reply = Reply::json(401, json!({"error":"invalid_token"}));
                reply.headers.push(("WWW-Authenticate".into(),
                    format!("Bearer resource_metadata=\"{base}/.well-known/oauth-protected-resource/mcp\"")));
                reply
            }
            ("POST", "/mcp") => mcp(&request, &make, &mut sessions, audit)?,
            ("DELETE", "/mcp") => {
                request.headers.get("mcp-session-id").map(|id| sessions.remove(id));
                Reply::empty(200)
            }
            (_, "/mcp") => Reply::empty(405),
            _ => Reply::empty(404),
        };
        let _ = reply.send(&mut stream);
    }
    Ok(())
}

fn mcp<'a>(request: &Request, make: &impl Fn() -> Server<'a>, sessions: &mut HashMap<String, Server<'a>>, audit: &mut Audit) -> Result<Reply> {
    let message = match crate::controller::json::parse(&request.body) {
        Ok(message) => message,
        Err(_) => return Ok(Reply::json(400, error(Value::Null, -32700, "invalid JSON request"))),
    };
    audit.record("request", Some(&message))?;
    let session = request.headers.get("mcp-session-id").cloned();
    if message["method"] == "initialize" {
        if sessions.len() >= 64 { return Ok(Reply::json(400, error(message["id"].clone(), -32603, "too many sessions"))); }
        let id = random(18)?;
        let mut server = make();
        let reply = server.handle(message);
        sessions.insert(id.clone(), server);
        let mut out = Reply::json(200, reply);
        out.headers.push(("Mcp-Session-Id".into(), id));
        return Ok(out);
    }
    let Some(server) = session.as_ref().and_then(|id| sessions.get_mut(id)) else {
        return Ok(Reply::json(404, error(message["id"].clone(), -32001, "unknown or missing session")));
    };
    let reply = server.handle(message);
    if reply.is_null() { return Ok(Reply::empty(202)); }
    Ok(Reply::json(200, reply))
}

