//! Full-only part of `Runtime`: dispatch and deployment gates, the host functions
//! only Full registers, and queued-job entry points. Registration order relative
//! to the shared host functions does not matter; each one is a table entry.
use super::*;

/// What the Full registrations read from `Runtime::build`.
pub(super) struct FullHost<'a> {
    pub(super) lua:&'a Lua,
    pub(super) host:&'a Table,
    pub(super) args:&'a Args,
    pub(super) config:&'a Config,
    pub(super) workspace:&'a Rc<Workspace>,
    pub(super) storage:&'a Rc<Storage>,
    pub(super) effects:&'a Rc<RefCell<Vec<Value>>>,
    pub(super) dispatch_claim:&'a Rc<DispatchContext>,
    pub(super) deployment_ready:&'a Rc<Cell<bool>>,
    pub(super) deployed_tools:&'a Option<Rc<crate::deployment_tools::Tools>>,
    pub(super) secret_broker:&'a Option<Rc<RefCell<crate::secret_broker::Broker>>>,
    pub(super) execution_journal:&'a Option<Rc<crate::execution_journal::Journal>>,
    pub(super) has_secret_broker:bool,
    pub(super) cancelled:&'static AtomicBool,
    pub(super) child:bool,
}

// The worker requests startup over a bounded TUI-owned channel. It never
// receives daemon credentials or starts the native parent itself.
pub(super) fn request_tui_queue_parent() -> Result<()> {
    if std::env::var_os("HRNS_TUI_QUEUE_CONTROL").as_deref() != Some(std::ffi::OsStr::new("1")) {
        bail!("queue parent is absent, unready or configured differently");
    }
    println!("{}", json!({"type":"tui_queue_start"}));
    std::io::stdout().flush()?;
    let deadline = std::time::Instant::now() + std::time::Duration::from_secs(12);
    loop {
        let remaining = deadline.saturating_duration_since(std::time::Instant::now());
        if remaining.is_zero() { bail!("TUI queue parent startup response timed out"); }
        let mut fd = libc::pollfd { fd: 0, events: libc::POLLIN, revents: 0 };
        let ready = unsafe { libc::poll(&mut fd, 1, remaining.as_millis().min(i32::MAX as u128) as i32) };
        if ready < 0 {
            let error = std::io::Error::last_os_error();
            if error.kind() == std::io::ErrorKind::Interrupted { continue; }
            return Err(error.into());
        }
        if ready == 0 { bail!("TUI queue parent startup response timed out"); }
        let mut reply = [0u8; 1];
        let n = unsafe { libc::read(0, reply.as_mut_ptr().cast(), 1) };
        if n != 1 || reply[0] != b'1' {
            bail!("TUI queue parent could not start; inspect the TUI queue error or /jobs");
        }
        return Ok(());
    }
}

/// A worker may ask only its own TUI. Headless, child and service invocations
/// return immediately; a missing TUI never turns into an approval wait.
pub(crate) fn request_tui_ask(command: &str, reason: &str, allow_session: bool) -> Result<String> {
    request_tui_ask_as(command, reason, allow_session, None)
}

/// `kind` "mcp" marks a request from an MCP server rather than a command the model wants to run.
pub(crate) fn request_tui_ask_as(command: &str, reason: &str, allow_session: bool, kind: Option<&str>) -> Result<String> {
    request_worker_answer(json!({"command":command,"reason":reason,"allow_session":allow_session,"kind":kind}))
}

pub(crate) fn request_worker_answer(mut question: Value) -> Result<String> {
    static NEXT: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
    static CHANNEL: std::sync::Mutex<()> = std::sync::Mutex::new(());
    let _channel = CHANNEL.lock().unwrap();
    if crate::CANCELLED.load(std::sync::atomic::Ordering::Relaxed) { return Ok("deny".into()); }
    let number = NEXT.fetch_add(1, std::sync::atomic::Ordering::Relaxed) + 1;
    question["type"] = json!("tui_ask");
    question["number"] = json!(number);
    let lifetime = crate::approvals::interactive::ASK_LIFETIME;
    let deadline = std::time::Instant::now() + lifetime;
    if question["subject_kind"] == "mcp_skill" {
        let expires = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH)? + lifetime;
        question["expires_unix_ms"] = json!(u64::try_from(expires.as_millis())?);
    }
    use std::io::Write;
    let mut output = std::io::stdout().lock();
    output.write_all(serde_json::to_string(&question)?.as_bytes())?;
    output.write_all(b"\n")?;
    output.flush()?;
    drop(output);
    let mut bytes = Vec::with_capacity(128);
    let reply = loop {
        if std::time::Instant::now() >= deadline || bytes.len() >= 512
            || crate::CANCELLED.load(std::sync::atomic::Ordering::Relaxed)
        {
            return Ok("deny".into());
        }
        let mut poll = libc::pollfd {fd:0,events:libc::POLLIN,revents:0};
        let ready = unsafe {libc::poll(&mut poll,1,100)};
        if ready < 0 {
            if std::io::Error::last_os_error().kind()==std::io::ErrorKind::Interrupted {continue;}
            return Ok("deny".into());
        }
        if ready == 0 {continue;}
        let mut byte=[0u8;1];
        if unsafe {libc::read(0,byte.as_mut_ptr().cast(),1)} != 1 {return Ok("deny".into());}
        if byte[0] == b'\n' {
            let candidate = crate::json_bounds::parse(&bytes).unwrap_or(Value::Null);
            if candidate["number"] == number { break candidate; }
            // A reply to a timed-out question can arrive before the current one.
            bytes.clear();
        } else {
            bytes.push(byte[0]);
        }
    };
    if question["kind"] == "approval" {
        if reply["binding_sha256"] != question["expected_sha256"] { return Ok("deny".into()); }
        return Ok(match reply["choice"].as_str() {
            Some(choice @ ("session" | "persistent")) => choice,
            _ => "deny",
        }.into());
    }
    Ok(match reply["choice"].as_str() {
        Some("once") => "once",
        Some("session") if question["allow_session"] == true => "session",
        _ => "deny",
    }.into())
}

pub(super) fn validate_queue_delay(delay: Option<u64>) -> Result<()> {
    if delay.is_some_and(|seconds| !(1..=30 * 86_400).contains(&seconds)) {
        bail!("queue delay must be between 1 second and 30 days");
    }
    Ok(())
}

pub(super) fn check_deployment_ready(ready:&Cell<bool>)->Result<()> {
    if !ready.get() {bail!("deployment catalog not verified during initialization");}
    Ok(())
}

