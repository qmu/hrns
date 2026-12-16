use crate::controller::{
    error::{Context, Result},
    inference::{self, Admission, Broker, HttpProvider, Ledger, Provider},
    store::Store,
    stream::LIMIT,
};
use serde_json::{Value,json};
use std::{
    fs,
    io::{Read, Write},
    os::unix::{
        fs::{FileTypeExt, MetadataExt, PermissionsExt},
        net::{UnixListener, UnixStream},
    },
    path::PathBuf,
    sync::{Arc, Mutex, MutexGuard},
    thread,
    time::{Duration, Instant},
};

// A nonblocking local connect distinguishes a refused stale endpoint from a
// listener, including one with a full accept queue. Only ECONNREFUSED permits
// removal; all ambiguous errors fail closed.
fn recover_socket(path: &std::path::Path) -> Result<()> {
    use std::os::{
        fd::{AsRawFd, FromRawFd, OwnedFd},
        unix::ffi::OsStrExt,
    };
    let before = fs::symlink_metadata(path)?;
    if !before.file_type().is_socket()
        || before.uid() != unsafe { libc::geteuid() }
        || before.mode() & 0o077 != 0
    {
        bail!("unsafe stale socket");
    }
    let bytes = path.as_os_str().as_bytes();
    let mut address: libc::sockaddr_un = unsafe { std::mem::zeroed() };
    if bytes.len() >= address.sun_path.len() || bytes.contains(&0) {
        bail!("socket path exceeds bound");
    }
    address.sun_family = libc::AF_UNIX as _;
    for (slot, byte) in address.sun_path.iter_mut().zip(bytes) {
        *slot = *byte as _;
    }
    let raw = unsafe { libc::socket(libc::AF_UNIX, libc::SOCK_STREAM, 0) };
    if raw < 0 {
        return Err(std::io::Error::last_os_error().into());
    }
    let socket = unsafe { OwnedFd::from_raw_fd(raw) };
    if unsafe { libc::fcntl(socket.as_raw_fd(), libc::F_SETFL, libc::O_NONBLOCK) } < 0
        || unsafe { libc::fcntl(socket.as_raw_fd(), libc::F_SETFD, libc::FD_CLOEXEC) } < 0
    {
        return Err(std::io::Error::last_os_error().into());
    }
    let result = unsafe {
        libc::connect(
            socket.as_raw_fd(),
            &address as *const _ as *const libc::sockaddr,
            std::mem::size_of_val(&address) as _,
        )
    };
    if result == 0 || std::io::Error::last_os_error().raw_os_error() != Some(libc::ECONNREFUSED) {
        bail!("existing socket is live or cannot be proven stale");
    }
    let after = fs::symlink_metadata(path)?;
    if !after.file_type().is_socket() || before.dev() != after.dev() || before.ino() != after.ino()
    {
        bail!("socket changed during recovery");
    }
    fs::remove_file(path)?;
    Ok(())
}

struct SocketLease {
    path: PathBuf,
    device: u64,
    inode: u64,
}
impl Drop for SocketLease {
    fn drop(&mut self) {
        if fs::symlink_metadata(&self.path).is_ok_and(|m| {
            m.file_type().is_socket() && m.dev() == self.device && m.ino() == self.inode
        }) {
            let _ = fs::remove_file(&self.path);
        }
    }
}

fn transfer(
    stream: &mut UnixStream,
    bytes: &mut [u8],
    writing: bool,
    deadline: Instant,
) -> Result<()> {
    let mut offset = 0;
    while offset < bytes.len() {
        if crate::controller::stopped() || Instant::now() >= deadline {
            bail!("client deadline or cancellation");
        }
        let result = if writing {
            stream.write(&bytes[offset..])
        } else {
            stream.read(&mut bytes[offset..])
        };
        match result {
            Ok(0) => bail!("client disconnected"),
            Ok(size) => offset += size,
            Err(error) if error.kind() == std::io::ErrorKind::WouldBlock => {
                thread::sleep(Duration::from_millis(5))
            }
            Err(error) if error.kind() == std::io::ErrorKind::Interrupted => (),
            Err(error) => return Err(error.into()),
        }
    }
    Ok(())
}

