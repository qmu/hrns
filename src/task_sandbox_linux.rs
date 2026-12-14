//! Rootless Linux task launcher. The helper is a fresh copy of this executable,
//! not a pre_exec callback in a multi-threaded worker. No external runtime/tool.
use super::{Prepared, Temporary};
use crate::error::{Context, Result};
use serde_json::{Value, json};
use std::{ffi::CString, fs::{self, File}, io::{Read, Seek, Write},
    os::{fd::{AsRawFd, FromRawFd}, unix::{ffi::OsStrExt, fs::{MetadataExt, OpenOptionsExt, PermissionsExt}, process::CommandExt}},
    path::{Component, Path, PathBuf}, process::Command};

const SEALS: i32 = libc::F_SEAL_SEAL | libc::F_SEAL_WRITE | libc::F_SEAL_GROW | libc::F_SEAL_SHRINK;
const ENVELOPE: usize = 65536;

fn cpath(path: &Path) -> Result<CString> { Ok(CString::new(path.as_os_str().as_bytes())?) }
fn text(path: &Path) -> Result<&str> { path.to_str().context("task boundary requires UTF-8 paths") }
fn absolute(value: &str) -> Result<PathBuf> {
    let path = PathBuf::from(value);
    if !path.is_absolute() || path.components().any(|c| matches!(c, Component::ParentDir)) {
        bail!("invalid task boundary absolute path");
    }
    Ok(path)
}
fn checked(code: i32, context: &str) -> Result<()> {
    if code == -1 { return Err(crate::err!("{context}: {}", std::io::Error::last_os_error())); }
    Ok(())
}

