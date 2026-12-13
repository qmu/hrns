//! Fail-fast Unix connect; no request bytes are sent on an incomplete connection.
use std::{
    io::{self, Read, Write},
    os::{
        fd::{AsRawFd, FromRawFd},
        unix::{ffi::OsStrExt, net::UnixStream},
    },
    path::Path,
    sync::atomic::{AtomicBool, Ordering},
    thread,
    time::{Duration, Instant},
};

pub fn check(cancelled: &AtomicBool, deadline: Instant) -> io::Result<()> {
    if cancelled.load(Ordering::Relaxed) {
        return Err(io::Error::new(io::ErrorKind::Interrupted, "cancelled"));
    }
    if Instant::now() >= deadline {
        return Err(io::Error::new(
            io::ErrorKind::TimedOut,
            "Unix channel deadline exceeded; request not retried",
        ));
    }
    Ok(())
}

pub fn read_exact(
    stream: &mut UnixStream,
    bytes: &mut [u8],
    cancelled: &AtomicBool,
    deadline: Instant,
) -> io::Result<()> {
    read_exact_checked(stream, bytes, &|| check(cancelled, deadline))
}

pub(crate) fn read_exact_checked<E: From<io::Error>>(
    stream: &mut UnixStream,
    mut bytes: &mut [u8],
    check_live: &dyn Fn() -> Result<(), E>,
) -> Result<(), E> {
    while !bytes.is_empty() {
        check_live()?;
        match stream.read(bytes) {
            Ok(0) => {
                return Err(io::Error::new(
                    io::ErrorKind::UnexpectedEof,
                    "Unix channel disconnected; request not retried",
                ).into());
            }
            Ok(size) => bytes = &mut bytes[size..],
            Err(error) if error.kind() == io::ErrorKind::WouldBlock => {
                thread::sleep(Duration::from_millis(10))
            }
            Err(error) if error.kind() == io::ErrorKind::Interrupted => (),
            Err(error) => return Err(error.into()),
        }
    }
    check_live()
}

pub fn write_all(
    stream: &mut UnixStream,
    bytes: &[u8],
    cancelled: &AtomicBool,
    deadline: Instant,
) -> io::Result<()> {
    write_all_checked(stream, bytes, &|| check(cancelled, deadline))
}

pub(crate) fn write_all_checked<E: From<io::Error>>(
    stream: &mut UnixStream,
    mut bytes: &[u8],
    check_live: &dyn Fn() -> Result<(), E>,
) -> Result<(), E> {
    while !bytes.is_empty() {
        check_live()?;
        match stream.write(bytes) {
            Ok(0) => {
                return Err(io::Error::new(
                    io::ErrorKind::WriteZero,
                    "Unix channel disconnected; request not retried",
                ).into());
            }
            Ok(size) => bytes = &bytes[size..],
            Err(error) if error.kind() == io::ErrorKind::WouldBlock => {
                thread::sleep(Duration::from_millis(10))
            }
            Err(error) if error.kind() == io::ErrorKind::Interrupted => (),
            Err(error) => return Err(error.into()),
        }
    }
    check_live()
}