pub fn serve(auth: PathBuf, run_directory: PathBuf, policy: Value, recover: bool, parent: Option<u32>, budget_directory: Option<PathBuf>) -> Result<()> {
    if let Some(parent) = parent {
        if parent <= 1 || unsafe { libc::getppid() } as u32 != parent {
            bail!("broker parent is no longer present");
        }
        // A kernel parent relationship, not a PID existence check: PID reuse
        // cannot attach an orphan broker to an unrelated replacement process.
        thread::spawn(move || loop {
            if unsafe { libc::getppid() } as u32 != parent {
                crate::controller::stop_handler(0);
                thread::sleep(Duration::from_secs(5));
                // An in-flight provider call may not observe STOP immediately.
                // Its durable broker intent remains unknown, never replayed.
                std::process::exit(1);
            }
            thread::sleep(Duration::from_millis(100));
        });
    }
    let auth = auth.canonicalize()?;
    let run = Store::open(&run_directory)?;
    let run_directory = run_directory.canonicalize()?;
    if auth.starts_with(&run_directory) || run_directory.starts_with(&auth) {
        bail!("auth and run directories must be separate");
    }
    let timeout = policy["timeout"].as_u64().context("timeout missing")?;
    let total_timeout = inference::total_timeout(&policy)?;
    let (budget_store,_transport_store)=if let Some(directory)=budget_directory {
        let budget=Store::open(&directory)?;
        let directory=directory.canonicalize()?;
        if directory.starts_with(&auth) || auth.starts_with(&directory)
            || directory.starts_with(&run_directory) || run_directory.starts_with(&directory) {
            bail!("auth, transport and budget directories must be separate");
        }
        (budget,Some(run))
    } else {(run,None)};
    // One pool per broker keeps provider HTTP connections across Unix requests.
    // Credentials remain request-local in HttpProvider and are never held by the pool.
    let agent = super::idle_transport::agent_with_total(timeout, total_timeout);
    let computer_agent = policy["computer_model"].is_string().then(|| {
        let seconds = policy["computer_timeout"].as_u64().unwrap_or(300);
        super::idle_transport::agent_with_total(seconds, total_timeout.min(seconds))
    });
    let broker = Broker::new(budget_store, auth, policy, HttpProvider::with_agent(timeout, total_timeout, agent.clone()))?;
    let path = run_directory.join("inference.sock");
    // The run Store holds the exclusive lock before any recovery inspection.
    if fs::symlink_metadata(&path).is_ok() {
        if !recover {
            bail!("broker socket path already exists");
        }
        recover_socket(&path)?;
    }
    let mask = unsafe { libc::umask(0o077) };
    let bound = UnixListener::bind(&path);
    unsafe {
        libc::umask(mask);
    }
    let listener = bound?;
    let metadata = fs::symlink_metadata(&path)?;
    let _lease = SocketLease {
        path: path.clone(),
        device: metadata.dev(),
        inode: metadata.ino(),
    };
    fs::set_permissions(&path, fs::Permissions::from_mode(0o600))?;
    listener.set_nonblocking(true)?;
    crate::controller::install_stop_handlers()?;
    println!("Native inference broker ready");
    std::io::stdout().flush()?;
    let (ledger, _) = broker.into_parts();
    let profile = ledger.profile();
    let ledger = Arc::new(Mutex::new(ledger));
    let mut workers: Vec<thread::JoinHandle<()>> = Vec::new();
    while !crate::controller::stopped() {
        workers.retain(|worker| !worker.is_finished());
        let (mut client, _) = match listener.accept() {
            Ok(value) => value,
            Err(error) if error.kind() == std::io::ErrorKind::WouldBlock => {
                thread::sleep(Duration::from_millis(20));
                continue;
            }
            Err(error) if error.kind() == std::io::ErrorKind::Interrupted => continue,
            Err(error) => return Err(error.into()),
        };
        if workers.len() >= CONCURRENCY {
            // Answered rather than queued, so a client can back off instead of waiting blind.
            let mut busy = inference::failure("transient", "broker has too many requests in flight");
            busy["error"]["retryable"] = json!(true);
            let _ = client.set_nonblocking(true);
            respond(&mut client, &busy);
            continue;
        }
        let (ledger, profile, agent) = (ledger.clone(), profile.clone(), agent.clone());
        let computer_agent = computer_agent.clone();
        workers.push(thread::spawn(move || serve_one(client, &ledger, &profile, timeout, total_timeout, agent, computer_agent)));
    }
    for worker in workers {
        let _ = worker.join();
    }
    super::anthropic::end_sessions();
    eprintln!("Native broker stopped: {}", lock(&ledger).budget());

    Ok(())
}

