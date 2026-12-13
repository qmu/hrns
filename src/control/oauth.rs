use crate::controller::{
    error::{Context, Result},
    identity::{self, ISSUER},
    store::Store,
};
use serde_json::{Value, json};
use std::{
    io::Read,
    time::{Duration, SystemTime, UNIX_EPOCH},
};

pub(crate) fn encode_form_component(value: &str) -> String {
    let mut result = String::new();
    for byte in value.bytes() {
        if byte.is_ascii_alphanumeric() || b"-._~".contains(&byte) {
            result.push(byte as char);
        } else {
            result.push_str(&format!("%{byte:02X}"));
        }
    }
    result
}

const RESOURCE: &str = "https://api.openai.com/v1";
const TOKEN: &str = "https://auth.openai.com/api/accounts/oauth/token";
const DISCOVERY: &str = "https://auth.openai.com/.well-known/openid-configuration";
const REQUIRED: [&str; 3] = ["openid", "resource.invoke", "chatgpt.tokens.use.direct"];
/// The ChatGPT-plan coding client (the same public OAuth client Codex and Pi
/// use). Its tokens reach chatgpt.com/backend-api/codex, where requests keep a
/// per-conversation prompt cache; the Sign-in-with-ChatGPT route cached only a
/// shared 3200-token prefix (good-problem rounds 15-16).
pub const CODEX_CLIENT: &str = "app_EMoamEEZ73f0CkXaXp7hrann";
const CODEX_REQUIRED: [&str; 2] = ["openid", "offline_access"];

/// The ChatGPT account id claim of a token from this issuer (Codex route
/// only). Pi reads it from the access token; the ID token is a fallback.
pub fn account_id(id_token: &str) -> Result<String> {
    use base64::Engine;
    let payload = id_token.split('.').nth(1).context("invalid ID token")?;
    let bytes = base64::engine::general_purpose::URL_SAFE_NO_PAD.decode(payload.trim_end_matches('='))?;
    let claims: Value = serde_json::from_slice(&bytes)?;
    let id = claims.pointer("/https:~1~1api.openai.com~1auth/chatgpt_account_id")
        .and_then(Value::as_str).context("ChatGPT account id missing")?;
    if id.is_empty() || id.len() > 256 || id.chars().any(|c| c.is_control()) { bail!("invalid ChatGPT account id"); }
    Ok(id.to_owned())
}

pub struct Reply {
    pub status: u16,
    pub body: Value,
}
pub trait Transport {
    fn get(&mut self, url: &str) -> Result<Reply>;
    fn refresh(&mut self, client: &str, token: &str) -> Result<Reply>;
}
pub trait LoginTransport: Transport {
    fn exchange(
        &mut self,
        client: &str,
        code: &str,
        verifier: &str,
        redirect: &str,
    ) -> Result<Reply>;
}
impl LoginTransport for Http {
    fn exchange(
        &mut self,
        client: &str,
        code: &str,
        verifier: &str,
        redirect: &str,
    ) -> Result<Reply> {
        Http::exchange(self, client, code, verifier, redirect)
    }
}

pub struct Http(ureq::Agent);
impl Http {
    pub fn new() -> Self {
        Self(
            ureq::Agent::config_builder()
                .proxy(None)
                .max_redirects(0)
                .http_status_as_error(false)
                .timeout_global(Some(Duration::from_secs(30)))
                .build()
                .new_agent(),
        )
    }
    fn read(mut response: ureq::http::Response<ureq::Body>) -> Result<Reply> {
        let status = response.status().as_u16();
        let mut bytes = Vec::new();
        response
            .body_mut()
            .as_reader()
            .take(1024 * 1024 + 1)
            .read_to_end(&mut bytes)?;
        Ok(Reply {
            status,
            body: crate::controller::json::parse(&bytes)?,
        })
    }
    pub fn exchange(
        &mut self,
        client: &str,
        code: &str,
        verifier: &str,
        redirect: &str,
    ) -> Result<Reply> {
        Self::read(self.0.post(TOKEN).send_form([
            ("grant_type", "authorization_code"),
            ("client_id", client),
            ("code", code),
            ("code_verifier", verifier),
            ("redirect_uri", redirect),
            ("resource", if client == CODEX_CLIENT { "" } else { RESOURCE }),
        ].into_iter().filter(|(k, v)| !(*k == "resource" && v.is_empty())))?)
    }
}
fn identity_url(url: &str) -> bool {
    url.starts_with("https://auth.openai.com/")
        && !url.contains(['@', '?', '#', '\\'])
        && !url.chars().any(|c| c.is_whitespace() || c.is_control())
}
impl Transport for Http {
    fn get(&mut self, url: &str) -> Result<Reply> {
        if !identity_url(url) {
            bail!("identity destination rejected");
        }
        Self::read(self.0.get(url).call()?)
    }
    fn refresh(&mut self, client: &str, token: &str) -> Result<Reply> {
        Self::read(self.0.post(TOKEN).send_form([
            ("grant_type", "refresh_token"),
            ("client_id", client),
            ("refresh_token", token),
            ("resource", if client == CODEX_CLIENT { "" } else { RESOURCE }),
        ].into_iter().filter(|(k, v)| !(*k == "resource" && v.is_empty())))?)
    }
}