pub(crate) fn prepare(program: &Path, argv: &[String], root: &Path) -> Result<Prepared> {
    architecture()?;
    if unsafe { libc::geteuid() == 0 || libc::getuid() == 0 } {
        bail!("native task command boundary requires an unprivileged user");
    }
    let root = root.canonicalize()?;
    crate::task_roots::check(&root)?;
    crate::task_roots::check_approval_mount(&root)?;
    // A native persistent workspace already has this private directory. Never
    // create state for an ephemeral child merely to install a mask.
    let _private = crate::confined::Confined::private_state_existing(&root)
        .context("native task boundary needs existing private workspace state; select an isolated executor")?;
    let invoked = if program.is_absolute() { program.to_owned() } else { root.join(program) };
    let resolved = invoked.canonicalize()?;
    let meta = resolved.metadata()?;
    if !meta.is_file() || meta.permissions().mode() & 0o111 == 0 || meta.permissions().mode() & 0o6000 != 0 {
        bail!("task program must be an executable regular file without set-id permissions");
    }
    if crate::task_roots::managed_paths()?.iter().any(|p| resolved.starts_with(p))
        || resolved.starts_with(root.join(".hrns")) { bail!("task program is in managed parent state"); }
    let temporary = Temporary::new()?;
    if temporary.0.starts_with(&root) { bail!("task boundary temporary directory must be outside workspace"); }
    let rootfs = temporary.0.join("rootfs"); fs::create_dir(&rootfs)?;
    let mut reads = Vec::new();
    for path in ["/bin", "/sbin", "/usr/bin", "/usr/sbin", "/usr/lib", "/usr/lib64",
        "/usr/libexec", "/usr/share", "/usr/include", "/lib", "/lib64",
        "/etc/alternatives", "/etc/ld.so.cache", "/etc/ssl/openssl.cnf", "/etc/ssl/certs"] {
        let path = PathBuf::from(path);
        if path.exists() { reads.push(json!({"source":text(&path.canonicalize()?)?,"target":text(&path)?})); }
    }
    let home = std::env::var_os("HOME").map(PathBuf::from);
    if let Some(home) = &home {
        for suffix in [".rustup/toolchains", ".rustup/settings.toml", ".rustup/update-hashes", ".cargo/bin"] {
            let path = home.join(suffix);
            if path.exists() { reads.push(json!({"source":text(&path.canonicalize()?)?,"target":text(&path)?})); }
        }
        let registry = home.join(".cargo/registry");
        if registry.is_dir() { reads.push(json!({"source":text(&registry.canonicalize()?)?,"target":"/tmp/cargo/registry"})); }
    }
    // Toolchains installed outside HOME (e.g. official Rust images: CARGO_HOME
    // and RUSTUP_HOME under /usr/local). Binaries keep their path so PATH
    // still resolves; rustup state is exposed where RUSTUP_HOME will point.
    let absolute_env = |key: &str| std::env::var_os(key).map(PathBuf::from).filter(|p| p.is_absolute());
    if let Some(cargo) = absolute_env("CARGO_HOME") {
        let bin = cargo.join("bin");
        if bin.is_dir() && !reads.iter().any(|r| r["target"] == json!(text(&bin).unwrap_or_default())) {
            reads.push(json!({"source":text(&bin.canonicalize()?)?,"target":text(&bin)?}));
        }
        let registry = cargo.join("registry");
        if registry.is_dir() && !reads.iter().any(|r| r["target"] == json!("/tmp/cargo/registry")) {
            reads.push(json!({"source":text(&registry.canonicalize()?)?,"target":"/tmp/cargo/registry"}));
        }
    }
    if let (Some(rustup), Some(home)) = (absolute_env("RUSTUP_HOME"), &home) {
        for suffix in ["toolchains", "settings.toml"] {
            let (path, target) = (rustup.join(suffix), home.join(".rustup").join(suffix));
            if path.exists() && !reads.iter().any(|r| r["target"] == json!(text(&target).unwrap_or_default())) {
                reads.push(json!({"source":text(&path.canonicalize()?)?,"target":text(&target)?}));
            }
        }
    }
    // Programs below the workspace/read grants are already visible. An exact
    // file binding otherwise preserves the invocation name of multicall tools.
    if !invoked.starts_with(&root) && !reads.iter().any(|r|
        Path::new(r["source"].as_str().unwrap()).is_dir()
            && invoked.starts_with(r["target"].as_str().unwrap())) {
        reads.push(json!({"source":text(&resolved)?,"target":text(&invoked)?}));
    }
    let body = serde_json::to_vec(&json!({"root":text(&root)?,"rootfs":text(&rootfs)?,
        "invoked":text(&invoked)?,"argv":argv,"reads":reads,
        "original_home":home.as_ref().map(|p|text(p)).transpose()?,"parent_pid":std::process::id()}))?;
    if body.len() > ENVELOPE { bail!("native task boundary envelope too large"); }
    let fd = unsafe { libc::memfd_create(c"hrns-task-spec".as_ptr(), libc::MFD_CLOEXEC | libc::MFD_ALLOW_SEALING) };
    if fd < 0 { return Err(std::io::Error::last_os_error().into()); }
    let mut spec = unsafe { File::from_raw_fd(fd) };
    spec.write_all(&body)?; spec.rewind()?;
    checked(unsafe { libc::fcntl(fd, libc::F_ADD_SEALS, SEALS) }, "sealing task boundary envelope")?;
    let executable = helper_executable(&root)?;
    let mut command = crate::spawn::control_executable(format!("/proc/self/fd/{}", executable.as_raw_fd()));
    command.args(["__native-task", &fd.to_string()]).env_clear().env(crate::spawn::LAUNCHED,"1");
    if let Some(home) = &home { command.env("HOME", home); }
    for key in ["LANG", "LC_ALL", "TERM"] {
        if let Some(value) = std::env::var_os(key) { command.env(key, value); }
    }
    // Only the sealed public spec survives exec; executable is CLOEXEC and is
    // held by Prepared until spawn has resolved its descriptor-relative path.
    unsafe { command.pre_exec(move || {
        if libc::fcntl(fd, libc::F_SETFD, 0) == -1 { return Err(std::io::Error::last_os_error()); }
        Ok(())
    }); }
    Ok(Prepared {command, _temporary:temporary, _descriptors:vec![spec, executable]})
}

#[cfg(not(test))]
fn helper_executable(_root: &Path) -> Result<File> {
    Ok(File::open("/proc/self/exe")?)
}

// libtest supplies its own main and cannot dispatch __native-task. Only test
// builds accept an explicit ordinary hrns binary; production always self-execs.
#[cfg(test)]
fn helper_executable(root: &Path) -> Result<File> {
    let path = std::env::var_os("HRNS_TEST_NATIVE_EXECUTABLE")
        .context("Linux exec tests require HRNS_TEST_NATIVE_EXECUTABLE pointing to a normal hrns binary")?;
    let path = PathBuf::from(path).canonicalize()?;
    if path.starts_with(root) { bail!("test helper must be outside the writable workspace"); }
    let file = File::open(path)?;
    let meta = file.metadata()?;
    if !meta.is_file() || meta.permissions().mode() & 0o111 == 0 || meta.permissions().mode() & 0o6000 != 0 {
        bail!("test helper must be an executable regular file without set-id permissions");
    }
    Ok(file)
}

