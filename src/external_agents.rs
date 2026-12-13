//! Opt-in external harness children (Full): Claude Code, Codex and Antigravity run read-only,
//! in parallel, each in its own process group with a wall-clock limit and an output
//! cap. hrns hands them none of its own credentials; each CLI uses its own login.
use crate::error::Result;
use serde_json::{json, Value};
use std::io::{Read, Write};
use std::os::unix::process::CommandExt;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::time::{Duration, Instant};

pub const HARNESSES: [&str; 3] = ["claude", "codex", "antigravity"];
pub const MAX_PROMPT: usize = 32 * 1024;
pub const MAX_OUTPUT: usize = 64 * 1024;
pub const MAX_TIMEOUT: u64 = 900;

pub struct Request {
    pub harness: String,
    pub program: PathBuf,
    pub prompt: String,
}

#[derive(Default)]
pub(crate) struct ModelOptions {
    pub model: String,
    pub effort: String,
    pub service_tier: String,
}

#[derive(Clone, Copy)]
enum Mode<'a> {
    Consult,
    Implement(&'a ModelOptions),
    Verify(&'a ModelOptions),
}

/// The prompt goes through stdin (Antigravity: as the `-p=` value, which its print mode
/// requires). Antigravity stays read-only in its default mode, where headless print denies
/// every tool needing permission, inside its sandbox; plan mode writes a plan instead of
/// answering. Role options come from validated config.
fn argv(harness: &str, answer_file: &Path, root: &Path, mode: Mode<'_>, prompt: &str) -> Vec<String> {
    if harness == "antigravity" {
        let mut args: Vec<String> = if matches!(mode, Mode::Implement(_)) {
            ["--mode", "accept-edits", "--output-format", "text"].map(str::to_owned).to_vec()
        } else {
            ["--sandbox", "--output-format", "text"].map(str::to_owned).to_vec()
        };
        if let Mode::Implement(options) | Mode::Verify(options) = mode {
            if !options.model.is_empty() { args.extend(["--model".into(), options.model.clone()]); }
            if !options.effort.is_empty() { args.extend(["--effort".into(), options.effort.clone()]); }
        }
        args.push(format!("-p={prompt}"));
        return args;
    }
    let mut args = if harness == "claude" {
        ["-p", "--output-format", "text", "--permission-mode", "plan", "--no-session-persistence",
            "--disallowedTools", "Bash,Edit,Write,NotebookEdit"].map(str::to_owned).to_vec()
    } else {
        let sandbox = if matches!(mode, Mode::Implement(_)) { "workspace-write" } else { "read-only" };
        ["exec", "-s", sandbox, "--skip-git-repo-check", "--ephemeral", "--color", "never"]
            .map(str::to_owned).to_vec()
    };
    if let Mode::Implement(options) | Mode::Verify(options) = mode {
        if !options.model.is_empty() {
            let flag = if harness == "claude" { "--model" } else { "-m" };
            args.extend([flag.to_owned(), options.model.clone()]);
        }
        if !options.effort.is_empty() {
            if harness == "claude" {
                args.extend(["--effort".into(), options.effort.clone()]);
            } else {
                args.extend(["-c".into(), format!(r#"model_reasoning_effort="{}""#, options.effort)]);
            }
        }
        if matches!(mode, Mode::Implement(_)) && !options.service_tier.is_empty() {
            args.extend(["-c".into(), format!(r#"service_tier="{}""#, options.service_tier)]);
        }
    }
    if harness != "claude" {
        args.extend(["-C".into(), root.to_string_lossy().into_owned(),
            "-o".into(), answer_file.to_string_lossy().into_owned(), "-".into()]);
    }
    args
}

/// Resolve a harness name to an executable on the parent's PATH (Antigravity's CLI is `agy`).
pub fn resolve(harness: &str) -> Option<PathBuf> {
    let program = if harness == "antigravity" { "agy" } else { harness };
    let path = std::env::var_os("PATH")?;
    std::env::split_paths(&path).map(|dir| dir.join(program))
        .find(|candidate| std::fs::metadata(candidate).is_ok_and(|m| m.is_file()))
}

/// Invariant: hrns hands out no credentials of its own.
fn withheld(keys: impl Iterator<Item = std::ffi::OsString>) -> Vec<std::ffi::OsString> {
    keys.filter(|key| {
        let name = key.to_string_lossy();
        (name.starts_with("HRNS_") && name != "HRNS_IN_COMMAND")
            || (name.starts_with("OTEL_EXPORTER_OTLP") && name.ends_with("_HEADERS"))
    }).collect()
}

fn kill_group(pid: u32) {
    // Every external child leads its own group; this also reaps its descendants.
    unsafe { libc::kill(-(pid as i32), libc::SIGKILL); }
}

fn clip(bytes: &[u8]) -> (String, bool) {
    let text = String::from_utf8_lossy(bytes);
    if text.len() <= MAX_OUTPUT { return (text.into_owned(), false); }
    let mut end = MAX_OUTPUT;
    while !text.is_char_boundary(end) { end -= 1; }
    (text[..end].to_owned(), true)
}

/// `subscription` when Codex is signed in with ChatGPT (no per-run charge is
/// reported; the plan's allowance is used), `api_key` when it uses an API key
/// (pay-as-you-go). Asked once per process with `codex login status`, which
/// prints the sign-in kind and no credential. None when it cannot be told.
fn codex_billing(program: &Path) -> Option<&'static str> {
    static KIND: std::sync::Mutex<Option<(PathBuf, Option<&'static str>)>> = std::sync::Mutex::new(None);
    let mut cached = KIND.lock().unwrap_or_else(|e| e.into_inner());
    if let Some((path, kind)) = cached.as_ref() && path == program { return *kind; }
    let kind = (|| {
        let mut command = Command::new(program);
        command.args(["login", "status"]).stdin(Stdio::null()).stdout(Stdio::piped()).stderr(Stdio::piped()).process_group(0);
        for key in withheld(std::env::vars_os().map(|(key, _)| key)) { command.env_remove(key); }
        let mut child = command.spawn().ok()?;
        let started = Instant::now();
        while child.try_wait().ok()?.is_none() {
            if started.elapsed() >= Duration::from_secs(5) { kill_group(child.id()); let _ = child.wait(); return None; }
            std::thread::sleep(Duration::from_millis(20));
        }
        let output = child.wait_with_output().ok()?;
        let mut text = String::from_utf8_lossy(&output.stdout).into_owned();
        text.push_str(&String::from_utf8_lossy(&output.stderr));
        codex_billing_kind(&text)
    })();
    *cached = Some((program.to_owned(), kind));
    kind
}

fn codex_billing_kind(status: &str) -> Option<&'static str> {
    let text = status.to_ascii_lowercase();
    if !text.contains("logged in") || text.contains("not logged in") { return None; }
    if text.contains("chatgpt") { Some("subscription") }
    else if text.contains("api key") { Some("api_key") }
    else { None }
}

fn codex_tokens_used(stderr: &str) -> Option<u64> {
    let mut lines = stderr.lines().rev();
    let mut following = None;
    for line in &mut lines {
        if line.trim() == "tokens used" {
            let number: &str = following?;
            let number = number.trim();
            if number.is_empty() || number.len() > 25 {
                return None;
            }
            let grouped = number.contains(',');
            let mut total = 0u64;
            for (index, group) in number.split(',').enumerate() {
                if group.is_empty() || grouped && (group.len() > 3 || index > 0 && group.len() != 3) {
                    return None;
                }
                for digit in group.bytes() {
                    if !digit.is_ascii_digit() {
                        return None;
                    }
                    total = total.checked_mul(10)?.checked_add(u64::from(digit - b'0'))?;
                }
            }
            return (total <= i64::MAX as u64).then_some(total);
        }
        following = Some(line);
    }
    None
}

fn run_one(request: &Request, root: &Path, timeout: Duration, scratch: &Path, mode: Mode<'_>, cancel: Option<&std::sync::atomic::AtomicBool>, progress: Option<&Progress>) -> Value {
    let started = Instant::now();
    let answer_file = scratch.join(format!("{}-answer.txt", request.harness));
    let mut command = Command::new(&request.program);
    command.env_remove("GEMINI_API_KEY");
    command.args(argv(&request.harness, &answer_file, root, mode, &request.prompt)).current_dir(root)
        .stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::piped()).process_group(0);
    for key in withheld(std::env::vars_os().map(|(key, _)| key)) { command.env_remove(key); }
    // macOS has no pipe2: a pipe made for one child is marked close-on-exec only after
    // creation, so a sibling started at that moment would inherit it and hold its stdin
    // open. Starting children one at a time keeps each child's pipes its own.
    static SPAWN: std::sync::Mutex<()> = std::sync::Mutex::new(());
    let spawned = { let _turn = SPAWN.lock().unwrap_or_else(|e| e.into_inner()); command.spawn() };
    let mut child = match spawned {
        Ok(child) => child,
        Err(error) => return json!({"harness":request.harness,"status":"unavailable","reason":error.to_string(),
            "elapsed_ms":started.elapsed().as_millis() as u64}),
    };
    let pid = child.id();
    let mut stdin = child.stdin.take();
    let prompt = request.prompt.clone();
    let writer = std::thread::spawn(move || { if let Some(stdin) = stdin.as_mut() { let _ = stdin.write_all(prompt.as_bytes()); } });
    let reader = |stream: Option<Box<dyn Read + Send>>, tail: bool| { let progress = progress.cloned(); std::thread::spawn(move || {
        let mut kept = Vec::new();
        let mut skipped = false;
        if let Some(mut stream) = stream {
            let mut buffer = [0u8; 8192];
            while let Ok(n) = stream.read(&mut buffer) {
                if n == 0 { break; }
                if let Some(progress) = &progress { note_progress(progress, &buffer[..n]); }
                if tail && kept.len() + n > MAX_OUTPUT {
                    kept.drain(..kept.len() + n - MAX_OUTPUT);
                    skipped = true;
                }
                if kept.len() <= MAX_OUTPUT { kept.extend_from_slice(&buffer[..n]); }
            }
        }
        (kept, skipped)
    })};
    let stdout = reader(child.stdout.take().map(|s| Box::new(s) as Box<dyn Read + Send>), false);
    let stderr = reader(child.stderr.take().map(|s| Box::new(s) as Box<dyn Read + Send>), true);
    // Wait without reaping: while the leader is an unreaped zombie its group id cannot be
    // reused, so killing the group can never reach an unrelated process.
    let exited = |pid: u32| unsafe {
        let mut info: libc::siginfo_t = std::mem::zeroed();
        libc::waitid(libc::P_PID, pid as libc::id_t, &mut info, libc::WEXITED | libc::WNOHANG | libc::WNOWAIT) == 0
            && {
                // libc exposes si_pid as a field on macOS and as a method on Linux.
                #[cfg(target_os = "linux")] { info.si_pid() != 0 }
                #[cfg(not(target_os = "linux"))] { info.si_pid != 0 }
            }
    };
    let mut timed_out = false;
    loop {
        if cancel.is_some_and(|flag| flag.load(std::sync::atomic::Ordering::Relaxed)) {break;}
        if exited(pid) { break; }
        if started.elapsed() >= timeout { timed_out = true; break; }
        std::thread::sleep(Duration::from_millis(50));
    }
    // Also stops descendants that outlive the leader and would hold the pipes open.
    kill_group(pid);
    let status = child.wait().ok();
    let _ = writer.join();
    let (out, _) = stdout.join().unwrap_or_default();
    let (err, stderr_clipped) = stderr.join().unwrap_or_default();
    let exit_code = status.and_then(|s| s.code());
    use std::os::unix::fs::{MetadataExt, OpenOptionsExt};
    let from_file = std::fs::OpenOptions::new().read(true)
        .custom_flags(libc::O_NOFOLLOW | libc::O_NONBLOCK).open(&answer_file).ok().and_then(|file| {
        let meta=file.metadata().ok()?;
        if !meta.is_file() || meta.nlink()!=1 {return None;}
        let mut bytes=Vec::new();
        file.take(MAX_OUTPUT as u64+1).read_to_end(&mut bytes).ok()?;
        (!bytes.is_empty()).then_some(bytes)
    });
    let (answer, truncated) = clip(from_file.as_deref().unwrap_or(&out));
    let stderr_text = String::from_utf8_lossy(&err);
    let stderr_tail: String = stderr_text.chars().rev().take(600).collect::<Vec<_>>().into_iter().rev().collect();
    let state = if cancel.is_some_and(|flag| flag.load(std::sync::atomic::Ordering::Relaxed)) {"cancelled"} else if timed_out { "timed_out" } else if exit_code == Some(0) && !answer.trim().is_empty() { "completed" } else { "failed" };
    let answer = if matches!(mode, Mode::Verify(_)) {
        answer.trim_end_matches(['\r', '\n'])
    } else {
        answer.trim()
    };
    let mut result = json!({"harness":request.harness,"status":state,"exit_code":exit_code,"answer":answer,
        "truncated":truncated,"elapsed_ms":started.elapsed().as_millis() as u64,"stderr_tail":stderr_tail});
    if request.harness == "codex" {
        // A retained tail can begin mid-line. Parse only whole lines.
        let usage_text = if stderr_clipped {
            stderr_text.split_once('\n').map_or("", |(_, whole_lines)| whole_lines)
        } else {
            &stderr_text
        };
        if let Some(tokens) = codex_tokens_used(usage_text) {
            result["tokens_used"] = json!(tokens);
        }
        // How Codex is signed in decides who pays; Codex itself returns no amount.
        if let Some(billing) = codex_billing(&request.program) {
            result["billing"] = json!(billing);
        }
    }
    result
}

pub(crate) fn implement(
    request: Request, root: &Path, timeout: u64, cancel: &std::sync::atomic::AtomicBool,
    options: &ModelOptions,
) -> Result<Value> {
    run_role(request, root, timeout, cancel, Mode::Implement(options), None)
}

pub(crate) fn verify(
    request: Request, root: &Path, timeout: u64, cancel: &std::sync::atomic::AtomicBool,
    options: &ModelOptions,
) -> Result<Value> {
    run_role(request, root, timeout, cancel, Mode::Verify(options), None)
}

/// A team member's run: read-only unless `write`, with the member's model options. The
/// latest output line is kept in `progress` while the harness runs.
pub(crate) fn run_member(
    request: Request, root: &Path, timeout: u64, cancel: &std::sync::atomic::AtomicBool,
    options: &ModelOptions, write: bool, progress: &Progress,
) -> Result<Value> {
    run_role(request, root, timeout, cancel, if write { Mode::Implement(options) } else { Mode::Verify(options) }, Some(progress))
}

/// The newest output line a running harness printed, for a progress display.
pub type Progress = std::sync::Arc<std::sync::Mutex<String>>;

fn note_progress(progress: &Progress, bytes: &[u8]) {
    let text = String::from_utf8_lossy(bytes);
    let Some(line) = text.lines().rev().map(str::trim).find(|line| !line.is_empty()) else { return };
    let line: String = line.chars().filter(|c| !c.is_control()).take(200).collect();
    if let Ok(mut slot) = progress.lock() { *slot = line; }
}

fn run_role(
    request: Request, root: &Path, timeout: u64, cancel: &std::sync::atomic::AtomicBool, mode: Mode<'_>,
    progress: Option<&Progress>,
) -> Result<Value> {
    use std::os::unix::fs::DirBuilderExt;
    let mut nonce = [0u8; 16];
    getrandom::getrandom(&mut nonce).map_err(|_| crate::err!("cannot allocate external role scratch directory"))?;
    let role = if matches!(mode, Mode::Implement(_)) { "implement" } else { "verify" };
    let scratch = std::env::temp_dir().join(format!("hrns-{role}-{:032x}", u128::from_be_bytes(nonce)));
    std::fs::DirBuilder::new().mode(0o700).create(&scratch)?;
    let result = run_one(&request, root, Duration::from_secs(timeout), &scratch, mode, Some(cancel), progress);
    std::fs::remove_dir_all(scratch)?;
    Ok(result)
}

/// Run every request at once and return one result per request, in order.
/// Results are unverified handoffs; a failed side never hides the other.
pub fn run_parallel(requests: Vec<Request>, root: &Path, timeout_secs: u64) -> Result<Vec<Value>> {
    let timeout = Duration::from_secs(timeout_secs.clamp(1, MAX_TIMEOUT));
    static NEXT: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
    let call = NEXT.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
    let scratch = std::env::temp_dir().join(format!("hrns-external-{}-{call}", std::process::id()));
    let _ = std::fs::remove_dir_all(&scratch);
    std::fs::create_dir_all(&scratch)?;
    let results = std::thread::scope(|scope| {
        let handles: Vec<_> = requests.iter().map(|request| {
            let scratch = &scratch;
            scope.spawn(move || run_one(request, root, timeout, scratch, Mode::Consult, None, None))
        }).collect();
        handles.into_iter().zip(&requests).map(|(handle, request)| handle.join()
            .unwrap_or_else(|_| json!({"harness":request.harness,"status":"failed","reason":"runner panicked"}))).collect()
    });
    let _ = std::fs::remove_dir_all(&scratch);
    Ok(results)
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::os::unix::fs::PermissionsExt;

    fn script(dir: &Path, name: &str, body: &str) -> PathBuf {
        let path = dir.join(name);
        std::fs::write(&path, format!("#!/bin/sh\n{body}\n")).unwrap();
        std::fs::set_permissions(&path, std::fs::Permissions::from_mode(0o755)).unwrap();
        path
    }
    struct Dir(PathBuf);
    impl Dir { fn path(&self) -> &Path { &self.0 } }
    impl Drop for Dir { fn drop(&mut self) { let _ = std::fs::remove_dir_all(&self.0); } }
    fn tempdir() -> Dir {
        let name = format!("hrns-external-test-{}-{:?}", std::process::id(), std::thread::current().id());
        let path = std::env::temp_dir().join(name.replace(['(', ')'], ""));
        let _ = std::fs::remove_dir_all(&path);
        std::fs::create_dir_all(&path).unwrap();
        Dir(path)
    }
    fn request(harness: &str, program: PathBuf) -> Request {
        Request { harness: harness.into(), program, prompt: "review this".into() }
    }

    #[test]
    fn codex_usage_requires_a_bounded_number_on_the_next_line() {
        assert_eq!(codex_billing_kind("Logged in using ChatGPT\n"), Some("subscription"));
        assert_eq!(codex_billing_kind("Logged in using an API key - sk-...\n"), Some("api_key"));
        for unknown in ["Not logged in", "", "Logged in", "error: something about ChatGPT"] {
            assert_eq!(codex_billing_kind(unknown), None, "{unknown:?}");
        }
        assert_eq!(codex_tokens_used("log\ntokens used\n137,059\n"), Some(137059));
        assert_eq!(codex_tokens_used("tokens used\r\n42\r\nextra text\r\n"), Some(42));
        assert_eq!(codex_tokens_used("tokens used\n0"), Some(0));
        for invalid in [
            "", "137,059", "tokens used", "tokens used\n\n137059",
            "tokens used\n13,70", "tokens used\n137059 tokens", "tokens used\n+42",
            "tokens used\n18446744073709551616", "tokens used\n9,223,372,036,854,775,808",
        ] {
            assert_eq!(codex_tokens_used(invalid), None, "{invalid:?}");
        }
    }

    #[test]
    fn both_children_run_in_parallel_and_keep_their_own_answers() {
        let dir = tempdir();
        // Each side waits until it sees the other's marker, so only overlapping runs can answer.
        let wait = |mine: &str, other: &str| format!("touch {mine}; i=0; while [ ! -f {other} ] && [ $i -lt 200 ]; do sleep 0.1; i=$((i+1)); done; [ -f {other} ] || exit 9");
        let claude = script(dir.path(), "claude", &format!("read p; {}; echo \"claude saw $p\"", wait("a", "b")));
        // Codex writes its last message to the -o file, not stdout.
        let codex = script(dir.path(), "codex", &format!("read p; {}; while [ \"$1\" != -o ]; do shift; done; echo \"codex saw $p\" > \"$2\"; echo noise; head -c 80000 /dev/zero >&2; printf '\\ntokens used\\n137,059\\n' >&2", wait("b", "a")));
        let results = run_parallel(vec![request("claude", claude), request("codex", codex)], dir.path(), 60).unwrap();
        assert_eq!(results[0]["status"], "completed", "{results:?}");
        assert_eq!(results[0]["answer"], "claude saw review this");
        assert_eq!(results[1]["answer"], "codex saw review this");
        assert_eq!(results[1]["tokens_used"], 137059);
        assert!(results[0].get("tokens_used").is_none());
    }

    #[test]
    fn a_hung_side_times_out_without_hiding_the_other_or_leaving_descendants() {
        let dir = tempdir();
        let marker = dir.path().join("grandchild-alive");
        let hung = script(dir.path(), "claude", &format!("(sleep 6; touch {}) & sleep 60", marker.display()));
        let fine = script(dir.path(), "codex", "while [ \"$1\" != -o ]; do shift; done; echo ok > \"$2\"");
        let results = run_parallel(vec![request("claude", hung), request("codex", fine)], dir.path(), 4).unwrap();
        assert_eq!(results[0]["status"], "timed_out");
        assert_eq!(results[1]["status"], "completed");
        std::thread::sleep(Duration::from_secs(4));
        assert!(!marker.exists(), "a descendant outlived its timed-out parent");
    }

    #[test]
    fn missing_failing_and_oversized_children_are_reported_truthfully() {
        let dir = tempdir();
        let failing = script(dir.path(), "claude", "echo partial; exit 3");
        let big = script(dir.path(), "codex", "head -c 200000 /dev/zero | tr '\\0' a");
        let results = run_parallel(vec![request("claude", failing), request("codex", big),
            request("claude", dir.path().join("absent"))], dir.path(), 30).unwrap();
        assert_eq!(results[0]["status"], "failed");
        assert_eq!(results[0]["exit_code"], 3);
        assert_eq!(results[1]["truncated"], true);
        assert!(results[1]["answer"].as_str().unwrap().len() <= MAX_OUTPUT);
        assert_eq!(results[2]["status"], "unavailable");
    }

    #[test]
    fn implementation_passes_stdin_and_uses_workspace_write() {
        let dir=tempdir();
        let program=script(dir.path(),"codex",r#"printf '%s\n' "$@"; cat"#);
        let cancel=std::sync::atomic::AtomicBool::new(false);
        let result=implement(Request { prompt: "instructions with spaces".into(), ..request("codex", program) }, dir.path(), 5, &cancel, &ModelOptions::default()).unwrap();
        assert_eq!(result["status"],"completed");
        let answer=result["answer"].as_str().unwrap();
        assert!(answer.starts_with("exec\n-s\nworkspace-write\n--skip-git-repo-check\n--ephemeral\n"));
        assert!(answer.ends_with("instructions with spaces"));
        let missing=implement(request("codex", dir.path().join("absent")), dir.path(), 5, &cancel, &ModelOptions::default()).unwrap();
        assert_eq!(missing["status"],"unavailable");
    }

    #[test]
    fn antigravity_runs_read_only_with_the_prompt_attached_to_print() {
        let options = ModelOptions { model: "m".into(), effort: "low".into(), service_tier: String::new() };
        let root = Path::new("/w");
        let consult = argv("antigravity", Path::new("/a"), root, Mode::Consult, "-x question");
        assert_eq!(consult, ["--sandbox", "--output-format", "text", "-p=-x question"]);
        let verify = argv("antigravity", Path::new("/a"), root, Mode::Verify(&options), "q");
        assert_eq!(verify, ["--sandbox", "--output-format", "text", "--model", "m", "--effort", "low", "-p=q"]);
        let implement = argv("antigravity", Path::new("/a"), root, Mode::Implement(&options), "q");
        assert_eq!(implement[1], "accept-edits");
    }

    #[test]
    fn role_argv_uses_only_configured_options_and_preserves_read_only_routes() {
        let dir = tempdir();
        let cancel = std::sync::atomic::AtomicBool::new(false);
        let defaults = ModelOptions::default();
        let configured = ModelOptions {
            model: "role-model_1.2".into(),
            effort: "low".into(),
            service_tier: "ultrafast".into(),
        };
        for (harness, write, options, flags) in [
            ("codex", true, &defaults, &[][..]),
            ("codex", true, &configured, &[
                "-m", "role-model_1.2", "-c", r#"model_reasoning_effort="low""#,
                "-c", r#"service_tier="ultrafast""#,
            ][..]),
            ("codex", false, &defaults, &[][..]),
            ("codex", false, &configured, &[
                "-m", "role-model_1.2", "-c", r#"model_reasoning_effort="low""#,
            ][..]),
            ("claude", false, &defaults, &[][..]),
            ("claude", false, &configured, &["--model", "role-model_1.2", "--effort", "low"][..]),
        ] {
            let program = script(dir.path(), harness, r#"printf '%s
' "$@"; cat; printf 'tokens used
137,059
' >&2"#);
            let request = request(harness, program);
            let result = if write {
                implement(request, dir.path(), 5, &cancel, options)
            } else {
                verify(request, dir.path(), 5, &cancel, options)
            }.unwrap();
            assert_eq!(result["status"], "completed", "{result}");
            if harness == "codex" {
                assert_eq!(result["tokens_used"], 137059);
            } else {
                assert!(result.get("tokens_used").is_none());
            }
            let args: Vec<_> = result["answer"].as_str().unwrap().lines().collect();
            let mut expected = if harness == "codex" {
                let sandbox = if write { "workspace-write" } else { "read-only" };
                vec!["exec", "-s", sandbox, "--skip-git-repo-check", "--ephemeral", "--color", "never"]
            } else {
                vec!["-p", "--output-format", "text", "--permission-mode", "plan",
                    "--no-session-persistence", "--disallowedTools", "Bash,Edit,Write,NotebookEdit"]
            };
            expected.extend(flags);
            if harness == "codex" {
                let answer_path = args[expected.len() + 3];
                assert_eq!(Path::new(answer_path).file_name().unwrap(), "codex-answer.txt");
                expected.extend(["-C", dir.path().to_str().unwrap(), "-o", answer_path, "-"]);
            }
            expected.push("review this");
            assert_eq!(args, expected);
        }
    }

    #[test]
    fn implementation_timeout_stops_descendants() {
        let dir=tempdir();
        let program=script(dir.path(),"codex","(sleep 2; touch escaped) & wait");
        let cancel=std::sync::atomic::AtomicBool::new(false);
        let result=implement(request("codex", program), dir.path(), 1, &cancel, &ModelOptions::default()).unwrap();
        assert_eq!(result["status"],"timed_out");
        std::thread::sleep(Duration::from_secs(2));
        assert!(!dir.path().join("escaped").exists());
    }

    #[test]
    fn children_do_not_inherit_hrns_credentials() {
        let keys = ["HRNS_API_KEY", "HRNS_IN_COMMAND", "OTEL_EXPORTER_OTLP_HEADERS", "OTEL_EXPORTER_OTLP_TRACES_HEADERS", "PATH", "HOME"];
        let removed = withheld(keys.iter().map(std::ffi::OsString::from));
        assert_eq!(removed, ["HRNS_API_KEY", "OTEL_EXPORTER_OTLP_HEADERS", "OTEL_EXPORTER_OTLP_TRACES_HEADERS"]);
    }
}