pub(super) type DispatchClaim = (std::path::PathBuf, Value, Option<crate::coordinator::LeaseFence>);

/// Same native effect gates for queued ownership and adopted deployment integrity.
/// No credentials are retained in RuntimeDeployment. A detected binding failure
/// is terminal for this invocation even if its files are later restored.
pub(super) struct DispatchContext {
    pub(super) claim:RefCell<Option<DispatchClaim>>,
    pub(super) deployment:RefCell<Option<Rc<crate::coordinator_rpc::RuntimeDeployment>>>,
    pub(super) invalid:Cell<bool>,
}

impl std::ops::Deref for DispatchContext {
    type Target=RefCell<Option<DispatchClaim>>;
    fn deref(&self)->&Self::Target {&self.claim}
}

pub(super) fn check_dispatch_context(context:&DispatchContext)->Result<()> {
    check_dispatch_claim(&context.claim)?;
    if context.invalid.get() {bail!("deployment binding invalidated for this invocation");}
    if let Some(deployment)=context.deployment.borrow().as_ref()
        && deployment.check_with_owner(&||check_dispatch_claim(&context.claim)).is_err() {
        context.invalid.set(true);
        bail!("deployment binding invalidated for this invocation");
    }
    check_dispatch_claim(&context.claim)
}

pub(crate) fn check_dispatch_claim(claim: &RefCell<Option<DispatchClaim>>) -> Result<()> {
    if let Some((queue, job, fence)) = claim.borrow().as_ref() {
        if let Some(fence) = fence { fence.check()?; }
        crate::daemon::ensure_claim_live(queue, job)?;
    }
    Ok(())
}

pub(super) fn verify_queued_bindings(confined:&crate::confined::Confined,paths:std::collections::BTreeSet<String>,
    bindings:&Value,file_limit:usize,cancelled:&AtomicBool,kind:&str) -> Result<()> {
    let expected=bindings.as_object().context("queued dependency receipts invalid")?;
    if paths.len()!=expected.len() || paths.iter().any(|path|!expected.contains_key(path)) {
        bail!("queued {kind} dependencies differ from saved receipts");
    }
    for name in paths {
        let (bytes,digest)=confined.sha256_receipt(&name,file_limit,cancelled)?;
        if expected[&name]["bytes"]!=json!(bytes) || expected[&name]["sha256"]!=digest {
            bail!("queued {kind} dependency changed before execution: {name}");
        }
    }
    Ok(())
}

pub(super) fn register_parent_services(context:&FullHost<'_>,parent_deployments:Option<crate::deployment_parent::Observer>)->Result<()> {
    let FullHost {lua,host,workspace,dispatch_claim,deployment_ready,secret_broker,has_secret_broker,cancelled,..}=*context;
    if let Some(observer)=parent_deployments {
        let observer=Rc::new(observer);
        let clients=observer.client_aliases();
        if !clients.is_empty() {
            host.set("parent_deployment_client_aliases",lua.to_value(&clients).map_err(external)?).map_err(external)?;
            let can_initialize=!workspace.read_only && workspace.allow_exec;
            host.set("parent_deployment_client_initialize",can_initialize).map_err(external)?;
            let service=observer.clone();let claim=dispatch_claim.clone();let ready=deployment_ready.clone();
            host.set("parent_deployment_client",lua.create_function(move |lua,(mode,alias):(String,String)| {
                if !matches!(mode.as_str(),"initialize"|"observe") {return Err(external("invalid deployment client mode"));}
                if mode=="initialize" && !can_initialize {return Err(external("deployment client initialization unavailable in this invocation"));}
                let check=|| {
                    if cancelled.load(Ordering::Relaxed) {bail!("cancelled");}
                    check_dispatch_context(&claim)?;
                    if mode=="initialize" {check_deployment_ready(&ready)?;}
                    Ok(())
                };
                let result=service.client(&alias,mode=="initialize",&check)
                    .map_err(|_|external("deployment client unavailable or outcome unknown; no initialization replayed"))?;
                check().map_err(external)?;
                lua.to_value(&result)
            }).map_err(external)?).map_err(external)?;
        }
        let authorities=observer.authority_aliases();
        if !authorities.is_empty() {
            host.set("parent_deployment_authority_aliases",lua.to_value(&authorities).map_err(external)?).map_err(external)?;
            let can_initialize=!workspace.read_only && workspace.allow_exec;
            host.set("parent_deployment_authority_initialize",can_initialize).map_err(external)?;
            let service=observer.clone();let claim=dispatch_claim.clone();let ready=deployment_ready.clone();
            host.set("parent_deployment_authority",lua.create_function(move |lua,(mode,alias):(String,String)| {
                if !matches!(mode.as_str(),"initialize"|"observe") {return Err(external("invalid deployment authority mode"));}
                if mode=="initialize" && !can_initialize {return Err(external("deployment authority initialization unavailable"));}
                let check=|| {
                    if cancelled.load(Ordering::Relaxed) {bail!("cancelled");}
                    check_dispatch_context(&claim)?;if mode=="initialize" {check_deployment_ready(&ready)?;}Ok(())
                };
                let result=service.authority(&alias,mode=="initialize",&check)
                    .map_err(|_|external("deployment authority unavailable or outcome unknown; no request replayed"))?;
                check().map_err(external)?;lua.to_value(&result)
            }).map_err(external)?).map_err(external)?;
        }
        host.set("parent_deployment_aliases",lua.to_value(&observer.aliases()).map_err(external)?).map_err(external)?;
        let claim=dispatch_claim.clone();
        host.set("parent_deployment_status",lua.create_function(move |lua,alias:String| {
            check_dispatch_context(&claim).map_err(external)?;
            let result=observer.observe(&alias).map_err(|_|external("deployment status unavailable; no operation replayed"))?;
            check_dispatch_context(&claim).map_err(external)?;
            lua.to_value(&result)
        }).map_err(external)?).map_err(external)?;
    }
    if has_secret_broker {
        let broker=secret_broker.as_ref().unwrap().clone();
        host.set("action_journal_id",broker.borrow().journal_identity()).map_err(external)?;
        let parent=workspace.clone();let claim=dispatch_claim.clone();
        host.set("pipeline_s3_effect",lua.create_function(move |lua,(mode,report,step):(String,String,String)| {
            check_dispatch_context(&claim).map_err(external)?;
            let check=||check_dispatch_context(&claim);
            let result=broker.borrow_mut().pipeline_s3_effect(&parent,&mode,&report,&step,&check).map_err(external)?;
            check_dispatch_context(&claim).map_err(external)?;
            lua.to_value(&result)
        }).map_err(external)?).map_err(external)?;
    }
    Ok(())
}

