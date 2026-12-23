//! Real framed dispatch, with a fixture in place of the outbound Workers AI POST.
use super::*;
use base64::Engine;
use crate::controller::stream::Outcome;
use std::sync::atomic::{AtomicUsize, Ordering};

const ID: &str = "fixture-account";
const TOKEN: &str = "fixture-token-never-export";
const PNG: &str = "iVBORw0KGgo=";

struct Fake(Option<Value>);
impl Provider for Fake {
    fn access(&mut self, _: &Store) -> Result<String> { panic!("main credential requested") }
    fn complete(&mut self, _: &str, _: &Value) -> Result<Outcome> { panic!("main request") }
    fn workers_ai(&self, url: &str, token: &str, session: &str, body: &Value) -> Result<Value> {
        assert_eq!(url, format!("https://api.cloudflare.com/client/v4/accounts/{ID}/ai/run/%40cf/cloudflare/clef-2"));
        assert!(token == TOKEN);
        assert_eq!(session.len(), 64);
        assert_eq!(body.as_object().unwrap().len(), 4);
        assert_eq!(body["model"], "clef-2");
        assert_eq!(body["state"], "private-state");
        assert_eq!(body["questions"]["done"]["type"], "noul");
        // Workers AI refuses bare base64 (HTTP 422 "embedded base64 data URI").
        assert_eq!(body["images"], json!([format!("data:image/png;base64,{PNG}"), "data:image/jpeg;base64,/9j/", "data:image/webp;base64,UklGRgAAAABXRUJQ"]));
        match &self.0 {
            None => panic!("refusal reached provider"),
            Some(Value::Null) => bail!("simulated disconnect {TOKEN}"),
            Some(value) => Ok(value.clone()),
        }
    }
}

fn request() -> Value {
    json!({"hrns_control":"decide","model":"clef-2","state":"private-state",
        "questions":{"done":{"type":"noul","instructions":"Done?"}},
        "images":[format!("data:image/png;base64,{PNG}"),"/9j/","UklGRgAAAABXRUJQ"]})
}

struct Tree(PathBuf);
impl Tree {
    fn new() -> Self {
        static NEXT: AtomicUsize = AtomicUsize::new(0);
        let path = std::env::temp_dir().join(format!("hrns-clef-{}-{}", std::process::id(), NEXT.fetch_add(1,Ordering::Relaxed)));
        fs::create_dir(&path).unwrap();
        Store::open(&path.join("auth")).unwrap().save("cloudflare.json",
            &json!({"account_id":ID,"api_token":TOKEN})).unwrap();
        Self(path)
    }
    fn open(&self, calls: u64, tokens: u64) -> Mutex<Ledger> {
        let grant = json!({"models":["clef-2"],"max_calls":calls}).to_string();
        let (_,_,policy,_,_,_) = options(["--run-dir","unused","--model","main","--decision",&grant,
            "--max-tokens",&tokens.to_string()].into_iter().map(str::to_owned)).unwrap();
        let broker = Broker::new(Store::open(&self.0.join("run")).unwrap(), self.0.join("auth"), policy, Fake(None)).unwrap();
        Mutex::new(broker.into_parts().0)
    }
}
impl Drop for Tree {
    fn drop(&mut self) { let _ = fs::remove_dir_all(&self.0); }
}

fn exchange(ledger: &Mutex<Ledger>, request: Value, fixture: Option<Value>) -> Value {
    let (mut client, server) = UnixStream::pair().unwrap();
    let data = serde_json::to_vec(&request).unwrap();
    thread::scope(|scope| {
        scope.spawn(move || serve_one_with_provider(server, ledger, |_| Fake(fixture)));
        client.write_all(&(data.len() as u32).to_be_bytes()).unwrap();
        client.write_all(&data).unwrap();
        let mut prefix = [0; 4];
        client.read_exact(&mut prefix).unwrap();
        let mut data = vec![0; u32::from_be_bytes(prefix) as usize];
        client.read_exact(&mut data).unwrap();
        let result: Value = serde_json::from_slice(&data).unwrap();
        assert!(result.as_object().unwrap().keys().all(|k| matches!(k.as_str(), "answers" | "usage" | "error")));
        for secret in [TOKEN, ID, PNG] { assert!(!result.to_string().contains(secret)); }
        result
    })
}