pub fn connect(path: &Path) -> io::Result<UnixStream> {
    let bytes = path.as_os_str().as_bytes();
    let mut address: libc::sockaddr_un = unsafe { std::mem::zeroed() };
    if bytes.is_empty() || bytes.contains(&0) || bytes.len() >= address.sun_path.len() {
        return Err(io::Error::new(
            io::ErrorKind::InvalidInput,
            "invalid Unix socket path",
        ));
    }
    address.sun_family = libc::AF_UNIX as libc::sa_family_t;
    for (target, byte) in address.sun_path.iter_mut().zip(bytes) {
        *target = *byte as libc::c_char;
    }
    let length = std::mem::offset_of!(libc::sockaddr_un, sun_path) + bytes.len() + 1;
    #[cfg(target_os = "macos")]
    {
        address.sun_len = length as u8;
    }
    #[cfg(target_os = "linux")]
    let kind = libc::SOCK_STREAM | libc::SOCK_CLOEXEC | libc::SOCK_NONBLOCK;
    #[cfg(not(target_os = "linux"))]
    let kind = libc::SOCK_STREAM;
    let raw = unsafe { libc::socket(libc::AF_UNIX, kind, 0) };
    if raw < 0 {
        return Err(io::Error::last_os_error());
    }
    // Take ownership immediately so every failure closes the descriptor.
    let stream = unsafe { UnixStream::from_raw_fd(raw) };
    if unsafe { libc::fcntl(stream.as_raw_fd(), libc::F_SETFD, libc::FD_CLOEXEC) } < 0 {
        return Err(io::Error::last_os_error());
    }
    stream.set_nonblocking(true)?;
    if unsafe {
        libc::connect(
            raw,
            (&address as *const libc::sockaddr_un).cast(),
            length as libc::socklen_t,
        )
    } < 0
    {
        // Includes a full backlog and an in-progress connect. Neither is retried;
        // closing is safe because no application request has been transmitted.
        return Err(io::Error::last_os_error());
    }
    Ok(stream)
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::{
        io::{Read, Write},
        os::unix::net::UnixListener,
        sync::mpsc,
        thread,
        time::Duration,
    };

    #[test]
    fn trickled_reads_do_not_extend_the_total_deadline() {
        let (mut client, mut server) = UnixStream::pair().unwrap();
        client.set_nonblocking(true).unwrap();
        let sender = thread::spawn(move || {
            for _ in 0..64 {
                if server.write_all(b"x").is_err() {
                    break;
                }
                thread::sleep(Duration::from_millis(20));
            }
        });
        let start = Instant::now();
        let error = read_exact(
            &mut client,
            &mut [0; 64],
            &AtomicBool::new(false),
            start + Duration::from_millis(60),
        )
        .unwrap_err();
        assert_eq!(error.kind(), io::ErrorKind::TimedOut);
        assert!(start.elapsed() < Duration::from_secs(1));
        drop(client);
        sender.join().unwrap();
    }

    #[test]
    fn stalled_writes_and_cancelled_reads_are_bounded() {
        let (mut client, _server) = UnixStream::pair().unwrap();
        client.set_nonblocking(true).unwrap();
        let size: libc::c_int = 4096;
        assert_eq!(
            unsafe {
                libc::setsockopt(
                    client.as_raw_fd(),
                    libc::SOL_SOCKET,
                    libc::SO_SNDBUF,
                    (&size as *const libc::c_int).cast(),
                    std::mem::size_of_val(&size) as libc::socklen_t,
                )
            },
            0
        );
        let error = write_all(
            &mut client,
            &vec![0; 1024 * 1024],
            &AtomicBool::new(false),
            Instant::now() + Duration::from_millis(40),
        )
        .unwrap_err();
        assert_eq!(error.kind(), io::ErrorKind::TimedOut);
        let cancelled = std::sync::Arc::new(AtomicBool::new(false));
        let flag = cancelled.clone();
        let task = thread::spawn(move || {
            thread::sleep(Duration::from_millis(20));
            flag.store(true, Ordering::Relaxed);
        });
        let error = read_exact(
            &mut client,
            &mut [0; 1],
            &cancelled,
            Instant::now() + Duration::from_secs(1),
        )
        .unwrap_err();
        assert_eq!(error.kind(), io::ErrorKind::Interrupted);
        task.join().unwrap();
    }

    #[test]
    fn a_stalled_read_checks_ownership_until_it_is_lost() {
        let (mut client, _server) = UnixStream::pair().unwrap();
        client.set_nonblocking(true).unwrap();
        let checks = std::cell::Cell::new(0);
        let error = read_exact_checked(&mut client, &mut [0; 1], &|| {
            checks.set(checks.get() + 1);
            if checks.get() == 3 {
                return Err(io::Error::new(io::ErrorKind::PermissionDenied, "owner lost"));
            }
            Ok(())
        }).unwrap_err();
        assert_eq!(error.kind(), io::ErrorKind::PermissionDenied);
    }

    #[test]
    fn a_full_backlog_does_not_block_and_a_healthy_service_still_works() {
        use std::os::unix::fs::DirBuilderExt;
        let directory = Path::new("/tmp").join(format!("hrns-connect-{}", std::process::id()));
        std::fs::DirBuilder::new()
            .mode(0o700)
            .create(&directory)
            .unwrap();
        let path = directory.join("socket");
        let listener = UnixListener::bind(&path).unwrap();
        assert_eq!(unsafe { libc::listen(listener.as_raw_fd(), 1) }, 0);
        let (sender, receiver) = mpsc::channel();
        let queued_path = path.clone();
        let task = thread::spawn(move || {
            let mut queued = Vec::new();
            for _ in 0..16 {
                match connect(&queued_path) {
                    Ok(stream) => queued.push(stream),
                    Err(_) => {
                        sender.send(!queued.is_empty()).unwrap();
                        return;
                    }
                }
            }
            sender.send(false).unwrap();
        });
        assert!(
            receiver
                .recv_timeout(Duration::from_secs(2))
                .expect("Unix connect blocked on full backlog")
        );
        task.join().unwrap();
        drop(listener);
        std::fs::remove_file(&path).unwrap();
        let listener = UnixListener::bind(&path).unwrap();
        let mut client = connect(&path).unwrap();
        client.write_all(b"request").unwrap();
        let (mut server, _) = listener.accept().unwrap();
        let mut bytes = [0; 7];
        server.read_exact(&mut bytes).unwrap();
        assert_eq!(&bytes, b"request");
        drop(listener);
        std::fs::remove_file(&path).unwrap();
        assert!(connect(&path).is_err());
        assert_eq!(
            connect(Path::new("")).unwrap_err().kind(),
            io::ErrorKind::InvalidInput
        );
        assert_eq!(
            connect(Path::new("bad\0path")).unwrap_err().kind(),
            io::ErrorKind::InvalidInput
        );
        std::fs::remove_dir(directory).unwrap();
    }
}
