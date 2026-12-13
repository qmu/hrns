mod vm_node_grade;
use std::{
    fs,
    io::{Read, Write},
    os::unix::{
        net::UnixStream,
        process::{CommandExt, ExitStatusExt},
    },
    process::{Command, Stdio},
    thread,
    time::{Duration, Instant},
};
unsafe extern "C" {
    fn reboot(how: i32) -> i32;
    fn sync();
    fn kill(pid: i32, signal: i32) -> i32;
    fn open(path: *const std::ffi::c_char, flags: i32, ...) -> i32;
    fn write(fd: i32, data: *const std::ffi::c_void, count: usize) -> isize;
    fn close(fd: i32) -> i32;
    fn socket(domain: i32, kind: i32, protocol: i32) -> i32;
    fn ioctl(fd: i32, request: std::ffi::c_ulong, ...) -> i32;
    fn mount(
        source: *const std::ffi::c_char,
        target: *const std::ffi::c_char,
        kind: *const std::ffi::c_char,
        flags: usize,
        data: *const std::ffi::c_void,
    ) -> i32;
}
fn enable_loopback() -> std::io::Result<()> {
    #[repr(C, align(8))]
    struct IfReq {
        name: [u8; 16],
        flags: i16,
        padding: [u8; 22],
    }
    let mut request = IfReq {
        name: [0; 16],
        flags: 0,
        padding: [0; 22],
    };
    request.name[..2].copy_from_slice(b"lo");
    unsafe {
        let fd = socket(2, 2 | 0x80000, 0); // Linux AF_INET, SOCK_DGRAM|SOCK_CLOEXEC.
        if fd < 0 {
            return Err(std::io::Error::last_os_error());
        }
        let result = (|| {
            if ioctl(fd, 0x8913, &mut request as *mut IfReq) < 0 {
                return Err(std::io::Error::last_os_error());
            }
            request.flags |= 1; // IFF_UP; preserve the other kernel-provided flags.
            if ioctl(fd, 0x8914, &mut request as *mut IfReq) < 0 {
                return Err(std::io::Error::last_os_error());
            }
            Ok(())
        })();
        close(fd);
        result
    }
}
fn measured<'a>(command: &'a mut Command, group: &'static std::ffi::CStr) -> &'a mut Command {
    // Attach before exec so startup allocations are included. Only raw syscalls
    // run after fork; no allocator, formatting or stdio locks in pre_exec.
    unsafe {
        command.pre_exec(move || {
            let fd = open(group.as_ptr(), 1 | 0x80000); // Linux O_WRONLY|O_CLOEXEC.
            if fd < 0 {
                return Err(std::io::Error::last_os_error());
            }
            let written = write(fd, b"0".as_ptr() as *const _, 1);
            let error = std::io::Error::last_os_error();
            close(fd);
            if written != 1 {
                return Err(error);
            }
            Ok(())
        });
    }
    command
}
fn memory_setup() -> std::io::Result<()> {
    if unsafe {
        mount(
            c"cgroup2".as_ptr(),
            c"/sys/fs/cgroup".as_ptr(),
            c"cgroup2".as_ptr(),
            14,
            std::ptr::null(),
        )
    } != 0
    {
        return Err(std::io::Error::last_os_error());
    }
    fs::write("/sys/fs/cgroup/cgroup.subtree_control", b"+memory +pids")?;
    for group in ["worker", "controller", "node-check"] {
        let root = format!("/sys/fs/cgroup/{group}");
        fs::create_dir(&root)?;
        fs::write(format!("{root}/memory.max"), b"67108864")?;
        fs::write(format!("{root}/memory.swap.max"), b"0")?;
    }
    fs::create_dir("/sys/fs/cgroup/limit-check")?;
    fs::write("/sys/fs/cgroup/limit-check/memory.max", b"8388608")?;
    fs::write("/sys/fs/cgroup/limit-check/memory.swap.max", b"0")?;
    fs::create_dir("/sys/fs/cgroup/native-tests")?;
    fs::write("/sys/fs/cgroup/native-tests/memory.max", b"67108864")?;
    fs::write("/sys/fs/cgroup/native-tests/memory.swap.max", b"0")?;
    Ok(())
}

