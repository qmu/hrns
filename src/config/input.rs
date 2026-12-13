//! Parent-owned configuration input. Task envelopes retain their pipe-only contract.
use crate::error::Result;
#[cfg(any(feature="full",test))]
use crate::error::Context;
use serde_json::Value;
use std::{fs::File,os::fd::{FromRawFd,IntoRawFd},os::unix::fs::{FileTypeExt,MetadataExt,FileExt}};

const LIMIT:usize=32*1024;

pub(super) fn read(fd:i32)->Result<Value> {
    if fd<3 {bail!("config descriptor must be at least 3");}
    let flags=unsafe {libc::fcntl(fd,libc::F_GETFL)};
    if flags<0 {return Err(std::io::Error::last_os_error().into());}
    // Ownership is consumed even when validation fails.
    let mut file=unsafe {File::from_raw_fd(fd)};
    let metadata=file.metadata()?;
    if metadata.file_type().is_fifo() {
        return crate::task::read_task_pipe(file.into_raw_fd(),std::time::Instant::now()+std::time::Duration::from_secs(10));
    }
    if !metadata.is_file() || metadata.nlink()!=0 || flags&libc::O_ACCMODE!=libc::O_RDONLY {
        bail!("config input must be a read-only pipe or unlinked read-only regular file");
    }
    if metadata.len()>LIMIT as u64 {bail!("config input exceeds 32768 bytes");}
    if unsafe {libc::fcntl(fd,libc::F_SETFD,libc::FD_CLOEXEC)}<0 {return Err(std::io::Error::last_os_error().into());}
    use std::io::Seek;
    if file.stream_position()?!=0 {bail!("config input must start at offset zero");}
    // fork/dup share an open-file cursor. Positional reads let independently
    // closing child descriptors consume one immutable parent input concurrently.
    let mut data=Vec::new();let mut buffer=[0u8;4096];
    loop {
        match file.read_at(&mut buffer,data.len() as u64) {
            Ok(0)=>break,
            Ok(count)=>{
                if data.len()+count>LIMIT {bail!("config input exceeds 32768 bytes");}
                data.extend_from_slice(&buffer[..count]);
            }
            Err(error) if error.kind()==std::io::ErrorKind::Interrupted=>continue,
            Err(error)=>return Err(error.into()),
        }
    }
    crate::json_bounds::parse(&data)
}

#[cfg(any(feature="full",test))]
struct PrivateDirectory(std::path::PathBuf);
#[cfg(any(feature="full",test))]
impl PrivateDirectory {
    fn new()->Result<Self> {
        let stamp=std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH)?.as_nanos();
        Self::at(&std::env::temp_dir(),stamp)
    }
    fn at(base:&std::path::Path,stamp:u128)->Result<Self> {
        use std::{os::unix::fs::DirBuilderExt,sync::atomic::{AtomicUsize,Ordering}};
        static NEXT:AtomicUsize=AtomicUsize::new(0);
        for _ in 0..128 {
            // Clock precision need not distinguish concurrent callers. Never
            // enter or clean a directory created by another caller/process.
            let sequence=NEXT.fetch_add(1,Ordering::Relaxed);
            let path=base.join(format!("hrns-config-{}-{stamp}-{sequence}",std::process::id()));
            match std::fs::DirBuilder::new().mode(0o700).create(&path) {
                Ok(())=>return Ok(Self(path)),
                Err(error) if error.kind()==std::io::ErrorKind::AlreadyExists=>continue,
                Err(error)=>return Err(error.into()),
            }
        }
        bail!("private config directory name collisions")
    }
}
#[cfg(any(feature="full",test))]
impl Drop for PrivateDirectory {fn drop(&mut self) {let _=std::fs::remove_dir_all(&self.0);}}

