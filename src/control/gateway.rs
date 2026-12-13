//! Private loopback transport for the existing strict native broker contract.
use crate::controller::{
    error::{Context, Result},
    inference::{Broker, HttpProvider},
    store::Store,
};
use serde_json::{Value, json};
use std::{
    collections::BTreeMap,
    io::{Read, Write},
    net::{TcpListener, TcpStream},
    path::PathBuf,
    thread,
    time::{Duration, Instant},
};
const LIMIT: usize = 1024 * 1024;

/// Keep the original JSON bytes alongside the strict parsed view. Native-wire
/// profiles must never reconstruct opaque signed history from a Value.
struct Request {
    body: Vec<u8>,
    value: Value,
    headers: BTreeMap<String, String>,
    native_path: Option<String>,
}
impl Request {
    fn responses(self) -> Result<Value> {
        if self.native_path.is_some() || self.headers.contains_key("anthropic-version")
            || self.headers.contains_key("anthropic-beta") {
            bail!("Messages headers require a native Messages route")
        }
        debug_assert!(self.body.len() <= LIMIT);
        Ok(self.value)
    }
}

fn request(stream: &mut TcpStream, host: &str, capability: &str) -> Result<Request> {
    request_profile(stream,host,capability,false)
}
fn request_profile(stream: &mut TcpStream, host: &str, capability: &str, native:bool) -> Result<Request> {
    let deadline = Instant::now() + Duration::from_secs(5);
    let mut bytes = Vec::new();
    let end = loop {
        if let Some(index) = bytes.windows(4).position(|w| w == b"\r\n\r\n") {
            break index + 4;
        }
        if bytes.len() >= 16384 {
            bail!("header bound")
        }
        stream.set_read_timeout(Some(
            deadline
                .checked_duration_since(Instant::now())
                .context("deadline")?,
        ))?;
        let mut part = [0u8; 1024];
        let size = stream.read(&mut part)?;
        if size == 0 {
            bail!("incomplete header")
        }
        bytes.extend_from_slice(&part[..size]);
    };
    if end > 16384 {
        bail!("header bound")
    }
    let text = std::str::from_utf8(&bytes[..end - 4])?;
    let mut lines = text.split("\r\n");
    let route=lines.next().context("route required")?;
    let native_path=match route {
        "POST /v1/responses HTTP/1.1" if !native=>None,
        "POST /v1/messages HTTP/1.1" if native=>Some("/v1/messages".to_owned()),
        "POST /v1/messages?beta=true HTTP/1.1" if native=>Some("/v1/messages?beta=true".to_owned()),
        _=>bail!("route"),
    };
    let mut headers = BTreeMap::new();
    for line in lines {
        let (name, value) = line.split_once(':').context("header")?;
        if name.is_empty()
            || !name.bytes().all(|b| b.is_ascii_alphanumeric() || b"!#$%&'*+-.^_`|~".contains(&b))
            || value.bytes().any(|b| b < 32 && b != b'\t')
            || headers
                .insert(name.to_ascii_lowercase(), value.trim().to_owned())
                .is_some()
        {
            bail!("header")
        }
    }
    if native && headers.keys().any(|k|(k.starts_with("anthropic-") || k.starts_with("x-anthropic-"))
        && !matches!(k.as_str(),"anthropic-version"|"anthropic-beta"|"anthropic-dangerous-direct-browser-access")) {bail!("unsupported native Messages header");}
    if headers.contains_key("x-api-key") && headers.contains_key("authorization") {bail!("ambiguous authorization");}
    let api_capability=native && headers.contains_key("x-api-key");
    let auth = headers.get(if api_capability {"x-api-key"} else {"authorization"}).context("authorization")?;
    // Fixed-length secret comparison; no credential or request text in errors.
    let expected = if api_capability {capability.to_owned()} else {format!("Bearer {capability}")};
    if auth.len() != expected.len()
        || auth
            .bytes()
            .zip(expected.bytes())
            .fold(0u8, |different, (a, b)| different | (a ^ b))
            != 0
    {
        bail!("authorization")
    }
    if headers.get("host").map(String::as_str) != Some(host)
        || headers.contains_key("origin")
        || headers.contains_key("transfer-encoding")
        || headers.contains_key("content-encoding")
        || headers.contains_key("expect")
    {
        bail!("framing")
    }
    if headers
        .get("content-type")
        .map(|v| v.split(';').next().unwrap_or("").trim())
        != Some("application/json")
    {
        bail!("media")
    }
    let length = headers
        .get("content-length")
        .filter(|s| !s.is_empty() && s.bytes().all(|b| b.is_ascii_digit()))
        .context("length")?
        .parse::<usize>()?;
    if length == 0 || length > LIMIT {
        bail!("body bound")
    }
    let mut body = bytes[end..].to_vec();
    while body.len() < length {
        stream.set_read_timeout(Some(
            deadline
                .checked_duration_since(Instant::now())
                .context("deadline")?,
        ))?;
        let mut part = [0u8; 4096];
        let bound = part.len().min(length - body.len());
        let size = stream.read(&mut part[..bound])?;
        if size == 0 {
            bail!("incomplete body")
        }
        body.extend_from_slice(&part[..size]);
    }
    if body.len() != length {
        bail!("body framing")
    }
    let value = crate::controller::json::parse(&body)?;
    if !value.is_object() {
        bail!("object required")
    }
    Ok(Request { body, value, headers, native_path })
}
fn respond(stream: &mut TcpStream, status: u16, media: &str, body: &[u8]) -> Result<()> {
    let header = format!(
        "HTTP/1.1 {status} Response\r\nContent-Type: {media}\r\nContent-Length: {}\r\nConnection: close\r\nCache-Control: no-store\r\nReferrer-Policy: no-referrer\r\nX-Content-Type-Options: nosniff\r\n\r\n",
        body.len()
    );
    stream.set_nonblocking(true)?;
    let deadline = Instant::now() + Duration::from_secs(5);
    for mut bytes in [header.as_bytes(), body] {
        while !bytes.is_empty() {
            if crate::controller::stopped() || Instant::now() >= deadline {
                bail!("gateway output deadline or cancellation")
            }
            match stream.write(bytes) {
                Ok(0) => bail!("gateway client disconnected"),
                Ok(size) => bytes = &bytes[size..],
                Err(error) if error.kind() == std::io::ErrorKind::WouldBlock => {
                    thread::sleep(Duration::from_millis(5))
                }
                Err(error) if error.kind() == std::io::ErrorKind::Interrupted => (),
                Err(error) => return Err(error.into()),
            }
        }
    }
    Ok(())
}
fn response(value: Value, allow_custom: bool) -> Result<(u16, &'static str, Vec<u8>)> {
    if value.get("error").is_some_and(|error| !error.is_null()) {
        let kind = value["error"]["kind"].as_str().unwrap_or("broker");
        let status = match kind {
            "policy" => 400,
            "auth" => 401,
            "budget" | "usage_limit" => 402,
            _ => 502,
        };
        // Error messages are fixed strings produced by the native broker.
        return Ok((status, "application/json", serde_json::to_vec(&value)?));
    }
    if value["status"] != "completed" {
        bail!("completion required")
    }
    // Nothing is delivered until the complete response passes native checks.
    let data = crate::controller::delivery::completed_profile(&value, allow_custom)?;
    Ok((200, "text/event-stream", data))
}
// Authenticated service control, not a model request. Keep the fixture and
// production route on the same read-only ledger response path.
fn control_response(body:&Value,broker:&mut Broker<impl super::inference::Provider>)
    ->Result<Option<(u16,&'static str,Vec<u8>)>> {
    if body!=&json!({"hrns_control":"budget_status"}) {return broker.scope_control(body)?.map(|v|Ok((200,"application/json",serde_json::to_vec(&v)?))).transpose();}
    Ok(Some((200,"application/json",serde_json::to_vec(&broker.budget_status())?)))
}
#[cfg(test)]
pub(super) fn synthetic_response(client: &mut TcpStream, host: &str, token: &str,
    broker: &mut Broker<impl super::inference::Provider>) -> Result<Value> {
    let body=request(client,host,token)?.responses()?;
    let (status,media,data)=match control_response(&body,broker)? {
        Some(reply)=>reply,
        None=>response(broker.complete(body.clone())?,false)?,
    };
    respond(client,status,media,&data)?;
    Ok(body)
}
#[cfg(test)]
pub(super) fn synthetic_messages(client:&mut TcpStream,host:&str,token:&str,broker:&mut Broker<HttpProvider>,policy:&Value,endpoint:&str,capture:&std::path::Path)->Result<Value> {
    let request=request_profile(client,host,token,true)?;
    let captured=request.value.clone();
    std::fs::write(capture,serde_json::to_vec_pretty(&json!({"path":request.native_path,
        "anthropic_version":request.headers.get("anthropic-version"),"anthropic_beta":request.headers.get("anthropic-beta"),
        "anthropic_browser_access":request.headers.get("anthropic-dangerous-direct-browser-access")}))?)?;
    let wire=super::messages::Wire::new(request.body,request.native_path.context("native path required")?,
        request.headers.get("anthropic-version").cloned(),request.headers.get("anthropic-beta").cloned(),
        request.headers.get("anthropic-dangerous-direct-browser-access").cloned(),policy)?;
    let (value,raw)=broker.synthetic_messages(wire,endpoint)?;
    let (status,media,data)=match raw {Some(bytes)=>(200,"text/event-stream",bytes),None=>response(value,false)?};
    respond(client,status,media,&data)?;
    Ok(captured)
}
fn access_record(host:&str,token:&str,profile:&Value)->Value {
    let native=profile==super::messages::PROFILE;
    json!({"base_url":format!("http://{host}{}",if native {""} else {"/v1"}),"token":token,
        "request_profile":profile,"delivery":if native {"buffered_native_messages_sse"} else {"buffered_client_events"}})
}
struct AccessLease<'a>(&'a Store);
impl Drop for AccessLease<'_> {
    fn drop(&mut self) {
        let _ = self.0.remove("http-access.json");
    }
}

