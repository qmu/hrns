//! Native task-command boundary. Parent control clients do not use this API.
use crate::error::Result;
use std::process::Command;
use std::path::Path;

pub(crate) struct Prepared {
    pub command: Command,
    #[cfg(any(target_os = "macos", target_os = "linux"))]
    _temporary: Temporary,
    #[cfg(target_os = "linux")]
    _descriptors: Vec<std::fs::File>,
}

/// Set once from `exec_network` at startup. Only the macOS profile reads it: the Linux boundary
/// runs each command in its own network namespace, whose loopback does not reach the host.
static LOOPBACK: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
pub(crate) fn allow_loopback(on: bool) { LOOPBACK.store(on, std::sync::atomic::Ordering::Relaxed); }
#[cfg_attr(not(target_os = "macos"), allow(dead_code))]
fn loopback() -> bool { LOOPBACK.load(std::sync::atomic::Ordering::Relaxed) }

#[cfg(not(any(target_os = "macos", target_os = "linux")))]
pub(crate) fn prepare(_program: &Path, _argv: &[String], _root: &Path,
    _access:crate::config::Access) -> Result<Prepared> {
    bail!("native task command boundary unavailable on this OS; select an isolated executor");
}

#[cfg(any(target_os = "macos", target_os = "linux"))]
use std::{ffi::CString, fs, os::unix::{ffi::{OsStrExt, OsStringExt}}, path::PathBuf};

#[cfg(any(target_os = "macos", target_os = "linux"))]
/// (canonical path for sandbox rules, path as created for TMPDIR)
pub(crate) struct Temporary(PathBuf, PathBuf);
#[cfg(any(target_os = "macos", target_os = "linux"))]
impl Temporary {
    #[cfg(all(feature = "full", feature = "http"))]
    pub(crate) fn path(&self) -> &Path { &self.0 }
    pub(crate) fn new() -> Result<Self> {
        // A short base keeps Unix socket paths that tests build under TMPDIR
        // within SUN_LEN (104 bytes on macOS); /var/folders/... alone uses ~50.
        // mkdtemp creates the directory 0700, so it stays private on shared /tmp.
        // TMPDIR keeps the uncanonical /tmp/... spelling, as on a normal macOS
        // shell (/var/folders is a symlink too): tests that forget to
        // canonicalize must fail here, not only in the user's environment.
        Self::under(Path::new("/tmp")).or_else(|_| Self::under(&std::env::temp_dir()))
    }
    fn under(base: &Path) -> Result<Self> {
        let mut name = CString::new(base.join("hrns-task-XXXXXX")
            .as_os_str().as_bytes())?.into_bytes_with_nul();
        if unsafe { libc::mkdtemp(name.as_mut_ptr().cast()) }.is_null() {
            return Err(std::io::Error::last_os_error().into());
        }
        name.pop();
        let created = PathBuf::from(std::ffi::OsString::from_vec(name));
        Ok(Self(created.canonicalize()?, created))
    }
}
#[cfg(any(target_os = "macos", target_os = "linux"))]
impl Drop for Temporary { fn drop(&mut self) { let _ = fs::remove_dir_all(&self.0); } }

#[cfg(target_os = "macos")]
use std::os::unix::fs::{DirBuilderExt, PermissionsExt};

#[cfg(target_os = "macos")]
fn quoted(path: &Path) -> Result<String> {
    let Some(text) = path.to_str() else { bail!("non-UTF-8 task boundary path"); };
    if text.chars().any(|c| c.is_control() || c == '"' || c == '\\') {
        bail!("unsupported task boundary path");
    }
    Ok(format!("\"{text}\""))
}

/// Opt-in: outbound connections to this machine's loopback addresses only.
#[cfg(target_os = "macos")]
const LOOPBACK_RULE: &str = "(allow network-outbound (remote ip \"localhost:*\"))\n";