fn required<'a>(record: &'a Value, key: &str) -> Result<&'a str> {
    let value = record
        .get(key)
        .and_then(Value::as_str)
        .context("required credential field missing")?;
    if value.is_empty() || value.len() > 16384 || value.chars().any(char::is_control) {
        bail!("invalid credential field");
    }
    Ok(value)
}
fn scopes_for(client: Option<&str>, value: &Value) -> Result<Vec<String>> {
    let values = value.as_array().context("invalid saved scopes")?;
    if values.len() > 64 {
        bail!("scope count exceeds bound");
    }
    let result: Vec<_> = values
        .iter()
        .map(|v| v.as_str().map(str::to_owned).context("invalid scope value"))
        .collect::<Result<_>>()?;
    let required: &[&str] = if client == Some(CODEX_CLIENT) { &CODEX_REQUIRED } else { &REQUIRED };
    if !required
        .iter()
        .all(|required| result.iter().any(|s| s == required))
    {
        bail!("inference scope missing");
    }
    Ok(result)
}

fn verify_identity<T: Transport>(
    transport: &mut T,
    token: &str,
    client: &str,
    subject: &str,
) -> Result<()> {
    let jwks = signing_keys(transport)?;
    identity::verify(token, &jwks, client, None, Some(subject)).map(|_| ())
}

fn signing_keys<T: Transport>(transport: &mut T) -> Result<Value> {
    let discovery = transport.get(DISCOVERY)?;
    if discovery.status != 200
        || discovery.body.get("issuer").and_then(Value::as_str) != Some(ISSUER)
    {
        bail!("identity discovery failed");
    }
    let url = discovery
        .body
        .get("jwks_uri")
        .and_then(Value::as_str)
        .context("identity JWKS destination missing")?;
    if !identity_url(url) {
        bail!("identity JWKS destination rejected");
    }
    let jwks = transport.get(url)?;
    if jwks.status != 200 {
        bail!("identity key fetch failed");
    }
    Ok(jwks.body)
}

pub fn login_record<T: Transport>(
    transport: &mut T,
    response: &Value,
    client: &str,
    host: &str,
    nonce: &str,
    subject: Option<&str>,
) -> Result<Value> {
    let token = required(response, "id_token")?;
    let verified = identity::verify(
        token,
        &signing_keys(transport)?,
        client,
        Some(nonce),
        subject,
    )?;
    let access = required(response, "access_token")?;
    let refresh = required(response, "refresh_token")?;
    if !required(response, "token_type")?.eq_ignore_ascii_case("bearer") {
        bail!("unexpected token type");
    }
    let lifetime = response
        .get("expires_in")
        .and_then(Value::as_f64)
        .context("token lifetime missing")?;
    if lifetime <= 0. || lifetime > 2_592_000. {
        bail!("invalid token lifetime");
    }
    // The Codex-route token response may omit `scope`; it then grants the
    // scopes that were requested.
    let granted: Vec<_> = match response.get("scope") {
        None if client == CODEX_CLIENT => "openid profile email offline_access",
        _ => required(response, "scope")?,
    }
        .split_whitespace()
        .map(str::to_owned)
        .collect();
    scopes_for(Some(client), &json!(granted))?;
    let mut record = json!({"issuer":ISSUER,"subject":verified,"client_id":client,"ext_agent_host_id":host,
              "scopes":granted,"access_token":access,"refresh_token":refresh,"id_token":token,
              "token_type":"Bearer","expires_at":SystemTime::now().duration_since(UNIX_EPOCH)?.as_secs_f64()+lifetime});
    // The ID token signature/issuer/audience/nonce were verified above.
    {
        use base64::Engine;
        if let Some(payload)=token.split('.').nth(1).and_then(|p|base64::engine::general_purpose::URL_SAFE_NO_PAD.decode(p.trim_end_matches('=')).ok())
            && let Ok(claims)=serde_json::from_slice::<Value>(&payload)
            && let Some(email)=claims["email"].as_str().filter(|s|!s.is_empty() && s.len()<=256 && !s.chars().any(char::is_control)) {
            record["display_name"]=json!(email);
        }
    }
    if client == CODEX_CLIENT {
        record["chatgpt_account_id"] = json!(account_id(access).or_else(|_| account_id(token))?);
    }
    Ok(record)
}