/// Materialize all bytes before fork, with no linked name once bytes are written.
/// OpenOptions/File::open use atomic O_CLOEXEC; only the read FD is passed on.
#[cfg(any(feature="full",test))]
pub(crate) fn anonymous(bytes:&[u8])->Result<File> {
    use std::{io::Write,os::unix::fs::OpenOptionsExt};
    if bytes.len()>LIMIT {bail!("delegated agent config exceeds 32 KiB");}
    let directory=PrivateDirectory::new()?;
    let path=directory.0.join("config");
    let mut writer=std::fs::OpenOptions::new().create_new(true).write(true).mode(0o600).open(&path)?;
    let reader=File::open(&path)?;
    std::fs::remove_file(&path).context("unlink private config before writing")?;
    writer.write_all(bytes)?;
    drop(writer);
    Ok(reader)
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::{io::{Seek,Write},os::fd::{AsRawFd,IntoRawFd},os::unix::fs::OpenOptionsExt};
    fn assert_original_file_released(fd:i32,original:&std::fs::Metadata) {
        // Other parallel tests may immediately reuse a closed descriptor number.
        loop {
            let mut info:libc::stat=unsafe {std::mem::zeroed()};
            if unsafe {libc::fstat(fd,&mut info)}==0 {
                assert_ne!((info.st_dev as u64,info.st_ino as u64),(original.dev(),original.ino()));
                return;
            }
            let error=std::io::Error::last_os_error();
            if error.kind()==std::io::ErrorKind::Interrupted {continue;}
            assert_eq!(error.raw_os_error(),Some(libc::EBADF));return;
        }
    }
    #[test]
    fn concurrent_config_directories_are_unique_even_with_one_clock_value() {
        use std::{collections::HashSet,os::unix::fs::PermissionsExt};
        let root=PrivateDirectory::new().unwrap();
        let dirs=std::thread::scope(|scope| {
            let threads:Vec<_>=(0..16).map(|_|scope.spawn(||PrivateDirectory::at(&root.0,1).unwrap())).collect();
            threads.into_iter().map(|thread|thread.join().unwrap()).collect::<Vec<_>>()
        });
        assert_eq!(dirs.iter().map(|dir|&dir.0).collect::<HashSet<_>>().len(),16);
        for dir in &dirs {assert_eq!(dir.0.metadata().unwrap().permissions().mode()&0o077,0);}
        let paths:Vec<_>=dirs.iter().map(|dir|dir.0.clone()).collect();drop(dirs);
        assert!(paths.iter().all(|path|!path.exists()));
    }
    #[test]
    fn anonymous_config_is_complete_readonly_unlinked_and_closed_after_read() {
        let value=serde_json::json!({"model":"selected","max_subagents":0});
        let file=anonymous(&serde_json::to_vec(&value).unwrap()).unwrap();let fd=file.as_raw_fd();
        let keeper=file.try_clone().unwrap(); // Keep this unique unlinked inode alive for the identity check.
        assert_eq!(file.metadata().unwrap().nlink(),0);
        assert_eq!(unsafe {libc::fcntl(fd,libc::F_GETFL)}&libc::O_ACCMODE,libc::O_RDONLY);
        assert_ne!(unsafe {libc::fcntl(fd,libc::F_GETFD)}&libc::FD_CLOEXEC,0);
        assert_eq!(read(file.into_raw_fd()).unwrap(),value);
        assert_original_file_released(fd,&keeper.metadata().unwrap());
    }
    #[test]
    fn shared_config_reads_do_not_share_a_cursor() {
        let value=serde_json::json!({"model":"shared","max_subagents":0});
        let mut input=anonymous(&serde_json::to_vec(&value).unwrap()).unwrap();
        for _ in 0..2 {assert_eq!(read(input.try_clone().unwrap().into_raw_fd()).unwrap(),value);}
        let threads:Vec<_>=(0..8).map(|_| {
            let file=input.try_clone().unwrap();let value=value.clone();
            std::thread::spawn(move || {for _ in 0..16 {assert_eq!(read(file.try_clone().unwrap().into_raw_fd()).unwrap(),value);}})
        }).collect();
        for thread in threads {thread.join().unwrap();}
        assert_eq!(input.stream_position().unwrap(),0);
    }
    #[test]
    fn unsafe_file_inputs_are_refused_and_consumed() {
        let dir=PrivateDirectory::new().unwrap();let path=dir.0.join("input");
        let mut writer=std::fs::OpenOptions::new().create_new(true).read(true).write(true).mode(0o600).open(&path).unwrap();
        writer.write_all(b"{}").unwrap();
        let linked=File::open(&path).unwrap();let fd=linked.as_raw_fd();
        assert!(read(linked.into_raw_fd()).unwrap_err().to_string().contains("unlinked"));
        assert_original_file_released(fd,&writer.metadata().unwrap());
        std::fs::remove_file(path).unwrap();
        assert!(read(writer.into_raw_fd()).unwrap_err().to_string().contains("read-only"));
        let mut offset=anonymous(b" {}").unwrap();offset.seek(std::io::SeekFrom::Start(1)).unwrap();
        assert!(read(offset.into_raw_fd()).unwrap_err().to_string().contains("offset zero"));
    }
    #[test]
    fn inherited_config_keeps_size_and_strict_json_bounds() {
        let body=format!("{{\"padding\":\"{}\"}}","x".repeat(LIMIT-14));assert_eq!(body.len(),LIMIT);
        assert_eq!(read(anonymous(body.as_bytes()).unwrap().into_raw_fd()).unwrap()["padding"].as_str().unwrap().len(),LIMIT-14);
        assert!(anonymous(&vec![b' ';LIMIT+1]).is_err());
        assert!(read(anonymous(br#"{"model":"a"}{}"#).unwrap().into_raw_fd()).is_err());
        let dir=PrivateDirectory::new().unwrap();let path=dir.0.join("large");
        std::fs::write(&path,vec![b' ';LIMIT+1]).unwrap();let large=File::open(&path).unwrap();std::fs::remove_file(path).unwrap();
        assert!(read(large.into_raw_fd()).unwrap_err().to_string().contains("32768"));
    }
}