pub(super) fn set_recoveries(context:&FullHost<'_>,scratch_recovery:Option<Value>,ssh_recovery:Option<Value>,execution_recovery:Option<Value>)->Result<()> {
    let FullHost {lua,host,secret_broker,..}=*context;
    if let Some(recovery) = scratch_recovery {
        host.set("scratch_recovery", lua.to_value(&recovery).map_err(external)?).map_err(external)?;
    }
    if let Some(recovery) = ssh_recovery {
        host.set("ssh_recovery", lua.to_value(&recovery).map_err(external)?).map_err(external)?;
    }
    if let Some(recovery) = execution_recovery {
        host.set("execution_recovery",lua.to_value(&recovery).map_err(external)?).map_err(external)?;
    }
    if let Some(recovery) = secret_broker.as_ref().and_then(|broker| broker.borrow().recovery()) {
        host.set("secret_recovery", lua.to_value(&recovery).map_err(external)?).map_err(external)?;
    }
    Ok(())
}

pub(super) fn register_startup_values(context:&FullHost<'_>,tool_image:Option<String>)->Result<()> {
    let FullHost {lua,host,has_secret_broker,child,..}=*context;
    host.set(
        "has_secret_broker",
        has_secret_broker,
    )
    .map_err(external)?;
    host.set("exec_image",tool_image.clone()).map_err(external)?;
    if !child && let Ok(encoded)=std::env::var("HRNS_TUI_FOLLOWUP_IDS") {
        if encoded.len()>1024 {bail!("followup metadata exceeds bound");}
        let ids:Vec<String>=serde_json::from_str(&encoded)?;
        if ids.is_empty() || ids.len()>16 || ids.iter().collect::<std::collections::BTreeSet<_>>().len()!=ids.len() || ids.iter().any(|id|
            !crate::storage::valid_name(id) || id.len()>40) {bail!("invalid followup metadata");}
        host.set("queue_followup_ids",lua.to_value(&ids).map_err(external)?).map_err(external)?;
    }
    host.set("approval_code", lua.create_function(|_, ()| {
        let mut bytes = [0u8; 16];
        getrandom::getrandom(&mut bytes).map_err(external)?;
        Ok(bytes.iter().map(|byte| format!("{byte:02x}")).collect::<String>())
    }).map_err(external)?).map_err(external)?;
    Ok(())
}

pub(super) fn register_workspace_identity(context:&FullHost<'_>)->Result<()> {
    let FullHost {lua,host,args,config,storage,secret_broker,cancelled,..}=*context;
    if !config.parent_stdio {
        use sha2::{Digest, Sha256};
        use std::os::unix::fs::MetadataExt;
        let owner_storage = storage.clone();
        let metadata = owner_storage.workspace_lock_copy()?.metadata()?;
        #[cfg(target_os="macos")]
        let host_identity = {
            let mut id=[0u8;16];let timeout=libc::timespec{tv_sec:1,tv_nsec:0};
            if unsafe {libc::gethostuuid(id.as_mut_ptr(),&timeout)}==0 && id.iter().any(|b|*b!=0) {Some(id.to_vec())} else {None}
        };
        #[cfg(target_os="linux")]
        let host_identity = {
            use std::io::Read;
            let mut bytes=Vec::new();
            std::fs::File::open("/proc/sys/kernel/random/boot_id").ok().and_then(|file| {
                file.take(128).read_to_end(&mut bytes).ok()?;
                let text=std::str::from_utf8(&bytes).ok()?.trim();
                (text.len()==36 && text.bytes().all(|b|b.is_ascii_hexdigit() || b==b'-')).then(||text.as_bytes().to_vec())
            })
        };
        #[cfg(not(any(target_os="macos",target_os="linux")))]
        let host_identity:Option<Vec<u8>>=None;
        let host_bound=host_identity.is_some();
        let mut key=Sha256::new();
        key.update(b"hrns.workspace-owner.v1\0");
        key.update(metadata.dev().to_be_bytes());key.update(metadata.ino().to_be_bytes());
        key.update(unsafe {libc::geteuid()}.to_be_bytes());
        key.update(host_identity.as_deref().unwrap_or_default());
        let identity=format!("{:x}",key.finalize());
        let mut random = [0u8;32];
        aws_lc_rs::rand::fill(&mut random).map_err(|_| crate::err!("workspace epoch generation failed"))?;
        let epoch:String = random.iter().map(|byte|format!("{byte:02x}")).collect();
        host.set("workspace_owner",lua.create_function(move |lua,expected:Option<mlua::Value>| {
            // Keep the lock's owning Storage alive for every observation.
            let _held_lock = owner_storage.workspace_lock_copy().map_err(external)?;
            let expected:Option<Value> = expected.map(|v|crate::lua_json::snapshot(lua,v,crate::lua_json::MAX_BYTES).map_err(external)).transpose()?;
            let status = match expected.as_ref() {
                None => "current_owner",
                Some(value) if value["kind"] != "native_workspace_epoch_v1" => "unavailable",
                Some(value) if value["workspace"] != identity => "foreign_workspace",
                Some(value) => match value["epoch"].as_str() {
                    Some(value) if value.len()==64 && value.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b)) => {
                        if value==epoch {"current_owner"} else if host_bound && expected.as_ref().is_some_and(|v|v["host_bound"]==true) {"previous_owner_absent"} else {"unavailable"}
                    },
                    _ => "unavailable",
                },
            };
            lua.to_value(&json!({"kind":"native_workspace_epoch_v1","workspace":identity,"epoch":epoch,
                "status":status,"exclusive_workspace_lock":true,"host_bound":host_bound}))
        }).map_err(external)?).map_err(external)?;
    }
    if !config.parent_stdio {
        let policy=config.clone();
        let allow_exec=args.allow_exec;
        let cached=RefCell::new(None::<String>);
        let secret_policy=secret_broker.as_ref().map(|broker|broker.borrow().policy_fingerprint().to_owned());
        host.set("pipeline_policy",lua.create_function(move |_,()| {
            use sha2::{Digest,Sha256};
            use std::io::Read;
            if let Some(value)=cached.borrow().as_ref() {return Ok(value.clone());}
            let computed=(|| -> Result<String> {
                let mut digest=Sha256::new();digest.update(b"hrns.pipeline-policy.v1\0");
                use std::os::unix::fs::OpenOptionsExt;
                let mut file=std::fs::OpenOptions::new().read(true).custom_flags(libc::O_NONBLOCK|libc::O_NOFOLLOW).open(std::env::current_exe()?)?;
                let metadata=file.metadata()?;
                if !metadata.is_file() || metadata.len()>128*1024*1024 {bail!("pipeline executable is not a bounded regular file");}
                let mut chunk=[0u8;16384];let mut total=0;
                loop {
                    if cancelled.load(Ordering::Relaxed) {bail!("cancelled");}
                    let n=file.read(&mut chunk)?;if n==0 {break;}
                    total+=n;if total>128*1024*1024 {bail!("pipeline executable exceeds 128 MiB");}
                    digest.update(&chunk[..n]);
                }
                let executable=format!("{:x}",digest.finalize());let mut digest=Sha256::new();
                digest.update(serde_json::to_vec(&json!({"executable":executable,"config":policy.to_json(),"model":policy.model,
                    "model_options":policy.model_options,"base_url":policy.base_url,"max_tokens_parameter":policy.max_tokens_parameter,
                    "ssh":policy.ssh,"secret_policy":secret_policy,"allow_exec":allow_exec,
                    "executor_stdio":policy.executor_stdio,"executor_socket":policy.executor_socket}))?);
                Ok(format!("{:x}",digest.finalize()))
            })().map_err(external)?;
            *cached.borrow_mut()=Some(computed.clone());Ok(computed)
        }).map_err(external)?).map_err(external)?;
    }
    Ok(())
}