#[cfg(target_os = "macos")]
pub(crate) fn prepare(program: &Path, argv: &[String], root: &Path,
    access:crate::config::Access) -> Result<Prepared> {
    if access==crate::config::Access::Workspace {return prepare_workspace(program,argv,root);}
    if unsafe { libc::geteuid() == 0 || libc::getuid() == 0 } {
        bail!("native task command boundary requires an unprivileged user");
    }
    let root = root.canonicalize()?;
    crate::task_roots::check(&root)?;
    let invoked = if program.is_absolute() { program.to_owned() } else { root.join(program) };
    let program = invoked.canonicalize()?;
    let meta = program.metadata()?;
    if !meta.is_file() || meta.permissions().mode() & 0o111 == 0 || meta.permissions().mode() & 0o6000 != 0 {
        bail!("task program must be an executable regular file without set-id permissions");
    }
    let protected = crate::task_roots::managed_paths()?;
    if protected.iter().any(|path| program.starts_with(path)) || program.starts_with(root.join(".hrns")) {
        bail!("task program is in managed parent state");
    }
    if !Path::new("/usr/bin/sandbox-exec").is_file() {
        bail!("native macOS task boundary unavailable; select an isolated executor");
    }
    let temporary = Temporary::new()?;
    let home = temporary.0.join("home"); fs::create_dir(&home)?;
    // Do not import cargo config, credentials, git remotes or HOME dotfiles.
    let original_home = std::env::var_os("HOME").map(PathBuf::from);
    // One CARGO_HOME per workspace that persists across commands: a fresh one
    // per command changes every dependency's source path, so each `cargo`
    // call rebuilt all dependencies (~25 s each in rounds 21-24).
    let cargo = match &original_home {
        Some(original) => {
            let mut hash: u64 = 0xcbf29ce484222325;
            for byte in root.as_os_str().as_encoded_bytes() { hash = (hash ^ u64::from(*byte)).wrapping_mul(0x100000001b3); }
            let dir = original.join("Library/Caches/hrns/cargo-home").join(format!("{hash:016x}"));
            fs::DirBuilder::new().recursive(true).mode(0o700).create(&dir)?;
            dir
        }
        None => { let dir = temporary.0.join("cargo"); fs::create_dir(&dir)?; dir }
    };
    let mut reads = vec![program.clone()];
    // Package-manager prefixes hold the libraries their programs load (Homebrew's
    // Python framework failed to open otherwise). Read-only; managed paths stay denied.
    for prefix in ["/opt/homebrew", "/usr/local", "/opt/local"] {
        let path = Path::new(prefix);
        if path.is_dir() { reads.push(path.canonicalize()?); }
    }
    if let Some(original) = &original_home {
        // Version managers keep whole runtimes here; npm's own modules failed to open otherwise.
        for suffix in [".rustup/toolchains", ".rustup/settings.toml", ".cargo/bin", ".cargo/registry",
            ".nodebrew/node", ".nvm/versions", ".pyenv/versions", ".rbenv/versions", ".asdf/installs", ".volta/tools", ".local/share/mise/installs"] {
            let path = original.join(suffix);
            if path.exists() { reads.push(path.canonicalize()?); }
        }
        let registry = original.join(".cargo/registry");
        if registry.is_dir() && fs::symlink_metadata(cargo.join("registry")).is_err() {
            std::os::unix::fs::symlink(registry.canonicalize()?, cargo.join("registry"))?;
        }
    }
    let mut policy = String::from(concat!(
        "(version 1)\n(deny default file-link)\n(import \"dyld-support.sb\")\n",
        "(allow process-exec)\n(allow process-fork)\n(deny process-info*)\n",
        // Signals, process inspection and AF_UNIX sockets stay inside the
        // task's own sandbox and writable roots (Codex's workspace-write
        // boundary grants the same). Without them ordinary test suites that
        // stop a child process or bind a local socket fail only inside hrns.
        "(allow process-info* (target same-sandbox))\n(allow signal (target same-sandbox))\n",
        "(allow system-socket (socket-domain AF_UNIX))\n(allow file-read-metadata)\n",
        "(allow sysctl-read (sysctl-name \"kern.ostype\" \"kern.osrelease\" \"kern.osversion\" ",
        "\"kern.version\" \"kern.hostname\" \"kern.argmax\" \"kern.boottime\" \"kern.maxfilesperproc\" ",
        "\"kern.tcsm_available\" \"kern.hv_vmm_present\" \"kern.usrstack64\" \"kern.usrstack\" ",
        "\"hw.machine\" \"hw.model\" \"hw.memsize\" \"hw.pagesize\" \"hw.pagesize_compat\" ",
        "\"hw.ncpu\" \"hw.activecpu\" \"hw.logicalcpu\" \"hw.logicalcpu_max\" \"hw.physicalcpu\" ",
        "\"hw.physicalcpu_max\" \"hw.cputype\" \"hw.cpusubtype\" \"hw.cpufamily\") ",
        "(sysctl-name-prefix \"hw.optional.\"))\n",
        "(allow file-read* file-map-executable (subpath \"/System\") (subpath \"/usr/lib\") ",
        "(subpath \"/usr/share\") (subpath \"/bin\") (subpath \"/usr/bin\") ",
        "(subpath \"/Library/Developer\") (subpath \"/Applications/Xcode.app\") ",
        "(subpath \"/private/var/db/timezone\") ",
        "(literal \"/private/etc/ssl/openssl.cnf\") (literal \"/private/etc/ssl/cert.pem\") ",
        "(literal \"/dev/null\") (literal \"/dev/random\") (literal \"/dev/urandom\"))\n",
        "(allow file-write* (literal \"/dev/null\"))\n"));
    for path in [&root, &temporary.0, &cargo] {
        policy.push_str(&format!("(allow file-read* file-write* file-map-executable (subpath {}))\n", quoted(path)?));
        policy.push_str(&format!("(allow network-bind (local unix-socket (subpath {0})))\n\
            (allow network-outbound (remote unix-socket (subpath {0})))\n", quoted(path)?));
    }
    // Shared /tmp is writable as in Codex's workspace-write boundary: compilers
    // (xcrun's cache) and test suites write there, and denying it produced
    // phantom test failures only inside hrns (round 21). hrns's own broker
    // directories, which fall back to /tmp, stay denied below.
    policy.push_str("(allow file-read* file-write* (subpath \"/private/tmp\"))\n\
        (allow network-bind (local unix-socket (subpath \"/private/tmp\")))\n\
        (allow network-outbound (remote unix-socket (subpath \"/private/tmp\")))\n");
    if loopback() { policy.push_str(LOOPBACK_RULE); }
    for path in reads {
        let kind = if path.is_dir() { "subpath" } else { "literal" };
        policy.push_str(&format!("(allow file-read* file-map-executable ({kind} {}))\n", quoted(&path)?));
    }
    // Explicit denials also cover a managed directory accidentally placed under
    // a toolchain grant. They cannot be relaxed by a task's nested sandbox.
    for path in protected.iter().chain(std::iter::once(&root.join(".hrns"))) {
        policy.push_str(&format!("(deny file-read* file-write* file-map-executable (subpath {0}))\n\
            (deny network-bind (local unix-socket (subpath {0})))\n\
            (deny network-outbound (remote unix-socket (subpath {0})))\n", quoted(path)?));
    }
    // Keep the former /tmp broker location protected during migration; new
    // TUI brokers live under ~/.hrns, which managed_paths already excludes.
    let private = format!("/private/tmp/.hrns-{}", unsafe { libc::getuid() });
    policy.push_str(&format!("(deny file-read* file-write* file-map-executable (subpath {0}))\n\
        (deny network-bind (local unix-socket (subpath {0})))\n\
        (deny network-outbound (remote unix-socket (subpath {0})))\n", quoted(Path::new(&private))?));
    let mut command = Command::new("/usr/bin/sandbox-exec");
    // Keep the invocation basename: rustup and other multicall programs use
    // argv[0] to select a tool. Authority is granted to the resolved file.
    command.args(["-p", &policy]).arg(&invoked).args(argv).env_clear().current_dir(&root)
        .env("HOME", &home).env("TMPDIR", &temporary.1).env("CARGO_HOME", &cargo);
    if let Some(original) = original_home { command.env("RUSTUP_HOME", original.join(".rustup")); }
    for key in ["LANG", "LC_ALL", "TERM"] {
        if let Some(value) = std::env::var_os(key) { command.env(key, value); }
    }
    Ok(Prepared {command, _temporary: temporary})
}

