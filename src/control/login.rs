//! Bounded loopback Authorization Code + PKCE flow. Never logs callbacks/tokens.
use crate::controller::{
    error::{Context, Result},
    encode_form_component as encode,
    oauth::{self, Http},
    store::Store,
};
use serde_json::json;
use std::{
    collections::BTreeMap,
    io::{Read, Write},
    net::{TcpListener, TcpStream},
    thread,
    time::{Duration, Instant},
};

fn random_hex() -> Result<String> {
    let mut bytes = [0u8; 32];
    aws_lc_rs::rand::fill(&mut bytes)?;
    Ok(bytes.iter().map(|byte| format!("{byte:02x}")).collect())
}
fn decode(value: &str) -> Result<String> {
    let mut bytes = Vec::new();
    let mut source = value.as_bytes().iter().copied();
    while let Some(byte) = source.next() {
        bytes.push(match byte {
            b'+' => b' ',
            b'%' => {
                let a = source
                    .next()
                    .and_then(|v| (v as char).to_digit(16))
                    .context("bad percent escape")?;
                let b = source
                    .next()
                    .and_then(|v| (v as char).to_digit(16))
                    .context("bad percent escape")?;
                (a * 16 + b) as u8
            }
            value => value,
        });
    }
    let value = String::from_utf8(bytes)?;
    if value.chars().any(char::is_control) {
        bail!("control character in callback");
    }
    Ok(value)
}
fn challenge(verifier: &str) -> String {
    // Base64url without padding; SHA-256 and randomness use maintained AWS-LC.
    const TABLE: &[u8] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_";
    let hash = aws_lc_rs::digest::digest(&aws_lc_rs::digest::SHA256, verifier.as_bytes());
    let mut result = String::new();
    let mut bits = 0u32;
    let mut count = 0;
    for byte in hash.as_ref() {
        bits = (bits << 8) | *byte as u32;
        count += 8;
        while count >= 6 {
            count -= 6;
            result.push(TABLE[((bits >> count) & 63) as usize] as char);
        }
    }
    if count > 0 {
        result.push(TABLE[((bits << (6 - count)) & 63) as usize] as char);
    }
    result
}

enum Callback {
    Code(String, String),
    Denied,
}
fn callback(target: &str, state: &str, existing: Option<&str>) -> Result<Callback> {
    if target.len() > 8192 || target.contains('#') {
        bail!("invalid callback target");
    }
    let (path, query) = target.split_once('?').context("callback query missing")?;
    if path != "/auth/callback" {
        bail!("invalid callback path");
    }
    let mut values = BTreeMap::new();
    for pair in query.split('&') {
        if values.len() >= 12 {
            bail!("callback parameter bound");
        }
        let (key, value) = pair.split_once('=').unwrap_or((pair, ""));
        if values.insert(decode(key)?, decode(value)?).is_some() {
            bail!("duplicate callback field");
        }
    }
    let supplied = values.get("state").context("callback state missing")?;
    aws_lc_rs::constant_time::verify_slices_are_equal(supplied.as_bytes(), state.as_bytes())?;
    if values.contains_key("error") {
        return Ok(Callback::Denied);
    }
    let client = values
        .get("client_id")
        .map(String::as_str)
        .or(existing)
        .context("issued client missing")?;
    if client.is_empty()
        || client.len() > 256
        || client == "dynamic_agent_client"
        || existing.is_some_and(|old| old != client)
    {
        bail!("issued client mismatch");
    }
    let code = values
        .get("code")
        .filter(|v| !v.is_empty())
        .context("authorization code missing")?;
    Ok(Callback::Code(code.clone(), client.to_owned()))
}