#[test]
fn workers_ai_envelope_and_persistent_grant_keep_secrets_and_images_out_of_run() {
    let tree = Tree::new();
    let ledger = tree.open(1, 500);
    let mut denied = request();
    denied["model"] = json!("clef-flash");
    assert_eq!(exchange(&ledger, denied, None)["error"]["kind"], "policy");
    let result = json!({"answers":{"done":{"noul":0.8}},"usage":{"input_tokens":48,"output_tokens":0}});
    let response = exchange(&ledger, request(), Some(json!({"result":result,"success":true,"diagnostics":TOKEN})));
    assert_eq!(response, result);
    drop(ledger);
    let ledger = tree.open(1, 500);
    let status = lock(&ledger).budget_status();
    assert_eq!(status["token_threshold_remaining"],452);
    assert_eq!(status["requests_remaining"],8);
    assert_eq!(status["decision_calls_remaining"],0);
    assert_eq!(status["estimated_total_tokens"],false);
    assert_eq!(exchange(&ledger, request(), None)["error"]["message"], "decision allowance exhausted");
    for file in fs::read_dir(tree.0.join("run")).unwrap().flatten() {
        let data = fs::read_to_string(file.path()).unwrap();
        for secret in [ID, TOKEN, PNG, "private-state"] { assert!(!data.contains(secret)); }
    }
}

#[test]
fn desktop_timeout_is_transport_only_and_zero_is_rejected() {
    let tree = Tree::new();
    let ledger = tree.open(1, 500);
    let mut body = request();
    body["_hrns_desktop_timeout_ms"] = json!(0);
    assert!(exchange(&ledger, body.clone(), None)["error"].is_object());
    body["_hrns_desktop_timeout_ms"] = json!(15000);
    let answer = json!({"answers":{"done":{"noul":0.8}},"usage":{"total_tokens":10}});
    assert_eq!(exchange(&ledger, body, Some(answer.clone())), answer);
}

#[test]
fn partial_and_missing_receipts_stay_estimated_and_spend_shared_tokens() {
    let tree = Tree::new();
    let ledger = tree.open(5, 500);
    let answer = json!({"answers":{"done":{"noul":0.4}},"usage":{"input_tokens":30}});
    assert_eq!(exchange(&ledger, request(), Some(answer.clone())),answer);
    assert_eq!(lock(&ledger).budget()["tokens"],30);
    assert_eq!(lock(&ledger).budget()["estimated"],true);
    let reply = exchange(&ledger, request(), Some(Value::Null));
    assert_eq!(reply["error"]["kind"],"transport");
    assert!(reply.get("answers").is_none());
    let prior = lock(&ledger).budget()["tokens"].as_u64().unwrap();
    assert!(prior > 30);
    exchange(&ledger, request(), Some(json!({"answers":{"done":{"noul":0.7}},"usage":{"total_tokens":500}})));
    assert_eq!(exchange(&ledger, request(), None)["error"]["code"],"tokens");
    let budget = lock(&ledger).budget().clone();
    assert_eq!(budget["requests"],0);
    assert_eq!(budget["decision_calls"],3);
    assert_eq!(budget["decision_tokens"],prior + 500);
    assert_eq!(budget["tokens"],prior + 500);
    assert_eq!(budget["estimated"],true);
}

#[test]
fn invalid_envelopes_are_free_and_reflections_or_failed_results_have_no_answers() {
    let tree = Tree::new();
    let ledger = tree.open(4, 5000);
    let encode = |n: usize| base64::engine::general_purpose::STANDARD.encode([0xff,0xd8,0xff].into_iter()
        .chain(std::iter::repeat_n(0,n-3)).collect::<Vec<u8>>());
    for images in [json!([PNG,PNG,PNG,PNG,PNG]),json!(["aGVsbG8="]),json!(["https://example.invalid/a.png"]),
        json!(["data:image/png;base64,/9j/"]),json!([encode(512*1024-2),"/9j/"])] {
        let mut body = request();
        body["images"] = images;
        assert_eq!(exchange(&ledger, body, None)["error"]["kind"], "policy");
    }
    let mut large = request();
    large["state"] = json!("x".repeat(64*1024));
    assert_eq!(exchange(&ledger, large, None)["error"]["kind"], "policy");
    let mut body = request();
    body["images"] = json!([encode(512*1024)]);
    body.as_object_mut().unwrap().remove("hrns_control");
    assert!(crate::decision::validate(&mut body,true).is_ok());
    assert_eq!(lock(&ledger).budget_status()["decision_calls_remaining"],4);
    for fixture in [json!({"success":false,"result":{"answers":{"done":true}}}),
        json!({"answers":{"reflected":TOKEN}}),json!({"answers":{"reflected":PNG}}),
        json!({"error":{"message":TOKEN},"answers":{"done":true}})] {
        let response = exchange(&ledger,request(),Some(fixture));
        assert!(response.get("answers").is_none() && response["error"].is_object());
    }
}
