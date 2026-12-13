//! Parallel child runs: one real hrns process per directory, for `subagents`.
use crate::error::{Context, Result};
use serde_json::{Value, json};
use std::io::{Read,Write};
use std::os::fd::AsRawFd;
use std::path::Path;
use std::process::{Child,ChildStdout,Stdio};
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::{Duration, Instant};

const STOP_GRACE: Duration = Duration::from_secs(2);
const ANSWER_LIMIT: u64 = 16 * 1024;
/// What of each answer reaches the parent: five full answers once overran the tool output and hid four of them.
const ANSWER_SHOWN: usize = 1800;
/// All answers together: with up to 128 children, each shows less so the tool output stays bounded.
const ANSWERS_SHOWN: usize = 64 * 1024;

/// The head and tail of a long answer, cut on character boundaries.
fn shown(answer: &str, limit: usize) -> String {
    if answer.len() <= limit { return answer.to_string(); }
    let half = limit / 2;
    let mut head = half;
    while !answer.is_char_boundary(head) { head -= 1; }
    let mut tail = answer.len() - half;
    while !answer.is_char_boundary(tail) { tail += 1; }
    format!("{}\n[... {} bytes omitted ...]\n{}", &answer[..head], tail - head, &answer[tail..])
}

// Owned guards cover every return path, including setup/poll/read failures.
struct PrivateConfigs(std::path::PathBuf);
impl Drop for PrivateConfigs {fn drop(&mut self) {let _=std::fs::remove_dir_all(&self.0);}}
struct Running {
    child:Child,pipe:Option<ChildStdout>,answer:Vec<u8>,ended:Option<(Option<i32>,u64)>,
    usage:Option<crate::storage::child_usage::Cursor>, stopping:Option<Instant>,
}
impl Drop for Running {
    fn drop(&mut self) {
        self.pipe.take();
        if self.ended.is_none() {let _=self.child.kill();let _=self.child.wait();}
    }
}
impl Running {
    fn new(child:Child,usage:Option<crate::storage::child_usage::Cursor>)->Result<Self> {
        let mut own=Self{child,pipe:None,answer:Vec::new(),ended:None,usage,stopping:None};
        own.pipe=Some(own.child.stdout.take().context("child stdout")?);
        let fd=own.pipe.as_ref().unwrap().as_raw_fd();
        let flags=unsafe {libc::fcntl(fd,libc::F_GETFL)};
        if flags<0 || unsafe {libc::fcntl(fd,libc::F_SETFL,flags|libc::O_NONBLOCK)}<0 {return Err(std::io::Error::last_os_error().into());}
        Ok(own)
    }
    fn drain(&mut self)->Result<()> {
        let Some(pipe)=self.pipe.as_mut() else {return Ok(())};
        let mut bytes=[0;8192];
        // Keep cancellation responsive even while an untrusted writer floods output.
        for _ in 0..128 {
            match pipe.read(&mut bytes) {
                Ok(0)=>{self.pipe=None;break;}
                Ok(n)=>{let keep=n.min((ANSWER_LIMIT as usize).saturating_sub(self.answer.len()));self.answer.extend_from_slice(&bytes[..keep]);}
                Err(e) if e.kind()==std::io::ErrorKind::WouldBlock=>break,
                Err(e) if e.kind()==std::io::ErrorKind::Interrupted=>continue,
                Err(e)=>return Err(e.into()),
            }
        }
        Ok(())
    }
    fn interrupt(&mut self) {
        if self.ended.is_none() && self.stopping.is_none() {
            // The owned, unreaped child PID cannot be reused here. Let its native
            // cancellation handler clean up foreground command process groups.
            unsafe {libc::kill(self.child.id() as i32,libc::SIGINT);}
            self.stopping=Some(Instant::now());
        }
    }
    fn poll(&mut self,started:Instant,stop:bool)->Result<()> {
        if self.ended.is_some() {return Ok(())}
        if stop {self.interrupt();}
        if self.stopping.is_some_and(|at|at.elapsed()>=STOP_GRACE) {let _=self.child.kill();}
        self.drain()?;
        if let Some(status)=self.child.try_wait()? {
            self.ended=Some((status.code(),started.elapsed().as_millis() as u64));
            self.drain()?;
            // A descendant holding stdout is not permission to wait for its EOF.
            self.pipe=None;
        }
        Ok(())
    }
}

// Signal the entire batch before waiting: cleanup costs one shared grace window,
// rather than two seconds per child. Running remains the emergency reap guard.
#[derive(Default)]
struct Batch(Vec<Running>);
impl Drop for Batch {
    fn drop(&mut self) {
        for entry in &mut self.0 {entry.interrupt();}
        let started=Instant::now();
        while self.0.iter().any(|entry|entry.ended.is_none()) && started.elapsed()<STOP_GRACE {
            for entry in &mut self.0 {let _=entry.poll(started,true);}
            if self.0.iter().any(|entry|entry.ended.is_none()) {std::thread::sleep(Duration::from_millis(20));}
        }
        // Vec drops all remaining Running guards, force-killing and reaping them.
    }
}