struct Binding { file: File, source: PathBuf, target: PathBuf, directory: bool }
impl Binding {
    fn pin(source: &Path, target: PathBuf, protected: &[PathBuf]) -> Result<Self> {
        let file = fs::OpenOptions::new().read(true).custom_flags(libc::O_PATH | libc::O_NOFOLLOW | libc::O_CLOEXEC).open(source)?;
        let meta = file.metadata()?;
        if !meta.is_file() && !meta.is_dir() { bail!("task read grant must be a file or directory"); }
        let actual = fs::read_link(format!("/proc/self/fd/{}", file.as_raw_fd()))?;
        if protected.iter().any(|p| actual.starts_with(p) || meta.is_dir() && p.starts_with(&actual)) {
            bail!("task read grant overlaps managed parent state");
        }
        Ok(Self {file, source:actual, target, directory:meta.is_dir()})
    }
    fn rebase(&mut self)->Result<()> {
        // An O_PATH handle opened before CLONE_NEWNS retains its old mount
        // object. MS_BIND rejects that foreign-mount path (EINVAL). Reopen in
        // the cloned namespace and require exactly the originally pinned inode.
        let file=fs::OpenOptions::new().read(true)
            .custom_flags(libc::O_PATH|libc::O_NOFOLLOW|libc::O_CLOEXEC).open(&self.source)?;
        let before=self.file.metadata()?;let after=file.metadata()?;
        if before.dev()!=after.dev() || before.ino()!=after.ino() || before.file_type()!=after.file_type() {
            bail!("task mount source changed while entering its namespace");
        }
        self.file=file;
        Ok(())
    }
}
fn mount(source: Option<&Path>, target: &Path, kind: Option<&str>, flags: libc::c_ulong, data: Option<&str>) -> Result<()> {
    let source=source.map(cpath).transpose()?; let target=cpath(target)?;
    let kind=kind.map(CString::new).transpose()?; let data=data.map(CString::new).transpose()?;
    let context=format!("installing task filesystem boundary (flags={flags:#x}, fs={})",
        kind.as_ref().map_or("bind/remount", |p|p.to_str().unwrap_or("invalid")));
    checked(unsafe { libc::mount(source.as_ref().map_or(std::ptr::null(), |p|p.as_ptr()), target.as_ptr(),
        kind.as_ref().map_or(std::ptr::null(), |p|p.as_ptr()), flags,
        data.as_ref().map_or(std::ptr::null(), |p|p.as_ptr().cast())) }, &context)
}
fn destination(rootfs: &Path, target: &Path, directory: bool) -> Result<PathBuf> {
    let target=rootfs.join(target.strip_prefix("/")?);
    if directory { fs::create_dir_all(&target)?; }
    else {
        fs::create_dir_all(target.parent().context("task mount parent missing")?)?;
        fs::OpenOptions::new().write(true).create_new(true).open(&target)?;
    }
    Ok(target)
}
fn bind(file: &File, target: &Path, readonly: bool, device: bool) -> Result<()> {
    let source=PathBuf::from(format!("/proc/self/fd/{}",file.as_raw_fd()));
    mount(Some(&source),target,None,libc::MS_BIND,None)?;
    let mut flags=libc::MS_BIND | libc::MS_REMOUNT | libc::MS_NOSUID;
    // Lower-privilege mount namespaces lock inherited security/atime flags.
    // Preserve them; a read grant must never clear noexec, nodev or readonly.
    let mut state:libc::statvfs=unsafe {std::mem::zeroed()};
    checked(unsafe {libc::statvfs(cpath(target)?.as_ptr(),&mut state)},"reading task mount flags")?;
    let inherited=state.f_flag;
    // Linux UAPI/musl sys/statvfs.h; Rust libc does not export this for musl.
    const STATFS_RELATIME:libc::c_ulong=4096;
    for (old,new) in [(libc::ST_RDONLY,libc::MS_RDONLY),(libc::ST_NOSUID,libc::MS_NOSUID),
        (libc::ST_NODEV,libc::MS_NODEV),(libc::ST_NOEXEC,libc::MS_NOEXEC),
        (libc::ST_NOATIME,libc::MS_NOATIME),(libc::ST_NODIRATIME,libc::MS_NODIRATIME),
        (STATFS_RELATIME,libc::MS_RELATIME),(libc::ST_SYNCHRONOUS,libc::MS_SYNCHRONOUS)] {
        if inherited & old != 0 {flags |= new;}
    }
    if inherited & (libc::ST_NOATIME|STATFS_RELATIME)==0 {flags |= libc::MS_STRICTATIME;}
    if !device { flags |= libc::MS_NODEV; }
    if readonly { flags |= libc::MS_RDONLY; }
    mount(None,target,None,flags,None)
}
fn parent_guard(expected: Option<libc::pid_t>, pipe: Option<i32>) -> Result<()> {
    checked(unsafe {libc::prctl(libc::PR_SET_PDEATHSIG,libc::SIGKILL as libc::c_ulong,0 as libc::c_ulong,0 as libc::c_ulong,0 as libc::c_ulong)}, "setting task parent-death guard")?;
    if expected.is_some_and(|pid|unsafe {libc::getppid()} != pid) { bail!("task parent exited before boundary setup"); }
    if let Some(fd)=pipe {
        let mut state=libc::pollfd {fd,events:libc::POLLIN,revents:0};
        checked(unsafe {libc::poll(&mut state,1,0)}, "checking task parent guard")?;
        if state.revents & libc::POLLHUP != 0 { bail!("task parent exited before namespace init"); }
    }
    Ok(())
}
fn status_code(status:i32)->i32 {
    if libc::WIFEXITED(status) {libc::WEXITSTATUS(status)} else {128+libc::WTERMSIG(status)}
}
fn wait_for(pid:i32)->Result<i32> {
    let mut status=0;
    loop {
        let code=unsafe {libc::waitpid(pid,&mut status,0)};
        if code==pid {return Ok(status_code(status));}
        if code<0 && std::io::Error::last_os_error().kind()!=std::io::ErrorKind::Interrupted {
            return Err(std::io::Error::last_os_error().into());
        }
    }
}
fn drop_capabilities()->Result<()> {
    checked(unsafe {libc::prctl(libc::PR_SET_SECUREBITS,15 as libc::c_ulong,0 as libc::c_ulong,0 as libc::c_ulong,0 as libc::c_ulong)},"locking task securebits")?;
    checked(unsafe {libc::prctl(libc::PR_CAP_AMBIENT,libc::PR_CAP_AMBIENT_CLEAR_ALL as libc::c_ulong,0 as libc::c_ulong,0 as libc::c_ulong,0 as libc::c_ulong)},"clearing task ambient capabilities")?;
    for bit in 0..64 {
        let code=unsafe {libc::prctl(libc::PR_CAPBSET_DROP,bit as libc::c_ulong,0 as libc::c_ulong,0 as libc::c_ulong,0 as libc::c_ulong)};
        if code<0 && std::io::Error::last_os_error().raw_os_error()!=Some(libc::EINVAL) {
            return Err(std::io::Error::last_os_error().into());
        }
    }
    #[repr(C)] struct Header {version:u32,pid:i32}
    #[repr(C)] #[derive(Clone,Copy)] struct Data {effective:u32,permitted:u32,inheritable:u32}
    let header=Header {version:0x20080522,pid:0};
    let data=[Data{effective:0,permitted:0,inheritable:0};2];
    checked(unsafe {libc::syscall(libc::SYS_capset,&header as *const Header,data.as_ptr()) as i32},"dropping task capabilities")?;
    checked(unsafe {libc::prctl(libc::PR_SET_NO_NEW_PRIVS,1 as libc::c_ulong,0 as libc::c_ulong,0 as libc::c_ulong,0 as libc::c_ulong)},"setting task no-new-privileges")
}