#[cfg(target_os = "macos")]
fn prepare_workspace(program:&Path,argv:&[String],root:&Path)->Result<Prepared> {
    if unsafe {libc::geteuid()==0 || libc::getuid()==0} {bail!("workspace boundary requires an unprivileged user");}
    let root=root.canonicalize()?;
    crate::task_roots::check(&root)?;
    let invoked=if program.is_absolute(){program.to_owned()}else{root.join(program)};
    let program=invoked.canonicalize()?;
    let meta=program.metadata()?;
    if !meta.is_file() || meta.permissions().mode()&0o111==0 || meta.permissions().mode()&0o6000!=0 {
        bail!("workspace program must be an executable regular file without set-id permissions");
    }
    let mut protected=crate::task_roots::managed_paths()?;
    protected.push(root.join(".hrns"));
    protected.push(PathBuf::from(format!("/private/tmp/.hrns-{}",unsafe{libc::getuid()})));
    if let Some(key)=std::env::var_os("HRNS_API_KEY_FILE") {
        let key=PathBuf::from(key);
        if !key.is_absolute(){bail!("HRNS_API_KEY_FILE must be absolute for workspace access");}
        let parent=crate::task_roots::resolve_managed(key.parent().ok_or_else(||crate::err!("key path has no parent"))?)?;
        protected.push(parent.clone());
        protected.push(parent.join(key.file_name().ok_or_else(||crate::err!("key path has no file"))?));
    }
    if protected.iter().any(|path|program.starts_with(path)) {bail!("workspace program is in managed parent state");}
    if !Path::new("/usr/bin/sandbox-exec").is_file() {bail!("workspace boundary unavailable on this macOS host");}
    let temporary=Temporary::new()?;
    let mut policy=String::from(concat!(
        "(version 1)\n(deny default file-link)\n(import \"dyld-support.sb\")\n",
        "(allow process-exec)\n(allow process-fork)\n(deny process-info*)\n",
        "(allow process-info* (target same-sandbox))\n(allow signal (target same-sandbox))\n",
        "(allow system-socket (socket-domain AF_UNIX))\n(allow ipc-posix-sem)\n",
        "(allow mach-lookup (global-name \"com.apple.system.opendirectoryd.libinfo\"))\n",
        "(allow file-read* file-map-executable)\n",
        "(allow file-write* (literal \"/dev/null\"))\n"));
    for path in [&root,&temporary.0] {
        policy.push_str(&format!("(allow file-write* (subpath {}))\n",quoted(path)?));
        policy.push_str(&format!("(allow network-bind (local unix-socket (subpath {0})))\n\
            (allow network-outbound (remote unix-socket (subpath {0})))\n",quoted(path)?));
    }
    for path in protected {
        policy.push_str(&format!("(deny file-read* file-write* file-map-executable (subpath {0}))\n\
            (deny network-bind (local unix-socket (subpath {0})))\n\
            (deny network-outbound (remote unix-socket (subpath {0})))\n",quoted(&path)?));
    }
    for path in [root.join(".git/config"),root.join(".git/hooks"),root.join(".git/info")] {
        policy.push_str(&format!("(deny file-write* (subpath {}))\n",quoted(&path)?));
    }
    let mut command=Command::new("/usr/bin/sandbox-exec");
    command.args(["-p",&policy]).arg(&invoked).args(argv).current_dir(&root)
        .env("TMPDIR",&temporary.1).env("HRNS_IN_COMMAND","1")
        .env("NO_COLOR","1").env("TERM","dumb").env("PAGER","cat")
        .env("GIT_PAGER","cat").env("GIT_TERMINAL_PROMPT","0");
    for (key,_) in std::env::vars_os() {
        let name=key.to_string_lossy();
        if (name.starts_with("HRNS_") && name!="HRNS_IN_COMMAND")
            || (name.starts_with("OTEL_EXPORTER_OTLP") && name.ends_with("_HEADERS")) {
            command.env_remove(key);
        }
    }
    Ok(Prepared{command,_temporary:temporary})
}