pub(super) fn register_tools(context:&FullHost<'_>)->Result<()> {
    let FullHost {lua,host,config,workspace,effects,dispatch_claim,deployment_ready,deployed_tools,execution_journal,child,..}=*context;
    {
        let w = workspace.clone();
        let evidence = effects.clone();
        let create_claim = dispatch_claim.clone();
        host.set("create_new", lua.create_function(move |_, (path, text, options):
            (String, String, Option<mlua::Table>)| {
            check_dispatch_context(&create_claim).map_err(external)?;
            if let Some(options)=options {
                let scope:String=options.get("scope")?;
                if scope!="workspace" {return Err(external("unsupported create scope"));}
                w.check_workspace_scope(&path).map_err(external)?;
            }
            if !child {
                w.create_new(&path, &text).map_err(external)?;
                // Recorded only once created (create_new never replaces a file), so `hrns undo` removes it.
                if w.confined.environment().is_none()
                    && let Err(error) = crate::undo::record(&w.root, &path, Ok(None), &text) {
                    eprintln!("hrns: undo record not kept for {path}: {error}");
                }
                check_dispatch_context(&create_claim).map_err(external)?;
                return Ok(());
            }
            let index = start_effect(&evidence, json!({"kind":"write","path":path,
                "outcome":"unknown","changed":null,"bytes":text.len()})).map_err(external)?;
            let result = w.create_new(&path, &text);
            if result.is_ok() {
                check_dispatch_context(&create_claim).map_err(external)?;
            }
            let mut effects = evidence.borrow_mut();
            if result.is_ok() {
                effects[index]["outcome"] = json!("applied");
                effects[index]["changed"] = json!(true);
            } else if result.as_ref().err().and_then(|error|
                error.downcast_ref::<std::io::Error>()).is_some_and(|error|
                    error.kind() == std::io::ErrorKind::AlreadyExists) {
                effects[index]["outcome"] = json!("rejected");
                effects[index]["changed"] = json!(false);
            }
            result.map_err(external)
        }).map_err(external)?).map_err(external)?;
    }
    {
        let w = workspace.clone();
        let allowance = config.tool_output_bytes.saturating_sub(256).min(65_536);
        host.set("find_paths", lua.create_function(move |lua, (path, query): (String, String)| {
            lua.to_value(&w.find_paths(&path, &query, allowance).map_err(external)?)
        }).map_err(external)?).map_err(external)?;
    }
    if !config.parent_stdio && let Some(journal) = &execution_journal {
        let journal = journal.clone();
        let policy = config.clone();
        let parent = workspace.clone();
        let evidence = effects.clone();
        let inspect_claim = dispatch_claim.clone();
        host.set("inspect_artifacts", lua.create_function(move |lua, (image, inputs, argv, seconds): (String, mlua::Value, mlua::Value, Option<u64>)| {
            check_dispatch_context(&inspect_claim).map_err(external)?;
            let argv=crate::lua_json::strings(lua,argv,128,32768).map_err(external)?;
            let check_owner = || check_dispatch_context(&inspect_claim);
            let index = if child { Some(start_effect(&evidence,json!({"kind":"exec","outcome":"unknown",
                "exit_code":null,"timed_out":null,"truncated":null,"file_effects":"not_observed"})).map_err(external)?) } else { None };
            let value = crate::supervisor::scoped::inspect_artifacts(&policy,&parent,journal.clone(),
                &image,crate::lua_json::snapshot(lua,inputs,crate::lua_json::MAX_BYTES).map_err(external)?,argv,seconds.unwrap_or(parent.timeout_secs),&check_owner).map_err(external)?;
            check_dispatch_context(&inspect_claim).map_err(external)?;
            if let Some(index) = index {
                let mut effects = evidence.borrow_mut();effects[index]["outcome"] = json!("returned");
                for key in ["exit_code","timed_out","truncated"] {effects[index][key] = value[key].clone();}
            }
            lua.to_value(&value)
        }).map_err(external)?).map_err(external)?;
    }
    {
        let tools=deployed_tools.clone();let ready=deployment_ready.clone();let claim=dispatch_claim.clone();
        host.set("check_tool",lua.create_function(move |lua,value:mlua::Value| {
            check_dispatch_context(&claim).map_err(external)?;
            if let Some(tools)=&tools {
                check_deployment_ready(&ready).map_err(external)?;
                tools.dispatch(lua,&crate::lua_json::snapshot(lua,value,1024*1024).map_err(external)?).map_err(external)?;
            }
            Ok(())
        })?)?;
    }
    host.set("plugin_preflight",lua.create_function(|_,(source,retained):(String,Option<String>)| {
        Ok(match retained {
            Some(retained)=>crate::lua_source::preflight_revision(&source,&retained),
            None=>crate::lua_source::preflight(&source),
        })
    }).map_err(external)?).map_err(external)?;
    host.set("plugin_placeholders",lua.create_function(|lua,source:String| {
        lua.to_value(&crate::lua_source::placeholders(&source))
    }).map_err(external)?).map_err(external)?;
    Ok(())
}