/// Requests in flight at once. Each holds a thread and a provider connection.
const CONCURRENCY: usize = 64;

fn lock(ledger: &Mutex<Ledger>) -> MutexGuard<'_, Ledger> {
    ledger.lock().unwrap_or_else(|poisoned| poisoned.into_inner())
}

fn write_frame(client: &mut UnixStream, response: &Value) -> Result<()> {
    let mut data = serde_json::to_vec(response).unwrap_or_default();
    if data.len() > LIMIT {
        data = serde_json::to_vec(&inference::failure("broker", "response exceeds bound")).unwrap_or_default();
    }
    let deadline = Instant::now() + Duration::from_secs(5);
    transfer(client, &mut (data.len() as u32).to_be_bytes(), true, deadline)?;
    transfer(client, &mut data, true, deadline)
}

fn respond(client: &mut UnixStream, response: &Value) {
    let _ = write_frame(client, response);
}

// Keep possible credential prefixes until they either match a protected value
// or prove safe. A credential split across provider chunks never reaches a worker.
struct PreviewGuard<'a> { pending: String, secrets: &'a [String] }
impl PreviewGuard<'_> {
    fn feed(&mut self, delta: &str) -> String {
        let mut safe = String::new();
        for ch in delta.chars() {
            self.pending.push(ch);
            while !self.pending.is_empty() {
                if let Some(secret) = self.secrets.iter().find(|secret| !secret.is_empty() && self.pending.starts_with(secret.as_str())) {
                    self.pending.drain(..secret.len());
                    safe.push_str("[redacted]");
                } else if self.secrets.iter().any(|secret| secret.starts_with(&self.pending)) {
                    break;
                } else {
                    safe.push(self.pending.remove(0));
                }
            }
        }
        safe
    }
}

/// One connection, one request. The ledger is held for admission and settlement only.
fn serve_one(client: UnixStream, ledger: &Mutex<Ledger>, profile: &str, timeout: u64, total_timeout: u64, agent: ureq::Agent, computer_agent: Option<ureq::Agent>) {
    serve_one_with_provider(client,ledger,|computer| {
        let agent = if computer { computer_agent.unwrap_or(agent) } else { agent };
        let mut provider=HttpProvider::with_agent(timeout, total_timeout, agent);provider.set_profile(profile);provider
    });
}