fn density_check() -> bool {
    if !fs::exists("/density-enable").unwrap_or(false) {
        println!("HRNS_VM_DENSITY skipped");
        return true;
    }
    struct Children(Vec<std::process::Child>);
    impl Drop for Children {
        fn drop(&mut self) {
            for child in &mut self.0 {
                if !matches!(child.try_wait(), Ok(Some(_))) {
                    let _ = child.kill();
                    let _ = child.wait();
                }
            }
        }
    }
    let mut children = Children(Vec::new());
    let result = (|| -> std::io::Result<(u64, usize)> {
        fs::create_dir("/sys/fs/cgroup/density")?;
        fs::write("/sys/fs/cgroup/density/memory.max", b"67108864")?;
        fs::write("/sys/fs/cgroup/density/memory.swap.max", b"0")?;
        fs::write("/sys/fs/cgroup/density/pids.max", b"32")?;
        fs::write(
            "/tmp/density.lua",
            br#"hrns.on("done", function()
  for _ = 1, 500 do
    if pcall(host.read, "release") then return end
    host.sleep(20)
  end
  error("density barrier timed out")
end)
"#,
        )?;
        for index in 0..8 {
            let root = format!("/workspace/density-{index}");
            fs::create_dir(&root)?;
            children.0.push(
                measured(
                    &mut Command::new("/hrns"),
                    c"/sys/fs/cgroup/density/cgroup.procs",
                )
                .env_clear()
                .args([
                    "--root",
                    &root,
                    "--plugin",
                    "/tmp/density.lua",
                    "--fixture",
                    "/offline.json",
                    "-p",
                    "offline density check",
                ])
                .stdin(Stdio::null())
                .stdout(Stdio::null())
                .stderr(Stdio::null())
                .spawn()?,
            );
        }
        let deadline = Instant::now() + Duration::from_secs(5);
        loop {
            let ready = (0..8).all(|index| {
                fs::read_to_string(format!("/workspace/density-{index}/.hrns/main.jsonl"))
                    .is_ok_and(|journal| journal.contains("\"type\":\"done\""))
            });
            let alive = children
                .0
                .iter_mut()
                .all(|child| matches!(child.try_wait(), Ok(None)));
            if !alive || Instant::now() >= deadline {
                return Err(std::io::Error::other("density barrier failed"));
            }
            if ready {
                break;
            }
            thread::sleep(Duration::from_millis(10));
        }
        let alive = fs::read_to_string("/sys/fs/cgroup/density/cgroup.procs")?
            .lines()
            .count();
        let peak = fs::read_to_string("/sys/fs/cgroup/density/memory.peak")?
            .trim()
            .parse::<u64>()
            .map_err(std::io::Error::other)?;
        for index in 0..8 {
            fs::write(format!("/workspace/density-{index}/release"), b"release")?;
        }
        for child in &mut children.0 {
            let deadline = Instant::now() + Duration::from_secs(2);
            loop {
                match child.try_wait()? {
                    Some(status) if status.success() => break,
                    Some(_) => return Err(std::io::Error::other("density worker failed")),
                    None if Instant::now() < deadline => thread::sleep(Duration::from_millis(10)),
                    None => return Err(std::io::Error::other("density worker did not exit")),
                }
            }
        }
        if !(0..8).all(|index| {
            fs::read(format!("/workspace/density-{index}/hello.txt"))
                .is_ok_and(|data| data == b"Hello from hrns.\n")
        }) {
            return Err(std::io::Error::other("density effects missing"));
        }
        Ok((peak, alive))
    })();
    let (peak, alive) = result.unwrap_or((0, 0));
    let ok = peak > 0 && peak <= 67108864 && alive == 8;
    println!("HRNS_VM_DENSITY 8 {peak} {alive} {ok}");
    ok
}