pub(super) fn register_queue_tools(context:&FullHost<'_>)->Result<()> {
    let FullHost {lua,host,args,config,workspace,storage,dispatch_claim,..}=*context;
    if let (Some(path),Some(expected))=(&args.tui_queue_worker,&args.tui_queue_policy)
    {
        let queue=crate::daemon::WebQueue::open(path,&workspace.root,args.queue_workspace_id.as_deref())?;
        let job_queue=crate::daemon::WebQueue::open(path,&workspace.root,args.queue_workspace_id.as_deref())?;
        let harness_queue=crate::daemon::WebQueue::open(path,&workspace.root,args.queue_workspace_id.as_deref())?;
        let result_queue=crate::daemon::WebQueue::open(path,&workspace.root,args.queue_workspace_id.as_deref())?;
        host.set("queue_job_result",lua.create_function(move |lua,id:String| {
            let result=result_queue.result(&id).map_err(external)?;
            lua.to_value(&result)
        }).map_err(external)?).map_err(external)?;
        if !args.read_only && args.allow_exec {
        let harness_owner=storage.clone();
        let harness_args=args.clone();
        let harness_config=config.clone();
        let harness_expected=expected.clone();
        let owner=storage.clone();
        let args=args.clone();
        let config=config.clone();
        let expected=expected.clone();
        let job_owner=storage.clone();
        let job_session=args.session.clone();
        let job_expected=expected.clone();
        let job_root=args.root.clone();
        let job_file_limit=config.file_bytes;
        let job_dispatch_claim=dispatch_claim.clone();
        let pipeline_dispatch_claim=dispatch_claim.clone();
        let resume_dispatch_claim=dispatch_claim.clone();
        let resume_queue=crate::daemon::WebQueue::open(path,&workspace.root,args.queue_workspace_id.as_deref())?;
        let resume_owner=storage.clone();
        let resume_args=args.clone();
        let resume_config=config.clone();
        let resume_expected=expected.clone();
        let repair_dispatch_claim=dispatch_claim.clone();
        let chain_dispatch_claim=dispatch_claim.clone();
        let harness_dispatch_claim=dispatch_claim.clone();
        let repair_queue=crate::daemon::WebQueue::open(path,&workspace.root,args.queue_workspace_id.as_deref())?;
        let repair_owner=storage.clone();
        let repair_args=args.clone();
        let repair_config=config.clone();
        let repair_expected=expected.clone();
        let chain_queue=crate::daemon::WebQueue::open(path,&workspace.root,args.queue_workspace_id.as_deref())?;
        let chain_owner=storage.clone();
        let chain_args=args.clone();
        let chain_config=config.clone();
        let chain_expected=expected.clone();
        host.set("queue_job",lua.create_function(move |lua,(prompt,id,inputs,delay_seconds):(String,Option<String>,mlua::Value,Option<u64>)| {
            check_dispatch_context(&job_dispatch_claim).map_err(external)?;
            let inputs=crate::lua_json::strings(lua,inputs,64,32768).map_err(external)?;
            validate_queue_delay(delay_seconds).map_err(external)?;
            let mut status=job_queue.status().map_err(external)?;
            if !crate::daemon::parent_submission_ready(&status,&job_expected,true).map_err(external)? {
                request_tui_queue_parent().map_err(external)?;
                status=job_queue.status().map_err(external)?;
                if !crate::daemon::parent_submission_ready(&status,&job_expected,true).map_err(external)? {
                    return Err(external("queue parent is absent, unready or configured differently"));
                }
            }
            let id=match id {
                Some(id)=>id,
                None=>{
                    let mut bytes=[0u8;16];
                    aws_lc_rs::rand::fill(&mut bytes).map_err(external)?;
                    format!("agent-{}",bytes.iter().map(|byte|format!("{byte:02x}")).collect::<String>())
                }
            };
            if inputs.len()>64 {return Err(external("general job input count exceeds 64"));}
            let root=crate::confined::Confined::open(&job_root).map_err(external)?;
            let cancelled=std::sync::atomic::AtomicBool::new(false);
            let mut bindings=serde_json::Map::new();
            let mut total=0usize;
            for name in inputs {
                let (bytes,sha256)=root.sha256_receipt(&name,job_file_limit,&cancelled).map_err(external)?;
                total=total.checked_add(bytes).ok_or_else(||external("general input byte count overflow"))?;
                if total>64*1024*1024 {return Err(external("general job inputs exceed 64 MiB"));}
                if bindings.insert(name,json!({"bytes":bytes,"sha256":sha256})).is_some() {
                    return Err(external("duplicate general job input"));
                }
            }
            check_dispatch_context(&job_dispatch_claim).map_err(external)?;
            let fence=job_dispatch_claim.borrow().as_ref().and_then(|(_,_,fence)|fence.clone());
            let check=||check_dispatch_context(&job_dispatch_claim);
            let guard=crate::daemon::QueuePublicationGuard {check:&check,fence:fence.as_ref()};
            let submission=json!({"id":id,"prompt":prompt,"input_bindings":bindings});
            let mut result=job_queue.enqueue_after_for_active_policy(&submission,&job_expected,
                &guard,delay_seconds).map_err(external)?;
            result["followup_persisted"]=json!(job_owner.append(&job_session,
                &json!({"type":"tui_queue_watch","id":id})).is_ok());
            lua.to_value(&result)
        }).map_err(external)?).map_err(external)?;
        host.set("queue_pipeline",lua.create_function(move |lua,(path,id):(String,Option<String>)| {
            check_dispatch_context(&pipeline_dispatch_claim).map_err(external)?;
            let mut status=queue.status().map_err(external)?;
            if !crate::daemon::parent_submission_ready(&status,&expected,true).map_err(external)? {
                request_tui_queue_parent().map_err(external)?;
                status=queue.status().map_err(external)?;
                if !crate::daemon::parent_submission_ready(&status,&expected,true).map_err(external)? {
                    return Err(external("queue parent is absent, unready or configured differently"));
                }
            }
            let id=match id {
                Some(id)=>id,
                None=>{
                    let mut bytes=[0u8;16];
                    aws_lc_rs::rand::fill(&mut bytes).map_err(external)?;
                    format!("agent-{}",bytes.iter().map(|byte|format!("{byte:02x}")).collect::<String>())
                }
            };
            let root=crate::confined::Confined::open(&args.root).map_err(external)?;
            let current=crate::web_pipeline::read(&root,&path,&args,&config).map_err(external)?;
            check_dispatch_context(&pipeline_dispatch_claim).map_err(external)?;
            let fence=pipeline_dispatch_claim.borrow().as_ref().and_then(|(_,_,fence)|fence.clone());
            let check=||check_dispatch_context(&pipeline_dispatch_claim);
            let guard=crate::daemon::QueuePublicationGuard {check:&check,fence:fence.as_ref()};
            let (code,mut result)=crate::web_pipeline::enqueue_owned_for_policy(&root,
                &json!({"path":path,"id":id,"sha256":current["sha256"]}),&args,&config,&queue,(&owner,&expected),
                Some(&guard)).map_err(external)?;
            if code!=200 {return Err(external(result["error"].as_str().unwrap_or("pipeline queue conflict")));}
            result["followup_persisted"]=json!(owner.append(&args.session,
                &json!({"type":"tui_queue_watch","id":id})).is_ok());
            lua.to_value(&result)
        }).map_err(external)?).map_err(external)?;
        host.set("queue_pipeline_resume",lua.create_function(move |lua,(report,id):(String,Option<String>)| {
            check_dispatch_context(&resume_dispatch_claim).map_err(external)?;
            let mut status=resume_queue.status().map_err(external)?;
            if !crate::daemon::parent_submission_ready(&status,&resume_expected,true).map_err(external)? {
                request_tui_queue_parent().map_err(external)?;
                status=resume_queue.status().map_err(external)?;
                if !crate::daemon::parent_submission_ready(&status,&resume_expected,true).map_err(external)? {
                    return Err(external("queue parent is absent, unready or configured differently"));
                }
            }
            let id=match id {
                Some(id)=>id,
                None=>{
                    let mut bytes=[0u8;16];
                    aws_lc_rs::rand::fill(&mut bytes).map_err(external)?;
                    format!("agent-{}",bytes.iter().map(|byte|format!("{byte:02x}")).collect::<String>())
                }
            };
            let root=crate::confined::Confined::open(&resume_args.root).map_err(external)?;
            let preview=crate::web_pipeline::report_preview(&root,&report).map_err(external)?;
            check_dispatch_context(&resume_dispatch_claim).map_err(external)?;
            let fence=resume_dispatch_claim.borrow().as_ref().and_then(|(_,_,fence)|fence.clone());
            let check=||check_dispatch_context(&resume_dispatch_claim);
            let guard=crate::daemon::QueuePublicationGuard {check:&check,fence:fence.as_ref()};
            let (code,mut result)=crate::web_pipeline::enqueue_resume_owned_for_policy(&root,
                &json!({"report":report,"id":id,"sha256":preview["sha256"]}),
                &resume_args,&resume_config,&resume_queue,(&resume_owner,&resume_expected),
                Some(&guard)).map_err(external)?;
            if code!=200 {return Err(external(result["error"].as_str().unwrap_or("pipeline resume queue conflict")));}
            result["followup_persisted"]=json!(resume_owner.append(&resume_args.session,
                &json!({"type":"tui_queue_watch","id":id})).is_ok());
            lua.to_value(&result)
        }).map_err(external)?).map_err(external)?;
        host.set("queue_repaired_pipeline",lua.create_function(move |lua,(source,id):(String,Option<String>)| {
            check_dispatch_context(&repair_dispatch_claim).map_err(external)?;
            let mut status=repair_queue.status().map_err(external)?;
            if !crate::daemon::parent_submission_ready(&status,&repair_expected,true).map_err(external)? {
                request_tui_queue_parent().map_err(external)?;
                status=repair_queue.status().map_err(external)?;
                if !crate::daemon::parent_submission_ready(&status,&repair_expected,true).map_err(external)? {
                    return Err(external("queue parent is absent, unready or configured differently"));
                }
            }
            let source_job=repair_queue.result(&source).map_err(external)?;
            let receipt=source_job["repair_plans"].as_array().and_then(|plans|plans.last())
                .ok_or_else(||external("source job has no recorded repair plan"))?;
            let path=receipt["path"].as_str().ok_or_else(||external("repair plan path missing"))?;
            let sha=receipt["sha256"].as_str().ok_or_else(||external("repair plan hash missing"))?;
            let id=match id {
                Some(id)=>id,
                None=>{
                    let mut bytes=[0u8;16];
                    aws_lc_rs::rand::fill(&mut bytes).map_err(external)?;
                    format!("agent-{}",bytes.iter().map(|byte|format!("{byte:02x}")).collect::<String>())
                }
            };
            let root=crate::confined::Confined::open(&repair_args.root).map_err(external)?;
            check_dispatch_context(&repair_dispatch_claim).map_err(external)?;
            let fence=repair_dispatch_claim.borrow().as_ref().and_then(|(_,_,fence)|fence.clone());
            let check=||check_dispatch_context(&repair_dispatch_claim);
            let guard=crate::daemon::QueuePublicationGuard {check:&check,fence:fence.as_ref()};
            let (code,mut result)=crate::web_pipeline::enqueue_owned_for_policy(&root,
                &json!({"path":path,"id":id,"sha256":sha,"repair_job":source}),
                &repair_args,&repair_config,&repair_queue,(&repair_owner,&repair_expected),
                Some(&guard)).map_err(external)?;
            if code!=200 {return Err(external(result["error"].as_str().unwrap_or("repair pipeline queue conflict")));}
            result["followup_persisted"]=json!(repair_owner.append(&repair_args.session,
                &json!({"type":"tui_queue_watch","id":id})).is_ok());
            lua.to_value(&result)
        }).map_err(external)?).map_err(external)?;
        host.set("queue_repair_chain",lua.create_function(move |lua,(arguments,id):(mlua::Value,Option<String>)| {
            check_dispatch_context(&chain_dispatch_claim).map_err(external)?;
            let mut status=chain_queue.status().map_err(external)?;
            if !crate::daemon::parent_submission_ready(&status,&chain_expected,true).map_err(external)? {
                request_tui_queue_parent().map_err(external)?;
                status=chain_queue.status().map_err(external)?;
                if !crate::daemon::parent_submission_ready(&status,&chain_expected,true).map_err(external)? {
                    return Err(external("queue parent is absent, unready or configured differently"));
                }
            }
            let id=match id {
                Some(id)=>id,
                None=>{
                    let mut bytes=[0u8;16];
                    aws_lc_rs::rand::fill(&mut bytes).map_err(external)?;
                    format!("agent-{}",bytes.iter().map(|byte|format!("{byte:02x}")).collect::<String>())
                }
            };
            let arguments:Value=crate::lua_json::snapshot(lua,arguments,crate::lua_json::MAX_BYTES).map_err(external)?;
            let root=crate::confined::Confined::open(&chain_args.root).map_err(external)?;
            check_dispatch_context(&chain_dispatch_claim).map_err(external)?;
            let fence=chain_dispatch_claim.borrow().as_ref().and_then(|(_,_,fence)|fence.clone());
            let check=||check_dispatch_context(&chain_dispatch_claim);
            let guard=crate::daemon::QueuePublicationGuard {check:&check,fence:fence.as_ref()};
            let mut result=crate::repair_queue::enqueue_owned(&root,&arguments,&id,
                &chain_args,&chain_config,&chain_queue,(&chain_owner,&chain_expected,
                Some(&guard))).map_err(external)?;
            result["followup_persisted"]=json!(chain_owner.append(&chain_args.session,
                &json!({"type":"tui_queue_watch","id":id})).is_ok());
            lua.to_value(&result)
        }).map_err(external)?).map_err(external)?;
        host.set("queue_harness",lua.create_function(move |lua,(path,id):(String,Option<String>)| {
            check_dispatch_context(&harness_dispatch_claim).map_err(external)?;
            let mut status=harness_queue.status().map_err(external)?;
            if !crate::daemon::parent_submission_ready(&status,&harness_expected,true).map_err(external)? {
                request_tui_queue_parent().map_err(external)?;
                status=harness_queue.status().map_err(external)?;
                if !crate::daemon::parent_submission_ready(&status,&harness_expected,true).map_err(external)? {
                    return Err(external("queue parent is absent, unready or configured differently"));
                }
            }
            let id=match id {
                Some(id)=>id,
                None=>{
                    let mut bytes=[0u8;16];
                    aws_lc_rs::rand::fill(&mut bytes).map_err(external)?;
                    format!("agent-{}",bytes.iter().map(|byte|format!("{byte:02x}")).collect::<String>())
                }
            };
            let root=crate::confined::Confined::open(&harness_args.root).map_err(external)?;
            check_dispatch_context(&harness_dispatch_claim).map_err(external)?;
            let fence=harness_dispatch_claim.borrow().as_ref().and_then(|(_,_,fence)|fence.clone());
            let check=||check_dispatch_context(&harness_dispatch_claim);
            let guard=crate::daemon::QueuePublicationGuard {check:&check,fence:fence.as_ref()};
            let mut result=crate::harness_queue::enqueue_owned_for_policy(&root,&path,&id,&harness_args,&harness_config,&harness_queue,
                (&harness_owner,&harness_expected,Some(&guard))).map_err(external)?;
            result["followup_persisted"]=json!(harness_owner.append(&harness_args.session,
                &json!({"type":"tui_queue_watch","id":id})).is_ok());
            lua.to_value(&result)
        }).map_err(external)?).map_err(external)?;
        }
    }
    Ok(())
}

