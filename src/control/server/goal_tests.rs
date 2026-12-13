//! Two native queued goal quanta with settled Full children. Supplied inference only.
use super::*;
#[derive(Default)]
struct GoalTrace {calls:usize,parent:usize,children:BTreeMap<String,usize>}
#[derive(Clone)]
struct Replies {run:PathBuf,trace:Arc<Mutex<GoalTrace>>}
fn arguments(stage:usize)->Value {
    let worker=format!("return {{run=function() return agent.run{{dir='item-{stage}',objective='goal-child-{stage}: read input.txt, sort it with LC_ALL=C into output.txt and finish.'}} end}}");
    json!({"worker":worker,"width":1,"max_jobs":1,"allow_agents":true})
}
impl Provider for Replies {
    fn anthropic_key(&mut self,_:&Store,_:&str)->Result<Option<String>> {Ok(Some(KEY.into()))}
    fn access(&mut self,_:&Store)->Result<String> {bail!("alternate credentials forbidden")}
    fn complete(&mut self,key:&str,body:&Value)->Result<Outcome> {
        assert_eq!(key,KEY);assert!(serde_json::to_vec(body)?.len()<=INPUT_BOUND as usize);
        let index={let mut t=self.trace.lock().unwrap();let i=t.calls;t.calls+=1;i};record(&self.run.join(format!("supplied-{index}-request.json")),body)?;
        let text=body["input"].to_string();let item=if text.contains("queued-goal-fixture:") {
            let step={let mut t=self.trace.lock().unwrap();let i=t.parent;t.parent+=1;i};let stage=step/3;
            if stage>1 {bail!("unexpected parent quantum; no rescue");}
            match step%3 {
                0=>call(&format!("fan-{stage}"),"fan",arguments(stage)),
                1=>{
                    let registry:Value=serde_json::from_slice(&fs::read(self.run.join("inference-scopes.json"))?)?;
                    let scopes=registry["scopes"].as_array().context("scope records missing")?;
                    if scopes.len()!=stage+1 || scopes.iter().any(|s|s["state"]!="closed"||s["requests"]!=3||s["tokens"]!=SUPPLIED_USAGE*3){bail!("goal parent continued without exact scoped closure");}
                    call(&format!("read-{stage}"),"read",json!({"path":format!("item-{stage}/output.txt")}))
                },
                _ if stage==0=>call("wait","goal",json!({"next_status":"waiting","reason":"Stage0 output inspected; registered stage1 input has not arrived.","wait_seconds":60,"finish":true})),
                _=>call("finish","plan",json!({"finish":"Both supplied stage outputs inspected under one original goal.","finish_status":"completed"})),
            }
        }else{
            let ids:Vec<_>=(0..2).map(|s|format!("goal-child-{s}")).filter(|id|text.contains(id)).collect();if ids.len()!=1 {bail!("child identity missing");}
            let id=&ids[0];let step={let mut t=self.trace.lock().unwrap();let n=t.children.entry(id.clone()).or_default();let s=*n;*n+=1;s};
            match step {0=>call(&format!("{id}-read"),"read",json!({"path":"input.txt"})),1=>call(&format!("{id}-exec"),"exec",json!({"argv":["sh","-c","LC_ALL=C sort input.txt > output.txt"]})),2=>call(&format!("{id}-finish"),"plan",json!({"finish":"Supplied child complete.","finish_status":"completed"})),_=>bail!("unexpected child request; no rescue")}
        };
        let response=json!({"id":"goal-supplied","status":"completed","output":[item],"usage":{"input_tokens":50000,"output_tokens":4096,"total_tokens":SUPPLIED_USAGE}});
        assert!(serde_json::to_vec(&response)?.len()<=OUTPUT as usize);record(&self.run.join(format!("supplied-{index}-response.json")),&response)?;Ok(Outcome::Completed(response))
    }
}
fn command_output(mut command:Command,base:&std::path::Path,name:&str)->std::process::ExitStatus {
    command.process_group(0).stdin(Stdio::null()).stdout(fs::File::create(base.join(format!("{name}.stdout"))).unwrap()).stderr(fs::File::create(base.join(format!("{name}.stderr"))).unwrap());
    let mut child=Parent(command.spawn().unwrap());let until=Instant::now()+Duration::from_secs(10);
    loop {if let Some(status)=child.0.try_wait().unwrap(){return status;}assert!(Instant::now()<until,"bounded CLI setup timed out; scratch retained");thread::sleep(Duration::from_millis(10));}
}
fn queue(path:&std::path::Path)->Value {serde_json::from_slice(&fs::read(path.join(".hrns/queue.record")).unwrap()).unwrap()}
#[test]
#[ignore="normal Full binary and fresh registered evidence path required; supplied Provider only"]
fn native_queued_goal_scoped_quanta_v1() {
    let binary=PathBuf::from(std::env::var_os("HRNS_TEST_NATIVE_EXECUTABLE").expect("normal Full binary required")).canonicalize().unwrap();
    let evidence=PathBuf::from(std::env::var_os("HRNS_NATIVE_GOAL_SCOPE_EVIDENCE").expect("fresh evidence required"));fs::create_dir(&evidence).unwrap();
    let base=PathBuf::from(format!("/tmp/hn-gsq-{}",std::process::id()));fs::DirBuilder::new().mode(0o700).create(&base).unwrap();let mut scratch=Scratch{path:base.clone(),exported:false};record(&evidence.join("working-directory.json"),&json!({"path":base})).unwrap();
    let root=base.join("work");let home=base.join("home");let auth=base.join("auth");let run=base.join("native");let q=base.join("queue");
    for path in [&root,&home,&auth]{fs::DirBuilder::new().mode(0o700).create(path).unwrap();}for i in 0..2{fs::create_dir(root.join(format!("item-{i}"))).unwrap();}fs::write(root.join("item-0/input.txt"),seed(0)).unwrap();
    let trace=Arc::new(Mutex::new(GoalTrace::default()));let supplied=Replies{run:run.clone(),trace:trace.clone()};let mut policy=inference::policy("claude-fixture","low",None,30,50000000,5).unwrap();policy["max_output_tokens"]=json!(OUTPUT);inference::grant_input_bound(&mut policy,INPUT_BOUND).unwrap();
    let (ledger,_)=Broker::new(Store::open(&run).unwrap(),auth,policy,supplied.clone()).unwrap().into_parts();let ledger=Arc::new(Mutex::new(ledger));
    let path=run.join("inference.sock");let listener=UnixListener::bind(&path).unwrap();fs::set_permissions(&path,fs::Permissions::from_mode(0o600)).unwrap();listener.set_nonblocking(true).unwrap();
    let stop=Arc::new(AtomicBool::new(false));let stopped=stop.clone();let state=ledger.clone();
    let worker=thread::spawn(move ||{let mut workers:Vec<thread::JoinHandle<()>>=vec![];while !stopped.load(Ordering::Relaxed){let mut i=0;while i<workers.len(){if workers[i].is_finished(){workers.swap_remove(i).join().unwrap();}else{i+=1;}}
        if workers.len()<CONCURRENCY {match listener.accept(){Ok((client,_))=>{let state=state.clone();let supplied=supplied.clone();workers.push(thread::spawn(move ||serve_one_with_provider(client,&state,|_|supplied)));},Err(e) if e.kind()==std::io::ErrorKind::WouldBlock=>{},Err(e)=>panic!("{e}")}}thread::sleep(Duration::from_millis(2));}for worker in workers{worker.join().unwrap();}});
    let mut service=Service{ledger:ledger.clone(),trace:Arc::new(Mutex::new(Trace::default())),stop,worker:Some(worker),path:path.clone()};
    let config=base.join("config.json");fs::write(&config,json!({"model":"claude-fixture","broker_socket":path,"max_requests":8,"max_total_tokens":8000000,"daemon_max_requests":13,"daemon_max_tokens":8000000,"max_subagents":1,"max_output_tokens":OUTPUT,"model_options":{"reasoning_effort":"low"}}).to_string()).unwrap();
    let host_policy=base.join("policy.lua");fs::write(&host_policy,"-- hrns-plugin: policy\nlocal run=host.run_fan;host.run_fan=function(r) r.max_model_calls=math.min(r.max_model_calls,6);r.max_tokens=math.min(r.max_tokens,4000000);r.deadline_s=math.min(r.deadline_s,30);return run(r) end\n").unwrap();
    let env=|command:&mut Command|{command.env_clear().env("PATH","/usr/bin:/bin:/usr/sbin:/sbin").env("HOME",&home).env("TMPDIR",&home).env("HRNS_PARENT_PID",std::process::id().to_string());};
    let mut listing=Command::new(&binary);env(&mut listing);listing.args(["--root",root.to_str().unwrap(),"--preset","full","--config",config.to_str().unwrap(),"--plugin",concat!(env!("CARGO_MANIFEST_DIR"),"/recipes/fan_scoped_broker.lua"),"--plugin",host_policy.to_str().unwrap(),"--list-tools"]);
    assert!(command_output(listing,&base,"catalog").success());let catalog:Value=serde_json::from_slice(&fs::read(base.join("catalog.stdout")).unwrap()).unwrap();let tool=catalog.as_array().unwrap().iter().find(|t|t["function"]["name"]=="fan").unwrap();for stage in 0..2 {check_arguments(&arguments(stage),&tool["function"]["parameters"]).unwrap();}assert_eq!(trace.lock().unwrap().calls,0);
    let limits=json!({"max_iterations":2,"max_requests":13,"token_threshold":8000000,"iteration_seconds":60,"deadline":std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap().as_secs()+300});
    let objective="queued-goal-fixture: Sort and inspect item-0/input.txt, then wait for registered item-1 input; after its event sort and inspect that output too. Preserve this original objective and finite budget.";
    let spec=base.join("job.json");fs::write(&spec,json!({"id":"scoped-goal","prompt":objective,"goal":limits}).to_string()).unwrap();let mut enqueue=Command::new(&binary);env(&mut enqueue);enqueue.args(["queue",q.to_str().unwrap(),"enqueue",spec.to_str().unwrap()]);assert!(command_output(enqueue,&base,"enqueue").success());
    let mut command=Command::new(&binary);env(&mut command);command.process_group(0).args(["--daemon",q.to_str().unwrap(),"--root",root.to_str().unwrap(),"--preset","full","--allow-exec","--config",config.to_str().unwrap(),"--plugin",concat!(env!("CARGO_MANIFEST_DIR"),"/recipes/fan_scoped_broker.lua"),"--plugin",host_policy.to_str().unwrap()]).stdin(Stdio::null()).stdout(fs::File::create(base.join("stdout")).unwrap()).stderr(fs::File::create(base.join("stderr")).unwrap());
    let mut owner=Parent(command.spawn().unwrap());let started=Instant::now();let mut first=None;let mut final_state=None;
    while started.elapsed()<Duration::from_secs(40) && owner.0.try_wait().unwrap().is_none(){let state=queue(&q);let job=&state["jobs"][0];
        if first.is_none() && job["goal_progress"]["status"]=="waiting" {record(&base.join("first-checkpoint.json"),&state).unwrap();first=Some(state);fs::write(root.join("item-1/input.txt"),seed(1)).unwrap();let note=base.join("note.json");fs::write(&note,json!({"id":"stage-1-ready","text":"Registered item-1/input.txt is now available; continue the original goal."}).to_string()).unwrap();let mut notify=Command::new(&binary);env(&mut notify);notify.args(["queue",q.to_str().unwrap(),"note","scoped-goal",note.to_str().unwrap()]);assert!(command_output(notify,&base,"note").success());}
        else if job["goal_progress"]["status"]=="claimed_completed" || job["status"]=="unknown" || job["goal_progress"]["status"]=="stopped" {final_state=Some(state);break;}thread::sleep(Duration::from_millis(20));}
    unsafe{libc::kill(owner.0.id() as i32,libc::SIGTERM);}let until=Instant::now()+Duration::from_secs(4);while owner.0.try_wait().unwrap().is_none()&&Instant::now()<until{thread::sleep(Duration::from_millis(20));}drop(owner);service.stop();
    let last=final_state.unwrap_or_else(||queue(&q));let native_budget=lock(&ledger).budget_status();let registry:Value=serde_json::from_slice(&fs::read(run.join("inference-scopes.json")).unwrap_or_else(|_|b"{\"scopes\":[]}".to_vec())).unwrap();
    record(&evidence.join("result.json"),&json!({"first":first,"final":last,"native_budget":native_budget,"registry":registry,"external_model_requests":0,"task_acceptance":"synthetic exact artifacts only"})).unwrap();copy(&base,&evidence.join("raw"));
    let good=last["jobs"][0]["goal_progress"]["status"]=="claimed_completed";scratch.exported=good;drop(service);drop(scratch);record(&evidence.join("cleanup.json"),&json!({"removed":!base.exists(),"working_directory":base})).unwrap();
    assert!(good);let first=first.unwrap();let a=&first["jobs"][0];let b=&last["jobs"][0];assert_eq!(a["session"],b["session"]);assert_eq!(a["prompt"],objective);assert_eq!(b["prompt"],objective);assert_eq!(a["goal"],limits);assert_eq!(b["goal"],limits);
    assert_eq!(a["request_grant"]["main"],8);assert_eq!(b["request_grant"]["main"],7);assert_eq!(a["token_grant"],8000000);assert_eq!(b["token_grant"],8000000-SUPPLIED_USAGE*6);
    assert_eq!(b["goal_progress"]["iterations"],2);assert_eq!(b["usage"]["requests"],12);assert_eq!(b["usage"]["tokens"],SUPPLIED_USAGE*12);assert_eq!(b["usage"]["fan_requests"],6);assert_eq!(b["usage"]["fan_tokens"],SUPPLIED_USAGE*6);assert_eq!(b["usage"]["usage_complete"],true);
    assert_eq!(native_budget["requests_remaining"],18);assert_eq!(native_budget["token_threshold_remaining"],50000000-SUPPLIED_USAGE*12);assert_eq!(registry["scopes"].as_array().unwrap().len(),2);assert!(registry["scopes"].as_array().unwrap().iter().all(|s|s["state"]=="closed"&&s["requests"]==3&&s["tokens"]==SUPPLIED_USAGE*3));
    for stage in 0..2 {let input=seed(stage);let mut lines:Vec<_>=input.lines().collect();lines.sort();let dir=evidence.join(format!("raw/work/item-{stage}"));assert_eq!(fs::read(dir.join("input.txt")).unwrap(),input.as_bytes());assert_eq!(fs::read(dir.join("output.txt")).unwrap(),(lines.join("\n")+"\n").as_bytes());}
    record(&evidence.join("checks.json"),&json!({"test_expectations_passed":true,"synthetic_task_completed":true,"external_model_requests":0})).unwrap();
}
