//! Explicitly invoked integration fixture. Never linked into product builds.
use super::{inference::{self, Broker, HttpProvider, Provider}, store::Store, stream::Outcome};
use crate::error::Result;
use serde_json::json;
use std::{fs, net::TcpListener, path::PathBuf, time::{Duration, Instant}};

struct Synthetic { http: HttpProvider, endpoint: String }
impl Provider for Synthetic {
    fn anthropic_key(&mut self, _: &Store, _: &str) -> Result<Option<String>> {
        Ok(Some("synthetic-portable-fixture-key".into()))
    }
    fn access(&mut self, _: &Store) -> Result<String> { panic!("fixture must not read vendor credentials") }
    fn complete(&mut self, key: &str, body: &serde_json::Value) -> Result<Outcome> {
        assert_eq!(key,"synthetic-portable-fixture-key");
        self.http.synthetic_anthropic_http(body,&self.endpoint)
    }
    fn timing(&self) -> Option<(u64,u64)> { self.http.timing() }
    fn request_layout(&self) -> Option<super::input_layout::Layout> { self.http.request_layout() }
    fn first_token_ms(&self) -> Option<u64> { self.http.first_token_ms() }
}

#[test]
#[ignore = "explicit isolated pinned-client integration driver required"]
fn pinned_codex_native_messages_roundtrip() -> Result<()> {
    let directory=PathBuf::from(std::env::var("HRNS_PORTABLE_FIXTURE_DIR")?);
    let endpoint=std::env::var("HRNS_PORTABLE_FIXTURE_UPSTREAM")?;
    assert!(directory.is_dir() && !directory.join("ready.json").exists());
    let auth=directory.join("synthetic-auth");
    let grant=std::env::var("HRNS_FRAME_FIXTURE_GRANT").unwrap_or_default();
    let quota=grant=="quota-boundary";
    let memory=grant=="memory-quality" || grant=="memory-double" || grant=="memory-invalid-tool";
    let frame=quota || memory || grant=="prospective";
    let timeout=if frame {180} else {10};
    let mut policy=inference::policy("claude-sonnet-4-6","high",None,if quota {2} else {8},if frame {557_056} else {2_000_000},timeout)?;
    policy["max_output_tokens"]=json!(4096);
    let profile=std::env::var("HRNS_PORTABLE_FIXTURE_PROFILE").unwrap_or_else(|_|super::portable::PROFILE.into());
    assert!(super::portable::profile(&profile) || profile=="hrns-strict-v1");
    super::profiles::select(&mut policy,&profile)?;
    inference::grant_thinking(&mut policy,"disabled")?;
    inference::grant_input_bound(&mut policy,if frame {65_536} else {200_000})?;
    // Store creates only its local lock; provider credentials are synthetic constants.
    drop(Store::open(&auth)?);
    let mut broker=Broker::new(Store::open(&directory.join("inference"))?,auth,policy,
        Synthetic{http:HttpProvider::new(timeout),endpoint})?;
    let listener=TcpListener::bind((std::net::Ipv4Addr::LOCALHOST,0))?;
    listener.set_nonblocking(true)?;
    let host=listener.local_addr()?.to_string();
    let token="synthetic-only";
    fs::write(directory.join("ready.json"),serde_json::to_vec(&json!({"host":host,"token":token}))?)?;
    let start=Instant::now(); let mut handled=0;
    while !directory.join("stop").exists() {
        if start.elapsed()>Duration::from_secs(120) {bail!("pinned client fixture deadline");}
        let (mut client,_)=match listener.accept() {
            Ok(value)=>value,
            Err(error) if error.kind()==std::io::ErrorKind::WouldBlock=>{
                std::thread::sleep(Duration::from_millis(10));continue;
            }
            Err(error)=>return Err(error.into()),
        };
        client.set_nonblocking(false)?;
        client.set_read_timeout(Some(Duration::from_secs(15)))?;
        client.set_write_timeout(Some(Duration::from_secs(15)))?;
        let captured=super::gateway::synthetic_response(&mut client,&host,token,&mut broker)?;
        if captured==json!({"hrns_control":"budget_status"}) {continue;}
        handled+=1;
        fs::write(directory.join(format!("fixture-request-{handled}.json")),serde_json::to_vec_pretty(&captured)?)?;
        if handled>8 {bail!("pinned client fixture request cap");}
    }
    fs::remove_file(directory.join("ready.json"))?;
    fs::write(directory.join("fixture-result.json"),serde_json::to_vec_pretty(&json!({
        "handled":handled,"budget":broker.budget(),"external_model_requests":0,
        "production_endpoint_override":false}))?)?;
    let expected=if quota || grant=="memory-invalid-tool" {2} else if grant=="memory-double" {7} else if memory {6} else {4};
    if quota {assert!((2..=8).contains(&handled));} else {assert_eq!(handled,expected);}
    assert_eq!(broker.budget()["tokens"],if std::env::var("HRNS_PORTABLE_FIXTURE_USAGE").as_deref()==Ok("cached") {expected*11} else {expected*2});
    assert_eq!(broker.budget()["estimated"],false);
    assert_eq!(broker.budget()["halted"],false);
    assert_eq!(broker.budget()["requests"],expected);
    Ok(())
}

