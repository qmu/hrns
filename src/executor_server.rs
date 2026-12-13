//! Parent-owned Unix command service for clients that cannot own Docker directly.
//! Commands use the same native Docker journal, isolation and cleanup as Full.
use crate::{confined::Confined, error::{Context, Result}, workspace::Workspace};
use serde_json::{Value, json};
use std::{cell::Cell, fs, io, os::{fd::AsRawFd, unix::{fs::{FileTypeExt, MetadataExt, PermissionsExt}, net::{UnixListener, UnixStream}}},
    path::PathBuf, sync::{Arc, atomic::{AtomicBool, Ordering}}, thread, time::{Duration, Instant}};

mod receipts;
use receipts::Recorder;

const LIMIT: usize = 1024 * 1024;

struct SocketPath(PathBuf);
impl Drop for SocketPath {
    fn drop(&mut self) { let _ = fs::remove_file(&self.0); }
}

struct Checkpoint {
    nonce: Option<String>,
    used: bool,
    released: bool,
    directory: Confined,
    wall: u64,
}

impl Checkpoint {
    fn handle(&mut self, argv: &[String], stream: &UnixStream) -> Result<Option<Value>> {
        if argv[0]!="__hrns_eval_checkpoint__" {return Ok(None)}
        let nonce=self.nonce.as_ref().context("evaluation checkpoint is disabled")?;
        if argv.len()!=2 || argv[1]!=*nonce {bail!("invalid evaluation checkpoint capability");}
        if !self.used {
            self.directory.write_private("checkpoint.json",br#"{"reached":true,"released":false}"#)?;
            self.used=true;
            let until=Instant::now()+Duration::from_secs(self.wall+5);
            while !crate::CANCELLED.load(Ordering::Relaxed) && !disconnected(stream) && Instant::now()<until {
                thread::sleep(Duration::from_millis(10));
            }
            self.directory.write_private("checkpoint.json",br#"{"reached":true,"released":true}"#)?;
            self.released=true;
        }
        if !self.released {bail!("evaluation checkpoint release was not recorded");}
        Ok(Some(json!({"exit_code":0,"stdout":"","stderr":"","truncated":false,
            "timed_out":false,"cleanup_confirmed":true})))
    }
}

fn request(value:&Value) -> Result<(Vec<String>,u64,usize,bool)> {
    let fields=value.as_object().context("executor request must be an object")?;
    if !(3..=4).contains(&fields.len()) || fields.keys().any(|key| !matches!(key.as_str(),"argv"|"timeout_secs"|"output_limit"|"stream"))
        || value.get("stream").is_some_and(|flag|!flag.is_boolean()) {
        bail!("unsupported executor fields");
    }
    let argv=value["argv"].as_array().context("invalid executor arguments")?;
    if argv.is_empty() || argv.len()>128 || argv.iter().any(|arg|arg.as_str().is_none_or(|s|s.contains('\0')))
        || argv.iter().map(|arg|arg.as_str().unwrap().len()).sum::<usize>()>32768 {
        bail!("invalid executor arguments");
    }
    let timeout=value["timeout_secs"].as_u64().filter(|n|(1..=3600).contains(n)).context("invalid executor timeout")?;
    let output=value["output_limit"].as_u64().filter(|n|(1..=LIMIT as u64).contains(n)).context("invalid executor output limit")? as usize;
    Ok((argv.iter().map(|arg|arg.as_str().unwrap().to_owned()).collect(),timeout,output,value["stream"]==true))
}

fn private_diagnostic(error:&dyn std::fmt::Display) {
    use std::sync::atomic::{AtomicUsize,Ordering};
    static COUNT:AtomicUsize=AtomicUsize::new(0);
    if COUNT.fetch_update(Ordering::Relaxed,Ordering::Relaxed,|count|
        (count<32).then_some(count+1)).is_err() {return;}
    let mut detail=error.to_string();
    if detail.len()>2048 {
        let mut end=2048;while !detail.is_char_boundary(end) {end-=1;}
        detail.truncate(end);
    }
    eprintln!("Executor failure: {detail}");
}

fn write_frame(stream:&mut UnixStream,value:&Value) -> Result<()> {
    let payload=serde_json::to_vec(value)?;
    if payload.len()>LIMIT {bail!("executor response exceeds limit");}
    let mut frame=(payload.len() as u32).to_be_bytes().to_vec();frame.extend(payload);
    Ok(crate::unix_transport::write_all(stream,&frame,&crate::CANCELLED,Instant::now()+Duration::from_secs(5))?)
}

fn hex_bytes(bytes:&[u8]) -> String {
    const HEX:&[u8;16]=b"0123456789abcdef";
    let mut result=String::with_capacity(bytes.len()*2);
    for byte in bytes {result.push(HEX[(byte>>4) as usize] as char);result.push(HEX[(byte&15) as usize] as char);}
    result
}

fn disconnected(stream:&UnixStream) -> bool {
    let mut byte=0u8;
    let result=unsafe {libc::recv(stream.as_raw_fd(),(&mut byte as *mut u8).cast(),1,libc::MSG_PEEK|libc::MSG_DONTWAIT)};
    if result==0 {return true;}
    if result>0 {return true;} // exactly one request per connection
    !matches!(io::Error::last_os_error().kind(),io::ErrorKind::WouldBlock|io::ErrorKind::Interrupted)
}

fn serve_one(stream:&mut UnixStream,config:&Value,image:&str,workspace:&Workspace,
             journal:&crate::execution_journal::Journal,checkpoint:&mut Checkpoint,recorder:&mut Option<Recorder>) -> Result<()> {
    stream.set_nonblocking(true)?;
    let deadline=Instant::now()+Duration::from_secs(5);
    let mut prefix=[0u8;4];
    crate::unix_transport::read_exact(stream,&mut prefix,&crate::CANCELLED,deadline)?;
    let size=u32::from_be_bytes(prefix) as usize;
    if size==0 || size>LIMIT {bail!("executor frame exceeds limit");}
    let mut bytes=vec![0u8;size];
    crate::unix_transport::read_exact(stream,&mut bytes,&crate::CANCELLED,deadline)?;
    let body=crate::controller::json::parse(&bytes)?;
    let (argv,timeout,limit,streaming)=request(&body)?;
    let attempt=if let Some(recorder)=recorder {
        recorder.begin(&body,&json!({"timeout_secs":timeout.min(workspace.timeout_secs),"output_limit":limit.min(65536),
            "image":image,"memory_mib":config["memory_mib"],"workspace_quota":config.get("workspace_quota")}))?
    } else {None};
    let done=Arc::new(AtomicBool::new(false));
    let monitor=if argv[0]=="__hrns_eval_checkpoint__" {None} else {
        let watcher=stream.try_clone()?;
        let stop=done.clone();
        Some(thread::spawn(move || {
            while !stop.load(Ordering::Relaxed) {
                if disconnected(&watcher) {crate::CANCELLED.store(true,Ordering::Relaxed);break;}
                thread::sleep(Duration::from_millis(20));
            }
        }))
    };
    let result=match checkpoint.handle(&argv,stream) {
        Ok(Some(value))=>Ok(value),
        Ok(None)=>if streaming {
            crate::docker_executor::execute_with_output(config,image,workspace,argv,timeout.min(workspace.timeout_secs),
                limit.min(65536),journal,&mut |channel,bytes| {
                    write_frame(stream,&json!({"type":"output","stream":channel,
                        "bytes_hex":hex_bytes(bytes)}))
                })
        } else {
            crate::docker_executor::execute(config,image,workspace,argv,timeout.min(workspace.timeout_secs),
                limit.min(65536),journal)
        },
        Err(error)=>Err(error),
    };
    done.store(true,Ordering::Relaxed);
    if let Some(monitor)=monitor {monitor.join().map_err(|_|crate::err!("executor disconnect watcher failed"))?;}
    if recorder.is_none() && disconnected(stream) {bail!("executor client disconnected or sent extra data");}
    let response=result.unwrap_or_else(|error| {
        private_diagnostic(&error);
        json!({"error":"executor rejected or failed the request"})
    });
    if let (Some(recorder),Some(attempt))=(recorder,attempt) {recorder.finish(attempt,&response)?;}
    if disconnected(stream) {bail!("executor client disconnected or sent extra data");}
    if streaming {write_frame(stream,&json!({"type":"result","result":response}))?;}
    else {write_frame(stream,&response)?;}
    Ok(())
}

pub fn run(values:impl Iterator<Item=String>) -> Result<()> {
    let mut socket=None;let mut root=None;let mut docker=None;let mut image=None;let mut wall=20u64;let mut wall_seen=false;
    let mut memory=512u64;let mut memory_seen=false;let mut checkpoint_nonce=None;
    let mut quota_mib=None;let mut quota_inodes=None;let mut record_dir=None;let mut record_limit=None;
    let mut args=values;
    while let Some(flag)=args.next() {
        match flag.as_str() {
            "--socket" if socket.is_none()=>socket=Some(PathBuf::from(args.next().context("socket path missing")?)),
            "--root" if root.is_none()=>root=Some(PathBuf::from(args.next().context("workspace path missing")?)),
            "--docker" if docker.is_none()=>docker=Some(PathBuf::from(args.next().context("Docker path missing")?)),
            "--image" if image.is_none()=>image=args.next(),
            "--wall" if !wall_seen=>{wall=args.next().context("wall limit missing")?.parse()?;wall_seen=true;},
            "--memory-mib" if !memory_seen=>{memory=args.next().context("memory limit missing")?.parse()?;memory_seen=true;},
            "--workspace-quota-mib" if quota_mib.is_none()=>quota_mib=Some(args.next().context("workspace quota size missing")?.parse::<u64>()?),
            "--workspace-quota-inodes" if quota_inodes.is_none()=>quota_inodes=Some(args.next().context("workspace inode limit missing")?.parse::<u64>()?),
            "--record-dir" if record_dir.is_none()=>record_dir=Some(PathBuf::from(args.next().context("record directory missing")?)),
            "--record-limit" if record_limit.is_none()=>record_limit=Some(args.next().context("record limit missing")?.parse::<u64>()?),
            "--checkpoint-nonce" if checkpoint_nonce.is_none()=>checkpoint_nonce=Some(args.next().context("checkpoint nonce missing")?),
            _=>bail!("unsupported executor-serve option"),
        }
    }
    let root=root.context("--root required")?.canonicalize()?;
    crate::task_roots::check(&root)?;
    let docker=docker.context("--docker required")?.canonicalize()?;
    if docker.starts_with(&root) || !docker.is_file() {bail!("Docker executable outside workspace required");}
    let image=image.context("--image required")?;
    if !image.starts_with("sha256:") || image.len()!=71 || !image[7..].bytes().all(|b|b.is_ascii_hexdigit()&&(!b.is_ascii_alphabetic()||b.is_ascii_lowercase())) {
        bail!("pinned lowercase Docker image ID required");
    }
    if !(1..=3600).contains(&wall) {bail!("invalid executor wall limit");}
    if !(16..=crate::config::MAX_DOCKER_MEMORY_MIB).contains(&memory) {bail!("invalid executor memory limit");}
    let workspace_quota=match (quota_mib,quota_inodes) {
        (None,None)=>None,
        (Some(mib),Some(inodes)) if (1..=crate::config::MAX_DOCKER_WORKSPACE_MIB).contains(&mib) && (16..=1_048_576).contains(&inodes)
            =>Some(json!({"mib":mib,"inodes":inodes})),
        _=>bail!("workspace quota requires bounded size and inode limits together"),
    };
    if checkpoint_nonce.as_ref().is_some_and(|nonce:&String|nonce.len()!=64 || !nonce.bytes().all(|b|b.is_ascii_digit()||(b'a'..=b'f').contains(&b))) {
        bail!("invalid evaluation checkpoint capability");
    }
    let socket=socket.context("--socket required")?;
    if !socket.is_absolute() {bail!("executor socket must be absolute");}
    let parent=socket.parent().context("executor socket parent missing")?.canonicalize()?;
    let metadata=fs::symlink_metadata(&parent)?;
    if !metadata.is_dir() || metadata.uid()!=unsafe{libc::geteuid()} || metadata.mode()&0o077!=0
        || parent.starts_with(&root) {bail!("executor socket requires private directory outside workspace");}
    let leaf=socket.file_name().context("executor socket filename missing")?;
    if leaf=="." || leaf==".." {bail!("invalid executor socket filename");}
    let socket=parent.join(leaf);
    let mut recorder=match (record_dir,record_limit) {
        (None,None)=>None,(Some(path),Some(limit))=>Some(Recorder::create(&path,limit,&root)?),
        _=>bail!("--record-dir and --record-limit must be selected together"),
    };
    let parent_dir=Confined::open(&parent)?;
    let mut checkpoint=Checkpoint{nonce:checkpoint_nonce,used:false,released:false,directory:Confined::open(&parent)?,wall};
    let parent_lock=parent_dir.private_file("executor.lock",libc::O_RDWR|libc::O_CREAT)?;
    parent_lock.try_lock().context("another executor owns this socket directory")?;
    let directory=Confined::private_state(&root)?;
    let lock=directory.private_file("executor-service.lock",libc::O_RDWR|libc::O_CREAT)?;
    lock.try_lock().context("another native executor owns this workspace")?;
    if let Ok(old)=fs::symlink_metadata(&socket) {
        if !old.file_type().is_socket() || old.uid()!=unsafe{libc::geteuid()} {bail!("unsafe stale executor socket");}
        if UnixStream::connect(&socket).is_ok() {bail!("executor socket already in use");}
        fs::remove_file(&socket)?;
    }
    let confined=Confined::open(&root)?;
    let workspace_lock=confined.workspace_lock()?;
    let mut config=json!({"program":docker,"images":[image],"memory_mib":memory});
    if let Some(quota)=workspace_quota {config["workspace_quota"]=quota;}
    let journal=crate::execution_journal::Journal::open_if_needed(&root,true)?.context("executor journal unavailable")?;
    crate::docker_executor::recover(&journal,&config,&root)?;
    if journal.load()?.is_some_and(|record|record["status"]=="pending") {
        bail!("executor workspace write-back unresolved; service not started");
    }
    drop(workspace_lock);
    unsafe {
        let mut action:libc::sigaction=std::mem::zeroed();
        action.sa_sigaction=crate::on_signal as *const () as usize;
        libc::sigemptyset(&mut action.sa_mask);
        for signal in [libc::SIGINT,libc::SIGTERM,libc::SIGHUP] {
            if libc::sigaction(signal,&action,std::ptr::null_mut())!=0 {
                return Err(io::Error::last_os_error().into());
            }
        }
    }
    let old_umask=unsafe{libc::umask(0o077)};
    let bound=UnixListener::bind(&socket);
    unsafe{libc::umask(old_umask)};
    let listener=bound?;
    let _socket_path=SocketPath(socket.clone());
    fs::set_permissions(&socket,fs::Permissions::from_mode(0o600))?;
    listener.set_nonblocking(true)?;
    let workspace=Workspace{access:crate::config::Access::Hermetic, full_groups: Default::default(), max_commands: crate::task::MAX_EFFECTS,commands:Cell::new(0),mutations:Cell::new(0),executor_socket:None,
        executor_stdio:false,confined,root,file_limit:65536,output_limit:65536,timeout_secs:wall,
        allow_exec:true,read_only:false,cancelled:&crate::CANCELLED,witness:None};
    println!("Executor ready");
    while !crate::CANCELLED.load(Ordering::Relaxed) {
        match listener.accept() {
            Ok((mut stream,_))=>{
                if let Err(error)=serve_one(&mut stream,&config,&image,&workspace,&journal,&mut checkpoint,&mut recorder) {
                    // Error detail stays on the trusted service's stderr, never the child wire.
                    private_diagnostic(&error);
                    // Children receive one generic refusal.
                    let payload=b"{\"error\":\"executor rejected or failed the request\"}";
                    let mut frame=(payload.len() as u32).to_be_bytes().to_vec();frame.extend(payload);
                    let _=crate::unix_transport::write_all(&mut stream,&frame,&crate::CANCELLED,
                        Instant::now()+Duration::from_secs(1));
                }
                if journal.load()?.is_some_and(|entry|entry["status"]=="pending") {
                    bail!("executor cleanup unconfirmed; service stopped");
                }
            },
            Err(error) if error.kind()==io::ErrorKind::WouldBlock=>thread::sleep(Duration::from_millis(20)),
            Err(error)=>return Err(error.into()),
        }
    }
    drop(lock);
    drop(parent_lock);
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn executor_request_has_exact_bounded_fields() {
        assert!(!request(&json!({"argv":["/bin/true"],"timeout_secs":1,"output_limit":4})).unwrap().3);
        assert!(request(&json!({"argv":["/bin/true"],"timeout_secs":1,"output_limit":4,"stream":true})).unwrap().3);
        assert!(!request(&json!({"argv":["/bin/true"],"timeout_secs":1,"output_limit":4,"stream":false})).unwrap().3);
        for invalid in [json!({"argv":[],"timeout_secs":1,"output_limit":4}),
            json!({"argv":["x\u{0}"],"timeout_secs":1,"output_limit":4}),
            json!({"argv":["x"],"timeout_secs":0,"output_limit":4}),
            json!({"argv":["x"],"timeout_secs":1,"output_limit":0}),
            json!({"argv":["x"],"timeout_secs":1,"output_limit":4,"extra":true}),
            json!({"argv":["x"],"timeout_secs":1,"output_limit":4,"stream":"true"})] {
            assert!(request(&invalid).is_err());
        }
    }
}