impl Runtime {
    #[cfg(test)]
    pub(crate) fn test_host_call(&self, source: &str) -> Result<()> {
        self.lua.load(source).exec().map_err(Into::into)
    }

    pub(crate) fn request_counts(&self) -> (usize,usize) {self.provider.borrow().request_counts()}

    pub(crate) fn broker_budget_stopped(&self) -> bool {self.broker_budget_stop.get().is_some()}

    pub(crate) fn token_budget_stopped(&self) -> bool {self.provider.borrow().token_budget_refused()}

    pub(crate) fn request_usage(&self) -> Value {
        let provider=self.provider.borrow();
        let mut usage=provider.usage();
        let budget=provider.budget_status();
        usage["decision_calls"]=budget["decision_calls"].clone();
        usage["decision_tokens"]=budget["decision_tokens"].clone();
        usage
    }

    #[cfg(test)]
    pub(crate) fn new_with_workspace_lock(args: &Args, config: Config, cancelled: &'static AtomicBool, workspace_lock: std::fs::File) -> Result<Self> {
        Self::build(args,config,cancelled,false,None,RuntimeStartup{workspace_lock:Some(workspace_lock),..RuntimeStartup::default()})
    }

    /// `claim` is the queue path, the claimed job and the lease fence that holds it.
    pub(crate) fn new_queued(args:&Args,config:Config,cancelled:&'static AtomicBool,
        workspace_lock:std::fs::File,claim:(&std::path::Path,&Value,Option<crate::coordinator::LeaseFence>),
        command_cache:crate::secret_broker::SharedCommandCache)->Result<Self> {
        let (queue,job,fence)=claim;
        if job["session"].as_str()!=Some(args.session.as_str()) {bail!("queued runtime session differs from claim");}
        Self::build(args,config,cancelled,false,None,RuntimeStartup{workspace_lock:Some(workspace_lock),
            claim:Some((queue.to_path_buf(),job.clone(),fence)),command_cache:Some(command_cache),..RuntimeStartup::default()})
    }

