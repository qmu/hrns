//! Parent-only scoped endpoint. No child-supplied control/scope metadata is forwarded.
use crate::error::{Context,Result};
use serde_json::{Value,json};
use std::{io::ErrorKind,os::unix::{net::{UnixListener,UnixStream},fs::{DirBuilderExt,PermissionsExt,MetadataExt,FileTypeExt}},path::{Path,PathBuf},sync::{Arc,atomic::{AtomicBool,Ordering}},thread::{self,JoinHandle},time::{Duration,Instant,SystemTime,UNIX_EPOCH}};
const LIMIT:usize=1024*1024;
fn now()->Result<u64> {Ok(SystemTime::now().duration_since(UNIX_EPOCH)?.as_secs())}
fn hex(v:&Value)->bool {v.as_str().is_some_and(|s|s.len()==64 && s.bytes().all(|b|b.is_ascii_digit()||(b'a'..=b'f').contains(&b)))}
struct Route { upstream:PathBuf,ledger:Value,scope:Value,opening:Option<Value>,requests:u64,tokens:u64,deadline:u64,timeout:u64 }
impl Route {
    fn control(&self,command:&str)->Result<Value> {
        let value=if command=="scope_close" {crate::responses::broker_close_scope(&self.upstream,&self.ledger,&self.scope)?}
            else {crate::responses::broker_complete(&self.upstream,&json!({"hrns_control":command,"ledger_id":self.ledger,"scope_id":self.scope}),2)?};
        if value["hrns_control"]!=command {bail!("scoped broker control reply unavailable");}Ok(value)
    }
    fn checked<'a>(&self,value:&'a Value)->Result<&'a Value> {
        let row=&value["scope"];
        if value.get("error").is_some() || value["ledger_id"]!=self.ledger || row["scope_id"]!=self.scope
            || self.opening.as_ref().is_some_and(|id|row.get("opening_id")!=Some(id))
            || row["max_requests"]!=self.requests || row["max_tokens"]!=self.tokens || row["deadline"]!=self.deadline
            || row["requests"].as_u64().is_none_or(|n|n>self.requests) || row["tokens"].as_u64().is_none()
            || row["in_flight"].as_u64().is_none() || !matches!(row["state"].as_str(),Some("open"|"closing"|"closed"|"unknown")) {
            bail!("scoped broker receipt mismatch");
        }
        Ok(row)
    }
    fn dispatch(&self,body:Value)->Result<Value> {
        if body==json!({"hrns_control":"budget_status"}) {
            let scoped=self.control("scope_status")?;let row=self.checked(&scoped)?;
            let global=crate::responses::broker_budget_status(&self.upstream)?;
            if global["ledger_id"]!=self.ledger {bail!("scoped broker ledger replaced");}
            let remaining=self.deadline.saturating_sub(now()?);
            return Ok(json!({"hrns_control":"budget_status",
                "requests_remaining":self.requests.saturating_sub(row["requests"].as_u64().unwrap()).min(global["requests_remaining"].as_u64().unwrap()),
                "token_threshold_remaining":self.tokens.saturating_sub(row["tokens"].as_u64().unwrap()).min(global["token_threshold_remaining"].as_u64().unwrap()),
                "estimated_total_tokens":row["state"]=="unknown" || row["in_flight"]!=0 || global["estimated_total_tokens"]==true,
                "halted":row["state"]!="open" || global["halted"]==true || remaining==0,"wall_time_remaining_ms":remaining.saturating_mul(1000)}));
        }
        if !body.is_object() || body.get("hrns_control").is_some() || body.get("hrns_scope").is_some() || now()? >=self.deadline {
            return Ok(json!({"error":{"kind":"policy","message":"scoped endpoint refused control, override or expired request","retryable":false}}));
        }
        crate::responses::broker_complete(&self.upstream,&json!({"hrns_scope":{"ledger_id":self.ledger,"scope_id":self.scope},"request":body}),self.timeout)
    }
}
fn client(mut stream:UnixStream,route:Arc<Route>) {
    let result=(||->Result<Value>{
        stream.set_nonblocking(true)?;
        let deadline=Instant::now()+Duration::from_secs(5);let cancelled=&crate::CANCELLED;
        let mut prefix=[0u8;4];crate::unix_transport::read_exact(&mut stream,&mut prefix,cancelled,deadline)?;
        let size=u32::from_be_bytes(prefix) as usize;if size>4*LIMIT {bail!("scoped request frame too large");}
        let mut data=vec![0;size];crate::unix_transport::read_exact(&mut stream,&mut data,cancelled,deadline)?;
        route.dispatch(crate::json_bounds::parse(&data)?)
    })();
    let value=result.unwrap_or_else(|_|json!({"error":{"kind":"broker","message":"scoped endpoint unavailable; not retried","retryable":false}}));
    if let Ok(data)=serde_json::to_vec(&value) && data.len()<=LIMIT {
        let deadline=Instant::now()+Duration::from_secs(5);
        let _=crate::unix_transport::write_all(&mut stream,&(data.len() as u32).to_be_bytes(),&crate::CANCELLED,deadline)
            .and_then(|_|crate::unix_transport::write_all(&mut stream,&data,&crate::CANCELLED,deadline));
    }
}
/// This value can only be constructed after matching the private backend closure.
pub struct ClosedUsage { requests:u64,tokens:u64 }
impl ClosedUsage {pub fn accounting(&self)->Value {json!({"requests":self.requests,"tokens":self.tokens,"complete":true})}}
pub struct ScopedBroker { route:Arc<Route>,path:PathBuf,directory:PathBuf,stop:Arc<AtomicBool>,worker:Option<JoinHandle<()>>,close_attempted:bool }
/// Limits of one scoped endpoint: model calls, tokens, the Unix-second deadline, the per-request
/// timeout in seconds and the number of requests relayed at once.
pub struct Bounds { pub requests:u64,pub tokens:u64,pub deadline:u64,pub timeout:u64,pub parallel:usize }
impl ScopedBroker {
    pub fn open(upstream:&Path,directory:&Path,workspace:&Path,bounds:Bounds)->Result<Self> {
        let Bounds{requests,tokens,deadline,timeout,parallel}=bounds;
        if requests==0 || tokens==0 || !(1..=300).contains(&timeout) || !(1..=128).contains(&parallel) || deadline<=now()? {bail!("invalid scoped endpoint bounds");}
        if !upstream.is_absolute() || !directory.is_absolute() {bail!("scoped endpoint paths must be absolute");}
        let workspace=workspace.canonicalize()?;
        let upstream_parent=upstream.parent().context("scoped upstream parent missing")?.canonicalize()?;
        let metadata=upstream_parent.metadata()?;
        let socket=std::fs::symlink_metadata(upstream)?;
        if upstream_parent.starts_with(&workspace) || metadata.uid()!=unsafe {libc::geteuid()} || metadata.mode()&0o077!=0
            || !socket.file_type().is_socket() || socket.uid()!=unsafe {libc::geteuid()} || socket.mode()&0o077!=0 {bail!("scoped upstream must be parent-private outside workspace");}
        // Freeze resolved parent components: a workspace-writable alias must
        // not redirect later model/control frames to a different socket.
        let trusted_upstream=upstream_parent.join(upstream.file_name().context("scoped upstream filename missing")?);
        let upstream=trusted_upstream.as_path();
        let parent=directory.parent().context("scoped endpoint needs a private parent")?.canonicalize()?;
        if parent.starts_with(&workspace) {bail!("scoped endpoint must stay outside workspace");}
        let name=directory.file_name().context("scoped endpoint directory missing")?;let directory=parent.join(name);
        let budget=crate::responses::broker_budget_status(upstream)?;
        if !hex(&budget["ledger_id"]) || budget["registered_input_token_bound"].as_u64().is_none() || budget["halted"]!=false {bail!("registered native scope unavailable");}
        let opening=if budget["scope_opening_lookup"]==true {
            let mut random=[0u8;32];getrandom::getrandom(&mut random).context("scope opening identity unavailable")?;
            Some(json!(random.iter().map(|b|format!("{b:02x}")).collect::<String>()))
        } else {None};
        std::fs::DirBuilder::new().mode(0o700).create(&directory)?;
        let path=directory.join("inference.sock");
        let mut opened_route:Option<Route>=None;
        let setup=(||->Result<UnixListener>{
            let listener=UnixListener::bind(&path)?;std::fs::set_permissions(&path,std::fs::Permissions::from_mode(0o600))?;listener.set_nonblocking(true)?;
            // Persist intent before the fallible open RPC. A lost reply must
            // leave the original ledger/grant reference, never invite a replay.
            let recovery=crate::confined::Confined::open(&directory)?;
            let mut reference=json!({"kind":"hrns_scoped_endpoint_opening_v1","upstream":upstream,
                "ledger_id":budget["ledger_id"],"scope_id":null,
                "max_requests":requests,"max_tokens":tokens,"deadline":deadline});
            let mut request=json!({"hrns_control":"scope_open","max_requests":requests,"max_tokens":tokens,"deadline":deadline});
            if let Some(id)=&opening {reference["opening_id"]=id.clone();request["opening_id"]=id.clone();}
            recovery.write_private("scope.json",&serde_json::to_vec(&reference)?)?;
            let opened=crate::responses::broker_complete(upstream,&request,2)?;
            if opened["hrns_control"]!="scope_open" || opened.get("error").is_some() || opened["ledger_id"]!=budget["ledger_id"]
                || !hex(&opened["scope"]["scope_id"]) || opening.as_ref().is_some_and(|id|opened["scope"].get("opening_id")!=Some(id)) {
                bail!("native scope open identity unavailable");
            }
            opened_route=Some(Route{upstream:upstream.to_owned(),ledger:opened["ledger_id"].clone(),scope:opened["scope"]["scope_id"].clone(),opening:opening.clone(),requests,tokens,deadline,timeout});
            let route=opened_route.as_ref().context("scope open identity missing")?;
            let row=route.checked(&opened)?;
            if row["state"]!="open" || row["requests"]!=0 || row["tokens"]!=0 || row["in_flight"]!=0 {bail!("new scope is not empty and open");}
            // Atomic replacement retains the opening intent if publication
            // fails before rename; both file and directory are made durable.
            reference["kind"]=json!("hrns_scoped_endpoint_v1");reference["scope_id"]=route.scope.clone();
            recovery.write_private("scope.json",&serde_json::to_vec(&reference)?)?;
            Ok(listener)
        })();
        let listener=match setup {Ok(value)=>value,Err(error)=>{
            // No endpoint worker or fan has started. Fence an acknowledged
            // scope exactly once even if validation or local publication failed.
            if let Some(route)=opened_route.take() {let _=route.control("scope_close");}
            let _=std::fs::remove_file(&path);
            if !directory.join("scope.json").exists() {let _=std::fs::remove_dir(&directory);}
            return Err(error);
        }};
        let route=opened_route.context("scope open identity missing")?;
        let route=Arc::new(route);let stop=Arc::new(AtomicBool::new(false));let endpoint_route=route.clone();let endpoint_stop=stop.clone();
        let worker=thread::Builder::new().name("hrns-scoped-broker".into()).spawn(move || {
            let mut workers:Vec<JoinHandle<()>>=Vec::new();
            while !endpoint_stop.load(Ordering::Relaxed) {
                let mut i=0;while i<workers.len() {if workers[i].is_finished() {let _=workers.swap_remove(i).join();} else {i+=1;}}
                if workers.len()>=parallel {thread::sleep(Duration::from_millis(5));continue;}
                match listener.accept() {
                    Ok((stream,_))=>{let route=endpoint_route.clone();match thread::Builder::new().name("hrns-scoped-call".into()).spawn(move ||client(stream,route)) {Ok(worker)=>workers.push(worker),Err(_)=>break}},
                    Err(error) if error.kind()==ErrorKind::WouldBlock=>thread::sleep(Duration::from_millis(5)),Err(_)=>break,
                }
            }
            for worker in workers {let _=worker.join();}
        });
        match worker {
            Ok(worker)=>Ok(Self{route,path,directory,stop,worker:Some(worker),close_attempted:false}),
            Err(error)=>{let _=route.control("scope_close");let _=std::fs::remove_file(path);Err(error.into())}
        }
    }
    pub fn endpoint(&self)->&Path {&self.path}
    pub fn reference(&self)->Value {
        let mut value=json!({"ledger_id":self.route.ledger,"scope_id":self.route.scope,"max_requests":self.route.requests,"max_tokens":self.route.tokens,"deadline":self.route.deadline,"recovery_file":self.directory.join("scope.json")});
        if let Some(id)=&self.route.opening {value["opening_id"]=id.clone();}value
    }
    fn stop_and_drain(&mut self)->Result<()> {
        self.stop.store(true,Ordering::Relaxed);
        let joined=self.worker.take().map(|worker|worker.join().map_err(|_|crate::err!("scoped endpoint worker failed"))).transpose();
        let removed=std::fs::remove_file(&self.path);
        joined?;removed?;Ok(())
    }
    pub fn finish(mut self)->Result<ClosedUsage> {
        self.stop.store(true,Ordering::Relaxed);self.close_attempted=true;
        // Backend fence precedes drain. A second read-only query is not a retry.
        let close=self.route.control("scope_close");let drained=self.stop_and_drain();close?;drained?;
        let status=self.route.control("scope_status")?;let row=self.route.checked(&status)?;
        if status["usage_complete"]!=true || status["global_halted"]!=false || row["state"]!="closed" || row["in_flight"]!=0 || row["tokens"].as_u64().unwrap()>self.route.tokens {bail!("scope not fully settled; retain original grant");}
        let usage=ClosedUsage{requests:row["requests"].as_u64().unwrap(),tokens:row["tokens"].as_u64().unwrap()};
        std::fs::remove_file(self.directory.join("scope.json"))?;std::fs::remove_dir(&self.directory)?;Ok(usage)
    }
}
impl Drop for ScopedBroker {
    fn drop(&mut self) {
        self.stop.store(true,Ordering::Relaxed);
        if !self.close_attempted {self.close_attempted=true;let _=self.route.control("scope_close");}
        if self.worker.is_some() {let _=self.stop_and_drain();}
    }
}
#[cfg(test)]
mod tests;
