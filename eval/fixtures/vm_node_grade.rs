//! One submission per guest; expected answers stay in the host grader.
use std::{
    fs,
    io::Read,
    os::fd::AsRawFd,
    os::unix::process::CommandExt,
    process::{Command, Stdio},
    thread,
    time::{Duration, Instant},
};
unsafe extern "C" {
    fn setgroups(count: usize, groups: *const u32) -> i32;
    fn setgid(gid: u32) -> i32;
    fn setuid(uid: u32) -> i32;
    fn prctl(option: i32, ...) -> i32;
    fn fcntl(fd: i32, command: i32, ...) -> i32;
}
fn hex(bytes: &[u8]) -> String {
    bytes.iter().map(|v| format!("{v:02x}")).collect()
}
pub fn run() -> bool {
    let executing = fs::exists("/grading/argv").unwrap_or(false);
    if !executing && !fs::exists("/grading/runner.js").unwrap_or(false) {
        return true;
    }
    let setup = (|| -> std::io::Result<()> {
        fs::create_dir("/sys/fs/cgroup/node-grade")?;
        fs::write("/sys/fs/cgroup/node-grade/memory.max", b"134217728")?;
        fs::write("/sys/fs/cgroup/node-grade/memory.swap.max", b"0")?;
        fs::write("/sys/fs/cgroup/node-grade/pids.max", b"64")?;
        fs::create_dir("/sys/fs/cgroup/node-pids-check")?;
        fs::write("/sys/fs/cgroup/node-pids-check/memory.max", b"33554432")?;
        fs::write("/sys/fs/cgroup/node-pids-check/memory.swap.max", b"0")?;
        fs::write("/sys/fs/cgroup/node-pids-check/pids.max", b"64")?;
        if unsafe {
            super::mount(
                c"/grading/workspace".as_ptr(),
                c"/workspace".as_ptr(),
                std::ptr::null(),
                4096,
                std::ptr::null(),
            )
        } != 0
        {
            return Err(std::io::Error::last_os_error());
        }
        Ok(())
    })();
    if setup.is_err() {
        println!("HRNS_VM_GRADE_ERROR setup");
        return false;
    }
    let pressure = super::measured(
        &mut Command::new("/init"),
        c"/sys/fs/cgroup/node-pids-check/cgroup.procs",
    )
    .arg("--pids-pressure")
    .env_clear()
    .stdin(Stdio::null())
    .stdout(Stdio::null())
    .stderr(Stdio::null())
    .status();
    let hit = fs::read_to_string("/sys/fs/cgroup/node-pids-check/pids.events")
        .ok()
        .and_then(|text| {
            text.lines().find_map(|line| {
                line.strip_prefix("max ")
                    .and_then(|v| v.parse::<u64>().ok())
            })
        });
    let limits_ok = ["node-grade", "node-pids-check"].iter().all(|group| {
        fs::read_to_string(format!("/sys/fs/cgroup/{group}/pids.max"))
            .is_ok_and(|v| v.trim() == "64")
    });
    let pids_ok = limits_ok && pressure.is_ok_and(|s| s.success()) && hit.is_some_and(|v| v > 0);
    println!("HRNS_VM_PIDS {pids_ok}");
    if !pids_ok {
        return false;
    }
    let arguments = if executing {
        let Ok(encoded) = fs::read_to_string("/grading/argv") else {
            return false;
        };
        if encoded.len() > 32768 {
            return false;
        }
        let args: Vec<String> = if encoded.is_empty() {
            Vec::new()
        } else {
            encoded.split_terminator('\0').map(str::to_owned).collect()
        };
        if args.len() > 127 {
            return false;
        }
        args
    } else {
        let Ok(runner) = fs::read_to_string("/grading/runner.js") else {
            return false;
        };
        let Ok(inputs) = fs::read_to_string("/grading/inputs.json") else {
            return false;
        };
        if runner.len() > 65536 || inputs.len() > 65536 {
            return false;
        }
        vec!["-e".to_owned(), runner, inputs]
    };
    let mut command = Command::new("/usr/local/bin/node");
    super::measured(&mut command, c"/sys/fs/cgroup/node-grade/cgroup.procs");
    // cgroup attachment runs first as root, then all credentials/caps are dropped.
    unsafe {
        command.pre_exec(|| {
            if setgroups(0, std::ptr::null()) != 0
                || setgid(65532) != 0
                || setuid(65532) != 0
                || prctl(38, 1usize, 0usize, 0usize, 0usize) != 0
            {
                return Err(std::io::Error::last_os_error());
            }
            Ok(())
        });
    }
    let Ok(mut child) = command
        .env_clear()
        .args(arguments)
        .current_dir("/workspace")
        .process_group(0)
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
    else {
        println!("HRNS_VM_GRADE_ERROR spawn");
        return false;
    };
    let mut out = child.stdout.take().unwrap();
    let mut err = child.stderr.take().unwrap();
    for fd in [out.as_raw_fd(), err.as_raw_fd()] {
        if unsafe { fcntl(fd, 4, 2048) } < 0 {
            let _ = child.kill();
            println!("HRNS_VM_GRADE_ERROR pipe");
            return false;
        }
    }
    let mut buffers = [Vec::new(), Vec::new()];
    let mut eof = [false, false];
    let deadline = Instant::now() + Duration::from_secs(10);
    let mut status = None;
    let mut ended = None;
    let mut truncated = false;
    let mut timed_out = false;
    let mut io_failed = false;
    loop {
        for (index, pipe) in [&mut out as &mut dyn Read, &mut err as &mut dyn Read]
            .into_iter()
            .enumerate()
        {
            if eof[index] {
                continue;
            }
            let mut data = [0u8; 4096];
            for _ in 0..16 {
                match pipe.read(&mut data) {
                    Ok(0) => {
                        eof[index] = true;
                        break;
                    }
                    Ok(size) => {
                        let room = 65536usize.saturating_sub(buffers[index].len());
                        buffers[index].extend_from_slice(&data[..size.min(room)]);
                        if size > room {
                            truncated = true;
                            break;
                        }
                    }
                    Err(e) if e.kind() == std::io::ErrorKind::WouldBlock => break,
                    Err(e) if e.kind() == std::io::ErrorKind::Interrupted => continue,
                    Err(_) => {
                        io_failed = true;
                        eof[index] = true;
                        break;
                    }
                }
            }
        }
        if status.is_none() {
            if let Ok(Some(value)) = child.try_wait() {
                status = Some(value);
                ended = Some(Instant::now());
            }
        }
        if status.is_some() && eof.iter().all(|v| *v) {
            break;
        }
        if truncated
            || io_failed
            || Instant::now() >= deadline
            || ended.is_some_and(|when| when.elapsed() > Duration::from_millis(200))
        {
            timed_out = Instant::now() >= deadline;
            unsafe {
                super::kill(-(child.id() as i32), 9);
            }
            if status.is_none() {
                // The leader can change process groups; always target the
                // still-owned, unreaped child as well as its original group.
                let _ = child.kill();
                status = child.wait().ok();
            }
            break;
        }
        thread::sleep(Duration::from_millis(5));
    }
    let complete = eof.iter().all(|v| *v) && !io_failed;
    let code = status.and_then(|value| value.code()).unwrap_or(-1);
    println!(
        "HRNS_VM_GRADE_EXIT {code} {} {} {}",
        truncated as u8, timed_out as u8, complete as u8
    );
    println!("HRNS_VM_GRADE_STDOUT {}", hex(&buffers[0]));
    println!("HRNS_VM_GRADE_STDERR {}", hex(&buffers[1]));
    // Application test failures are data; the host decides correctness only
    // after guest shutdown. No expected answer is available in this process.
    true
}