    pub fn tool_server(args: &Args, config: Config, cancelled: &'static AtomicBool, image:Option<String>,
        pinned_mcp_root: Option<crate::confined::Confined>) -> Result<Self> {
        Self::build(args,config,cancelled,true,image,RuntimeStartup { pinned_mcp_root, ..RuntimeStartup::default() })
    }

    #[cfg(test)]
    pub(crate) fn bind_pipeline_job(&self,queue:&std::path::Path,root:&std::path::Path,job:&Value,
        fence:Option<crate::coordinator::LeaseFence>) -> Result<()> {
        if let Some(fence) = &fence { fence.check()?; }
        crate::daemon::ensure_claim_live(queue, job)?;
        *self.dispatch_claim.borrow_mut() = Some((queue.to_path_buf(), job.clone(), fence.clone()));
        Self::bind_pipeline_host(&self.lua,queue,root,job,fence)
    }

    pub(super) fn bind_pipeline_host(lua:&Lua,queue:&std::path::Path,root:&std::path::Path,job:&Value,
        fence:Option<crate::coordinator::LeaseFence>)->Result<()> {
        let queue=queue.to_path_buf();let root=root.to_path_buf();
        let id=job["id"].as_str().context("job identity missing")?.to_owned();
        let session=job["session"].as_str().context("job session missing")?.to_owned();
        let epoch=job["owner_epoch"].as_str().context("job owner epoch missing")?.to_owned();
        let host:Table=lua.globals().get("host")?;
        for (name,harness) in [("record_pipeline",false),("record_harness",true)] {
            let (queue,root,id,session,epoch)=(queue.clone(),root.clone(),id.clone(),session.clone(),epoch.clone());
            let fence=fence.clone();
            host.set(name,lua.create_function(move |_,report:String| {
                if let Some(fence)=&fence { fence.check().map_err(external)?; }
                if harness {crate::daemon::record_harness(&queue,&root,&id,&session,&epoch,&report,fence.as_ref())}
                else {crate::daemon::record_pipeline(&queue,&root,&id,&session,&epoch,&report,fence.as_ref())}.map_err(external)
            })?)?;
        }
        let (pipeline_queue,pipeline_root,pipeline_id,pipeline_session,pipeline_epoch)=(queue.clone(),root.clone(),id.clone(),session.clone(),epoch.clone());
        let pipeline_fence=fence.clone();
        host.set("record_pipeline_intent",lua.create_function(move |_,report:String| {
            if let Some(fence)=&pipeline_fence { fence.check().map_err(external)?; }
            crate::daemon::record_pipeline_intent(&pipeline_queue,&pipeline_root,&pipeline_id,&pipeline_session,&pipeline_epoch,&report,pipeline_fence.as_ref()).map_err(external)
        })?)?;
        let (repair_queue,repair_root,repair_id,repair_session,repair_epoch)=
            (queue.clone(),root.clone(),id.clone(),session.clone(),epoch.clone());
        let harness_fence=fence.clone();
        host.set("record_harness_intent",lua.create_function(move |_,report:String| {
            if let Some(fence)=&harness_fence { fence.check().map_err(external)?; }
            crate::daemon::record_harness_intent(&queue,&root,&id,&session,&epoch,&report,harness_fence.as_ref()).map_err(external)
        })?)?;
        let repair_fence=fence;
        host.set("record_repair_plan",lua.create_function(move |lua,plan:mlua::Value| {
            if let Some(fence)=&repair_fence { fence.check().map_err(external)?; }
            let plan:Value=crate::lua_json::snapshot(lua,plan,crate::lua_json::MAX_BYTES).map_err(external)?;
            crate::daemon::record_repair_plan(&repair_queue,&repair_root,&repair_id,&repair_session,&repair_epoch,&plan,repair_fence.as_ref()).map_err(external)
        })?)?;
        Ok(())
    }