fn serve_one_with_provider<P:Provider>(mut client:UnixStream,ledger:&Mutex<Ledger>,provider:impl FnOnce(bool)->P) {
    let result = (|| -> Result<Value> {
        client.set_nonblocking(true)?;
        let deadline = Instant::now() + Duration::from_secs(5);
        let mut prefix = [0u8; 4];
        transfer(&mut client, &mut prefix, false, deadline)?;
        let size = u32::from_be_bytes(prefix) as usize;
        if size > super::stream::REQUEST_LIMIT {
            bail!("request frame exceeds bound");
        }
        let mut body = vec![0u8; size];
        transfer(&mut client, &mut body, false, deadline)?;
        let request = crate::controller::json::parse_bounded(&body,super::stream::REQUEST_LIMIT)?;
        if size>super::stream::LIMIT && request["hrns_control"]!="computer" {bail!("JSON exceeds limit");}
        if request == json!({"hrns_control":"budget_status"}) {
            return Ok(lock(ledger).budget_status());
        }
        #[cfg(all(feature = "full", target_os = "macos"))]
        if request["hrns_control"] == "desktop_warm" {
            use std::os::fd::AsRawFd;
            let mut pid = 0i32;
            let mut len = size_of::<i32>() as libc::socklen_t;
            let peer = unsafe {libc::getsockopt(client.as_raw_fd(),libc::SOL_LOCAL,libc::LOCAL_PEERPID,
                (&mut pid as *mut i32).cast(), &mut len)};
            if peer != 0 || pid <= 1 || pid != unsafe {libc::getppid()}
                || request["prefix"] != include_str!("../../lua/desktop_plan.txt") {
                bail!("invalid desktop warm request")
            }
            let model = request["model"].as_str().context("missing desktop model")?;
            let endpoint = lock(ledger).warm_endpoint(model);
            if let Some(endpoint) = endpoint {provider(false).warm(endpoint);}
            return Ok(json!({"status":"attempted"}));
        }
        if request["hrns_control"] == "designer" {
            let body = super::gemini::body(&request)?;
            let grant = lock(ledger).reserve_designer();
            return match grant {
                Ok((model,auth,timeout)) => super::gemini::complete(&model,&auth,timeout,body),
                Err(reason) => Ok(json!({"status":"refused","reason":reason.to_string()})),
            };
        }
        // A worker may shorten this one exchange only. Strip the transport
        // hint before validating, persisting or forwarding the model body.
        #[cfg(feature = "full")]
        let mut request = request;
        #[cfg(feature = "full")]
        let desktop_deadline = request.as_object_mut()
            .and_then(|obj| obj.remove("_hrns_desktop_timeout_ms"))
            .map(|v| v.as_u64().filter(|ms| (1..=1_800_000).contains(ms))
                .map(|ms| Instant::now() + Duration::from_millis(ms))
                .context("invalid desktop timeout")).transpose()?;
        let computer = request["hrns_control"] == "computer";
        let desktop = cfg!(feature="full") && request["hrns_control"]=="desktop_plan";
        let preview = desktop || request["hrns_control"] == "preview";
        let channel = if desktop {"desktop_delta"} else {"preview"};
        let mut request = if preview {
            request.get("request").filter(|value| value.is_object())
                .cloned().ok_or_else(|| crate::err!("invalid preview request"))?
        } else { request };
        if desktop {
            if request.get("tools").is_some() || request["input"].as_array().is_none_or(|v|v.len()!=2)
                || request["input"][0]["role"]!="developer" || request["input"][1]["role"]!="user" {
                bail!("invalid desktop plan request")
            }
            let grammar=request["input"][0]["content"].as_str().context("expected desktop instruction")?;
            request["input"][0]["content"]=json!(format!("{}{}", include_str!("../../lua/desktop_plan.txt"), grammar));
        }
        let mut provider=provider(computer);
        #[cfg(feature = "full")]
        if let Some(end) = desktop_deadline {
            provider.desktop_deadline(end);
        }
        #[cfg(feature = "full")]
        if !preview && request["hrns_control"] == "decide" {
            return inference::decision::dispatch(ledger, &provider, request);
        }
        let admission = if computer {lock(ledger).admit_computer(&mut provider,request)?}
            else {lock(ledger).admit(&mut provider,request)?};
        let ticket = match admission {
            Admission::Reply(reply) => return if computer {super::computer::project(reply)} else {Ok(reply)},
            Admission::Go(ticket) => ticket,
        };
        let outcome = if preview {
            let mut guard=PreviewGuard {pending:String::new(),secrets:&ticket.secrets};
            let mut disconnected=false;
            provider.complete_with_preview(&ticket.key,&ticket.body,&mut |delta| {
                let safe=guard.feed(delta);
                if desktop && safe.contains("[redacted]") {disconnected=true;}
                if disconnected {return;}
                let mut start=0;
                for (end,_) in safe.char_indices().filter(|(end,_)|*end>0) {
                    if end-start<4096 {continue;}
                    if write_frame(&mut client,&json!({"hrns_control":channel,"delta":&safe[start..end]})).is_err() {
                        disconnected=true;return;
                    }
                    start=end;
                }
                if start<safe.len() && write_frame(&mut client,&json!({"hrns_control":channel,"delta":&safe[start..]})).is_err() {
                    disconnected=true;
                }
            })
        } else {provider.complete(&ticket.key, &ticket.body)};
        let mut ledger=lock(ledger);
        let mut response=ledger.settle(&provider, ticket, outcome)?;
        // The worker can use this settled snapshot for its repeated Lua budget
        // reads. Admission remains authoritative in this broker.
        if computer {return super::computer::project(response);}
        response["_hrns_budget_status"]=ledger.budget_status();
        Ok(response)
    })();
    let response = result.unwrap_or_else(|_| inference::failure("broker", "broker rejected or failed request; not retried"));
    respond(&mut client, &response);
}