fn request(stream: &mut TcpStream, host: &str) -> Result<String> {
    // Accepted sockets can inherit the listener's nonblocking mode on macOS.
    // Use bounded blocking reads so fragmented browser headers are accepted.
    stream.set_nonblocking(false)?;
    stream.set_read_timeout(Some(Duration::from_secs(3)))?;
    stream.set_write_timeout(Some(Duration::from_secs(3)))?;
    let deadline = Instant::now() + Duration::from_secs(3);
    let mut data = Vec::new();
    loop {
        if crate::controller::stopped() || Instant::now() >= deadline || data.len() >= 16384 {
            bail!("callback deadline or bound");
        }
        let mut bytes = [0u8; 512];
        stream.set_read_timeout(Some(
            deadline
                .saturating_duration_since(Instant::now())
                .max(Duration::from_millis(1)),
        ))?;
        let size = stream.read(&mut bytes)?;
        if size == 0 {
            bail!("callback disconnected");
        }
        if data.len() + size > 16384 {
            bail!("callback header bound");
        }
        data.extend_from_slice(&bytes[..size]);
        if data.windows(4).any(|v| v == b"\r\n\r\n") {
            break;
        }
    }
    let text = std::str::from_utf8(&data)?;
    let (headers, body) = text.split_once("\r\n\r\n").context("bad HTTP headers")?;
    if !body.is_empty() {
        bail!("callback body forbidden");
    }
    let mut lines = headers.split("\r\n");
    let parts: Vec<_> = lines
        .next()
        .context("request missing")?
        .split(' ')
        .collect();
    if parts.len() != 3 || parts[0] != "GET" || !matches!(parts[2], "HTTP/1.0" | "HTTP/1.1") {
        bail!("bad HTTP request");
    }
    let mut seen = BTreeMap::new();
    for line in lines {
        let (key, value) = line.split_once(':').context("invalid header")?;
        if key.is_empty()
            || !key.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'-')
            || value.chars().any(|c| c.is_control() && c != '\t')
            || seen
                .insert(key.to_ascii_lowercase(), value.trim())
                .is_some()
        {
            bail!("invalid or duplicate header");
        }
    }
    if seen.get("host") != Some(&host)
        || seen.contains_key("transfer-encoding")
        || seen.get("content-length").is_some_and(|v| *v != "0")
    {
        bail!("unexpected callback host/body");
    }
    Ok(parts[1].to_owned())
}
fn reply(stream: &mut TcpStream, callback: Option<&Callback>) {
    let (status, body) = match callback {
        Some(Callback::Code(..)) => ("200 OK",
            "認証の応答を受け取りました。HRNS の端末に戻り、接続結果を確認してください。"),
        Some(Callback::Denied) => ("400 Bad Request",
            "認証は完了しませんでした。端末に戻り、もう一度接続する場合は同じログイン操作を開始してください。"),
        None => ("400 Bad Request",
            "この画面の応答を現在の認証で確認できませんでした。HRNS が開いた最新の認証画面で続けてください。端末で認証が終了している場合は、同じログイン操作をやり直してください。"),
    };
    let _ = write!(
        stream,
        "HTTP/1.1 {status}\r\nContent-Type: text/plain; charset=utf-8\r\nCache-Control: no-store\r\nReferrer-Policy: no-referrer\r\nConnection: close\r\nContent-Length: {}\r\n\r\n{body}",
        body.len()
    );
}

/// While the browser sign-in is pending, `c` copies the URL (as in Claude Code), and
/// Esc or Ctrl-C cancels only this login. Ctrl-C arrives as a key rather than a
/// signal, so a TUI that launched the login keeps running. The original terminal
/// mode returns when the login ends.
struct CopyKey(libc::termios);

impl CopyKey {
    fn new() -> Option<Self> {
        use std::io::IsTerminal;
        if !std::io::stdin().is_terminal() || !std::io::stdout().is_terminal() { return None; }
        let mut original = unsafe { std::mem::zeroed::<libc::termios>() };
        if unsafe { libc::tcgetattr(0, &mut original) } != 0 { return None; }
        let mut keys = original;
        keys.c_lflag &= !(libc::ICANON | libc::ECHO | libc::ISIG);
        keys.c_cc[libc::VMIN] = 1;
        keys.c_cc[libc::VTIME] = 0;
        if unsafe { libc::tcsetattr(0, libc::TCSANOW, &keys) } != 0 { return None; }
        Some(Self(original))
    }

    fn listen(&self, url: String) {
        let original = self.0;
        thread::spawn(move || {
            let mut byte = [0u8; 1];
            while std::io::stdin().read(&mut byte).is_ok_and(|n| n == 1) {
                if byte[0] == 0x1b || byte[0] == 0x03 {
                    unsafe { libc::tcsetattr(0, libc::TCSANOW, &original); }
                    println!("ログインを取り消しました。");
                    let _ = std::io::stdout().flush();
                    std::process::exit(130);
                }
                if byte[0] == b'c' || byte[0] == b'C' {
                    let copied = copy_url(&url);
                    println!("{}", if copied { "URL をコピーしました。" } else { "コピーできませんでした。上の URL を選択してコピーしてください。" });
                    let _ = std::io::stdout().flush();
                }
            }
        });
    }
}

impl Drop for CopyKey {
    fn drop(&mut self) { unsafe { libc::tcsetattr(0, libc::TCSANOW, &self.0); } }
}