    pub(crate) fn start_pipeline_job(&self,root:&std::path::Path,path:&str,expected_sha:&str,
        bindings:Option<&Value>,file_limit:usize) -> Result<String> {
        use sha2::{Digest,Sha256};
        let confined=crate::confined::Confined::open(root)?;
        let source=confined.read_bytes(path,32768)?;
        if format!("{:x}",Sha256::digest(&source))!=expected_sha {
            bail!("queued pipeline specification changed before execution");
        }
        if let Some(bindings)=bindings {
            let document=crate::controller::json::parse(&source)?;
            let paths=crate::web_pipeline::source_paths(&document)?;
            verify_queued_bindings(&confined,paths,bindings,file_limit,self.cancelled,"pipeline")?;
        }
        let source=String::from_utf8(source)?;
        let api:Table=self.lua.globals().get("hrns")?;
        let function:mlua::Function=api.get("start_pipeline_job")?;
        let saved=match bindings {Some(value)=>self.lua.to_value(value)?,None=>mlua::Value::Nil};
        Ok(function.call((path.to_owned(),source,saved))?)
    }

    pub(crate) fn start_harness_job(&self,root:&std::path::Path,path:&str,expected_sha:&str,
        bindings:Option<&Value>,file_limit:usize) -> Result<String> {
        use sha2::{Digest,Sha256};
        let confined=crate::confined::Confined::open(root)?;
        let source=confined.read_bytes(path,32768)?;
        if format!("{:x}",Sha256::digest(&source))!=expected_sha {
            bail!("queued harness specification changed before execution");
        }
        if let Some(bindings)=bindings {
            let document=crate::controller::json::parse(&source)?;
            let paths=crate::harness_queue::source_paths(&confined,&document)?;
            verify_queued_bindings(&confined,paths,bindings,file_limit,self.cancelled,"harness")?;
        }
        let source=String::from_utf8(source)?;
        let api:Table=self.lua.globals().get("hrns")?;
        let function:mlua::Function=api.get("start_harness_job")?;
        let saved=match bindings {Some(value)=>self.lua.to_value(value)?,None=>mlua::Value::Nil};
        Ok(function.call((path.to_owned(),source,saved))?)
    }

    pub(crate) fn start_repair_chain_job(&self,root:&std::path::Path,path:&str,expected_sha:&str,
        bindings:&Value,file_limit:usize) -> Result<String> {
        use sha2::{Digest,Sha256};
        let confined=crate::confined::Confined::open(root)?;
        let source=confined.read_bytes(path,32768)?;
        if format!("{:x}",Sha256::digest(&source))!=expected_sha {
            bail!("queued repair specification changed before execution");
        }
        let document=crate::controller::json::parse(&source)?;
        let paths=crate::repair_queue::source_paths(&confined,&document)?;
        verify_queued_bindings(&confined,paths,bindings,file_limit,self.cancelled,"repair")?;
        let source=String::from_utf8(source)?;
        let api:Table=self.lua.globals().get("hrns")?;
        let function:mlua::Function=api.get("start_repair_chain_job")?;
        Ok(function.call((path.to_owned(),source))?)
    }

    pub(crate) fn resume_pipeline_job(&self,report:&str) -> Result<String> {
        let api:Table=self.lua.globals().get("hrns")?;
        let function:mlua::Function=api.get("resume_pipeline_job")?;
        Ok(function.call(report)?)
    }

    pub(crate) fn resume_harness_job(&self,report:&str) -> Result<String> {
        let api:Table=self.lua.globals().get("hrns")?;
        let function:mlua::Function=api.get("resume_harness_job")?;
        Ok(function.call(report)?)
    }

    pub fn tool_request(&self, request: &Value) -> Result<Value> {
        self.lua.load(include_str!("../../lua/mcp_tools.lua"))
            .set_name("mcp_tools").set_mode(mlua::chunk::ChunkMode::Text).exec()?;
        let text=self.run_external(&serde_json::to_string(request)?)?;
        crate::controller::json::parse(text.as_bytes())
    }

    pub(crate) fn deployment_snapshot(&self)->Result<Value> {
        let prepared=self.deployment_snapshot.as_ref().context("Runtime is not in deployment snapshot mode")?;
        let tools=self.tools()?;
        let registry=crate::deployment_tools::Tools::registry(&self.lua)?;
        prepared.document(tools,registry,self.cancelled)
    }
}