pub fn serve(auth: PathBuf, run: PathBuf, policy: Value, evaluation:Option<super::recovery_barrier::Options>) -> Result<()> {
    let native=super::messages::selected(&policy);
    if native && evaluation.is_some() {bail!("native Messages evaluation barrier unsupported");}
    let auth = auth.canonicalize()?;
    let access = Store::open(&run)?;
    if access.load("budget.json")?.is_some() {
        bail!(
            "gateway requires its own run directory; existing root budget cannot be reinterpreted"
        );
    }
    let run = run.canonicalize()?;
    if auth.starts_with(&run) || run.starts_with(&auth) {
        bail!("auth and run directories must be separate")
    }
    let timeout = policy["timeout"].as_u64().context("timeout required")?;
    let profile = policy
        .get("request_profile")
        .cloned()
        .unwrap_or(json!("hrns-strict-v1"));
    let mut barrier=evaluation.map(|options|super::recovery_barrier::GatewayBarrier::new(&access,&profile,options)).transpose()?;
    let mut broker = Broker::new(
        Store::open(&run.join("inference"))?,
        auth,
        policy,
        HttpProvider::new(timeout),
    )?;
    let listener = TcpListener::bind((std::net::Ipv4Addr::LOCALHOST, 0))?;
    listener.set_nonblocking(true)?;
    let host = listener.local_addr()?.to_string();
    let mut random = [0u8; 32];
    aws_lc_rs::rand::fill(&mut random)?;
    let token: String = random.iter().map(|b| format!("{b:02x}")).collect();
    // A caller may stop us as soon as this readiness file appears.
    crate::controller::install_stop_handlers()?;
    access.save("http-access.json",&access_record(&host,&token,&profile))?;
    let _lease = AccessLease(&access);
    println!("Private native gateway ready");
    std::io::stdout().flush()?;
    while !crate::controller::stopped() {
        let (mut client, _) = match listener.accept() {
            Ok(value) => value,
            Err(e) if e.kind() == std::io::ErrorKind::WouldBlock => {
                thread::sleep(Duration::from_millis(20));
                continue;
            }
            Err(e) if e.kind() == std::io::ErrorKind::Interrupted => continue,
            Err(e) => return Err(e.into()),
        };
        let result = (|| -> Result<_> {
            client.set_nonblocking(false)?;
            let request = if native {request_profile(&mut client,&host,&token,true)?} else {request(&mut client,&host,&token)?};
            if native {
                let (value,raw)=broker.complete_messages(request.body,request.native_path.context("native path required")?,
                    request.headers.get("anthropic-version").cloned(),request.headers.get("anthropic-beta").cloned(),request.headers.get("anthropic-dangerous-direct-browser-access").cloned())?;
                return match raw {Some(bytes)=>Ok((200,"text/event-stream",bytes)),None=>response(value,false)};
            }
            // This existing route speaks Responses only. Do not accept native
            // Messages version/beta semantics and then silently discard them.
            let body = request.responses()?;
            if let Some(reply)=control_response(&body,&mut broker)? {return Ok(reply);}
            if let Some(barrier)=&mut barrier {
                if broker.validate(&body).is_err() {barrier.policy_rejected();bail!("evaluation request policy rejected");}
                if barrier.intercept(&access,&body)? {
                    return Ok((409,"application/json",serde_json::to_vec(&json!({"error":{
                        "kind":"evaluation_interrupted","code":"hrns_evaluation_interrupted",
                        "message":"evaluation request discarded before inference","retryable":false}}))?));
                }
            }
            response(
                broker.complete(body)?,
                profile == crate::controller::profiles::CODEX,
            )
        })();
        match result {
            Ok((status, media, data)) => {
                let _ = respond(&mut client, status, media, &data);
            }
            Err(_) => {
                let _=respond(&mut client,400,"application/json",br#"{"error":{"kind":"gateway","message":"gateway rejected or failed request; not retried","retryable":false}}"#);
            }
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    fn parse_wire(route: &str, extra: &str, body: &[u8]) -> Result<Request> {
        parse_wire_profile(route,extra,body,false)
    }
    fn parse_wire_profile(route:&str,extra:&str,body:&[u8],native:bool)->Result<Request> {
        let listener = TcpListener::bind((std::net::Ipv4Addr::LOCALHOST, 0))?;
        let address = listener.local_addr()?;
        let mut sender = TcpStream::connect(address)?;
        let auth=if native {"x-api-key: synthetic-local-capability"} else {"Authorization: Bearer synthetic-local-capability"};
        let header = format!("POST {route} HTTP/1.1\r\nHost: {address}\r\n{auth}\r\nContent-Type: application/json\r\nContent-Length: {}\r\n{extra}\r\n", body.len());
        sender.write_all(header.as_bytes())?;
        sender.write_all(body)?;
        let (mut receiver, _) = listener.accept()?;
        request_profile(&mut receiver, &address.to_string(), "synthetic-local-capability",native)
    }
    #[test]
    fn valid_token_header_names_accept_session_affinity_without_loosening_framing() {
        let parsed=parse_wire("/v1/responses","session_id: synthetic-session\r\n",b"{}").unwrap();
        assert_eq!(parsed.headers["session_id"],"synthetic-session");
        for extra in ["session_id: one\r\nSESSION_ID: two\r\n", "bad name: x\r\n", "bad/name: x\r\n",
            " bad: x\r\n", "Origin: https://untrusted.invalid\r\n", "Transfer-Encoding: chunked\r\n"] {
            assert!(parse_wire("/v1/responses",extra,b"{}").is_err());
        }
    }
    #[test]
    fn strict_http_parse_keeps_original_json_bytes_and_rejects_ambiguous_json() {
        let raw = br#"{ "opaque" : "signature +/= \u96ea", "array" : [ 1, 2 ] }"#;
        let parsed = parse_wire("/v1/responses", "", raw).unwrap();
        assert_eq!(parsed.body, raw);
        assert_eq!(parsed.value["opaque"], "signature +/= 雪");
        assert!(parsed.responses().is_ok());
        for invalid in [br#"{"a":1,"a":2}"#.as_slice(), br#"{"a":NaN}"#, b"[]"] {
            assert!(parse_wire("/v1/responses", "", invalid).is_err());
        }
    }
    #[test]
    fn responses_route_does_not_discard_native_messages_header_semantics() {
        for extra in ["anthropic-version: 2023-06-01\r\n", "Anthropic-Beta: per-turn-control-2026-07-01\r\n"] {
            let parsed = parse_wire("/v1/responses", extra, b"{}").unwrap();
            assert!(parsed.responses().is_err());
        }
        assert!(parse_wire("/v1/messages?beta=true", "", b"{}").is_err());
        assert!(parse_wire("/v1/messages", "", b"{}").is_err());
    }
    #[test]
    fn native_http_profile_preserves_path_headers_and_bytes_but_not_cross_protocol_authority() {
        let raw=br#"{ "messages":[], "signature":"opaque +/= \u96ea" }"#;
        let parsed=parse_wire_profile("/v1/messages?beta=true","anthropic-version: 2023-06-01\r\nanthropic-beta: fixed-beta\r\n",raw,true).unwrap();
        assert_eq!(parsed.body,raw);assert_eq!(parsed.native_path.as_deref(),Some("/v1/messages?beta=true"));
        assert_eq!(parsed.headers["anthropic-beta"],"fixed-beta");assert!(parsed.responses().is_err());
        assert!(parse_wire_profile("/v1/responses","",b"{}",true).is_err());
        assert!(parse_wire_profile("/v1/messages?beta=false","",b"{}",true).is_err());
        assert!(parse_wire_profile("/v1/messages","Authorization: Bearer synthetic-local-capability\r\n",b"{}",true).is_err());
        assert!(parse_wire_profile("/v1/messages","anthropic-organization-id: unregistered\r\n",b"{}",true).is_err());
        assert!(parse_wire_profile("/v1/messages","anthropic-beta: a\r\nanthropic-beta: b\r\n",b"{}",true).is_err());
    }
    #[test]
    fn duplicate_and_encoded_headers_remain_closed_before_body_admission() {
        for extra in ["Content-Length: 2\r\n", "Transfer-Encoding: chunked\r\n",
            "Content-Encoding: gzip\r\n", "Origin: https://example.invalid\r\n",
            "anthropic-beta: one\r\nAnthropic-Beta: two\r\n"] {
            assert!(parse_wire("/v1/responses", extra, b"{}").is_err());
        }
    }
    #[test]
    fn access_urls_match_each_native_sdk_path_convention() {
        let native=access_record("127.0.0.1:1234","synthetic-capability",&json!(super::super::messages::PROFILE));
        assert_eq!(native["base_url"],"http://127.0.0.1:1234");
        assert_eq!(format!("{}/v1/messages",native["base_url"].as_str().unwrap()),"http://127.0.0.1:1234/v1/messages");
        assert_eq!(native["delivery"],"buffered_native_messages_sse");
        let responses=access_record("127.0.0.1:1234","synthetic-capability",&json!("hrns-strict-v1"));
        assert_eq!(responses["base_url"],"http://127.0.0.1:1234/v1");
    }
    #[test]
    fn completed_delivery_preserves_final_output_and_fixed_broker_errors() {
        let value = json!({"status":"completed","error":null,"output":[{"id":"message","type":"message","content":[{"type":"output_text","text":"observed"}]}],"usage":{"total_tokens":7}});
        let (status, media, bytes) = response(value.clone(), false).unwrap();
        assert_eq!(status, 200);
        assert_eq!(media, "text/event-stream");
        let last = bytes
            .split(|b| *b == b'\n')
            .rfind(|line| line.starts_with(b"data: "))
            .unwrap();
        let event = crate::controller::json::parse(&last[6..]).unwrap();
        assert_eq!(event["type"], "response.completed");
        assert_eq!(event["response"], value);
        for (kind, expected) in [
            ("policy", 400),
            ("auth", 401),
            ("budget", 402),
            ("transport", 502),
        ] {
            let result = response(
                crate::controller::inference::failure(kind, "fixed diagnostic"),
                false,
            )
            .unwrap();
            assert_eq!(result.0, expected);
            assert_eq!(result.1, "application/json");
        }
        assert!(response(json!({"status":"incomplete"}), false).is_err());
    }
}