/// Runs one child per validated task. This is direct-child cleanup, not an OS-tree fence.
pub fn run(root: &Path, base_config: &Value, preset: &str, tasks: &Value, cancelled: &AtomicBool,
    parent_access: crate::config::Access) -> Result<Value> {
    let tasks = tasks.as_array().context("tasks must be a list")?;
    if tasks.is_empty() || tasks.len()>128 {bail!("tasks must contain 1..128 children");}
    base_config.as_object().context("child config must be an object")?;
    let root = root.canonicalize()?;
    let mut seen = std::collections::HashSet::new();
    let mut dirs = Vec::new();
    let mut configs=Vec::new();
    // Finish all fallible input preparation before the first child or private file.
    for task in tasks {
        let dir = root.join(task["dir"].as_str().context("task needs dir")?).canonicalize().context("task dir must exist")?;
        if dir == root || !dir.starts_with(&root) || !dir.is_dir() { bail!("task dir must be a subdirectory of the workspace"); }
        if dirs.iter().any(|other: &std::path::PathBuf| other.starts_with(&dir) || dir.starts_with(other)) || !seen.insert(dir.clone()) {
            bail!("task dirs must not overlap");
        }
        dirs.push(dir);
        let objective=task["objective"].as_str().context("task needs objective")?;
        if objective.trim().is_empty() || objective.len()>16384 {bail!("task objective must contain 1..16384 bytes");}
        let requests=task["max_requests"].as_u64().filter(|n|(1..=1000).contains(n)).context("task requests must be 1..1000")?;
        let tokens=task["max_total_tokens"].as_u64().and_then(|n|usize::try_from(n).ok()).filter(|n|*n>0).context("task tokens must be a positive native integer")?;
        let mut config=base_config.clone();
        config["max_requests"]=json!(requests);config["max_total_tokens"]=json!(tokens);config["max_subagents"]=json!(0);
        let bytes=serde_json::to_vec(&config)?;
        if bytes.len()>16*1024 {bail!("child configuration exceeds 16 KiB input limit");}
        configs.push(bytes);
    }
    if cancelled.load(Ordering::Relaxed) {bail!("cancelled");}
    let path=std::env::temp_dir().join(format!("hrns-children-{}-{}",std::process::id(),stamp()));
    {use std::os::unix::fs::DirBuilderExt;std::fs::DirBuilder::new().mode(0o700).create(&path)?;}
    let private=PrivateConfigs(path);
    let started=Instant::now();
    let mut running=Batch::default();
    for (index,((task,dir),config)) in tasks.iter().zip(&dirs).zip(&configs).enumerate() {
        if cancelled.load(Ordering::Relaxed) {bail!("cancelled");}
        let path=private.0.join(format!("{index}.json"));
        {use std::os::unix::fs::OpenOptionsExt;let mut file=std::fs::OpenOptions::new().create_new(true).write(true).mode(0o600).open(&path)?;file.write_all(config)?;}
        let usage=crate::storage::child_usage::Cursor::start(dir).ok();
        let child=crate::spawn::agent(parent_access,crate::config::Access::Hermetic)?
            .args(["--root",&dir.to_string_lossy(),"--preset",preset,"--config",&path.to_string_lossy(),"--allow-exec","-p",task["objective"].as_str().unwrap()])
            .env("HRNS_PARENT_PID",std::process::id().to_string())
            .stdin(Stdio::null()).stdout(Stdio::piped()).stderr(Stdio::null()).spawn().context("cannot start a child")?;
        running.0.push(Running::new(child,usage)?);
    }
    while running.0.iter().any(|entry|entry.ended.is_none()) {
        let stop=cancelled.load(Ordering::Relaxed);
        if stop {for entry in &mut running.0 {entry.interrupt();}}
        for entry in &mut running.0 {entry.poll(started,stop)?;}
        if running.0.iter().any(|entry|entry.ended.is_none()) {std::thread::sleep(Duration::from_millis(20));}
    }
    let limit=ANSWER_SHOWN.min(ANSWERS_SHOWN/dirs.len());
    let mut results=Vec::new();
    for (entry,task) in running.0.iter_mut().zip(tasks) {
        let (code,ms)=entry.ended.context("child end")?;
        let (requests,tokens)=entry.usage.take().and_then(|cursor|cursor.read().ok()).unwrap_or_default();
        results.push(json!({"dir":task["dir"],"status":if code==Some(0) {"completed"} else {"failed"},"exit_code":code,
            "ms":ms,"requests":requests,"tokens":tokens,"unverified_answer":shown(&String::from_utf8_lossy(&entry.answer),limit)}));
    }
    Ok(Value::Array(results))
}

