use super::Workspace;
use crate::error::{Context, Result};
use serde_json::{Value,json};
use std::{cell::RefCell, ffi::{CString,OsString}, fs::{self,File,OpenOptions}, io::{self,Read,Seek},
    os::{fd::{AsRawFd,FromRawFd},unix::{ffi::{OsStrExt,OsStringExt},fs::OpenOptionsExt,process::CommandExt}},
    path::PathBuf, process::{Child,Command,Stdio}, sync::atomic::Ordering,
    thread,time::{Duration,Instant}};

#[derive(Default)]
pub struct FullGroups(RefCell<Vec<Entry>>);

impl FullGroups {
    fn prune(&self) -> Result<()> {
        let mut entries=self.0.borrow_mut();
        let mut index=0;
        while index<entries.len() {
            if entries[index].writer_alive()? {index+=1;} else {entries.remove(index);}
        }
        Ok(())
    }
    fn add(&self,entry:Entry)->Result<()> {
        self.prune()?;
        let mut entries=self.0.borrow_mut();
        if entries.len()>=16 {bail!("background process limit reached; stop an earlier command before starting another");}
        entries.push(entry);Ok(())
    }
    fn has_room(&self)->Result<()> {
        self.prune()?;
        if self.0.borrow().len()>=16 {bail!("background process limit reached; stop an earlier command before starting another");}
        Ok(())
    }
}

struct Scratch(PathBuf);
impl Drop for Scratch {fn drop(&mut self){let _=fs::remove_dir_all(&self.0);}}

struct Entry {child:Child, keeper:File, _directory:Scratch}
impl Entry {
    fn writer_alive(&self)->Result<bool> {
        let mut byte=0u8;
        loop {
            let n=unsafe{libc::read(self.keeper.as_raw_fd(),(&mut byte as *mut u8).cast(),1)};
            if n==0 {return Ok(false)}
            if n>0 {return Ok(true)}
            let error=io::Error::last_os_error();
            if error.kind()==io::ErrorKind::Interrupted {continue}
            if error.kind()==io::ErrorKind::WouldBlock {return Ok(true)}
            return Err(error.into());
        }
    }
}
impl Drop for Entry {
    fn drop(&mut self) {
        unsafe{libc::kill(-(self.child.id() as i32),libc::SIGKILL);}
        let _=self.child.wait();
    }
}

fn private_directory()->Result<Scratch> {
    let template=PathBuf::from("/tmp/hrns-full-XXXXXX");
    let mut bytes=CString::new(template.as_os_str().as_bytes())?.into_bytes_with_nul();
    if unsafe{libc::mkdtemp(bytes.as_mut_ptr().cast())}.is_null() {return Err(io::Error::last_os_error().into());}
    bytes.pop();Ok(Scratch(PathBuf::from(OsString::from_vec(bytes))))
}

fn keeper_pipe()->Result<(File,File)> {
    let mut fds=[-1,-1];
    if unsafe{libc::pipe(fds.as_mut_ptr())}<0 {return Err(io::Error::last_os_error().into());}
    let (read,write)=unsafe{(File::from_raw_fd(fds[0]),File::from_raw_fd(fds[1]))};
    let flags=unsafe{libc::fcntl(read.as_raw_fd(),libc::F_GETFL)};
    if flags<0 || unsafe{libc::fcntl(read.as_raw_fd(),libc::F_SETFL,flags|libc::O_NONBLOCK)}<0 {
        return Err(io::Error::last_os_error().into());
    }
    Ok((read,write))
}

fn bounded_file(path:&PathBuf,limit:usize)->Result<(Vec<u8>,bool)> {
    let mut bytes=Vec::new();File::open(path)?.take(limit.saturating_add(1) as u64).read_to_end(&mut bytes)?;
    let truncated=bytes.len()>limit;bytes.truncate(limit);Ok((bytes,truncated))
}

/// A started Full command whose output goes to private files, so several can run at once
/// without anyone draining pipes; `finish` waits for it and builds the same result as `run`.
pub struct Pending {entry:Entry, stdout_path:PathBuf, stderr_path:PathBuf, start:Instant, limit:Duration}

pub(super) fn run(workspace:&Workspace,argv:&[String],timeout_secs:u64,
    on_output:&mut dyn FnMut(&str,&[u8])->Result<()>) -> Result<Value> {
    let pending=start(workspace,argv,timeout_secs)?;
    finish(workspace,pending,on_output)
}