fn copy_url(url: &str) -> bool {
    use std::process::{Command, Stdio};
    if cfg!(target_os = "macos")
        && let Ok(mut child) = Command::new("/usr/bin/pbcopy").stdin(Stdio::piped()).stdout(Stdio::null()).stderr(Stdio::null()).spawn()
    {
        let wrote = child.stdin.take().is_some_and(|mut input| input.write_all(url.as_bytes()).is_ok());
        return child.wait().is_ok_and(|status| status.success()) && wrote;
    }
    // Elsewhere ask the terminal itself (OSC 52), which also works over SSH.
    use base64::Engine;
    print!("\x1b]52;c;{}\x07", base64::engine::general_purpose::STANDARD.encode(url));
    std::io::stdout().flush().is_ok()
}

pub fn login(store: &Store) -> Result<()> {
    // Sign in with ChatGPT registration is OpenAI's documented route for open-source
    // apps. The borrowed Codex client stays only as an explicit opt-in for existing setups.
    let codex = std::env::var("HRNS_LOGIN_ROUTE").as_deref() == Ok("codex");
    let keys = CopyKey::new();
    let result = login_with(store, &mut Http::new(), Duration::from_secs(600), codex, |url| {
        use std::io::IsTerminal;
        if std::io::stdout().is_terminal() {
            // Never resolve a browser launcher from the project or pass the URL to a shell.
            let launcher = if cfg!(target_os = "macos") { "/usr/bin/open" } else { "/usr/bin/xdg-open" };
            use std::process::{Command, Stdio};
            if let Ok(mut child) = Command::new(launcher).arg(url)
                .stdin(Stdio::null()).stdout(Stdio::null()).stderr(Stdio::null()).spawn()
            {
                thread::spawn(move || { let _ = child.wait(); });
            }
            println!("ブラウザーで ChatGPT にログインしてください。画面が開かない場合は次の URL を開いてください。");
            if let Some(keys) = &keys {
                println!("c で URL をコピー、Esc で取り消し。");
                keys.listen(url.to_owned());
            }
        }
        println!("Continue with ChatGPT (hrns):\n{url}");
        std::io::stdout().flush()?;
        Ok(())
    });
    drop(keys);
    result?;
    println!("hrns: ChatGPT authorization validated and saved securely.");
    Ok(())
}