#[cfg(test)]
fn dispatch<P:inference::Provider>(broker:&mut Broker<P>,request:Value) -> Result<Value> {
    if request==json!({"hrns_control":"budget_status"}) {
        Ok(broker.budget_status())
    } else {
        broker.complete(request)
    }
}

pub type Options = (PathBuf, PathBuf, Value, bool, Option<u32>, Option<PathBuf>);
pub fn options(mut args: impl Iterator<Item = String>) -> Result<Options> {
    let mut values = std::collections::BTreeMap::new();
    let mut recover = false;
    while let Some(key) = args.next() {
        if key=="--usage-probe-once" {
            if values.insert(key,"true".to_owned()).is_some() {bail!("duplicate usage probe option");}
            continue;
        }
        if key == "--recover-stale-socket" {
            if recover {
                bail!("duplicate recovery option");
            }
            recover = true;
            continue;
        }
        if !matches!(
            key.as_str(),
            "--auth-dir"
                | "--run-dir"
                | "--budget-dir"
                | "--model"
                | "--models"
                | "--decision"
                | "--efforts"
                | "--effort"
                | "--verbosity"
                | "--computer-model" | "--computer-max-requests" | "--computer-connection" | "--computer-timeout"
                | "--designer-model"
                | "--designer-max-requests"
                | "--max-requests"
                | "--max-tokens"
                | "--max-output-tokens"
                | "--input-token-bound"
                | "--anthropic-thinking"
                | "--timeout"
                | "--total-timeout"
                | "--parent-pid"
                | "--request-profile"
                | "--messages-beta"
                | "--messages-browser-access"
                | "--reasoning-summary"
        ) || values.contains_key(&key)
        {
            bail!("unknown or duplicate broker option");
        }
        values.insert(key, args.next().context("broker option value missing")?);
    }
    let auth = match values.remove("--auth-dir") {
        Some(path) => PathBuf::from(path),
        None => PathBuf::from(std::env::var_os("HOME").context("HOME or auth directory required")?)
            .join(".local/share/hrns-control/auth"),
    };
    let run = PathBuf::from(
        values
            .remove("--run-dir")
            .context("run directory required")?,
    );
    let model = values.remove("--model").context("default model required")?;
    let effort = values.remove("--effort").unwrap_or_else(|| crate::effort::DEFAULT.into());
    let verbosity = values.remove("--verbosity");
    let requests = values
        .remove("--max-requests")
        .unwrap_or_else(|| "8".into())
        .parse()?;
    let tokens = values
        .remove("--max-tokens")
        .unwrap_or_else(|| "8000".into())
        .parse()?;
    let output_tokens: u64 = values.remove("--max-output-tokens")
        .unwrap_or_else(|| "32768".into()).parse()?;
    if !(16..=32_768).contains(&output_tokens) {
        bail!("broker output token limit must be 16..32768");
    }
    let timeout = values
        .remove("--timeout")
        .unwrap_or_else(|| "60".into())
        .parse()?;
    let mut policy = inference::policy(
        &model,
        &effort,
        verbosity.as_deref(),
        requests,
        tokens,
        timeout,
    )?;
    if let Some(value) = values.remove("--total-timeout") {
        policy["total_timeout"] = json!(value.parse::<u64>()?);
        inference::total_timeout(&policy)?;
    }
    if let Some(model)=values.remove("--computer-model") {
        if !cfg!(feature="full") {bail!("computer use requires Full");}
        if model.is_empty() || model.len()>128 || !model.bytes().all(|b| b.is_ascii_alphanumeric() || b"-_.".contains(&b)) {bail!("invalid computer model");}
        if let Some(selection)=values.remove("--computer-connection") {
            if selection!="registered" {bail!("invalid computer connection selection");}
            let home=PathBuf::from(std::env::var_os("HOME").context("HOME required for registered connections")?);
            let accounts=super::connections::accounts(&home)?;
            let mut accounts=accounts.iter().filter(|a|a.provider=="chatgpt" && !a.reauthentication_required);
            match (accounts.next(),accounts.next()) {
                (Some(account),None)=>policy["computer_auth_dir"]=json!(super::connections::for_id(&home,&account.id)?),
                _=>policy["computer_connection_unavailable"]=json!(true),
            }
        }
        let seconds = values.remove("--computer-timeout").unwrap_or_else(|| "300".into()).parse::<u64>()?;
        if !(30..=1800).contains(&seconds) { bail!("computer timeout must be 30..1800 seconds"); }
        if seconds != 300 { policy["computer_timeout"] = json!(seconds); }
        policy["computer_model"]=json!(model);
        policy["computer_max_requests"]=json!(values.remove("--computer-max-requests").unwrap_or_else(||"120".into()).parse::<u64>()?);
    }
    if values.contains_key("--computer-timeout") {bail!("computer timeout requires --computer-model");}
    if values.contains_key("--computer-connection") {bail!("computer connection requires --computer-model");}
    if values.contains_key("--computer-max-requests") {bail!("computer request budget requires --computer-model");}
    if let Some(model)=values.remove("--designer-model") {
        if model.is_empty() || model.len()>128 || !model.bytes().all(|b| b.is_ascii_alphanumeric() || b"-_.".contains(&b)) {bail!("invalid designer model");}
        policy["designer_model"]=json!(model);
        policy["designer_max_requests"]=json!(values.remove("--designer-max-requests").unwrap_or_else(||"8".into()).parse::<u64>()?);
    }
    if values.contains_key("--designer-max-requests") {bail!("designer request budget requires --designer-model");}
    policy["max_output_tokens"] = json!(output_tokens);
    if values.remove("--usage-probe-once").is_some() {policy["usage_probe_once"]=json!(true);}
    if let Some(summary) = values.remove("--reasoning-summary") {
        if summary != "auto" { bail!("reasoning summary must be auto"); }
        policy["reasoning_summary"] = json!(summary);
    }
    #[cfg(feature = "full")]
    if let Some(grant) = values.remove("--decision") {
        inference::decision::grant(&mut policy, super::json::parse(grant.as_bytes())?)?;
    }
    #[cfg(not(feature = "full"))]
    if values.contains_key("--decision") { bail!("brokered decisions require Full"); }
    if let Some(models) = values.remove("--models") {
        inference::grant_models(&mut policy, crate::controller::json::parse(models.as_bytes())?)?;
    }
    if let Some(efforts) = values.remove("--efforts") {
        inference::grant_efforts(&mut policy, crate::controller::json::parse(efforts.as_bytes())?)?;
    }
    if let Some(profile)=values.remove("--request-profile") {
        crate::controller::profiles::select(&mut policy,&profile)?;
    }
    if let Some(bound) = values.remove("--input-token-bound") {
        inference::grant_input_bound(&mut policy, bound.parse()?)?;
    }
    if let Some(mode) = values.remove("--anthropic-thinking") {
        inference::grant_thinking(&mut policy, &mode)?;
    }
    if let Some(beta)=values.remove("--messages-beta") {
        if !super::messages::selected(&policy) {bail!("messages beta requires native Messages profile");}
        policy["messages_beta"]=json!(beta);
    }
    if let Some(browser)=values.remove("--messages-browser-access") {
        if !super::messages::selected(&policy) || browser!="true" {bail!("native browser header requires explicit true and Messages profile");}
        policy["messages_browser_access"]=json!(true);
    }
    let parent = values.remove("--parent-pid").map(|v| v.parse()).transpose()?;
    let budget_directory=values.remove("--budget-dir").map(PathBuf::from);
    Ok((auth, run, policy, recover, parent, budget_directory))
}