fn stamp() -> u128 {
    std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_or(0, |time| time.as_nanos())
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::process::Command;
    fn wait(entry:&mut Running) {
        let start=Instant::now();
        while entry.ended.is_none() {assert!(start.elapsed()<Duration::from_secs(3));entry.poll(start,false).unwrap();std::thread::sleep(Duration::from_millis(5));}
    }
    #[test]
    fn batch_drop_force_reaps_uncooperative_children_with_one_grace_window() {
        let mut batch=Batch::default();let mut pids=Vec::new();
        for _ in 0..2 {
            let child=Command::new("sh").args(["-c","trap '' INT; printf ready; exec sleep 30"]).stdout(Stdio::piped()).spawn().unwrap();
            pids.push(child.id() as i32);batch.0.push(Running::new(child,None).unwrap());
        }
        let ready=Instant::now();
        while batch.0.iter().any(|entry|entry.answer!=b"ready") {
            assert!(ready.elapsed()<Duration::from_secs(3));
            for entry in &mut batch.0 {entry.drain().unwrap();}
            std::thread::sleep(Duration::from_millis(5));
        }
        let started=Instant::now();drop(batch);
        assert!(started.elapsed()>=STOP_GRACE);
        assert!(started.elapsed()<STOP_GRACE+Duration::from_secs(1));
        for pid in pids {
            assert_eq!(unsafe {libc::waitpid(pid,std::ptr::null_mut(),libc::WNOHANG)},-1);
            assert_eq!(std::io::Error::last_os_error().raw_os_error(),Some(libc::ECHILD));
        }
    }
    #[test]
    fn owned_child_is_killed_and_reaped_on_early_drop() {
        let child=Command::new("sh").args(["-c","exec sleep 30"]).stdout(Stdio::piped()).spawn().unwrap();
        let pid=child.id() as i32;let own=Running::new(child,None).unwrap();drop(own);
        assert_eq!(unsafe {libc::waitpid(pid,std::ptr::null_mut(),libc::WNOHANG)},-1);
        assert_eq!(std::io::Error::last_os_error().raw_os_error(),Some(libc::ECHILD));
    }
    #[test]
    fn exited_child_does_not_wait_for_another_pipe_writer() {
        use std::os::fd::{FromRawFd,OwnedFd};
        let mut fds=[-1;2];assert_eq!(unsafe {libc::pipe(fds.as_mut_ptr())},0);
        let read=unsafe {OwnedFd::from_raw_fd(fds[0])};let write=unsafe {std::fs::File::from_raw_fd(fds[1])};
        let mut child=Command::new("sh").args(["-c","printf ready"]).stdout(Stdio::from(write.try_clone().unwrap())).spawn().unwrap();
        child.stdout=Some(ChildStdout::from(read));
        let mut entry=Running::new(child,None).unwrap();wait(&mut entry);
        assert_eq!(entry.ended.unwrap().0,Some(0));assert_eq!(entry.answer,b"ready");assert!(entry.pipe.is_none());
        drop(write); // The other writer stayed open throughout the observation.
    }
    #[test]
    fn large_output_is_drained_without_growing_the_retained_answer() {
        let child=Command::new("sh").args(["-c","printf '%050000d' 0"]).stdout(Stdio::piped()).spawn().unwrap();
        let mut entry=Running::new(child,None).unwrap();wait(&mut entry);
        assert_eq!(entry.ended.unwrap().0,Some(0));assert_eq!(entry.answer.len(),ANSWER_LIMIT as usize);assert!(entry.answer.iter().all(|b|*b==b'0'));
    }
    #[test]
    fn long_answers_keep_head_and_tail() {
        let long = format!("{}日本{}", "a".repeat(1000), "b".repeat(1000));
        let cut = shown(&long, ANSWER_SHOWN);
        assert!(cut.len() < 2000 && cut.starts_with("aaa") && cut.ends_with("bbb") && cut.contains("omitted"));
        assert_eq!(shown("short", ANSWER_SHOWN), "short");
        let many = shown(&long, ANSWER_SHOWN.min(ANSWERS_SHOWN / 128));
        assert!(many.len() < 700 && many.ends_with("bbb"));
    }
    #[test]
    fn overlapping_or_outside_dirs_are_refused_before_any_child() {
        let base = std::env::temp_dir().join(format!("hrns-children-test-{}", stamp()));
        std::fs::create_dir_all(base.join("a/b")).unwrap();
        let stop = AtomicBool::new(false);
        let call = |dirs: &[&str]| {
            let tasks: Vec<Value> = dirs.iter().map(|dir| json!({"dir":dir,"objective":"x","max_requests":1,"max_total_tokens":1})).collect();
            run(&base, &json!({}), "full", &json!(tasks), &stop,crate::config::Access::Hermetic).unwrap_err().to_string()
        };
        assert!(call(&["a", "a"]).contains("overlap"));
        assert!(call(&["a", "a/b"]).contains("overlap"));
        assert!(call(&[".."]).contains("subdirectory"));
        assert!(call(&["."]).contains("subdirectory"));
        std::fs::remove_dir_all(base).unwrap();
    }
}