#[cfg(target_os = "linux")]
#[path = "task_sandbox_linux.rs"]
mod linux;
#[cfg(target_os = "linux")]
pub(crate) use linux::run_internal;
#[cfg(target_os = "linux")]
pub(crate) fn prepare(program:&Path,argv:&[String],root:&Path,access:crate::config::Access)->Result<Prepared> {
    if access==crate::config::Access::Workspace {
        static NOTED:std::sync::Once=std::sync::Once::new();
        NOTED.call_once(||eprintln!("hrns: Linux workspace access uses hermetic boundary"));
    }
    linux::prepare(program,argv,root)
}

/// Test-only: why this host cannot build the Linux task boundary, or `None` when it can.
/// Only a kernel refusal while creating the boundary's namespaces or mounts counts; any
/// other probe failure returns `None` so the guarded tests still run and report it.
/// Its callers, the queued daemon tests, exist only in Full.
#[cfg(test)]
#[cfg_attr(not(feature = "full"), allow(dead_code))]
pub(crate) fn test_boundary_unavailable() -> Option<&'static str> {
    #[cfg(target_os = "linux")]
    {
        static REASON: std::sync::OnceLock<Option<String>> = std::sync::OnceLock::new();
        REASON.get_or_init(linux_probe).as_deref()
    }
    #[cfg(not(target_os = "linux"))]
    { None }
}

