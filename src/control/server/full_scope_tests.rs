//! Actual Full subprocesses through native dispatch/ledger; provider replies are supplied.
use super::*;
use crate::controller::stream::Outcome;
use std::{collections::BTreeMap,os::unix::{fs::DirBuilderExt,process::CommandExt},process::{Child,Command,Stdio},sync::atomic::{AtomicBool,AtomicUsize,Ordering}};
const INPUT_BOUND:u64=1_000_000;
const OUTPUT:u64=8192;
const SUPPLIED_USAGE:u64=54_096;
const KEY:&str="synthetic-native-scope-key";
#[derive(Default)]
struct Trace { calls:usize,parent:usize,children:BTreeMap<String,usize>,unrelated:usize,post_scope:Vec<Value>,requests:Vec<Value> }
struct Supplied { trace:Arc<Mutex<Trace>>,run:PathBuf,count:usize,unknown:bool }
fn call(id:&str,name:&str,args:Value)->Value {
    json!({"type":"function_call","id":format!("fc-{id}"),"call_id":format!("call-{id}"),"name":name,"namespace":"hrns","arguments":args.to_string(),"status":"completed"})
}
fn fan_arguments(count:usize)->Value {
    let worker="return {roles={item=function(job) return agent.run{dir=job.dir,objective=job.id..': read input.txt, sort with LC_ALL=C into output.txt and finish.'} end},run=function(args) local jobs={} for i=0,args.count-1 do jobs[#jobs+1]={role='item',dir=string.format('item-%03d',i),id=string.format('child-fixture-%03d',i)} end return {children=fan.map(jobs)} end}";
    json!({"worker":worker,"args":{"count":count},"width":count,"max_jobs":count+1,"allow_agents":true})
}
fn record(path:&std::path::Path,value:&Value)->Result<()> {
    use std::os::unix::fs::OpenOptionsExt;
    let mut file=fs::OpenOptions::new().write(true).create_new(true).mode(0o600).open(path)?;
    file.write_all(&serde_json::to_vec(value)?)?;file.sync_all()?;Ok(())
}
fn check_arguments(arguments:&Value,schema:&Value)->Result<()> {
    let args=arguments.as_object().context("tool arguments must be an object")?;
    let properties=schema["properties"].as_object().context("tool schema properties missing")?;
    if schema["additionalProperties"]!=false {bail!("expected a closed public schema");}
    for key in schema["required"].as_array().context("required schema missing")? {if !args.contains_key(key.as_str().context("invalid required field")?) {bail!("required tool argument missing");}}
    for (key,value) in args {
        let field=properties.get(key).context("unknown public tool argument")?;
        let typed=match field["type"].as_str() {Some("string")=>value.is_string(),Some("integer")=>value.as_i64().is_some(),Some("boolean")=>value.is_boolean(),Some("object")=>value.is_object(),Some("array")=>value.is_array(),_=>false};
        if !typed {bail!("public tool argument has wrong type");}
        if let Some(values)=field["enum"].as_array() {if !values.contains(value) {bail!("public tool argument outside enum");}}
        if let Some(limit)=field["minimum"].as_u64() {if value.as_u64().is_none_or(|n|n<limit) {bail!("public tool argument below minimum");}}
        if let Some(limit)=field["maximum"].as_u64() {if value.as_u64().is_none_or(|n|n>limit) {bail!("public tool argument above maximum");}}
        if let Some(limit)=field["maxLength"].as_u64() {if value.as_str().is_none_or(|v|v.chars().count() as u64>limit) {bail!("public tool argument exceeds string bound");}}
    }
    Ok(())
}
impl Provider for Supplied {
    fn anthropic_key(&mut self,_:&Store,model:&str)->Result<Option<String>> {assert_eq!(model,"claude-fixture");Ok(Some(KEY.into()))}
    fn access(&mut self,_:&Store)->Result<String> {bail!("alternate credential route forbidden in fixture")}
    fn complete(&mut self,key:&str,body:&Value)->Result<Outcome> {
        let index={let mut trace=self.trace.lock().unwrap();let index=trace.calls;trace.calls+=1;index};
        record(&self.run.join(format!("supplied-{index}-request.json")),body)?;
        let outcome=self.reply(key,body);
        let value=match &outcome {Ok(Outcome::Completed(value))=>value.clone(),Err(error)=>json!({"fixture_error":error.to_string().replace(KEY,"[redacted]")}),_=>json!({"fixture_error":"unexpected supplied outcome"})};
        record(&self.run.join(format!("supplied-{index}-response.json")),&value)?;
        outcome
    }
}
impl Supplied {
    fn reply(&mut self,key:&str,body:&Value)->Result<Outcome> {
        assert_eq!(key,KEY);let bytes=serde_json::to_vec(body)?;assert!(bytes.len()<=INPUT_BOUND as usize);
        let text=body["input"].to_string();let mut output=Vec::new();let mut missing=false;
        if text.contains("parent-fixture-fullscope") {
            let step={let mut t=self.trace.lock().unwrap();let step=t.parent;t.parent+=1;step};
            match step {
                0=>{
                    output.push(call("parent-fan","fan",fan_arguments(self.count)));
                },
                1=>{
                    let registry:Value=serde_json::from_slice(&fs::read(self.run.join("inference-scopes.json"))?)?;
                    let rows=registry["scopes"].as_array().context("scope registry missing")?;
                    if rows.len()!=1 || rows[0]["state"]!="closed" || rows[0]["requests"]!=(self.count*3) as u64 || rows[0]["tokens"]!=SUPPLIED_USAGE*(self.count*3) as u64 {bail!("parent continued before exact native scope closure");}
                    self.trace.lock().unwrap().post_scope.push(rows[0].clone());
                    for i in 0..self.count {output.push(call(&format!("parent-read-{i}"),"read",json!({"path":format!("item-{i:03}/output.txt")})));}
                },
                2=>output.push(call("parent-finish","plan",json!({"finish":"Supplied child outputs read after native scope closure.","finish_status":"completed"}))),
                _=>bail!("unexpected parent request; no rescue"),
            }
        } else if text.contains("unrelated-fixture") {
            self.trace.lock().unwrap().unrelated+=1;
        } else {
            let ids:Vec<_>=(0..self.count).map(|i|format!("child-fixture-{i:03}")).filter(|id|text.contains(id)).collect();
            if ids.len()!=1 {bail!("one child identity required");}let id=&ids[0];
            let step={let mut t=self.trace.lock().unwrap();let value=t.children.entry(id.clone()).or_default();let step=*value;*value+=1;step};
            let (name,args)=match step {
                0=>("read",json!({"path":"input.txt"})),
                1=>("exec",json!({"argv":["sh","-c","LC_ALL=C sort input.txt > output.txt"]})),
                2=>("plan",json!({"finish":"Supplied child complete.","finish_status":"completed"})),
                _=>bail!("unexpected child request; no rescue"),
            };
            missing=self.unknown && step==2;output.push(call(&format!("{id}-{step}"),name,args));
            thread::sleep(Duration::from_millis(30));
        }
        let mut value=json!({"id":"supplied-native-reply","status":"completed","output":output});
        if !missing {value["usage"]=json!({"input_tokens":50_000,"output_tokens":4096,"total_tokens":SUPPLIED_USAGE});}
        assert!(serde_json::to_vec(&value)?.len()<=OUTPUT as usize);
        self.trace.lock().unwrap().requests.push(json!({"input_bytes":bytes.len(),"supplied_usage_missing":missing,"request":body,"response":value}));
        Ok(Outcome::Completed(value))
    }
}
struct Service { ledger:Arc<Mutex<Ledger>>,trace:Arc<Mutex<Trace>>,stop:Arc<AtomicBool>,worker:Option<thread::JoinHandle<()>>,path:PathBuf }
impl Service {
    fn start(base:&std::path::Path,count:usize,unknown:bool)->Self {
        let run=base.join("native");let auth=base.join("auth");fs::DirBuilder::new().mode(0o700).create(&auth).unwrap();
        let trace=Arc::new(Mutex::new(Trace::default()));let mut policy=inference::policy("claude-fixture","low",None,30,50_000_000,5).unwrap();
        policy["max_output_tokens"]=json!(OUTPUT);inference::grant_input_bound(&mut policy,INPUT_BOUND).unwrap();
        let supplied=Supplied{trace:trace.clone(),run:run.clone(),count,unknown};
        let (ledger,_)=Broker::new(Store::open(&run).unwrap(),auth,policy,supplied).unwrap().into_parts();let ledger=Arc::new(Mutex::new(ledger));
        let path=run.join("inference.sock");let listener=UnixListener::bind(&path).unwrap();fs::set_permissions(&path,fs::Permissions::from_mode(0o600)).unwrap();listener.set_nonblocking(true).unwrap();
        let stop=Arc::new(AtomicBool::new(false));let stopped=stop.clone();let state=ledger.clone();let observed=trace.clone();
        let worker=thread::spawn(move || {
            let mut workers:Vec<thread::JoinHandle<()>>=Vec::new();
            while !stopped.load(Ordering::Relaxed) {
                let mut i=0;while i<workers.len() {if workers[i].is_finished(){workers.swap_remove(i).join().unwrap();}else{i+=1;}}
                if workers.len()>=CONCURRENCY {thread::sleep(Duration::from_millis(2));continue;}
                match listener.accept() {
                    Ok((client,_))=>{let ledger=state.clone();let trace=observed.clone();let run=run.clone();workers.push(thread::spawn(move ||serve_one_with_provider(client,&ledger,|_|Supplied{trace,run,count,unknown})));},
                    Err(e) if e.kind()==std::io::ErrorKind::WouldBlock=>thread::sleep(Duration::from_millis(2)),Err(e)=>panic!("{e}"),
                }
            }
            for worker in workers {worker.join().unwrap();}
        });
        Self{ledger,trace,stop,worker:Some(worker),path}
    }
    fn stop(&mut self) {self.stop.store(true,Ordering::Relaxed);if let Some(worker)=self.worker.take(){worker.join().unwrap();let _=fs::remove_file(&self.path);}}
}
impl Drop for Service {fn drop(&mut self){self.stop();}}
struct Parent(Child);
impl Drop for Parent {fn drop(&mut self){if self.0.try_wait().ok().flatten().is_none(){unsafe{libc::kill(-(self.0.id() as i32),libc::SIGINT);}thread::sleep(Duration::from_millis(300));let _=self.0.kill();let _=self.0.wait();}}}
struct Scratch {path:PathBuf,exported:bool}
impl Drop for Scratch {fn drop(&mut self){if self.exported {let _=fs::remove_dir_all(&self.path);}}}
fn copy(source:&std::path::Path,target:&std::path::Path) {
    fs::create_dir(target).unwrap();
    for entry in fs::read_dir(source).unwrap(){let entry=entry.unwrap();let kind=entry.file_type().unwrap();if kind.is_dir(){copy(&entry.path(),&target.join(entry.file_name()));}else if kind.is_file(){fs::copy(entry.path(),target.join(entry.file_name())).unwrap();}else{assert!(kind.is_socket());}}
}
fn seed(i:usize)->String {(0..127).map(|j|format!("{:03}:item-{i:03}:row-{j:03}\n",(j*37+i*13)%101)).collect()}
fn lines(path:&std::path::Path)->Vec<Value> {if !path.exists(){return vec![];}fs::read_to_string(path).unwrap().lines().map(|line|serde_json::from_str(line).unwrap()).collect()}
fn rpc(path:&std::path::Path,body:&Value)->Value {
    let mut stream=UnixStream::connect(path).unwrap();stream.set_read_timeout(Some(Duration::from_secs(5))).unwrap();stream.set_write_timeout(Some(Duration::from_secs(5))).unwrap();
    let bytes=serde_json::to_vec(body).unwrap();stream.write_all(&(bytes.len() as u32).to_be_bytes()).unwrap();stream.write_all(&bytes).unwrap();
    let mut size=[0;4];stream.read_exact(&mut size).unwrap();let size=u32::from_be_bytes(size) as usize;assert!(size<=LIMIT);
    let mut bytes=vec![0;size];stream.read_exact(&mut bytes).unwrap();crate::controller::json::parse(&bytes).unwrap()
}
fn run(unknown:bool,preflight_only:bool) {
    let binary=PathBuf::from(std::env::var_os("HRNS_TEST_NATIVE_EXECUTABLE").expect("normal all-feature hrns path required")).canonicalize().unwrap();
    let evidence=PathBuf::from(std::env::var_os("HRNS_NATIVE_SCOPE_PIPELINE_EVIDENCE").expect("fresh evidence path required"));assert!(!evidence.exists());fs::create_dir_all(&evidence).unwrap();
    static NEXT:AtomicUsize=AtomicUsize::new(0);let base=PathBuf::from(format!("/tmp/hn-nsp-{}-{}",std::process::id(),NEXT.fetch_add(1,Ordering::Relaxed)));fs::DirBuilder::new().mode(0o700).create(&base).unwrap();let mut scratch=Scratch{path:base.clone(),exported:false};fs::write(evidence.join("working-directory.json"),json!({"path":base}).to_string()).unwrap();
    let root=base.join("work");let home=base.join("home");fs::create_dir(&root).unwrap();fs::DirBuilder::new().mode(0o700).create(&home).unwrap();let count=if unknown{1}else{4};
    for i in 0..count {let dir=root.join(format!("item-{i:03}"));fs::create_dir(&dir).unwrap();fs::write(dir.join("input.txt"),seed(i)).unwrap();}
    let mut service=Service::start(&base,count,unknown);let before=lock(&service.ledger).budget_status();
    let config=base.join("config.json");fs::write(&config,json!({"model":"claude-fixture","broker_socket":service.path,"max_requests":30,"max_total_tokens":50_000_000,"max_subagents":2,"max_output_tokens":OUTPUT,"model_options":{"reasoning_effort":"low"}}).to_string()).unwrap();
    let policy=base.join("cap-policy.lua");fs::write(&policy,"-- hrns-plugin: policy\nlocal run=host.run_fan\nhost.run_fan=function(r) r.max_model_calls=math.min(r.max_model_calls,16);r.max_tokens=math.min(r.max_tokens,20000000);r.deadline_s=math.min(r.deadline_s,30);return run(r) end\n").unwrap();
    let mut listing=Command::new(&binary);listing.process_group(0).env_clear().env("PATH","/usr/bin:/bin:/usr/sbin:/sbin").env("HOME",&home).env("TMPDIR",&home).env("HRNS_PARENT_PID",std::process::id().to_string())
        .args(["--root",root.to_str().unwrap(),"--preset","full","--allow-exec","--config",config.to_str().unwrap(),"--plugin",concat!(env!("CARGO_MANIFEST_DIR"),"/recipes/fan_scoped_broker.lua"),"--plugin",policy.to_str().unwrap(),"--list-tools"])
        .stdin(Stdio::null()).stdout(fs::File::create(base.join("catalog.stdout")).unwrap()).stderr(fs::File::create(base.join("catalog.stderr")).unwrap());
    let mut listing=Parent(listing.spawn().unwrap());let until=Instant::now()+Duration::from_secs(10);
    let listed=loop {if let Some(status)=listing.0.try_wait().unwrap(){break status;}assert!(Instant::now()<until,"catalogue preflight timeout; working copy retained");thread::sleep(Duration::from_millis(10));};drop(listing);
    assert!(listed.success(),"catalogue preflight failed; working copy retained");
    let catalog:Value=serde_json::from_slice(&fs::read(base.join("catalog.stdout")).unwrap()).unwrap();
    let schema=&catalog.as_array().unwrap().iter().find(|tool|tool["function"]["name"]=="fan").expect("public fan tool missing")["function"]["parameters"];
    for n in [1,4] {check_arguments(&fan_arguments(n),schema).unwrap();}
    let old_fields=["agent_parallel","deadline_s","max_model_calls","max_tokens"];
    for name in old_fields {let mut old=fan_arguments(count);old[name]=json!(1);assert!(check_arguments(&old,schema).is_err());}
    assert_eq!(lock(&service.ledger).budget_status(),before);assert_eq!(service.trace.lock().unwrap().calls,0);
    record(&base.join("preflight.json"),&json!({"passed":true,"call_shapes":[fan_arguments(1),fan_arguments(4)],"rejected_previous_host_fields":old_fields,"model_admissions":0})).unwrap();
    if preflight_only {
        service.stop();copy(&base,&evidence.join("raw"));scratch.exported=true;drop(service);drop(scratch);
        record(&evidence.join("cleanup.json"),&json!({"working_directory":base,"removed":!base.exists(),"server_stopped":true})).unwrap();
        record(&evidence.join("checks.json"),&json!({"test_expectations_passed":true,"task_completed":false,"preflight_only":true,"external_model_requests":0})).unwrap();return;
    }
    let stdout=base.join("stdout");let stderr=base.join("stderr");let mut command=Command::new(&binary);command.process_group(0).env_clear().env("PATH","/usr/bin:/bin:/usr/sbin:/sbin").env("HOME",&home).env("TMPDIR",&home).env("HRNS_PARENT_PID",std::process::id().to_string())
        .args(["--root",root.to_str().unwrap(),"--preset","full","--allow-exec","--config",config.to_str().unwrap(),"--plugin",concat!(env!("CARGO_MANIFEST_DIR"),"/recipes/fan_scoped_broker.lua"),"--plugin",policy.to_str().unwrap(),"--json","-p","parent-fixture-fullscope: run the bounded child operations, read every sorted output and finish."])
        .stdin(Stdio::null()).stdout(fs::File::create(&stdout).unwrap()).stderr(fs::File::create(&stderr).unwrap());
    let mut parent=Parent(command.spawn().unwrap());let started=Instant::now();let mut unrelated=false;let mut timeout=false;
    let status=loop {
        if let Some(status)=parent.0.try_wait().unwrap(){break status;}
        if !unknown && !unrelated && !service.trace.lock().unwrap().children.is_empty() {
            let request=json!({"model":"claude-fixture","input":[{"role":"user","content":"unrelated-fixture"}],"reasoning":{"effort":"low"},"store":false,"stream":true,"include":["reasoning.encrypted_content"],"max_output_tokens":OUTPUT});
            assert_eq!(rpc(&service.path,&request)["status"],"completed");unrelated=true;
        }
        if started.elapsed()>Duration::from_secs(40){timeout=true;let _=parent.0.kill();break parent.0.wait().unwrap();}
        thread::sleep(Duration::from_millis(10));
    };
    record(&base.join("parent-exit.json"),&json!({"exit_code":status.code(),"timeout":timeout,"parent_reaped":true})).unwrap();
    drop(parent);service.stop();let budget=lock(&service.ledger).budget_status();let trace=service.trace.lock().unwrap();
    let registry_path=base.join("native/inference-scopes.json");
    let registry:Value=if registry_path.exists(){serde_json::from_slice(&fs::read(registry_path).unwrap()).unwrap()}else{json!({"scopes":[],"observation":"not_created"})};let scope=&registry["scopes"][0];
    let history=lines(&root.join(".hrns/main.jsonl"));let ends:Vec<_>=history.iter().filter(|r|r["type"]=="tool_end").collect();let done:Vec<_>=history.iter().filter(|r|r["type"]=="done").collect();
    let mut artifacts=Vec::new();let mut child_history=Vec::new();
    for i in 0..count {let dir=root.join(format!("item-{i:03}"));let expected=seed(i);let mut sorted:Vec<_>=expected.lines().collect();sorted.sort();let sorted=sorted.join("\n")+"\n";
        artifacts.push(json!({"index":i,"input_preserved":fs::read(dir.join("input.txt")).unwrap()==expected.as_bytes(),"output_exact":fs::read(dir.join("output.txt")).is_ok_and(|bytes|bytes==sorted.as_bytes())}));
        let journal=dir.join(".hrns/main.jsonl");child_history.push(if journal.exists(){json!(lines(&journal))}else{json!([])});
    }
    let fan=ends.iter().find(|r|r["name"]=="fan").and_then(|r|r["result"].as_str()).and_then(|s|serde_json::from_str::<Value>(s).ok());
    let managed_drained=fan.as_ref().and_then(|v|v.pointer("/summary/agent_usage_observed")).is_some_and(|v|v["attempts"].as_u64()==Some(count as u64) && v["exits_observed"]==v["attempts"]);
    let result=json!({"managed_drained":managed_drained,"unknown":unknown,"exit_code":status.code(),"timeout":timeout,"before":before,"budget":budget,"registry":registry,"provider_parent_calls":trace.parent,"provider_child_calls":trace.children,"provider_unrelated_calls":trace.unrelated,"post_fan_native_scope_snapshots":trace.post_scope,"artifacts":artifacts,"fan":fan,"parent_done":done,"external_model_requests":0,"qualification":"native ledger and production socket dispatch with supplied Provider; actual Full processes; no provider HTTP or real token measurement"});
    fs::write(evidence.join("result.json"),serde_json::to_vec_pretty(&result).unwrap()).unwrap();fs::write(evidence.join("supplied-protocol.json"),serde_json::to_vec_pretty(&trace.requests).unwrap()).unwrap();
    fs::write(evidence.join("parent-history.json"),serde_json::to_vec_pretty(&history).unwrap()).unwrap();fs::write(evidence.join("child-histories.json"),serde_json::to_vec_pretty(&child_history).unwrap()).unwrap();
    copy(&base,&evidence.join("raw"));scratch.exported=!timeout && managed_drained;drop(trace);drop(service);drop(scratch);fs::write(evidence.join("cleanup.json"),json!({"working_directory":base,"removed":!base.exists(),"server_stopped":true}).to_string()).unwrap();
    assert!(!timeout);assert!(managed_drained,"managed child exit observation missing; working copy retained");assert_eq!(registry["scopes"].as_array().unwrap().len(),1);
    if unknown {
        assert!(!status.success());assert_eq!(scope["state"],"unknown");assert_eq!(scope["requests"],3);assert_eq!(scope["tokens"],SUPPLIED_USAGE*2+INPUT_BOUND+OUTPUT);assert_eq!(budget["halted"],true);
        assert_eq!(budget["requests_remaining"],26);assert_eq!(budget["token_threshold_remaining"],50_000_000-SUPPLIED_USAGE*3-INPUT_BOUND-OUTPUT);
        assert_eq!(result["provider_parent_calls"],1);assert!(result["post_fan_native_scope_snapshots"].as_array().unwrap().is_empty());assert!(artifacts[0]["output_exact"].as_bool().unwrap());
    } else {
        assert!(status.success());assert_eq!(scope["state"],"closed");assert_eq!(scope["requests"],12);assert_eq!(scope["tokens"],SUPPLIED_USAGE*12);assert_eq!(budget["requests_remaining"],14);assert_eq!(budget["token_threshold_remaining"],50_000_000-SUPPLIED_USAGE*16);assert_eq!(budget["halted"],false);
        assert_eq!(result["provider_parent_calls"],3);assert_eq!(result["provider_unrelated_calls"],1);assert_eq!(result["post_fan_native_scope_snapshots"].as_array().unwrap().len(),1);
        assert!(artifacts.iter().all(|r|r["input_preserved"]==true && r["output_exact"]==true));assert_eq!(done.last().unwrap()["status"],"completed");
        assert_eq!(fan.as_ref().unwrap()["scoped_inference"]["usage_complete"],true);assert_eq!(fan.as_ref().unwrap()["scoped_inference"]["requests"],12);assert_eq!(fan.as_ref().unwrap()["summary"]["usage_complete"],false);
        assert_eq!(ends.iter().filter(|r|r["name"]=="read").count(),4);assert!(ends.iter().all(|r|r["is_error"]==false));
        for journal in &child_history {let ends:Vec<_>=journal.as_array().unwrap().iter().filter(|r|r["type"]=="tool_end").collect();assert_eq!(ends.iter().map(|r|r["name"].as_str().unwrap()).collect::<Vec<_>>(),vec!["read","exec","plan"]);assert!(ends.iter().all(|r|r["is_error"]==false));}
        let assistants:Vec<_>=history.iter().filter(|r|r["type"]=="assistant").collect();assert_eq!(assistants.last().unwrap()["requests"],15);
    }
    assert!(result["artifacts"].as_array().unwrap().iter().all(|r|r["input_preserved"]==true));
    fs::write(evidence.join("checks.json"),json!({"test_expectations_passed":true,"task_completed":!unknown,"external_model_requests":0}).to_string()).unwrap();
}
#[test]
#[ignore="requires normal all-feature hrns and a fresh evidence path; supplied responses only"]
fn native_scope_full_known_v2(){run(false,false)}
#[test]
#[ignore="requires normal all-feature hrns and a fresh evidence path; supplied responses only"]
fn native_scope_full_unknown_v2(){run(true,false)}

#[test]
#[ignore="requires normal all-feature hrns and fresh evidence; no model admission"]
fn native_scope_full_schema_preflight_v2(){run(false,true)}

#[path="cancel_tests.rs"]
mod cancellation;

#[path="goal_tests.rs"]
mod queued_goal;