fn workspace_quota_check() -> std::io::Result<(bool, bool)> {
    // Dedicated guest-only mounts: never fill the worker/auth filesystems.
    for (path, target, options) in [
        (
            "/tmp/hrns-quota-bytes",
            c"/tmp/hrns-quota-bytes",
            c"size=65536,nr_inodes=16,mode=0700",
        ),
        (
            "/tmp/hrns-quota-inodes",
            c"/tmp/hrns-quota-inodes",
            c"size=1048576,nr_inodes=16,mode=0700",
        ),
    ] {
        fs::create_dir(path)?;
        if unsafe {
            mount(
                c"tmpfs".as_ptr(),
                target.as_ptr(),
                c"tmpfs".as_ptr(),
                14,
                options.as_ptr() as *const _,
            )
        } != 0
        {
            return Err(std::io::Error::last_os_error());
        }
    }
    let first = "/tmp/hrns-quota-bytes/first";
    let second = "/tmp/hrns-quota-bytes/second";
    fs::write(first, [0u8; 32768])?;
    let mut file = fs::File::create(second)?;
    let mut byte_denied = false;
    for _ in 0..32 {
        match file.write_all(&[0u8; 4096]) {
            Ok(()) => (),
            Err(error) => {
                byte_denied = error.raw_os_error() == Some(28); // Linux ENOSPC.
                break;
            }
        }
    }
    drop(file);
    let used = fs::metadata(first)?.len() + fs::metadata(second)?.len();
    fs::remove_file(first)?;
    fs::remove_file(second)?;
    fs::write(first, b"benign-control")?;
    let byte_ok = byte_denied && used <= 65536 && fs::read(first)? == b"benign-control";
    fs::remove_file(first)?;

    let mut count = 0;
    let mut inode_denied = false;
    for index in 0..64 {
        match fs::File::create_new(format!("/tmp/hrns-quota-inodes/file-{index}")) {
            Ok(file) => {
                drop(file);
                count += 1;
            }
            Err(error) => {
                inode_denied = error.raw_os_error() == Some(28);
                break;
            }
        }
    }
    let inode_ok = if inode_denied && (1..16).contains(&count) {
        fs::remove_file("/tmp/hrns-quota-inodes/file-0")?;
        fs::write("/tmp/hrns-quota-inodes/control", b"benign-control")?;
        fs::read("/tmp/hrns-quota-inodes/control")? == b"benign-control"
    } else {
        false
    };
    Ok((byte_ok, inode_ok))
}
fn node_check() -> bool {
    if !fs::exists("/usr/local/bin/node").unwrap_or(false) {
        println!("HRNS_VM_NODE skipped");
        return true;
    }
    let mut good = true;
    for (args, expected) in [
        (vec!["--version"], None),
        (
            vec![
                "--max-old-space-size=32",
                "-e",
                "process.stdout.write(JSON.stringify([1,2,3].map(x=>x*2)))",
            ],
            Some("[2,4,6]"),
        ),
    ] {
        let result = measured(
            &mut Command::new("/usr/local/bin/node"),
            c"/sys/fs/cgroup/node-check/cgroup.procs",
        )
        .env_clear()
        .args(args)
        .output();
        match result {
            Ok(result) => {
                let text = String::from_utf8_lossy(&result.stdout);
                good &= result.status.success();
                eprint!("{}", String::from_utf8_lossy(&result.stderr));
                if let Some(expected) = expected {
                    good &= text == expected;
                } else {
                    println!("HRNS_VM_NODE_VERSION {}", text.trim());
                    good &= text.starts_with('v');
                }
            }
            Err(error) => {
                println!("HRNS_VM_NODE_ERROR {error}");
                good = false;
            }
        }
    }
    println!("HRNS_VM_NODE {good}");
    good
}
fn native_tests_check() -> bool {
    if !fs::exists("/native-tests").unwrap_or(false) {
        println!("HRNS_VM_NATIVE_TESTS skipped");
        return true;
    }
    if let Err(error) = enable_loopback() {
        println!("HRNS_VM_LOOPBACK_FAILED {error}");
        return false;
    }
    let result = measured(
        &mut Command::new("/native-tests"),
        c"/sys/fs/cgroup/native-tests/cgroup.procs",
    )
    .env_clear()
    .arg("--test-threads=1")
    .output();
    let mut good = false;
    if let Ok(result) = result {
        print!("{}", String::from_utf8_lossy(&result.stdout));
        eprint!("{}", String::from_utf8_lossy(&result.stderr));
        good = result.status.success();
    }
    let peak = fs::read_to_string("/sys/fs/cgroup/native-tests/memory.peak")
        .ok()
        .and_then(|v| v.trim().parse::<u64>().ok());
    match peak {
        Some(bytes) if bytes > 0 && bytes <= 67108864 => {
            println!("HRNS_VM_NATIVE_TEST_MEMORY {bytes}")
        }
        _ => good = false,
    }
    println!("HRNS_VM_NATIVE_TESTS {good}");
    good
}
fn limit_check() -> bool {
    let result = measured(
        &mut Command::new("/init"),
        c"/sys/fs/cgroup/limit-check/cgroup.procs",
    )
    .env_clear()
    .arg("--memory-pressure")
    .status();
    let killed = result.is_ok_and(|status| status.signal() == Some(9));
    let events = fs::read_to_string("/sys/fs/cgroup/limit-check/memory.events").unwrap_or_default();
    let oom = events
        .lines()
        .find_map(|line| line.strip_prefix("oom_kill "))
        .and_then(|v| v.parse::<u64>().ok());
    killed && oom.is_some_and(|count| count > 0)
}
fn memory_report() -> bool {
    let mut good = true;
    for group in ["worker", "controller"] {
        let peak = fs::read_to_string(format!("/sys/fs/cgroup/{group}/memory.peak"))
            .ok()
            .and_then(|v| v.trim().parse::<u64>().ok());
        let events =
            fs::read_to_string(format!("/sys/fs/cgroup/{group}/memory.events")).unwrap_or_default();
        let oom = events
            .lines()
            .find_map(|line| line.strip_prefix("oom_kill "))
            .and_then(|v| v.parse::<u64>().ok());
        match (peak, oom) {
            (Some(bytes), Some(0)) if bytes > 0 && bytes <= 67108864 => {
                println!("HRNS_VM_MEMORY {group} {bytes}")
            }
            _ => {
                println!("HRNS_VM_MEMORY_FAILED {group}");
                good = false;
            }
        }
    }
    good
}
fn broker_check() -> bool {
    let Ok(mut child) = measured(
        &mut Command::new("/hrns-control"),
        c"/sys/fs/cgroup/controller/cgroup.procs",
    )
    .env_clear()
    .args([
        "serve",
        "--auth-dir",
        "/auth",
        "--run-dir",
        "/workspace/broker",
        "--model",
        "fixture",
        "--max-requests",
        "1",
    ])
    .stdout(Stdio::null())
    .stderr(Stdio::null())
    .spawn() else {
        return false;
    };
    let ready = Instant::now() + Duration::from_secs(3);
    let socket = "/workspace/broker/inference.sock";
    while !fs::exists(socket).unwrap_or(false) && Instant::now() < ready {
        thread::sleep(Duration::from_millis(10));
    }
    let wire_ok = (|| -> Option<()> {
        let mut stream = UnixStream::connect(socket).ok()?;
        stream.set_read_timeout(Some(Duration::from_secs(2))).ok()?;
        stream.set_write_timeout(Some(Duration::from_secs(2))).ok()?;
        let body = br#"{"model":"fixture","input":[{"role":"user","content":"hello"}],"reasoning":{"effort":"low"},"store":false,"stream":true,"include":["reasoning.encrypted_content"],"max_output_tokens":2048}"#;
        stream.write_all(&(body.len() as u32).to_be_bytes()).ok()?;
        stream.write_all(body).ok()?;
        let mut prefix = [0u8;4];stream.read_exact(&mut prefix).ok()?;
        let size = u32::from_be_bytes(prefix) as usize;
        if size > 1024 * 1024 { return None; }
        let mut response = vec![0;size];stream.read_exact(&mut response).ok()?;
        String::from_utf8(response).ok()?.contains("\"kind\":\"auth\"").then_some(())
    })().is_some();
    unsafe {
        kill(child.id() as i32, 15);
    }
    let stop = Instant::now() + Duration::from_secs(3);
    while Instant::now() < stop {
        if let Ok(Some(status)) = child.try_wait() {
            return wire_ok
                && status.success()
                && !fs::exists(socket).unwrap_or(true)
                && fs::read_to_string("/workspace/broker/budget.json")
                    .is_ok_and(|text| text.contains("\"requests\":1"));
        }
        thread::sleep(Duration::from_millis(10));
    }
    let _ = child.kill();
    false
}
fn finish(good: bool) -> ! {
    println!("HRNS_VM_RESULT {}", if good { "pass" } else { "fail" });
    unsafe {
        sync();
        reboot(0x4321fedc);
    }
    loop {
        thread::sleep(Duration::from_secs(1));
    }
}
fn main() {
    if std::env::args().nth(1).as_deref() == Some("--pids-pressure") {
        use std::sync::{
            Arc,
            atomic::{AtomicBool, Ordering},
        };
        let stop = Arc::new(AtomicBool::new(false));
        let mut threads = Vec::new();
        let mut denied = false;
        for _ in 0..128 {
            let stop = stop.clone();
            match thread::Builder::new().stack_size(32768).spawn(move || {
                while !stop.load(Ordering::Relaxed) {
                    thread::sleep(Duration::from_millis(5));
                }
            }) {
                Ok(handle) => threads.push(handle),
                Err(error) => {
                    denied = error.raw_os_error() == Some(11);
                    break;
                }
            }
        }
        let count = threads.len();
        stop.store(true, Ordering::Relaxed);
        for handle in threads {
            let _ = handle.join();
        }
        std::process::exit(if denied && count == 63 { 0 } else { 1 });
    }
    if std::env::args().nth(1).as_deref() == Some("--memory-pressure") {
        let mut bytes = vec![0u8; 64 * 1024 * 1024];
        for page in bytes.chunks_mut(4096) {
            unsafe {
                std::ptr::write_volatile(page.as_mut_ptr(), 1);
            }
        }
        std::hint::black_box(bytes);
        return;
    }
    println!("HRNS_VM_BEGIN");
    unsafe {
        for path in [
            b"/workspace\0".as_slice(),
            b"/auth\0".as_slice(),
            b"/tmp\0".as_slice(),
        ] {
            let code = mount(
                c"tmpfs".as_ptr(),
                path.as_ptr() as *const std::ffi::c_char,
                c"tmpfs".as_ptr(),
                14, // Linux MS_NOSUID | MS_NODEV | MS_NOEXEC, guest data only.
                c"size=8m,mode=0700".as_ptr() as *const _,
            );
            if code != 0 {
                println!("HRNS_VM_MOUNT_FAILED {}", std::io::Error::last_os_error());
                finish(false);
            }
        }
    }
    if let Err(error) = memory_setup() {
        println!("HRNS_VM_MEMORY_SETUP_FAILED {error}");
        finish(false);
    }
    let worker = measured(
        &mut Command::new("/hrns"),
        c"/sys/fs/cgroup/worker/cgroup.procs",
    )
    .env_clear()
    .args([
        "--root",
        "/workspace",
        "--fixture",
        "/offline.json",
        "--json",
        "-p",
        "offline ARM64 verification",
    ])
    .output();
    let mut good = false;
    if let Ok(result) = worker {
        print!("{}", String::from_utf8_lossy(&result.stdout));
        eprint!("{}", String::from_utf8_lossy(&result.stderr));
        good = result.status.success()
            && fs::read("/workspace/hello.txt").ok().as_deref() == Some(b"Hello from hrns.\n");
    }
    let status = measured(
        &mut Command::new("/hrns-control"),
        c"/sys/fs/cgroup/controller/cgroup.procs",
    )
    .env_clear()
    .args(["status", "--auth-dir", "/auth"])
    .output();
    if let Ok(result) = status {
        println!(
            "HRNS_VM_CONTROL {} {}",
            result.status.success(),
            String::from_utf8_lossy(&result.stdout)
        );
        good &= result.status.success();
    } else {
        good = false;
    }
    let broker_ok = broker_check();
    println!("HRNS_VM_BROKER {broker_ok}");
    let memory_ok = memory_report();
    let limit_ok = limit_check();
    println!("HRNS_VM_LIMIT {limit_ok}");
    let tests_ok = native_tests_check();
    let (byte_quota_ok, inode_quota_ok) = workspace_quota_check().unwrap_or((false, false));
    println!("HRNS_VM_WORKSPACE_BYTES {byte_quota_ok}");
    println!("HRNS_VM_WORKSPACE_INODES {inode_quota_ok}");
    let node_ok = node_check();
    let grading_ok = vm_node_grade::run();
    let density_ok = density_check();
    finish(
        good && broker_ok
            && memory_ok
            && limit_ok
            && tests_ok
            && byte_quota_ok
            && inode_quota_ok
            && node_ok
            && grading_ok
            && density_ok,
    );
}