fn login_with<T: oauth::LoginTransport>(
    store: &Store,
    http: &mut T,
    timeout: Duration,
    codex: bool,
    mut announce: impl FnMut(&str) -> Result<()>,
) -> Result<()> {
    let previous = store.load("account.json")?;
    let client = previous
        .as_ref()
        .map(|v| {
            v.get("client_id")
                .and_then(|v| v.as_str())
                .context("saved client missing")
        })
        .transpose()?;
    let previous_client = client;
    let subject = previous
        .as_ref()
        .map(|v| {
            v.get("subject")
                .and_then(|v| v.as_str())
                .context("saved subject missing")
        })
        .transpose()?;
    if client.is_some_and(|v| {
        v.is_empty()
            || v.len() > 256
            || v.chars().any(char::is_control)
            || v == "dynamic_agent_client"
    }) || subject
        .is_some_and(|v| v.is_empty() || v.len() > 1024 || v.chars().any(char::is_control))
    {
        bail!("invalid saved registration");
    }
    let host = match store.load("host.json")? {
        Some(value) => value
            .get("id")
            .and_then(|v| v.as_str())
            .filter(|v| !v.is_empty() && v.len() <= 256 && !v.chars().any(char::is_control))
            .context("invalid host id")?
            .to_owned(),
        None => {
            let raw = random_hex()?;
            let variant = (raw.as_bytes()[16] as char).to_digit(16).unwrap() & 3 | 8;
            let id = format!(
                "urn:uuid:{}-{}-4{}-{variant:x}{}-{}",
                &raw[..8],
                &raw[8..12],
                &raw[13..16],
                &raw[17..20],
                &raw[20..32]
            );
            store.save("host.json", &json!({"id":id}))?;
            id
        }
    };
    // The Codex-route client has a fixed registered loopback redirect; a saved
    // Sign-in-with-ChatGPT registration is replaced (subject stays pinned).
    // Moving off the Codex route must register anew: its client ID is invalid here.
    let client = if codex { Some(oauth::CODEX_CLIENT) } else { client.filter(|id| *id != oauth::CODEX_CLIENT) };
    let mut selected = client.map(str::to_owned);
    const RESTART: &str = "再接続するには、セッション画面で /login を選ぶか、端末で先ほどと同じオプションを指定して hrns control login を実行してください。";
    let deadline = Instant::now() + timeout;
    for attempt in 0..3 {
        let client = selected.as_deref();
        let listener = TcpListener::bind((std::net::Ipv4Addr::LOCALHOST, if codex { 1455 } else { 0 }))?;
        listener.set_nonblocking(true)?;
        crate::controller::install_stop_handlers()?;
        let host_port = if codex { "localhost:1455".to_owned() }
            else { format!("127.0.0.1:{}", listener.local_addr()?.port()) };
        let redirect = format!("http://{host_port}/auth/callback");
        let state = random_hex()?;
        let nonce = random_hex()?;
        let verifier = random_hex()?;
        let mut params = vec![
            ("client_id", client.unwrap_or("dynamic_agent_client")),
            ("ext_agent_host_id", host.as_str()),
            ("response_type", "code"),
            ("redirect_uri", redirect.as_str()),
            (
                "scope",
                "openid profile email offline_access resource.invoke chatgpt.tokens.use.direct",
            ),
            ("resource", "https://api.openai.com/v1"),
            ("state", state.as_str()),
            ("nonce", nonce.as_str()),
            ("code_challenge_method", "S256"),
        ];
        if codex {
            params.retain(|(k, _)| !matches!(*k, "ext_agent_host_id" | "scope" | "resource"));
            params.push(("scope", "openid profile email offline_access"));
            params.push(("id_token_add_organizations", "true"));
            params.push(("codex_cli_simplified_flow", "true"));
            params.push(("originator", "hrns"));
        }
        let hashed = challenge(&verifier);
        params.push(("code_challenge", hashed.as_str()));
        if client.is_none() {
            params.push(("agent_name_hint", "hrns"));
        }
        // Intentionally omit account hints: no ID token is placed in terminal output
        // or browser-launch arguments. Returning accounts are pinned after validation.
        let query = params
            .iter()
            .map(|(k, v)| format!("{k}={}", encode(v)))
            .collect::<Vec<_>>()
            .join("&");
        announce(&if codex { format!("https://auth.openai.com/oauth/authorize?{query}") }
            else { format!("https://auth.openai.com/api/accounts/authorize?{query}") })?;
        let (code, issued) = loop {
            if crate::controller::stopped() {
                bail!("ログインを中止しました。{RESTART}");
            }
            if Instant::now() >= deadline {
                bail!("認証の有効期限が切れました。{RESTART}");
            }
            let (mut stream, peer) = match listener.accept() {
                Ok(value) => value,
                Err(e) if e.kind() == std::io::ErrorKind::WouldBlock => {
                    thread::sleep(Duration::from_millis(20));
                    continue;
                }
                Err(e) if e.kind() == std::io::ErrorKind::Interrupted => continue,
                Err(e) => return Err(e.into()),
            };
            if !peer.ip().is_loopback() {
                continue;
            }
            let value = request(&mut stream, &host_port)
                .and_then(|target| callback(&target, &state, client));
            reply(&mut stream, value.as_ref().ok());
            match value {
                Ok(Callback::Code(code, issued)) => break (code, issued),
                Ok(Callback::Denied) => bail!("ブラウザでログインが許可されませんでした。{RESTART}"),
                Err(_) => continue,
            }
        };
        drop(listener);
        let response = http.exchange(&issued, &code, &verifier, &redirect)?;
        if response.status != 200 {
            if attempt < 2
                && response.status == 400
                && response.body.get("error").and_then(|v| v.as_str()) == Some("invalid_grant")
            {
                selected = Some(issued);
                continue; // Fresh listener, code, state, nonce and PKCE; never retry the code.
            }
            bail!("認証コードを検証できませんでした。{RESTART}");
        }
        // Subjects are issued per OAuth client, so the pin applies only when the
        // sign-in route is unchanged; switching routes is an explicit re-login.
        let pinned = subject.filter(|_| previous_client == Some(issued.as_str()));
        let record = oauth::login_record(http, &response.body, &issued, &host, &nonce, pinned)?;
        store.save("account.json", &record)?;
        return Ok(());
    }
    bail!("authorization attempt limit reached");
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::controller::{
        identity::tests::{claims, jwks, token},
        oauth::{LoginTransport, Reply, Transport},
    };
    use std::{cell::RefCell, rc::Rc};

    struct MockLogin {
        parameters: Rc<RefCell<BTreeMap<String, String>>>,
        exchanges: usize,
        gets: usize,
        expired_code: bool,
        wrong_subject: bool,
    }
    impl Transport for MockLogin {
        fn get(&mut self, url: &str) -> Result<Reply> {
            self.gets += 1;
            let body = if self.gets % 2 == 1 {
                assert_eq!(
                    url,
                    "https://auth.openai.com/.well-known/openid-configuration"
                );
                json!({"issuer":"https://auth.openai.com","jwks_uri":"https://auth.openai.com/keys"})
            } else {
                assert_eq!(url, "https://auth.openai.com/keys");
                jwks()
            };
            Ok(Reply { status: 200, body })
        }
        fn refresh(&mut self, _: &str, _: &str) -> Result<Reply> {
            panic!("login must not refresh")
        }
    }
    impl LoginTransport for MockLogin {
        fn exchange(
            &mut self,
            client: &str,
            code: &str,
            verifier: &str,
            redirect: &str,
        ) -> Result<Reply> {
            self.exchanges += 1;
            let params = self.parameters.borrow();
            assert_eq!(client, "synthetic-client");
            assert_eq!(code, format!("code-{}", self.exchanges));
            assert_eq!(redirect, params["redirect_uri"]);
            assert_eq!(challenge(verifier), params["code_challenge"]);
            if self.expired_code && self.exchanges == 1 {
                return Ok(Reply {
                    status: 400,
                    body: json!({"error":"invalid_grant"}),
                });
            }
            let mut identity = claims();
            identity["nonce"] = json!(params["nonce"]);
            if self.wrong_subject {
                identity["sub"] = json!("another-account");
            }
            Ok(Reply {
                status: 200,
                body: json!({"access_token":"synthetic-access","refresh_token":"synthetic-refresh",
                "id_token":token(identity),"token_type":"Bearer","expires_in":3600,
                "scope":"openid profile email offline_access resource.invoke chatgpt.tokens.use.direct"}),
            })
        }
    }
    #[test]
    fn complete_loopback_login_recovers_expired_code_and_rejects_account_switch() {
        for (retry, wrong_subject) in [(false, false), (true, false), (false, true)] {
            let directory =
                std::env::temp_dir().join(format!("hrns-login-test-{}", random_hex().unwrap()));
            let store = Store::open(&directory).unwrap();
            let old = json!({"client_id":"synthetic-client","subject":"synthetic-subject","access_token":"keep-old"});
            if wrong_subject {
                store.save("account.json", &old).unwrap();
            }
            let parameters = Rc::new(RefCell::new(BTreeMap::new()));
            let mut http = MockLogin {
                parameters: parameters.clone(),
                exchanges: 0,
                gets: 0,
                expired_code: retry,
                wrong_subject,
            };
            let mut clients = Vec::new();
            let mut stale_clients = Vec::new();
            let mut previous: Option<BTreeMap<String, String>> = None;
            let result = login_with(&store, &mut http, Duration::from_secs(3), false, |url| {
                let query = url.split_once('?').unwrap().1;
                let params: BTreeMap<String, String> = query
                    .split('&')
                    .map(|p| {
                        let (k, v) = p.split_once('=').unwrap();
                        (decode(k).unwrap(), decode(v).unwrap())
                    })
                    .collect();
                assert!(!params.contains_key("id_token_hint"));
                if let Some(old) = &previous {
                    assert_eq!(params["client_id"], "synthetic-client");
                    for key in ["state", "nonce", "code_challenge"] {
                        assert_ne!(old[key], params[key]);
                    }
                } else {
                    assert_eq!(
                        params["client_id"],
                        if wrong_subject {
                            "synthetic-client"
                        } else {
                            "dynamic_agent_client"
                        }
                    );
                }
                let address = params["redirect_uri"]
                    .strip_prefix("http://")
                    .unwrap()
                    .split('/')
                    .next()
                    .unwrap();
                let mut stale = TcpStream::connect(address)?;
                stale.set_read_timeout(Some(Duration::from_secs(3)))?;
                write!(stale, "GET /auth/callback?state=old-session&error=access_denied HTTP/1.1\r\nHost: {address}\r\n\r\n")?;
                stale_clients.push(stale);
                let mut client = TcpStream::connect(address)?;
                client.set_read_timeout(Some(Duration::from_secs(3)))?;
                write!(
                    client,
                    "GET /auth/callback?state={}&code=code-{}&client_id=synthetic-client HTTP/1.1\r\nHost: {address}\r\n\r\n",
                    params["state"],
                    clients.len() + 1
                )?;
                clients.push(client);
                previous = Some(params.clone());
                *parameters.borrow_mut() = params;
                Ok(())
            });
            assert_eq!(result.is_err(), wrong_subject);
            assert_eq!(http.exchanges, if retry { 2 } else { 1 });
            let saved = store.load("account.json").unwrap().unwrap();
            if wrong_subject {
                assert_eq!(saved, old);
            } else {
                assert_eq!(saved["subject"], "synthetic-subject");
                assert_eq!(saved["access_token"], "synthetic-access");
            }
            for mut stale in stale_clients {
                let mut response = String::new();
                stale.read_to_string(&mut response).unwrap();
                assert!(response.starts_with("HTTP/1.1 400"));
                assert!(response.contains("最新の認証画面"));
                assert!(!response.contains("old-session"));
            }
            for mut client in clients {
                let mut response = String::new();
                client.read_to_string(&mut response).unwrap();
                assert!(response.starts_with("HTTP/1.1 200"));
            }
            drop(store);
            std::fs::remove_dir_all(directory).unwrap();
        }
    }
    #[test]
    fn denied_and_expired_login_explain_how_to_restart_without_changing_the_account() {
        for denied in [false, true] {
            let directory=std::env::temp_dir().join(format!("hrns-login-test-{}",random_hex().unwrap()));
            let store=Store::open(&directory).unwrap();
            let old=json!({"client_id":"synthetic-client","subject":"pinned","access_token":"unchanged"});
            store.save("account.json", &old).unwrap();
            let mut http=MockLogin { parameters:Rc::default(), exchanges:0, gets:0, expired_code:false, wrong_subject:false };
            let timeout=if denied { Duration::from_secs(3) } else { Duration::ZERO };
            let error=login_with(&store,&mut http,timeout,false,|url| {
                if denied {
                    let fields:BTreeMap<_,_>=url.split_once('?').unwrap().1.split('&')
                        .map(|pair| { let (k,v)=pair.split_once('=').unwrap(); (k,decode(v).unwrap()) }).collect();
                    let address=fields["redirect_uri"].strip_prefix("http://").unwrap().split('/').next().unwrap();
                    let mut client=TcpStream::connect(address)?;
                    write!(client,"GET /auth/callback?state={}&error=access_denied HTTP/1.1\r\nHost: {address}\r\n\r\n",fields["state"])?;
                }
                Ok(())
            }).unwrap_err().to_string();
            assert_eq!(store.load("account.json").unwrap(),Some(old));
            drop(store);
            std::fs::remove_dir_all(directory).unwrap();
            assert_eq!(http.exchanges,0);
            assert!(error.contains(if denied {"許可"} else {"有効期限"}), "{error}");
            assert!(error.contains("/login") && error.contains("hrns control login"), "{error}");
        }
    }

    #[test]
    fn pkce_matches_rfc7636_and_random_values_are_fresh() {
        assert_eq!(
            challenge("dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"),
            "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"
        );
        let a = random_hex().unwrap();
        let b = random_hex().unwrap();
        assert_eq!(a.len(), 64);
        assert_ne!(a, b);
        assert_eq!(decode(&encode("a /?&=+é")).unwrap(), "a /?&=+é");
        for bad in ["%", "%0", "%GG", "%00", "%FF"] {
            assert!(decode(bad).is_err());
        }
    }
    #[test]
    fn callback_requires_state_unique_fields_and_issued_client() {
        let good = "/auth/callback?state=attempt&code=secret-code&client_id=issued";
        assert!(
            matches!(callback(good,"attempt",None).unwrap(),Callback::Code(_,client) if client=="issued")
        );
        for bad in [
            good.replace("state=attempt", "state=other"),
            format!("{good}&code=again"),
            good.replace("client_id=issued", "client_id=dynamic_agent_client"),
            good.replace("/auth/callback", "https://evil.invalid/auth/callback"),
            format!("{good}#fragment"),
            good.replace("code=secret-code", "code="),
        ] {
            assert!(callback(&bad, "attempt", None).is_err());
        }
        assert!(callback(good, "attempt", Some("another-client")).is_err());
        assert!(matches!(
            callback(
                "/auth/callback?state=attempt&error=access_denied",
                "attempt",
                None
            )
            .unwrap(),
            Callback::Denied
        ));
        assert!(
            callback(
                "/auth/callback?state=other&error=access_denied",
                "attempt",
                None
            )
            .is_err()
        );
    }
}
