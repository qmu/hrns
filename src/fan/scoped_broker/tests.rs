use super::*;
use std::{io::{Read,Write},sync::{Mutex,atomic::AtomicUsize}};
struct State { requests:u64,pending:u64,deadline:u64,closing:bool,closed:bool,hold:bool,bad:bool,opening_lookup:bool,opening_id:Option<Value>,record_fault:Option<PathBuf>,lose_open_reply:bool,bad_open_grant:bool,bad_open_nonce:bool,events:Vec<&'static str> }
struct Backend { root:PathBuf,path:PathBuf,state:Arc<Mutex<State>>,stop:Arc<AtomicBool>,worker:Option<JoinHandle<()>> }
fn snapshot(state:&State)->Value {let mut value=json!({"ledger_id":if state.bad && state.closed {"c".repeat(64)} else {"a".repeat(64)},
    "scope":{"scope_id":"b".repeat(64),"max_requests":4,"max_tokens":200,"deadline":state.deadline,"requests":state.requests,"tokens":state.requests*12,"in_flight":state.pending,
    "state":if state.closed {"closed"} else if state.closing {"closing"} else {"open"}},"usage_complete":state.closed,"global_halted":false});if let Some(id)=&state.opening_id {value["scope"]["opening_id"]=id.clone();}value}
fn handle(mut stream:UnixStream,state:Arc<Mutex<State>>) {
    stream.set_nonblocking(false).unwrap();stream.set_read_timeout(Some(Duration::from_secs(5))).unwrap();
    let mut prefix=[0u8;4];stream.read_exact(&mut prefix).unwrap();let size=u32::from_be_bytes(prefix) as usize;assert!(size<=LIMIT);
    let mut bytes=vec![0;size];stream.read_exact(&mut bytes).unwrap();let body:Value=serde_json::from_slice(&bytes).unwrap();
    let reply=if body==json!({"hrns_control":"budget_status"}) {
        let state=state.lock().unwrap();let mut budget=json!({"hrns_control":"budget_status","ledger_id":"a".repeat(64),"in_flight_requests":state.pending,
            "observed_settlement_state":if state.pending>0 {"in_flight"} else {"settled"},"requests_remaining":8-state.requests,"token_threshold_remaining":1000-state.requests*12,"registered_input_token_bound":64,"estimated_total_tokens":state.pending>0,"halted":false});if state.opening_lookup {budget["scope_opening_lookup"]=json!(true);}budget
    } else if body["hrns_control"]=="scope_open" {
        assert_eq!(body["max_requests"],4);assert_eq!(body["max_tokens"],200);let mut state=state.lock().unwrap();state.deadline=body["deadline"].as_u64().unwrap();state.events.push("open");state.opening_id=body.get("opening_id").cloned();
        if let Some(path)=&state.record_fault {
            let _file=std::fs::OpenOptions::new().write(true).create(true).truncate(false).open(path).unwrap();
            std::fs::set_permissions(path,std::fs::Permissions::from_mode(0o644)).unwrap();
        }
        if state.lose_open_reply {return;}
        let mut reply=snapshot(&state);if state.bad_open_grant {reply["scope"]["max_requests"]=json!(5);}
        if state.bad_open_nonce {let id=state.opening_id.as_ref().unwrap().as_str().unwrap();reply["scope"]["opening_id"]=json!(format!("{}{}",if id.starts_with('0') {"1"} else {"0"},&id[1..]));}reply
    } else if body["hrns_control"]=="scope_close" {
        assert_eq!(body["ledger_id"],"a".repeat(64));assert_eq!(body["scope_id"],"b".repeat(64));
        let mut state=state.lock().unwrap();state.closing=true;state.closed=state.pending==0;state.events.push("close");snapshot(&state)
    } else if body["hrns_control"]=="scope_status" {snapshot(&state.lock().unwrap())}
    else {
        assert_eq!(body["hrns_scope"]["ledger_id"],"a".repeat(64));assert_eq!(body["hrns_scope"]["scope_id"],"b".repeat(64));assert!(body["request"].get("hrns_scope").is_none());assert!(body["request"].get("hrns_control").is_none());
        {let mut state=state.lock().unwrap();assert!(!state.closing);state.requests+=1;state.pending+=1;state.events.push("model");}
        let deadline=Instant::now()+Duration::from_secs(5);
        while {let state=state.lock().unwrap();state.hold && !state.closing} {assert!(Instant::now()<deadline,"close must fence before waiting for this model");thread::sleep(Duration::from_millis(2));}
        let mut state=state.lock().unwrap();state.pending-=1;if state.closing && state.pending==0 {state.closed=true;}state.events.push("settled");
        json!({"status":"completed","output":[],"usage":{"input_tokens":5,"output_tokens":7,"total_tokens":12}})
    };
    let mut reply=reply;
    if let Some(command)=body.get("hrns_control") {reply["hrns_control"]=command.clone();}
    let data=serde_json::to_vec(&reply).unwrap();stream.write_all(&(data.len() as u32).to_be_bytes()).unwrap();stream.write_all(&data).unwrap();
}
impl Backend {
    fn new(hold:bool,bad:bool)->Self {
        static NEXT:AtomicUsize=AtomicUsize::new(0);
        let root=std::env::temp_dir().join(format!("hs-{}-{}",std::process::id(),NEXT.fetch_add(1,Ordering::Relaxed)));
        std::fs::DirBuilder::new().mode(0o700).create(&root).unwrap();std::fs::create_dir(root.join("w")).unwrap();let path=root.join("b.sock");let listener=UnixListener::bind(&path).unwrap();std::fs::set_permissions(&path,std::fs::Permissions::from_mode(0o600)).unwrap();listener.set_nonblocking(true).unwrap();
        let state=Arc::new(Mutex::new(State{requests:0,pending:0,deadline:0,closing:false,closed:false,hold,bad,opening_lookup:false,opening_id:None,record_fault:None,lose_open_reply:false,bad_open_grant:false,bad_open_nonce:false,events:vec![]}));let stop=Arc::new(AtomicBool::new(false));let stopped=stop.clone();let data=state.clone();
        let worker=thread::spawn(move || {let mut clients=Vec::new();while !stopped.load(Ordering::Relaxed) {match listener.accept() {Ok((stream,_))=>{let data=data.clone();clients.push(thread::spawn(move ||handle(stream,data)));},Err(e) if e.kind()==ErrorKind::WouldBlock=>thread::sleep(Duration::from_millis(2)),Err(e)=>panic!("{e}")}}for client in clients {client.join().unwrap();}});
        Self{root,path,state,stop,worker:Some(worker)}
    }
    fn proxy(&self)->ScopedBroker {ScopedBroker::open(&self.path,&self.root.join("p"),&self.root.join("w"),Bounds{requests:4,tokens:200,deadline:now().unwrap()+60,timeout:10,parallel:4}).unwrap()}
}
impl Drop for Backend {fn drop(&mut self) {self.stop.store(true,Ordering::Relaxed);if let Some(worker)=self.worker.take(){worker.join().unwrap();}std::fs::remove_dir_all(&self.root).unwrap();}}
#[test]
fn scoped_endpoint_rejects_child_control_and_override_and_hides_identity() {
    let backend=Backend::new(false,false);let proxy=backend.proxy();let endpoint=proxy.endpoint().to_owned();
    let budget=crate::responses::broker_budget_status(&endpoint).unwrap();assert_eq!(budget["requests_remaining"],4);assert_eq!(budget["token_threshold_remaining"],200);assert!(budget.get("ledger_id").is_none());assert!(budget.get("scope_id").is_none());
    for body in [json!({"hrns_control":"scope_open"}),json!({"hrns_control":"scope_close","scope_id":"foreign"}),json!({"hrns_scope":{},"request":{}})] {
        let denied=crate::responses::broker_complete(&endpoint,&body,2).unwrap();assert_eq!(denied["error"]["kind"],"policy");
    }
    assert_eq!(backend.state.lock().unwrap().events,vec!["open"]);
    assert_eq!(crate::responses::broker_complete(&endpoint,&json!({"model":"fixture"}),2).unwrap()["status"],"completed");
    let usage=proxy.finish().unwrap().accounting();assert_eq!(usage,json!({"requests":1,"tokens":12,"complete":true}));assert!(!endpoint.exists());assert!(!backend.root.join("p").exists());
}
#[test]
fn scoped_endpoint_fences_before_draining_original_requests() {
    let backend=Backend::new(true,false);let proxy=backend.proxy();let endpoint=proxy.endpoint().to_owned();
    let child=thread::spawn(move ||crate::responses::broker_complete(&endpoint,&json!({"model":"fixture"}),10).unwrap());
    let until=Instant::now()+Duration::from_secs(5);while backend.state.lock().unwrap().pending==0 {assert!(Instant::now()<until);thread::sleep(Duration::from_millis(2));}
    assert_eq!(proxy.finish().unwrap().accounting()["requests"],1);assert_eq!(child.join().unwrap()["status"],"completed");
    assert_eq!(backend.state.lock().unwrap().events,vec!["open","model","close","settled"]);
}
#[test]
fn scoped_endpoint_wrong_closure_retains_private_reference_and_no_accounting() {
    let backend=Backend::new(false,true);let proxy=backend.proxy();let endpoint=proxy.endpoint().to_owned();let reference=proxy.reference();
    assert!(proxy.finish().is_err());assert!(!endpoint.exists());assert!(Path::new(reference["recovery_file"].as_str().unwrap()).is_file());
}
#[test]
fn scoped_endpoint_refuses_workspace_endpoint_before_any_scope_open() {
    let backend=Backend::new(false,false);
    assert!(ScopedBroker::open(&backend.path,&backend.root.join("w/private"),&backend.root.join("w"),Bounds{requests:4,tokens:200,deadline:now().unwrap()+60,timeout:10,parallel:4}).is_err());
    assert!(backend.state.lock().unwrap().events.is_empty());
}

#[test]
fn scoped_endpoint_pins_upstream_before_workspace_alias_changes() {
    let backend=Backend::new(false,false);let workspace=backend.root.join("w");let alias=workspace.join("alias");
    std::os::unix::fs::symlink(&backend.root,&alias).unwrap();
    let proxy=ScopedBroker::open(&alias.join("b.sock"),&backend.root.join("p"),&workspace,Bounds{requests:4,tokens:200,deadline:now().unwrap()+60,timeout:10,parallel:4}).unwrap();
    std::fs::remove_file(&alias).unwrap();let fake=workspace.join("fake");std::fs::create_dir(&fake).unwrap();std::os::unix::fs::symlink(&fake,&alias).unwrap();
    let listener=UnixListener::bind(fake.join("b.sock")).unwrap();listener.set_nonblocking(true).unwrap();
    assert_eq!(crate::responses::broker_complete(proxy.endpoint(),&json!({"model":"fixture"}),2).unwrap()["status"],"completed");
    assert_eq!(proxy.finish().unwrap().accounting()["requests"],1);
    assert!(matches!(listener.accept(),Err(error) if error.kind()==ErrorKind::WouldBlock));
}

#[test]
fn scoped_setup_publication_failure_closes_once_without_dispatch() {
    let backend=Backend::new(false,false);let directory=backend.root.join("p");
    backend.state.lock().unwrap().record_fault=Some(directory.join("scope.json"));
    assert!(ScopedBroker::open(&backend.path,&directory,&backend.root.join("w"),Bounds{requests:4,tokens:200,deadline:now().unwrap()+60,timeout:10,parallel:4}).is_err());
    let state=backend.state.lock().unwrap();
    assert_eq!(state.events,vec!["open","close"]);
    assert!(state.closed);assert_eq!(state.requests,0);assert!(!directory.join("inference.sock").exists());
    let record:Value=serde_json::from_slice(&std::fs::read(directory.join("scope.json")).unwrap()).unwrap();
    assert_eq!(record["kind"],"hrns_scoped_endpoint_opening_v1");
    assert_eq!(record["ledger_id"],"a".repeat(64));assert!(record["scope_id"].is_null());
}
#[test]
fn lost_scope_open_reply_retains_pre_dispatch_intent_without_retry() {
    let backend=Backend::new(false,false);backend.state.lock().unwrap().lose_open_reply=true;
    let directory=backend.root.join("p");
    assert!(ScopedBroker::open(&backend.path,&directory,&backend.root.join("w"),Bounds{requests:4,tokens:200,deadline:now().unwrap()+60,timeout:10,parallel:4}).is_err());
    let state=backend.state.lock().unwrap();assert_eq!(state.events,vec!["open"]);assert_eq!(state.requests,0);
    assert!(!directory.join("inference.sock").exists());
    let record:Value=serde_json::from_slice(&std::fs::read(directory.join("scope.json")).unwrap()).unwrap();
    assert_eq!(record["kind"],"hrns_scoped_endpoint_opening_v1");assert_eq!(record["upstream"],json!(backend.path.canonicalize().unwrap()));
    assert_eq!(record["ledger_id"],"a".repeat(64));assert_eq!(record["max_requests"],4);assert_eq!(record["max_tokens"],200);
    assert_eq!(record["deadline"],state.deadline);assert!(record["scope_id"].is_null());
}
#[test]
fn mismatched_open_grant_is_fenced_without_starting_endpoint() {
    let backend=Backend::new(false,false);backend.state.lock().unwrap().bad_open_grant=true;
    let directory=backend.root.join("p");
    assert!(ScopedBroker::open(&backend.path,&directory,&backend.root.join("w"),Bounds{requests:4,tokens:200,deadline:now().unwrap()+60,timeout:10,parallel:4}).is_err());
    let state=backend.state.lock().unwrap();assert_eq!(state.events,vec!["open","close"]);assert_eq!(state.requests,0);
    assert!(!directory.join("inference.sock").exists());assert!(directory.join("scope.json").is_file());
}

#[test]
fn scoped_opening_identity_is_private_and_required_for_closure() {
    for mismatch in [false,true] {
        let backend=Backend::new(false,false);backend.state.lock().unwrap().opening_lookup=true;
        let proxy=backend.proxy();let reference=proxy.reference();let opening=reference["opening_id"].clone();assert!(hex(&opening));
        let record:Value=serde_json::from_slice(&std::fs::read(reference["recovery_file"].as_str().unwrap()).unwrap()).unwrap();
        assert_eq!(record["opening_id"],opening);assert_eq!(backend.state.lock().unwrap().opening_id,Some(opening));
        let budget=crate::responses::broker_budget_status(proxy.endpoint()).unwrap();assert!(budget.get("opening_id").is_none());assert!(budget.get("scope_opening_lookup").is_none());
        let denied=crate::responses::broker_complete(proxy.endpoint(),&json!({"hrns_control":"scope_lookup","ledger_id":"a".repeat(64),"opening_id":"f".repeat(64)}),2).unwrap();assert_eq!(denied["error"]["kind"],"policy");
        if mismatch {backend.state.lock().unwrap().opening_id=Some(json!("f".repeat(64)));assert!(proxy.finish().is_err());assert!(Path::new(reference["recovery_file"].as_str().unwrap()).exists());}
        else {assert_eq!(proxy.finish().unwrap().accounting(),json!({"complete":true,"requests":0,"tokens":0}));}
    }
}

#[test]
fn mismatched_opening_identity_never_closes_the_returned_scope() {
    let backend=Backend::new(false,false);
    {let mut state=backend.state.lock().unwrap();state.opening_lookup=true;state.bad_open_nonce=true;}
    let directory=backend.root.join("p");
    assert!(ScopedBroker::open(&backend.path,&directory,&backend.root.join("w"),Bounds{requests:4,tokens:200,deadline:now().unwrap()+60,timeout:10,parallel:4}).is_err());
    let state=backend.state.lock().unwrap();assert_eq!(state.events,vec!["open"]);assert_eq!(state.requests,0);
    let record:Value=serde_json::from_slice(&std::fs::read(directory.join("scope.json")).unwrap()).unwrap();
    assert_eq!(Some(&record["opening_id"]),state.opening_id.as_ref());assert!(record["scope_id"].is_null());assert!(!directory.join("inference.sock").exists());
}
