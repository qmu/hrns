//! Nonzero native inference at actual Full interruption barriers. Supplied replies only.
use super::*;
#[derive(Default)]
struct Barrier { calls:usize, parent:usize, child:usize, release:bool }
struct Replies { run:PathBuf, state:Arc<Mutex<Barrier>>, outstanding:bool }
fn arguments()->Value {
    let worker="return {run=function() return agent.run{dir='item',objective='cancel-child: execute the bounded command.'} end}";
    json!({"worker":worker,"width":1,"max_jobs":1,"allow_agents":true})
}
impl Provider for Replies {
    fn anthropic_key(&mut self,_:&Store,_:&str)->Result<Option<String>> {Ok(Some(KEY.into()))}
    fn access(&mut self,_:&Store)->Result<String> {bail!("alternate credential route forbidden")}
    fn complete(&mut self,key:&str,body:&Value)->Result<Outcome> {
        assert_eq!(key,KEY);
        let (index,parent)={let mut b=self.state.lock().unwrap();let i=b.calls;b.calls+=1;let p=body["input"].to_string().contains("cancel-parent:");if p {b.parent+=1;}else{b.child+=1;}(i,p)};
        record(&self.run.join(format!("supplied-{index}-request.json")),body)?;
        let item=if parent {
            call("cancel-fan","fan",arguments())
        }else{
            if self.outstanding {
                let until=Instant::now()+Duration::from_secs(12);
                while !self.state.lock().unwrap().release && Instant::now()<until {thread::sleep(Duration::from_millis(5));}
            }
            call("cancel-exec","exec",json!({"argv":["sh","-c","printf started > started; sleep 30; printf bad > after-interrupt"]}))
        };
        let mut value=json!({"id":"cancel-supplied","status":"completed","output":[item]});
        if parent || !self.outstanding {value["usage"]=json!({"input_tokens":50000,"output_tokens":4096,"total_tokens":SUPPLIED_USAGE});}
        record(&self.run.join(format!("supplied-{index}-response.json")),&value)?;
        Ok(Outcome::Completed(value))
    }
}
struct Release(Arc<Mutex<Barrier>>);
impl Drop for Release {fn drop(&mut self){self.0.lock().unwrap().release=true;}}
fn process_rows()->BTreeMap<u32,(u32,String,String)> {
    let output=Command::new("/bin/ps").args(["-axo","pid=,ppid=,stat=,lstart="]).output().unwrap();assert!(output.status.success());
    String::from_utf8(output.stdout).unwrap().lines().map(|line| {let fields:Vec<_>=line.split_whitespace().collect();(fields[0].parse().unwrap(),(fields[1].parse().unwrap(),fields[2].to_string(),fields[3..].join(" ")))}).collect()
}
fn registry(run:&std::path::Path)->Value {serde_json::from_slice(&fs::read(run.join("inference-scopes.json")).unwrap()).unwrap()}
fn cancellation(outstanding:bool,abrupt:bool) {
    let binary=PathBuf::from(std::env::var_os("HRNS_TEST_NATIVE_EXECUTABLE").expect("normal Full binary required")).canonicalize().unwrap();
    let evidence=PathBuf::from(std::env::var_os("HRNS_NATIVE_CANCEL_EVIDENCE").expect("fresh evidence path required"));fs::create_dir(&evidence).unwrap();
    let base=PathBuf::from(format!("/tmp/hn-nzc-{}",std::process::id()));fs::DirBuilder::new().mode(0o700).create(&base).unwrap();let mut scratch=Scratch{path:base.clone(),exported:false};
    record(&evidence.join("working-directory.json"),&json!({"path":base})).unwrap();
    let run=base.join("native");let auth=base.join("auth");let home=base.join("home");let root=base.join("work");
    for dir in [&auth,&home,&root] {fs::DirBuilder::new().mode(0o700).create(dir).unwrap();}fs::create_dir(root.join("item")).unwrap();
    let state=Arc::new(Mutex::new(Barrier::default()));let mut policy=inference::policy("claude-fixture","low",None,30,50000000,5).unwrap();policy["max_output_tokens"]=json!(OUTPUT);inference::grant_input_bound(&mut policy,INPUT_BOUND).unwrap();
    let supplied=Replies{run:run.clone(),state:state.clone(),outstanding};
    let (ledger,_)=Broker::new(Store::open(&run).unwrap(),auth,policy,supplied).unwrap().into_parts();let ledger=Arc::new(Mutex::new(ledger));
    let path=run.join("inference.sock");let listener=UnixListener::bind(&path).unwrap();fs::set_permissions(&path,fs::Permissions::from_mode(0o600)).unwrap();listener.set_nonblocking(true).unwrap();
    let stopped=Arc::new(AtomicBool::new(false));let stop=stopped.clone();let ls=ledger.clone();let rs=run.clone();let bs=state.clone();
    let worker=thread::spawn(move || {let mut workers:Vec<thread::JoinHandle<()>>=vec![];while !stop.load(Ordering::Relaxed) {
        let mut i=0;while i<workers.len(){if workers[i].is_finished(){workers.swap_remove(i).join().unwrap();}else{i+=1;}}
        if workers.len()<CONCURRENCY {match listener.accept(){Ok((client,_))=>{let l=ls.clone();let r=rs.clone();let b=bs.clone();workers.push(thread::spawn(move ||serve_one_with_provider(client,&l,|_|Replies{run:r,state:b,outstanding})));},Err(e) if e.kind()==std::io::ErrorKind::WouldBlock=>{},Err(e)=>panic!("{e}")}}
        thread::sleep(Duration::from_millis(2));
    }for worker in workers {worker.join().unwrap();}});
    let mut service=Service{ledger:ledger.clone(),trace:Arc::new(Mutex::new(Trace::default())),stop:stopped,worker:Some(worker),path:path.clone()};
    // Drop releases a blocked Provider before Service joins, including on assertions.
    let release=Release(state.clone());
    let config=base.join("config.json");fs::write(&config,json!({"model":"claude-fixture","broker_socket":path,"max_requests":30,"max_total_tokens":50000000,"max_subagents":1,"max_output_tokens":OUTPUT,"model_options":{"reasoning_effort":"low"}}).to_string()).unwrap();
    let policy=base.join("policy.lua");fs::write(&policy,"-- hrns-plugin: policy\nlocal run=host.run_fan;host.run_fan=function(r) r.max_model_calls=math.min(r.max_model_calls,16);r.max_tokens=math.min(r.max_tokens,20000000);r.deadline_s=math.min(r.deadline_s,30);return run(r) end\n").unwrap();
    let mut command=Command::new(&binary);command.process_group(0).env_clear().env("PATH","/usr/bin:/bin:/usr/sbin:/sbin").env("HOME",&home).env("TMPDIR",&home).env("HRNS_PARENT_PID",std::process::id().to_string())
        .args(["--root",root.to_str().unwrap(),"--preset","full","--allow-exec","--config",config.to_str().unwrap(),"--plugin",concat!(env!("CARGO_MANIFEST_DIR"),"/recipes/fan_scoped_broker.lua"),"--plugin",policy.to_str().unwrap(),"--json","-p","cancel-parent: delegate the bounded command."])
        .stdin(Stdio::null()).stdout(fs::File::create(base.join("stdout")).unwrap()).stderr(fs::File::create(base.join("stderr")).unwrap());
    let mut listing=Command::new(&binary);listing.process_group(0).env_clear().env("PATH","/usr/bin:/bin:/usr/sbin:/sbin").env("HOME",&home).env("TMPDIR",&home).env("HRNS_PARENT_PID",std::process::id().to_string())
        .args(["--root",root.to_str().unwrap(),"--preset","full","--allow-exec","--config",config.to_str().unwrap(),"--plugin",concat!(env!("CARGO_MANIFEST_DIR"),"/recipes/fan_scoped_broker.lua"),"--plugin",policy.to_str().unwrap(),"--list-tools"])
        .stdin(Stdio::null()).stdout(fs::File::create(base.join("catalog.stdout")).unwrap()).stderr(fs::File::create(base.join("catalog.stderr")).unwrap());
    let mut listing=Parent(listing.spawn().unwrap());let until=Instant::now()+Duration::from_secs(10);
    let listed=loop {if let Some(status)=listing.0.try_wait().unwrap(){break status;}assert!(Instant::now()<until,"catalogue timeout; scratch retained");thread::sleep(Duration::from_millis(10));};drop(listing);assert!(listed.success());
    let catalog:Value=serde_json::from_slice(&fs::read(base.join("catalog.stdout")).unwrap()).unwrap();let tool=catalog.as_array().unwrap().iter().find(|r|r["function"]["name"]=="fan").unwrap();check_arguments(&arguments(),&tool["function"]["parameters"]).unwrap();
    assert_eq!(state.lock().unwrap().calls,0);assert_eq!(lock(&ledger).budget_status()["requests_remaining"],30);
    record(&base.join("preflight.json"),&json!({"passed":true,"arguments":arguments(),"model_admissions":0})).unwrap();
    let mut parent=Parent(command.spawn().unwrap());let started=Instant::now();let mut barrier=false;
    while started.elapsed()<Duration::from_secs(15) && parent.0.try_wait().unwrap().is_none() {
        if outstanding {barrier=state.lock().unwrap().child==1 && run.join("supplied-1-request.json").exists() && lock(&ledger).budget_status()["in_flight_requests"]==1;}
        else {barrier=root.join("item/started").exists() && lock(&ledger).budget_status()["in_flight_requests"]==0;}
        if barrier {break;}thread::sleep(Duration::from_millis(10));
    }
    record(&base.join("barrier.json"),&json!({"reached":barrier,"outstanding":outstanding,"budget":lock(&ledger).budget_status(),"registry":if run.join("inference-scopes.json").exists(){registry(&run)}else{Value::Null}})).unwrap();
    assert!(barrier,"cancellation barrier missing; scratch retained");
    let before=process_rows();let mut observed=vec![parent.0.id()];loop {let n=observed.len();for (pid,(ppid,_,_)) in &before {if observed.contains(ppid)&&!observed.contains(pid){observed.push(*pid);}}if observed.len()==n{break;}}
    record(&base.join("observed-processes.json"),&json!({"pids":observed,"rows":before})).unwrap();
    unsafe{assert_eq!(libc::kill(parent.0.id() as i32,if abrupt{libc::SIGKILL}else{libc::SIGINT}),0);}
    // Observe the outstanding scope before returning the deliberately usage-less reply.
    let signal_scope=registry(&run);record(&base.join("signal-scope.json"),&signal_scope).unwrap();drop(release);
    let status=loop {if let Some(status)=parent.0.try_wait().unwrap(){break status;}assert!(started.elapsed()<Duration::from_secs(40),"parent timeout; scratch retained");thread::sleep(Duration::from_millis(10));};drop(parent);
    let mut live=vec![];let until=Instant::now()+Duration::from_secs(8);
    loop {let after=process_rows();live.clear();for pid in &observed {if let (Some(old),Some(new))=(before.get(pid),after.get(pid)){if old.2==new.2&&!new.1.starts_with('Z'){live.push(*pid);}}}if live.is_empty()||Instant::now()>=until{break;}thread::sleep(Duration::from_millis(25));}
    service.stop();let final_registry=registry(&run);let budget=lock(&ledger).budget_status();let b=state.lock().unwrap();let history=lines(&root.join(".hrns/main.jsonl"));
    let result=json!({"outstanding":outstanding,"abrupt":abrupt,"exit_code":status.code(),"signal":std::os::unix::process::ExitStatusExt::signal(&status),"registry":final_registry,"budget":budget,"supplied_parent_calls":b.parent,"supplied_child_calls":b.child,"live_observed_pids":live,"after_interrupt_effect":root.join("item/after-interrupt").exists(),"history":history,"external_model_requests":0});drop(b);
    record(&evidence.join("result.json"),&result).unwrap();copy(&base,&evidence.join("raw"));scratch.exported=live.is_empty();drop(service);drop(scratch);
    record(&evidence.join("cleanup.json"),&json!({"working_directory":base,"removed":!base.exists(),"server_stopped":true})).unwrap();
    assert!(!status.success());assert!(live.is_empty());assert_eq!(result["after_interrupt_effect"],false);assert_eq!(result["supplied_parent_calls"],1);assert_eq!(result["supplied_child_calls"],1);
    assert_eq!(final_registry["scopes"].as_array().unwrap().len(),1);let scope=&final_registry["scopes"][0];assert_eq!(scope["requests"],1);
    assert_eq!(scope["scope_id"],signal_scope["scopes"][0]["scope_id"]);assert!(!history.iter().any(|r|r["type"]=="done"&&r["status"]=="completed"));
    if outstanding {assert_eq!(scope["state"],"unknown");assert_eq!(scope["tokens"],INPUT_BOUND+OUTPUT);assert_eq!(budget["halted"],true);assert_eq!(budget["token_threshold_remaining"],50000000-SUPPLIED_USAGE-INPUT_BOUND-OUTPUT);}
    else {assert_eq!(scope["state"],if abrupt{"open"}else{"closed"});assert_eq!(scope["tokens"],SUPPLIED_USAGE);assert_eq!(budget["halted"],false);assert_eq!(budget["token_threshold_remaining"],50000000-SUPPLIED_USAGE*2);}
    record(&evidence.join("checks.json"),&json!({"test_expectations_passed":true,"task_completed":false,"external_model_requests":0})).unwrap();
}
#[test] #[ignore="normal Full binary, fresh evidence path and registered supplied-provider trial required"]
fn native_nonzero_sigint_settled_v1(){cancellation(false,false)}
#[test] #[ignore="normal Full binary, fresh evidence path and registered supplied-provider trial required"]
fn native_nonzero_sigint_outstanding_v1(){cancellation(true,false)}
#[test] #[ignore="normal Full binary, fresh evidence path and registered supplied-provider trial required"]
fn native_nonzero_owner_loss_v1(){cancellation(false,true)}