#[cfg(test)]
mod budget_status_tests {
    use super::*;
    use std::sync::atomic::{AtomicUsize,Ordering};

    #[test]
    fn preview_guard_never_releases_split_credentials() {
        let secrets=vec!["sensitive-key".to_owned(),"雪の鍵".to_owned()];
        let mut guard=PreviewGuard{pending:String::new(),secrets:&secrets};
        let shown=["hello sen","sitive-","key and 雪","の鍵 done"]
            .into_iter().map(|part|guard.feed(part)).collect::<String>();
        assert_eq!(shown,"hello [redacted] and [redacted] done");
        assert!(!shown.contains("sensitive-key"));
        assert!(!shown.contains("雪の鍵"));
    }

    #[test]
    fn thinking_option_is_explicit_and_single_native_model_only() {
        let base = ["--run-dir", "/tmp/not-started", "--model", "claude-fixture"];
        for mode in ["adaptive", "disabled"] {
            let (_,_,policy,_,_,_) = options(base.into_iter().chain(["--anthropic-thinking", mode]).map(str::to_owned)).unwrap();
            assert_eq!(policy["anthropic_thinking"], mode);
        }
        for mode in ["enabled", "auto", "", "true"] {
            assert!(options(base.into_iter().chain(["--anthropic-thinking",mode]).map(str::to_owned)).is_err());
        }
        for extra in [vec!["--model","fixture"], vec!["--models","[\"claude-other\"]"], vec!["--request-profile","opencode-mcp-v2"]] {
            assert!(options(base.into_iter().chain(["--anthropic-thinking","adaptive"]).chain(extra).map(str::to_owned)).is_err());
        }
    }