/// Runs one `exec` through a normal hrns binary: `HRNS_TEST_NATIVE_EXECUTABLE`, or else the
/// `hrns` that Cargo built beside this test executable. Without either, nothing is skipped.
#[cfg(all(test, target_os = "linux"))]
#[cfg_attr(not(feature = "full"), allow(dead_code))]
fn linux_probe() -> Option<String> {
    use std::os::unix::fs::DirBuilderExt;
    let binary = std::env::var_os("HRNS_TEST_NATIVE_EXECUTABLE").map(PathBuf::from).or_else(|| {
        let deps = std::env::current_exe().ok()?;
        Some(deps.parent()?.parent()?.join("hrns"))
    }).filter(|path| path.is_file())?;
    let directory = Temporary::new().ok()?;
    let root = directory.0.join("workspace");
    fs::DirBuilder::new().recursive(true).mode(0o700).create(&root).ok()?;
    let fixture = directory.0.join("fixture.json");
    fs::write(&fixture, serde_json::json!([
        {"role":"assistant","content":null,"tool_calls":[{"id":"probe","type":"function",
            "function":{"name":"exec","arguments":"{\"command\":\"printf ok > probe.txt\"}"}}]},
        {"role":"assistant","content":"Done."}
    ]).to_string()).ok()?;
    let output = Command::new(binary).arg("--root").arg(&root).args(["--access", "hermetic", "--fixture"])
        .arg(&fixture).args(["-p", "probe the task boundary"])
        .env_remove("HRNS_API_KEY").env_remove("HRNS_API_KEY_FILE")
        .env_remove("HRNS_MODEL").env_remove("HRNS_BASE_URL")
        .stdin(std::process::Stdio::null()).output().ok()?;
    if fs::read_to_string(root.join("probe.txt")).is_ok_and(|text| text == "ok") { return None; }
    let mut text = String::from_utf8_lossy(&output.stdout).into_owned();
    text.push_str(&String::from_utf8_lossy(&output.stderr));
    for entry in fs::read_dir(root.join(".hrns")).into_iter().flatten().flatten() {
        if let Ok(bytes) = fs::read(entry.path()) { text.push_str(&String::from_utf8_lossy(&bytes)); }
    }
    test_boundary_refusal(&text)
}

/// The boundary-building error in `text`, if the kernel refused it.
#[cfg(all(test, target_os = "linux"))]
#[cfg_attr(not(feature = "full"), allow(dead_code))]
fn test_boundary_refusal(text: &str) -> Option<String> {
    const BUILDING: [&str; 3] = ["creating rootless task namespaces", "writing task user namespace map",
        "installing task filesystem boundary"];
    const REFUSED: [&str; 3] = ["Operation not permitted", "Permission denied", "No space left on device"];
    let start = BUILDING.iter().filter_map(|phrase| text.find(phrase)).min()?;
    let rest = &text[start..];
    let end = [rest.find('"'), rest.find('\n'), rest.find("\\n")].into_iter().flatten()
        .min().unwrap_or(rest.len());
    let line: String = rest[..end].chars().take(400).collect();
    // A plain bind over a locked child mount can fail with EINVAL in a container.
    let locked_bind = line.starts_with("installing task filesystem boundary (flags=0x1000, fs=bind/remount): Invalid argument");
    (locked_bind || REFUSED.iter().any(|refusal| line.contains(refusal))).then_some(line)
}