fn architecture()->Result<u32> {
    if !cfg!(target_endian="little") {bail!("native Linux task boundary requires a little-endian ABI");}
    #[cfg(target_arch="x86_64")] {Ok(0xc000003e)}
    #[cfg(target_arch="aarch64")] {Ok(0xc00000b7)}
    #[cfg(target_arch="arm")] {Ok(0x40000028)}
    #[cfg(target_arch="x86")] {Ok(0x40000003)}
    #[cfg(not(any(target_arch="x86_64",target_arch="aarch64",target_arch="arm",target_arch="x86")))]
    {bail!("native Linux task boundary does not support this architecture")}
}
fn filter_rules()->Result<Vec<libc::sock_filter>> {
    let stmt=|code:u16,k:u32|libc::sock_filter{code,jt:0,jf:0,k};
    let jump=|k:u32,jt:u8,jf:u8|libc::sock_filter{code:0x15,jt,jf,k};
    let deny=libc::SECCOMP_RET_ERRNO | libc::EPERM as u32;
    let allow=libc::SECCOMP_RET_ALLOW;
    let mut rules=vec![stmt(0x20,4),jump(architecture()?,1,0),stmt(0x06,libc::SECCOMP_RET_KILL_PROCESS),stmt(0x20,0)];
    #[cfg(target_arch="x86_64")]
    {rules.push(libc::sock_filter{code:0x35,jt:0,jf:1,k:0x40000000});rules.push(stmt(0x06,libc::SECCOMP_RET_ERRNO|libc::ENOSYS as u32));}
    // Unknown clone3 flags live behind a pointer. ENOSYS gives libc's normal
    // fallback to inspectable clone(2), as with common container policies.
    rules.extend([jump(libc::SYS_clone3 as u32,0,1),stmt(0x06,libc::SECCOMP_RET_ERRNO|libc::ENOSYS as u32)]);
    let clone_allowed=0x7fu32 | 0x100 | 0x200 | 0x400 | 0x800 | 0x1000 | 0x4000 | 0x8000 |
        0x10000 | 0x40000 | 0x80000 | 0x100000 | 0x200000 | 0x400000 | 0x800000 | 0x1000000;
    rules.extend([jump(libc::SYS_clone as u32,0,7),stmt(0x20,20),jump(0,1,0),stmt(0x06,deny),
        stmt(0x20,16),libc::sock_filter{code:0x45,jt:0,jf:1,k:!clone_allowed},stmt(0x06,deny),stmt(0x06,allow)]);
    rules.extend([jump(libc::SYS_prctl as u32,0,4),stmt(0x20,16),jump(libc::PR_SET_PDEATHSIG as u32,0,1),stmt(0x06,deny),stmt(0x06,allow)]);
    let blocked=[libc::SYS_unshare,libc::SYS_setns,libc::SYS_mount,libc::SYS_umount2,
        libc::SYS_pivot_root,libc::SYS_chroot,libc::SYS_ptrace,libc::SYS_process_vm_readv,
        libc::SYS_process_vm_writev,libc::SYS_pidfd_getfd,libc::SYS_open_by_handle_at,
        libc::SYS_bpf,libc::SYS_perf_event_open,libc::SYS_keyctl,libc::SYS_add_key,libc::SYS_request_key,
        libc::SYS_init_module,libc::SYS_finit_module,libc::SYS_delete_module,libc::SYS_io_uring_setup,
        libc::SYS_socket,libc::SYS_connect,libc::SYS_bind,libc::SYS_listen,libc::SYS_accept4,
        libc::SYS_linkat,libc::SYS_mknodat];
    for nr in blocked {rules.extend([jump(nr as u32,0,1),stmt(0x06,deny)]);}
    #[cfg(any(target_arch="x86_64",target_arch="x86",target_arch="arm"))]
    for nr in [libc::SYS_link,libc::SYS_mknod] {rules.extend([jump(nr as u32,0,1),stmt(0x06,deny)]);}
    #[cfg(target_arch="x86")]
    rules.extend([jump(libc::SYS_socketcall as u32,0,1),stmt(0x06,deny)]);
    rules.push(stmt(0x06,allow));
    Ok(rules)
}
fn filter()->Result<()> {
    let mut rules=filter_rules()?;
    let program=libc::sock_fprog {len:rules.len() as u16,filter:rules.as_mut_ptr()};
    checked(unsafe {libc::syscall(libc::SYS_seccomp,1,0,&program as *const libc::sock_fprog) as i32},"installing task syscall boundary")
}