    #[test]
    fn registered_input_bound_is_explicit_and_excludes_unbounded_client_routes() {
        let base = ["--run-dir", "/tmp/not-started", "--model", "claude-fixture", "--max-tokens", "200"];
        let selected = base.into_iter().chain(["--input-token-bound", "64"]);
        let (_,_,policy,_,_,_) = options(selected.map(str::to_owned)).unwrap();
        assert_eq!(policy["input_token_bound"], 64);
        for value in ["0", "201", "-1", "true"] {
            assert!(options(base.into_iter().chain(["--input-token-bound", value]).map(str::to_owned)).is_err());
        }
        for extra in [vec!["--model","fixture"], vec!["--models","[\"claude-other\"]"],
            vec!["--request-profile","opencode-mcp-v2"], vec!["--input-token-bound","64"]] {
            assert!(options(base.into_iter().chain(["--input-token-bound","64"]).chain(extra).map(str::to_owned)).is_err());
        }
    }

    #[test]
    fn effort_allowances_require_an_explicit_parent_option() {
        let base=["--run-dir","/tmp/not-started","--model","fixture"];
        let (_,_,default,_,_,_)=options(base.into_iter().map(str::to_owned)).unwrap();
        assert!(default.get("efforts").is_none());
        let selected=base.into_iter().chain(["--efforts","[\"high\"]"]);
        let (_,_,policy,_,_,_)=options(selected.map(str::to_owned)).unwrap();
        assert_eq!(policy["effort"],"low");assert_eq!(policy["efforts"],json!(["high"]));
        for value in ["null","[3]","[\"bad effort\"]"] {
            assert!(options(base.into_iter().chain(["--efforts",value]).map(str::to_owned)).is_err());
        }
    }