pub fn refresh<T: Transport>(store: &Store, transport: &mut T) -> Result<bool> {
    // Store owns the same exclusive flock as the Python controller for this
    // entire transaction, including rotation and identity verification.
    let previous = store.load("account.json")?.context("not signed in")?;
    if previous
        .get("reauthentication_required")
        .is_some_and(|v| v.as_bool() != Some(false))
    {
        bail!("sign-in required");
    }
    if previous.get("issuer").and_then(Value::as_str) != Some(ISSUER) {
        bail!("saved identity issuer differs");
    }
    let client = required(&previous, "client_id")?;
    let subject = required(&previous, "subject")?;
    let old_refresh = required(&previous, "refresh_token")?;
    required(&previous, "access_token")?;
    let old_scopes = scopes_for(Some(client), previous.get("scopes").context("saved scopes missing")?)?;
    let expires = previous
        .get("expires_at")
        .and_then(Value::as_f64)
        .context("invalid saved expiry")?;
    let now = SystemTime::now().duration_since(UNIX_EPOCH)?.as_secs_f64();
    if expires > now + 120. {
        return Ok(false);
    }
    let response = transport.refresh(client, old_refresh)?;
    if response.status != 200 {
        let error = response.body.get("error");
        let code = error.and_then(|e| e.as_str().or_else(|| e.get("code").and_then(Value::as_str)));
        if (400..500).contains(&response.status)
            && code.is_some_and(|c| {
                [
                    "invalid_grant",
                    "invalid_refresh_token",
                    "token_expired",
                    "refresh_token_expired",
                    "refresh_token_invalidated",
                    "refresh_token_reused",
                ]
                .contains(&c)
            })
        {
            store.save(
                "account.json",
                &json!({"client_id":client,"subject":subject,"reauthentication_required":true}),
            )?;
        }
        bail!("identity refresh failed");
    }
    let response = response.body;
    let access = required(&response, "access_token")?;
    let refresh = required(&response, "refresh_token")?;
    if !required(&response, "token_type")?.eq_ignore_ascii_case("bearer") {
        bail!("unexpected token type");
    }
    let lifetime = response
        .get("expires_in")
        .and_then(Value::as_f64)
        .context("token lifetime missing")?;
    if lifetime <= 0. || lifetime > 2_592_000. {
        bail!("invalid token lifetime");
    }
    let granted = match response.get("scope") {
        Some(value) => {
            let values: Vec<_> = value
                .as_str()
                .context("invalid granted scopes")?
                .split_whitespace()
                .map(str::to_owned)
                .collect();
            scopes_for(Some(client), &json!(values))?
        }
        None => old_scopes,
    };
    if let Some(token) = response.get("id_token") {
        verify_identity(
            transport,
            token.as_str().context("invalid new ID token")?,
            client,
            subject,
        )?;
    }
    let mut updated = previous.clone();
    updated["access_token"] = json!(access);
    updated["refresh_token"] = json!(refresh);
    updated["expires_at"] =
        json!(SystemTime::now().duration_since(UNIX_EPOCH)?.as_secs_f64() + lifetime);
    updated["scopes"] = json!(granted);
    updated["token_type"] = json!("Bearer");
    if let Some(earliest) = response.get("earliest_refresh_at") {
        updated["earliest_refresh_at"] = earliest.clone();
    }
    if let Some(token) = response.get("id_token") {
        updated["id_token"] = token.clone();
    }
    if client == CODEX_CLIENT && let Ok(id) = account_id(access) {
        updated["chatgpt_account_id"] = json!(id);
    }
    store.save("account.json", &updated)?;
    Ok(true)
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn form_component_preserves_all_ascii_and_utf8_encoding() {
        let ascii = String::from_utf8((0..=127).collect()).unwrap();
        assert_eq!(encode_form_component(&ascii), "%00%01%02%03%04%05%06%07%08%09%0A%0B%0C%0D%0E%0F%10%11%12%13%14%15%16%17%18%19%1A%1B%1C%1D%1E%1F%20%21%22%23%24%25%26%27%28%29%2A%2B%2C-.%2F0123456789%3A%3B%3C%3D%3E%3F%40ABCDEFGHIJKLMNOPQRSTUVWXYZ%5B%5C%5D%5E_%60abcdefghijklmnopqrstuvwxyz%7B%7C%7D~%7F");
        assert_eq!(encode_form_component("é水🦀"), "%C3%A9%E6%B0%B4%F0%9F%A6%80");
        assert_eq!(encode_form_component(""), "");
    }

    use crate::controller::identity::tests::{claims, jwks, token};
    use std::{
        collections::VecDeque,
        fs,
        os::unix::fs::DirBuilderExt,
        path::PathBuf,
        sync::atomic::{AtomicU64, Ordering},
    };
    struct Tree(PathBuf);
    impl Tree {
        fn new() -> Self {
            static NEXT: AtomicU64 = AtomicU64::new(0);
            let path = std::env::temp_dir().join(format!(
                "hrns-native-refresh-{}-{}",
                std::process::id(),
                NEXT.fetch_add(1, Ordering::Relaxed)
            ));
            fs::DirBuilder::new().mode(0o700).create(&path).unwrap();
            Self(path)
        }
    }
    impl Drop for Tree {
        fn drop(&mut self) {
            let _ = fs::remove_dir_all(&self.0);
        }
    }
    struct Mock {
        responses: VecDeque<Reply>,
        gets: Vec<String>,
        refreshes: usize,
    }
    impl Mock {
        fn new(reply: Reply) -> Self {
            Self {
                responses: VecDeque::from([reply]),
                gets: vec![],
                refreshes: 0,
            }
        }
    }
    impl Transport for Mock {
        fn get(&mut self, url: &str) -> Result<Reply> {
            self.gets.push(url.into());
            self.responses
                .pop_front()
                .context("missing synthetic reply")
        }
        fn refresh(&mut self, client: &str, refresh: &str) -> Result<Reply> {
            assert_eq!(client, "synthetic-client");
            assert_eq!(refresh, "synthetic-old-refresh");
            self.refreshes += 1;
            self.responses
                .pop_front()
                .context("missing synthetic reply")
        }
    }
    fn account() -> Value {
        json!({"issuer":ISSUER,"client_id":"synthetic-client","subject":"synthetic-subject",
        "access_token":"synthetic-old-access","refresh_token":"synthetic-old-refresh","id_token":"previous-opaque-id",
        "ext_agent_host_id":"synthetic-host","expires_at":0,"scopes":REQUIRED})
    }
    fn response() -> Reply {
        Reply {
            status: 200,
            body: json!({"access_token":"synthetic-new-access","refresh_token":"synthetic-new-refresh",
        "token_type":"Bearer","expires_in":3600}),
        }
    }

    #[test]
    fn first_login_requires_verified_identity_complete_credentials_and_inference_grant() {
        let mut valid = response().body;
        valid["id_token"] = json!(token(claims()));
        valid["scope"] = json!(REQUIRED.join(" "));
        let check = |body: &Value, subject: Option<&str>| {
            let mut transport = Mock::new(Reply {
                status: 200,
                body: json!({"issuer":ISSUER,"jwks_uri":"https://auth.openai.com/keys"}),
            });
            transport.responses.push_back(Reply {
                status: 200,
                body: jwks(),
            });
            login_record(
                &mut transport,
                body,
                "synthetic-client",
                "synthetic-host",
                "synthetic-nonce",
                subject,
            )
        };
        let saved = check(&valid, None).unwrap();
        assert_eq!(saved["subject"], "synthetic-subject");
        assert_eq!(saved["client_id"], "synthetic-client");
        assert_eq!(saved["access_token"], "synthetic-new-access");
        assert_eq!(saved["ext_agent_host_id"], "synthetic-host");
        assert!(check(&valid, Some("different-account")).is_err());
        for (key, value) in [
            ("scope", json!("openid")),
            ("token_type", json!("Basic")),
            ("expires_in", json!(0)),
            ("expires_in", json!(2_592_001)),
            ("expires_in", json!(true)),
            ("access_token", json!("")),
            ("refresh_token", json!(null)),
            ("id_token", json!("not-a-jwt")),
        ] {
            let mut bad = valid.clone();
            bad[key] = value;
            assert!(check(&bad, None).is_err(), "{key}");
        }
    }

    #[test]
    fn rotates_atomically_and_keeps_cached_identity_when_no_new_id_token_is_returned() {
        let tree = Tree::new();
        let store = Store::open(&tree.0).unwrap();
        store.save("account.json", &account()).unwrap();
        let mut transport = Mock::new(response());
        assert!(refresh(&store, &mut transport).unwrap());
        let saved = store.load("account.json").unwrap().unwrap();
        assert_eq!(saved["refresh_token"], "synthetic-new-refresh");
        assert_eq!(saved["access_token"], "synthetic-new-access");
        assert_eq!(saved["id_token"], "previous-opaque-id");
        assert_eq!(saved["subject"], "synthetic-subject");
        assert!(transport.gets.is_empty());
        assert_eq!(transport.refreshes, 1);
    }

    #[test]
    fn new_identity_is_verified_and_account_switching_is_rejected() {
        for wrong in [false, true] {
            let tree = Tree::new();
            let store = Store::open(&tree.0).unwrap();
            let old = account();
            store.save("account.json", &old).unwrap();
            let mut c = claims();
            if wrong {
                c["sub"] = json!("other-subject");
            }
            let mut reply = response();
            reply.body["id_token"] = json!(token(c));
            let mut transport = Mock::new(reply);
            transport.responses.push_back(Reply {
                status: 200,
                body: json!({"issuer":ISSUER,"jwks_uri":"https://auth.openai.com/keys"}),
            });
            transport.responses.push_back(Reply {
                status: 200,
                body: jwks(),
            });
            assert_eq!(refresh(&store, &mut transport).is_err(), wrong);
            if wrong {
                assert_eq!(store.load("account.json").unwrap(), Some(old));
            }
            assert_eq!(
                transport.gets,
                vec![DISCOVERY, "https://auth.openai.com/keys"]
            );
        }
    }

    #[test]
    fn only_confirmed_terminal_refresh_errors_clear_the_token_set() {
        for (status, code, terminal) in [
            (400, "invalid_grant", true),
            (401, "refresh_token_reused", true),
            (503, "invalid_grant", false),
            (400, "invalid_client", false),
            (403, "access_denied", false),
        ] {
            let tree = Tree::new();
            let store = Store::open(&tree.0).unwrap();
            let old = account();
            store.save("account.json", &old).unwrap();
            let mut transport = Mock::new(Reply {
                status,
                body: json!({"error":{"code":code,"message":"synthetic-secret-canary"}}),
            });
            assert!(refresh(&store, &mut transport).is_err());
            let saved = store.load("account.json").unwrap().unwrap();
            if terminal {
                assert!(saved.get("refresh_token").is_none());
                assert!(saved.get("access_token").is_none());
                assert_eq!(saved["reauthentication_required"], true);
                assert_eq!(saved["client_id"], "synthetic-client");
            } else {
                assert_eq!(saved, old);
            }
        }
    }

    #[test]
    fn invalid_updates_and_jwks_redirects_leave_credentials_untouched() {
        for mutation in [
            json!({"scope":"openid"}),
            json!({"expires_in":0}),
            json!({"token_type":"unknown"}),
            json!({"refresh_token":""}),
            json!({"id_token":"malformed"}),
        ] {
            let tree = Tree::new();
            let store = Store::open(&tree.0).unwrap();
            let old = account();
            store.save("account.json", &old).unwrap();
            let mut reply = response();
            for (key, value) in mutation.as_object().unwrap() {
                reply.body[key] = value.clone();
            }
            let mut transport = Mock::new(reply);
            transport.responses.push_back(Reply {
                status: 200,
                body: json!({"issuer":ISSUER,"jwks_uri":"https://attacker.invalid/keys"}),
            });
            assert!(refresh(&store, &mut transport).is_err());
            assert_eq!(store.load("account.json").unwrap(), Some(old));
            assert!(transport.gets.iter().all(|url| url == DISCOVERY));
        }
        for url in [
            "http://auth.openai.com/keys",
            "https://auth.openai.com@attacker.invalid/keys",
            "https://auth.openai.com/keys?target=other",
            "https://auth.openai.com.evil.invalid/keys",
        ] {
            assert!(!identity_url(url));
        }
    }

    #[test]
    fn fresh_access_is_not_rotated_and_transport_failures_are_not_retried() {
        let tree = Tree::new();
        let store = Store::open(&tree.0).unwrap();
        let mut old = account();
        old["expires_at"] = json!(
            SystemTime::now()
                .duration_since(UNIX_EPOCH)
                .unwrap()
                .as_secs()
                + 3600
        );
        store.save("account.json", &old).unwrap();
        let mut transport = Mock::new(response());
        assert!(!refresh(&store, &mut transport).unwrap());
        assert_eq!(transport.refreshes, 0);
        old["expires_at"] = json!(0);
        store.save("account.json", &old).unwrap();
        transport.responses.clear();
        assert!(refresh(&store, &mut transport).is_err());
        assert_eq!(transport.refreshes, 1);
        assert_eq!(store.load("account.json").unwrap(), Some(old));
    }
}