pub(crate) fn run_internal(args:Vec<String>)->Result<()> {
    run_boundary(args).map_err(|error| {
        let text=error.to_string();
        let denied=text.contains("Permission denied") || text.contains("Operation not permitted");
        let restricted=fs::read_to_string("/proc/sys/kernel/apparmor_restrict_unprivileged_userns")
            .is_ok_and(|v| v.trim()=="1");
        if denied && restricted {
            crate::err!("{text}; this host restricts unprivileged user namespaces \
                (kernel.apparmor_restrict_unprivileged_userns=1, Ubuntu 24.04+), so the task boundary \
                cannot be built. An administrator can install packaging/apparmor/hrns for this binary; \
                see docs/linux-task-boundary.md")
        } else { error }
    })
}

fn run_boundary(args:Vec<String>)->Result<()> {
    if args.len()!=1 {bail!("invalid native task helper invocation");}
    let fd=args[0].parse::<i32>()?;
    let seals=unsafe{libc::fcntl(fd,libc::F_GET_SEALS)};
    if fd<3 || seals<0 || seals & SEALS != SEALS {bail!("native task helper requires a sealed envelope");}
    let spec:Value={let file=unsafe{File::from_raw_fd(fd)};let mut bytes=Vec::new();
        file.take(ENVELOPE as u64+1).read_to_end(&mut bytes)?;
        if bytes.len()>ENVELOPE {bail!("native task boundary envelope too large");}
        serde_json::from_slice(&bytes)?};
    let object=spec.as_object().context("native task envelope must be an object")?;
    if object.len()!=7 || object.keys().any(|k| !["root","rootfs","invoked","argv","reads","original_home","parent_pid"].contains(&k.as_str())) {
        bail!("invalid native task envelope fields");
    }
    if unsafe{libc::geteuid()==0 || libc::getuid()==0} {bail!("native task helper requires an unprivileged user");}
    let path=|key:&str|absolute(spec[key].as_str().context("native task envelope path missing")?);
    let root=path("root")?.canonicalize()?;let rootfs=path("rootfs")?.canonicalize()?;
    crate::task_roots::check(&root)?;
    crate::task_roots::check_approval_mount(&root)?;
    let state=crate::confined::Confined::private_state_existing(&root)?;
    let parent=rootfs.parent().context("task private directory missing")?.metadata()?;
    if rootfs.starts_with(&root) || parent.uid()!=unsafe{libc::geteuid()} || parent.mode()&0o077!=0 {
        bail!("invalid native task private directory");
    }
    let protected=crate::task_roots::managed_paths()?;
    let reads=spec["reads"].as_array().context("native task read grants missing")?;
    if reads.len()>32 {bail!("too many native task read grants");}
    let mut bindings=Vec::new();
    for row in reads {
        if row.as_object().is_none_or(|r|r.len()!=2) {bail!("invalid native task read grant");}
        let source=absolute(row["source"].as_str().context("task read source missing")?)?;
        let target=absolute(row["target"].as_str().context("task read target missing")?)?;
        if target.starts_with(&root) {bail!("task read grant must not replace writable workspace data");}
        bindings.push(Binding::pin(&source,target,&protected)?);
    }
    let mut workspace=Binding::pin(&root,root.clone(),&[])?;
    let _invoked=path("invoked")?;
    let argv=spec["argv"].as_array().context("task argv missing")?;
    if argv.len()>127 || argv.iter().any(|v|v.as_str().is_none())
        || argv.iter().filter_map(Value::as_str).map(str::len).sum::<usize>()>32768 {
        bail!("task argv exceeds bound or has an invalid type");
    }
    if !spec["original_home"].is_null() {
        absolute(spec["original_home"].as_str().context("invalid original task home")?)?;
    }
    let parent_pid=spec["parent_pid"].as_i64().filter(|n|*n>0 && *n<=i32::MAX as i64).context("invalid task parent identity")? as i32;
    parent_guard(Some(parent_pid),None)?;
    let uid=unsafe{libc::geteuid()};let gid=unsafe{libc::getegid()};
    checked(unsafe{libc::unshare(libc::CLONE_NEWUSER|libc::CLONE_NEWNS|libc::CLONE_NEWNET|libc::CLONE_NEWIPC|libc::CLONE_NEWPID|libc::CLONE_NEWUTS)},
        "creating rootless task namespaces (an isolated executor is required if unavailable)")?;
    fs::write("/proc/self/setgroups","deny").context("writing task user namespace map (setgroups)")?;
    fs::write("/proc/self/uid_map",format!("0 {uid} 1")).context("writing task user namespace map (uid)")?;
    fs::write("/proc/self/gid_map",format!("0 {gid} 1")).context("writing task user namespace map (gid)")?;
    parent_guard(Some(parent_pid),None)?;
    mount(None,Path::new("/"),None,libc::MS_REC|libc::MS_PRIVATE,None)?;
    for binding in &mut bindings {binding.rebase()?;}
    workspace.rebase()?;
    mount(None,&rootfs,Some("tmpfs"),libc::MS_NOSUID|libc::MS_NODEV,Some("size=8m,nr_inodes=2048,mode=0755"))?;
    let tmp=destination(&rootfs,Path::new("/tmp"),true)?;
    mount(None,&tmp,Some("tmpfs"),libc::MS_NOSUID|libc::MS_NODEV,Some("size=128m,nr_inodes=4096,mode=1777"))?;
    for dir in ["home","cargo"] {fs::create_dir(tmp.join(dir))?;}
    for (index,binding) in bindings.iter().enumerate() {
        let target=destination(&rootfs,&binding.target,binding.directory)?;
        bind(&binding.file,&target,true,false).map_err(|error|crate::err!("task read grant {index}: {error}"))?;
    }
    let work=destination(&rootfs,&root,true)?;
    bind(&workspace.file,&work,false,false)?;
    mount(None,&work.join(".hrns"),Some("tmpfs"),libc::MS_RDONLY|libc::MS_NOSUID|libc::MS_NODEV|libc::MS_NOEXEC,Some("size=4096,nr_inodes=1,mode=0000"))?;
    fs::create_dir_all(rootfs.join("etc"))?;
    fs::write(rootfs.join("etc/passwd"),"task:x:0:0:task:/tmp/home:/bin/sh\n")?;
    fs::write(rootfs.join("etc/group"),"task:x:0:\n")?;
    for name in ["null","zero","random","urandom"] {
        let source=File::open(format!("/dev/{name}"))?;
        let target=destination(&rootfs,&PathBuf::from(format!("/dev/{name}")),false)?;
        bind(&source,&target,name!="null",true)?;
    }
    std::os::unix::fs::symlink("/proc/self/fd",rootfs.join("dev/fd"))?;
    for (name,n) in [("stdin",0),("stdout",1),("stderr",2)] {
        std::os::unix::fs::symlink(format!("/proc/self/fd/{n}"),rootfs.join("dev").join(name))?;
    }
    fs::create_dir(rootfs.join("proc"))?;
    let mut guard=[0;2];checked(unsafe{libc::pipe2(guard.as_mut_ptr(),libc::O_CLOEXEC)},"creating task lifetime guard")?;
    let init=unsafe{libc::fork()};if init<0 {return Err(std::io::Error::last_os_error().into());}
    if init>0 {
        unsafe{libc::close(guard[0]);}
        let code=wait_for(init)?;
        unsafe{libc::close(guard[1]);}
        std::process::exit(code);
    }
    unsafe{libc::close(guard[1]);}
    parent_guard(None,Some(guard[0]))?;
    mount(Some(Path::new("proc")),&rootfs.join("proc"),Some("proc"),libc::MS_RDONLY|libc::MS_NOSUID|libc::MS_NODEV|libc::MS_NOEXEC,None)?;
    mount(None,&rootfs,None,libc::MS_REMOUNT|libc::MS_RDONLY|libc::MS_NOSUID|libc::MS_NODEV,None)?;
    std::env::set_current_dir(&rootfs)?;
    checked(unsafe{libc::chroot(c".".as_ptr())},"entering task filesystem")?;
    std::env::set_current_dir(&root)?;
    drop(bindings);drop(workspace);drop(state);
    checked(unsafe{libc::syscall(libc::SYS_close_range,3u32,u32::MAX,0) as i32},"closing inherited task descriptors")?;
    drop_capabilities()?;
    let task=unsafe{libc::fork()};if task<0 {return Err(std::io::Error::last_os_error().into());}
    if task==0 {
        filter()?;
        let argv=spec["argv"].as_array().context("task argv missing")?;
        if argv.len()>127 {bail!("task argv exceeds bound");}
        let argv=argv.iter().map(|v|v.as_str().context("invalid task argv")).collect::<Result<Vec<_>>>()?;
        let invoked=path("invoked")?;
        let mut command=Command::new(&invoked);
        command.args(argv).env_clear().env("HOME","/tmp/home").env("TMPDIR","/tmp").env("CARGO_HOME","/tmp/cargo");
        if let Some(home)=spec["original_home"].as_str() {command.env("RUSTUP_HOME",absolute(home)?.join(".rustup"));}
        for key in ["PATH","LANG","LC_ALL","TERM"] {
            if let Some(value)=std::env::var_os(key) {command.env(key,value);}
        }
        return Err(command.exec().into());
    }
    // This trusted process stays PID1: task exec cannot clear its death guard.
    // Exiting init also terminates setsid/double-fork descendants in this PID NS.
    let mut status=0;
    loop {
        let pid=unsafe{libc::waitpid(-1,&mut status,0)};
        if pid==task {std::process::exit(status_code(status));}
        if pid<0 && std::io::Error::last_os_error().kind()!=std::io::ErrorKind::Interrupted {
            return Err(std::io::Error::last_os_error().into());
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    // Tiny independent interpreter for the classic BPF operations emitted by
    // this policy, so syscall-argument branches are tested without filtering
    // the Rust test driver itself.
    fn decision(nr:u32,arch:u32,arg:u64)->u32 {
        let code=filter_rules().unwrap();
        let mut data=[0u8;64];
        data[0..4].copy_from_slice(&nr.to_ne_bytes());
        data[4..8].copy_from_slice(&arch.to_ne_bytes());
        data[16..24].copy_from_slice(&arg.to_ne_bytes());
        let mut pc=0;let mut value=0;
        for _ in 0..256 {
            let row=code.get(pc).expect("BPF fell outside program");pc+=1;
            match row.code {
                0x20=>value=u32::from_ne_bytes(data[row.k as usize..row.k as usize+4].try_into().unwrap()),
                0x15|0x35|0x45=>{
                    let condition=match row.code {0x15=>value==row.k,0x35=>value>=row.k,_=>value&row.k!=0};
                    pc+=if condition {row.jt}else{row.jf} as usize;
                }
                0x06=>return row.k,
                other=>panic!("unsupported BPF operation {other}"),
            }
        }
        panic!("BPF did not terminate")
    }
    #[test]
    fn syscall_policy_blocks_escape_and_argument_abi_bypasses() {
        let arch=architecture().unwrap();let deny=libc::SECCOMP_RET_ERRNO|libc::EPERM as u32;
        for nr in [libc::SYS_ptrace,libc::SYS_unshare,libc::SYS_mount,libc::SYS_chroot,
            libc::SYS_socket,libc::SYS_connect,libc::SYS_pidfd_getfd,libc::SYS_linkat,
            libc::SYS_process_vm_writev,libc::SYS_io_uring_setup] {
            assert_eq!(decision(nr as u32,arch,0),deny,"syscall {nr}");
        }
        for flags in [libc::CLONE_NEWUSER as u64,libc::CLONE_NEWNS as u64,1u64<<32,1u64<<63] {
            assert_eq!(decision(libc::SYS_clone as u32,arch,flags),deny);
        }
        assert_eq!(decision(libc::SYS_clone as u32,arch,libc::SIGCHLD as u64),libc::SECCOMP_RET_ALLOW);
        let thread=(libc::CLONE_VM|libc::CLONE_FS|libc::CLONE_FILES|libc::CLONE_SIGHAND|
            libc::CLONE_THREAD|libc::CLONE_SYSVSEM|libc::CLONE_SETTLS|
            libc::CLONE_PARENT_SETTID|libc::CLONE_CHILD_CLEARTID) as u64;
        assert_eq!(decision(libc::SYS_clone as u32,arch,thread),libc::SECCOMP_RET_ALLOW);
        assert_eq!(decision(libc::SYS_clone3 as u32,arch,0),libc::SECCOMP_RET_ERRNO|libc::ENOSYS as u32);
        assert_eq!(decision(libc::SYS_prctl as u32,arch,libc::PR_SET_PDEATHSIG as u64),deny);
        assert_eq!(decision(libc::SYS_prctl as u32,arch,libc::PR_GET_NAME as u64),libc::SECCOMP_RET_ALLOW);
        assert_eq!(decision(libc::SYS_read as u32,0,0),libc::SECCOMP_RET_KILL_PROCESS);
        #[cfg(target_arch="x86_64")]
        assert_eq!(decision(0x40000000|libc::SYS_read as u32,arch,0),libc::SECCOMP_RET_ERRNO|libc::ENOSYS as u32);
    }
}