    #[test]
    fn reasoning_summary_is_an_explicit_frozen_policy_option() {
        let args = ["--run-dir", "/tmp/not-started", "--model", "fixture", "--reasoning-summary", "auto"];
        let (_, _, policy, _, _, _) = options(args.into_iter().map(str::to_owned)).unwrap();
        assert_eq!(policy["reasoning_summary"], "auto");
        let bad = ["--run-dir", "/tmp/not-started", "--model", "fixture", "--reasoning-summary", "detailed"];
        assert!(options(bad.into_iter().map(str::to_owned)).is_err());
    }

    #[cfg(feature = "full")]
    #[test]
    fn computer_timeout_is_independent_and_preserves_default_broker_policy() {
        let base = ["--run-dir", "/tmp/run", "--model", "gpt-5", "--computer-model", "gpt-5"];
        let policy = |seconds| options(base.into_iter().chain(["--computer-timeout", seconds]).map(str::to_owned));
        let (_, _, default, _, _, _) = options(base.into_iter().map(str::to_owned)).unwrap();
        let (_, _, explicit_default, _, _, _) = policy("300").unwrap();
        let (_, _, maximum, _, _, _) = policy("1800").unwrap();
        assert_eq!(explicit_default, default);
        assert_eq!(default["timeout"], 60);
        assert_eq!(maximum["computer_timeout"], 1800);
        assert!(policy("29").is_err());
        assert!(policy("1801").is_err());
    }

    #[test]
    fn total_timeout_is_explicit_and_bounded_without_changing_default_policy() {
        let base = ["--run-dir", "/tmp/not-started", "--model", "fixture"];
        let (_, _, default, _, _, _) = options(base.into_iter().map(str::to_owned)).unwrap();
        assert!(default.get("total_timeout").is_none());
        assert_eq!(inference::total_timeout(&default).unwrap(), 1800);
        let (_, _, selected, _, _, _) = options(base.into_iter()
            .chain(["--total-timeout", "1200"]).map(str::to_owned)).unwrap();
        assert_eq!(inference::total_timeout(&selected).unwrap(), 1200);
        for value in ["0", "1801", "-1", "abc"] {
            assert!(options(base.into_iter().chain(["--total-timeout", value])
                .map(str::to_owned)).is_err());
        }
    }

    #[test]
    fn native_budget_query_does_not_spend_model_requests() {
        static NEXT:AtomicUsize=AtomicUsize::new(0);
        let directory=std::env::temp_dir().join(format!("hrns-control-budget-{}-{}",
            std::process::id(),NEXT.fetch_add(1,Ordering::Relaxed)));
        std::fs::create_dir(&directory).unwrap();
        let run=Store::open(&directory.join("run")).unwrap();
        let policy=inference::policy("gpt-6-luna","low",None,8,10000,10).unwrap();
        let mut broker=Broker::new(run,directory.join("auth"),policy,HttpProvider::new(10)).unwrap();
        let response=dispatch(&mut broker,json!({"hrns_control":"budget_status"})).unwrap();
        assert_eq!(response["requests_remaining"],8);
        assert_eq!(response["token_threshold_remaining"],10000);
        assert_eq!(broker.budget()["requests"],0);
        drop(broker);
        std::fs::remove_dir_all(directory).unwrap();
    }
}

#[cfg(all(test,feature="full"))]
#[path="server/full_scope_tests.rs"]
mod full_scope_tests;

#[cfg(all(test, feature = "full"))]
mod decision_tests;