#[test]
#[ignore = "explicit isolated Claude Code integration driver required"]
fn pinned_claude_native_messages_roundtrip() -> Result<()> {
    let directory=PathBuf::from(std::env::var("HRNS_MESSAGES_FIXTURE_DIR")?);
    let endpoint=std::env::var("HRNS_MESSAGES_FIXTURE_UPSTREAM")?;
    assert!(endpoint.starts_with("http://127.0.0.1:") && endpoint.ends_with("/v1/messages"));
    assert!(directory.is_dir() && !directory.join("ready.json").exists());
    let auth=directory.join("synthetic-auth");
    Store::open(&auth)?.save("anthropic.json",&json!({"api_key":"synthetic-messages-fixture-key"}))?;
    let grant=std::env::var("HRNS_FRAME_FIXTURE_GRANT").unwrap_or_default();
    let quota=grant=="quota-boundary";
    let frame=quota || grant=="prospective";
    let timeout=if frame {180} else {10};
    let mut policy=inference::policy("claude-sonnet-4-6","high",None,if quota {2} else {8},if frame {557_056} else {2_000_000},timeout)?;
    policy["max_output_tokens"]=json!(4096);
    super::profiles::select(&mut policy,super::messages::PROFILE)?;
    inference::grant_thinking(&mut policy,"disabled")?;
    inference::grant_input_bound(&mut policy,if frame {65_536} else {200_000})?;
    policy["messages_beta"]=json!("claude-code-20250219,interleaved-thinking-2025-05-14,context-management-2025-06-27,thinking-token-count-2026-05-13,effort-2025-11-24");
    policy["messages_browser_access"]=json!(true);
    let mut broker=Broker::new(Store::open(&directory.join("inference"))?,auth,policy.clone(),HttpProvider::new(timeout))?;
    let listener=TcpListener::bind((std::net::Ipv4Addr::LOCALHOST,0))?;
    listener.set_nonblocking(true)?;
    let host=listener.local_addr()?.to_string();
    let capability=if frame {
        let mut bytes=[0u8;32];aws_lc_rs::rand::fill(&mut bytes)?;
        bytes.iter().map(|b|format!("{b:02x}")).collect::<String>()
    } else {"synthetic-local-only".to_owned()};
    let ready=if frame {json!({"host":host,"token":capability})} else {json!({"host":host})};
    fs::write(directory.join("ready.json"),serde_json::to_vec(&ready)?)?;
    let start=Instant::now();let mut handled=0;
    while !directory.join("stop").exists() {
        if start.elapsed()>Duration::from_secs(120) {bail!("native Messages fixture deadline");}
        let (mut client,_)=match listener.accept() {
            Ok(value)=>value,
            Err(error) if error.kind()==std::io::ErrorKind::WouldBlock=>{std::thread::sleep(Duration::from_millis(10));continue;},
            Err(error)=>return Err(error.into()),
        };
        client.set_nonblocking(false)?;
        client.set_read_timeout(Some(Duration::from_secs(15)))?;
        client.set_write_timeout(Some(Duration::from_secs(15)))?;
        let captured=match super::gateway::synthetic_messages(&mut client,&host,&capability,&mut broker,&policy,&endpoint,&directory.join("ingress-headers.json")) {
            Ok(value)=>value,
            Err(error)=>{
                fs::write(directory.join("fixture-result.json"),serde_json::to_vec_pretty(&json!({"handled":handled,"budget":broker.budget(),"external_model_requests":0,"ingress_failed":true}))?)?;
                return Err(error);
            }
        };
        handled+=1;
        fs::write(directory.join(format!("fixture-request-{handled}.json")),serde_json::to_vec_pretty(&captured)?)?;
        if handled>4 {bail!("native Messages fixture cap");}
    }
    fs::remove_file(directory.join("ready.json"))?;
    fs::write(directory.join("fixture-result.json"),serde_json::to_vec_pretty(&json!({"handled":handled,"budget":broker.budget(),"external_model_requests":0,"production_endpoint_override":false}))?)?;
    if quota {assert!((2..=4).contains(&handled));} else {assert_eq!(handled,4);}
    assert_eq!(broker.budget()["requests"],if quota {2} else {4});
    assert_eq!(broker.budget()["tokens"],if std::env::var("HRNS_MESSAGES_FIXTURE_USAGE").as_deref()==Ok("cached") {if quota {22} else {44}} else {if quota {50} else {100}});
    assert_eq!(broker.budget()["estimated"],false);
    assert_eq!(broker.budget()["halted"],false);
    Ok(())
}