pub(super) fn start(workspace:&Workspace,argv:&[String],timeout_secs:u64) -> Result<Pending> {
    if workspace.cancelled.load(Ordering::Relaxed) {bail!("cancelled before command start");}
    workspace.full_groups.has_room()?;
    let directory=private_directory()?;
    let stdout_path=directory.0.join("stdout");let stderr_path=directory.0.join("stderr");
    let stdout=OpenOptions::new().write(true).create_new(true).mode(0o600).open(&stdout_path)?;
    let stderr=OpenOptions::new().write(true).create_new(true).mode(0o600).open(&stderr_path)?;
    let (keeper,writer)=keeper_pipe()?;
    let mut command=Command::new(&argv[0]);command.args(&argv[1..]).current_dir(&workspace.root)
        .stdin(Stdio::null()).stdout(Stdio::from(stdout)).stderr(Stdio::from(stderr));
    for (key,_) in std::env::vars_os() {
        let name=key.to_string_lossy();
        if (name.starts_with("HRNS_") && name!="HRNS_IN_COMMAND")
            || (name.starts_with("OTEL_EXPORTER_OTLP") && name.ends_with("_HEADERS")) {
            command.env_remove(key);
        }
    }
    command.env("HRNS_IN_COMMAND","1").env("NO_COLOR","1").env("TERM","dumb")
        .env("PAGER","cat").env("GIT_PAGER","cat").env("GIT_TERMINAL_PROMPT","0");
    unsafe {command.pre_exec(||{
        if libc::setsid()<0 {Err(io::Error::last_os_error())} else {Ok(())}
    });}
    let child=command.spawn().context("starting full command")?;
    drop(writer);
    Ok(Pending{entry:Entry{child,keeper,_directory:directory},stdout_path,stderr_path,
        start:Instant::now(),limit:Duration::from_secs(timeout_secs.max(1))})
}

pub(super) fn finish(workspace:&Workspace,pending:Pending,
    on_output:&mut dyn FnMut(&str,&[u8])->Result<()>) -> Result<Value> {
    let Pending{entry,stdout_path,stderr_path,start,limit}=pending;
    let mut timed_out=false;
    // Output streams while the command runs: every quarter second the bytes added to the
    // files since the last look are passed on, up to the output limit.
    let mut sent=[0u64;2];
    let mut last_look=Instant::now();
    let pass_new=|sent:&mut [u64;2],on_output:&mut dyn FnMut(&str,&[u8])->Result<()>|->Result<()> {
        for (index,(stream,path)) in [("stdout",&stdout_path),("stderr",&stderr_path)].into_iter().enumerate() {
            let room=(workspace.output_limit as u64).saturating_sub(sent[0]+sent[1]);
            if room==0 {break;}
            let mut file=File::open(path)?;
            file.seek(io::SeekFrom::Start(sent[index]))?;
            let mut bytes=Vec::new();file.take(room).read_to_end(&mut bytes)?;
            if !bytes.is_empty() {sent[index]+=bytes.len() as u64;on_output(stream,&bytes)?;}
        }
        Ok(())
    };
    let exit_code=loop {
        let mut info:libc::siginfo_t=unsafe{std::mem::zeroed()};
        let checked=unsafe{libc::waitid(libc::P_PID,entry.child.id() as libc::id_t,&mut info,
            libc::WEXITED|libc::WNOHANG|libc::WNOWAIT)};
        if checked<0 {return Err(io::Error::last_os_error()).context("checking full command");}
        if unsafe{info.si_pid()}!=0 {
            break if info.si_code==libc::CLD_EXITED {Some(unsafe{info.si_status()})} else {None};
        }
        if workspace.cancelled.load(Ordering::Relaxed) {bail!("cancelled");}
        if start.elapsed()>=limit {timed_out=true;break None;}
        if last_look.elapsed()>=Duration::from_millis(250) {last_look=Instant::now();pass_new(&mut sent,on_output)?;}
        thread::sleep(Duration::from_millis(10));
    };
    if timed_out {unsafe{libc::kill(-(entry.child.id() as i32),libc::SIGKILL);}}
    let (out,out_cut)=bounded_file(&stdout_path,workspace.output_limit)?;
    let (err,err_cut)=bounded_file(&stderr_path,workspace.output_limit.saturating_sub(out.len()))?;
    pass_new(&mut sent,on_output)?;
    let background=!timed_out && entry.writer_alive()?;
    if background {workspace.full_groups.add(entry)?;} else {drop(entry);}
    Ok(json!({"exit_code":exit_code,"stdout":String::from_utf8_lossy(&out),
        "stderr":String::from_utf8_lossy(&err),"truncated":out_cut||err_cut,
        "timed_out":timed_out,"background":background}))
}
