//! Operator-selected SSH targets. Inference and publication remain in the parent.
use super::*;
use sha2::{Digest, Sha256};
use std::path::Path;

type GatheredOutputs = Vec<(String, Vec<u8>)>;

pub(super) fn validate(value: &Value, root: &Path) -> Result<()> {
    Target::parse(value, root).map(|_| ())
}

fn quote(value: &str) -> String {
    format!("'{}'", value.replace('\'', "'\\''"))
}

struct Target {
    ssh: PathBuf,
    scp: PathBuf,
    host: String,
    worker: PathBuf,
    seconds: u64,
}
impl Target {
    fn parse(value: &Value, root: &Path) -> Result<Self> {
        let object = value.as_object().context("SSH target must be an object")?;
        if object.len() != 5
            || object
                .keys()
                .any(|k| !matches!(k.as_str(), "ssh" | "scp" | "host" | "worker" | "seconds"))
        {
            bail!("SSH target requires ssh/scp/host/worker/seconds");
        }
        let path = |key: &str| -> Result<PathBuf> {
            let path = Path::new(
                value[key]
                    .as_str()
                    .context("SSH executable must be a path")?,
            );
            if !path.is_absolute() || path.starts_with(root) {
                bail!("SSH executables must be outside the workspace");
            }
            let path = path.canonicalize()?;
            if path.starts_with(root) || !path.is_file() {
                bail!("invalid SSH executable");
            }
            Ok(path)
        };
        let host = value["host"]
            .as_str()
            .context("SSH host must be a string")?;
        if host.is_empty()
            || host.len() > 253
            || host.starts_with('-')
            || !host
                .bytes()
                .all(|b| b.is_ascii_alphanumeric() || b".-_@".contains(&b))
        {
            bail!("invalid configured SSH host");
        }
        let seconds = value["seconds"]
            .as_u64()
            .filter(|n| (1..=3600).contains(n))
            .context("SSH seconds must be 1–3600")?;
        Ok(Self {
            ssh: path("ssh")?,
            scp: path("scp")?,
            worker: path("worker")?,
            host: host.into(),
            seconds,
        })
    }
    fn policy(&self) -> Value {
        json!({"ssh":self.ssh,"scp":self.scp,"host":self.host,"worker":self.worker,"seconds":self.seconds})
    }
    fn command(&self, remote: &str) -> Command {
        let mut command = Command::new(&self.ssh);
        command.args([
            "-T",
            "-o",
            "BatchMode=yes",
            "-o",
            "ConnectTimeout=10",
            "-o",
            "StrictHostKeyChecking=yes",
            "-o",
            "ClearAllForwardings=yes",
            "-o",
            "ForwardAgent=no",
            "-o",
            "ForwardX11=no",
            &self.host,
            remote,
        ]);
        command
    }
}

pub(crate) fn bounded(
    mut command: Command,
    bytes: &[u8],
    limit: usize,
    seconds: u64,
    cleanup: bool,
    cancelled: &AtomicBool,
) -> Result<Vec<u8>> {
    let deadline = Instant::now() + Duration::from_secs(seconds);
    let never_cancel = AtomicBool::new(false);
    let signal = if cleanup { &never_cancel } else { cancelled };
    crate::unix_transport::check(signal, deadline)?;
    command
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .process_group(0);
    let mut child = Guard(command.spawn().context("starting SSH transport")?, false);
    let mut input = child.0.stdin.take();
    let mut output = child.0.stdout.take().unwrap();
    nonblocking(input.as_ref().unwrap().as_raw_fd())?;
    nonblocking(output.as_raw_fd())?;
    let mut sent = 0;
    let mut result = Vec::new();
    let mut eof = false;
    loop {
        crate::unix_transport::check(signal, deadline)?;
        if let Some(writer) = input.as_mut() {
            write_some(writer, bytes, &mut sent)?;
        }
        if sent == bytes.len() {
            input.take();
        }
        let mut chunk = [0; 16384];
        match output.read(&mut chunk) {
            Ok(0) => eof = true,
            Ok(n) => {
                if result.len() + n > limit {
                    bail!("SSH output exceeds bound");
                }
                result.extend_from_slice(&chunk[..n]);
            }
            Err(e)
                if matches!(
                    e.kind(),
                    std::io::ErrorKind::WouldBlock | std::io::ErrorKind::Interrupted
                ) => {}
            Err(e) => return Err(e.into()),
        }
        if eof && let Some(status) = child.0.try_wait()? {
            child.1 = true;
            if !status.success() {
                bail!("SSH operation failed; remote effects may be unknown");
            }
            return Ok(result);
        }
        std::thread::sleep(Duration::from_millis(5));
    }
}

fn fingerprint(path: &Path) -> Result<String> {
    let mut bytes = Vec::new();
    File::open(path)?
        .take(64 * 1024 * 1024 + 1)
        .read_to_end(&mut bytes)?;
    if bytes.len() > 64 * 1024 * 1024 {
        bail!("SSH executable exceeds fingerprint bound");
    }
    Ok(format!("{:x}", Sha256::digest(bytes)))
}

// No remote hrns binary is available yet. These read-only OS identifiers bind
// preparation to the machine before any executable is copied. Never use hostname
// or SSH alias as an absence proof. Missing identifiers fail before allocation.
const BOOTSTRAP_IDENTITY: &str = r#"printf '%s\n' "$(/usr/bin/id -u)" "$(/usr/bin/uname -s)"; case "$(/usr/bin/uname -s)" in Linux) /usr/bin/head -c 33 /etc/machine-id;; Darwin) /usr/sbin/ioreg -rd1 -c IOPlatformExpertDevice | /usr/bin/awk -F '"' '/IOPlatformUUID/ {print $(NF-1); exit}';; *) exit 1;; esac"#;

fn bootstrap_identity(target: &Target, cancelled: &AtomicBool) -> Result<Value> {
    let bytes = bounded(target.command(BOOTSTRAP_IDENTITY), &[], 256, 15, false, cancelled)?;
    let parts: Vec<_> = std::str::from_utf8(&bytes)?.trim().lines().collect();
    if parts.len() != 3 {
        bail!("remote bootstrap identity unavailable");
    }
    let identity = json!({"uid":parts[0].parse::<u32>()?,"kind":parts[1],"id":parts[2]});
    if !crate::ssh_journal::bootstrap_identity(&identity) {
        bail!("invalid remote bootstrap identity");
    }
    Ok(identity)
}

fn bootstrap_guard(identity: &Value) -> String {
    let expected = format!(
        "{}\n{}\n{}",
        identity["uid"],
        identity["kind"].as_str().unwrap(),
        identity["id"].as_str().unwrap()
    );
    format!(
        "hrns_identity=$(/bin/sh -c {}) || exit 1; test \"$hrns_identity\" = {} || exit 1; ",
        quote(BOOTSTRAP_IDENTITY),
        quote(&expected)
    )
}

fn cleanup_command(record: &Value) -> String {
    let base = record["base"].as_str().unwrap();
    let owner = record["owner"].as_str().unwrap();
    let uid = record["host_identity"]["uid"].as_u64().unwrap();
    if record["version"] == 2 {
        let (dir_stat, file_stat) = if record["host_identity"]["kind"] == "Linux" {
            ("-c '%u:%a'", "-c '%u:%a:%h:%s'")
        } else {
            ("-f '%u:%Lp'", "-f '%u:%Lp:%l:%z'")
        };
        return format!(
            "{}if test ! -e {base} && test ! -L {base}; then exit 0; fi; test -d {base} && test ! -L {base} && test \"$(/usr/bin/stat {dir_stat} {base})\" = '{uid}:700' && test -f {base}/deployment-owner && test ! -L {base}/deployment-owner && test \"$(/usr/bin/stat {file_stat} {base}/deployment-owner)\" = '{uid}:600:1:64' && test \"$(/usr/bin/head -c 65 {base}/deployment-owner)\" = '{owner}' && rm -rf -- {base}",
            bootstrap_guard(&record["host_identity"])
        );
    }
    let identity = record["host_identity"]["id"].as_str().unwrap();
    format!(
        "test \"$(/usr/bin/id -u)\" = {uid} && test \"$(/usr/bin/head -c 65 /var/tmp/hrns-host-{uid}/.hrns/host.identity)\" = {identity} || exit 1; if test ! -e {base} && test ! -L {base}; then exit 0; fi; {base}/hrns remote-clean {base} {owner}"
    )
}

/// Caller holds the original workspace lock. Never replays the task or publishes outputs.
pub(crate) fn recover(
    journal: &crate::ssh_journal::Journal,
    configured: &Value,
    root: &Path,
) -> Result<Option<Value>> {
    let Some(record) = journal.load()?.filter(|r| r["status"] == "pending") else {
        return Ok(None);
    };
    let target = Target::parse(&record["target"], root)?;
    if !configured.as_object().is_some_and(|targets| {
        targets
            .values()
            .any(|value| Target::parse(value, root).is_ok_and(|t| t.policy() == target.policy()))
    }) || fingerprint(&target.ssh)? != record["program_sha256"].as_str().unwrap()
    {
        bail!("pending SSH target or executable no longer matches configured ownership");
    }
    // Require the recorded identity even for absence. Preparation checks its
    // private marker; initialized bundles additionally use the native lease.
    let command = cleanup_command(&record);
    bounded(target.command(&command), &[], 4096, 15, true, &crate::CANCELLED)?;
    journal.removed(&record, true)?;
    Ok(Some(
        json!({"status":"removed","backend":"ssh","effects":"unknown","automatic_replay":false}),
    ))
}

struct Session {
    target: Target,
    base: String,
    cleaned: bool,
    journal: Rc<crate::ssh_journal::Journal>,
    record: Value,
    cancelled: &'static AtomicBool,
}
impl Session {
    fn new(target: Target, journal: Rc<crate::ssh_journal::Journal>,
        cancelled: &'static AtomicBool) -> Result<Self> {
        let identity = bootstrap_identity(&target, cancelled)?;
        let program_sha256 = fingerprint(&target.ssh)?;
        let owner = crate::execution_journal::owner()?;
        let bytes = bounded(
            target.command(&format!("{}umask 077; hrns_base=$(mktemp -d /tmp/hrns-remote-XXXXXXXXXXXX) || exit 1; printf '%s' {owner} > \"$hrns_base/deployment-owner\" || exit 1; printf '%s\\n' \"$hrns_base\"", bootstrap_guard(&identity))),
            &[],
            256,
            15,
            false,
            cancelled,
        )?;
        let base = std::str::from_utf8(&bytes)?.trim().to_owned();
        let prefix = "/tmp/hrns-remote-";
        if !base.starts_with(prefix)
            || base.len() != prefix.len() + 12
            || !base[prefix.len()..]
                .bytes()
                .all(|b| b.is_ascii_alphanumeric())
        {
            bail!("unexpected remote directory");
        }
        // A lost allocation acknowledgement can leave only an empty directory
        // and owner marker. No binary or task data is sent before this fsync.
        let record =
            journal.begin_bootstrap(target.policy(), &base, &owner, &program_sha256, identity)?;
        let session = Self {
            target,
            base,
            cleaned: false,
            journal,
            record,
            cancelled,
        };
        let mut copy = Command::new(&session.target.scp);
        copy.args([
            "-q",
            "-o",
            "BatchMode=yes",
            "-o",
            "ConnectTimeout=10",
            "-o",
            "StrictHostKeyChecking=yes",
            "-o",
            "ClearAllForwardings=yes",
            "-o",
            "ForwardAgent=no",
        ])
        .arg(&session.target.worker)
        .arg(format!("{}:{}/hrns", session.target.host, session.base));
        bounded(copy, &[], 4096, 120, false, session.cancelled)?;
        bounded(
            session.target.command(&format!(
                "chmod 500 {0}/hrns && mkdir -m 700 {0}/workspace {0}/plugins",
                session.base
            )),
            &[],
            4096,
            15,
            false,
            session.cancelled,
        )?;
        Ok(session)
    }
    fn track(&mut self) -> Result<()> {
        let identity: Value = serde_json::from_slice(&bounded(
            self.target.command(&format!(
                "{}{}/hrns remote-identity",
                bootstrap_guard(&self.record["host_identity"]),
                self.base
            )),
            &[],
            256,
            15,
            false,
            self.cancelled,
        )?)?;
        self.record = self.journal.initialized(&self.record, identity)?;
        Ok(())
    }
    fn file(&self, action: &str, path: &str, data: &[u8], limit: usize) -> Result<Vec<u8>> {
        bounded(
            self.target.command(&format!(
                "{0}/hrns remote-file {0} {action} {1} {limit}",
                self.base,
                quote(path)
            )),
            data,
            if action == "put" { 4096 } else { limit },
            60,
            false,
            self.cancelled,
        )
    }
    fn cleanup(&mut self) -> bool {
        if self.cleaned {
            return true;
        }
        let command = cleanup_command(&self.record);
        self.cleaned = bounded(self.target.command(&command), &[], 4096, 15, true, self.cancelled).is_ok();
        if self.cleaned && self.journal.removed(&self.record, false).is_err() {
            self.cleaned = false;
        }
        self.cleaned
    }
}
impl Drop for Session {
    fn drop(&mut self) {
        if !self.cleaned {
            let _ = self.cleanup();
        }
    }
}

impl Supervisor {
    pub(super) fn run_ssh(
        &mut self,
        target: Value,
        task: &crate::task::Task,
        child_config: &Config,
        task_bytes: Vec<u8>,
        config_bytes: Vec<u8>,
        before: Value,
    ) -> Result<Value> {
        self.check_grant()?;
        if task.exec || self.lua_dir.is_some() || self.extensions.is_some() {
            bail!("SSH deployment requires no exec or external Lua directory/extensions");
        }
        let target = Target::parse(&target, &self.root)?;
        let (inputs, outputs) = self
            .remote_files
            .clone()
            .context("SSH deployment requires declared-file scope")?;
        self.calls += 1;
        let journal = self
            .services
            .ssh_journal
            .clone()
            .context("SSH deployment journal missing")?;
        if journal.load()?.is_some_and(|r| r["status"] == "pending") {
            bail!("unresolved SSH deployment; no new child started");
        }
        let mut remote = Session::new(target, journal, self.cancelled)?;
        remote.track()?;
        let work = (|| -> Result<(Value, GatheredOutputs)> {
            remote.file("put", "task.json", &task_bytes, 32768)?;
            remote.file("put", "config.json", &config_bytes, 32768)?;
            for (index, plugin) in self.plugins.iter().enumerate() {
                let bytes = std::fs::read(plugin)?;
                remote.file("put", &format!("plugins/{index:02}.lua"), &bytes, 16384)?;
            }
            for name in inputs {
                let bytes = self
                    .workspace
                    .confined
                    .read_bytes(&name, self.config.file_bytes)?;
                remote.file(
                    "put",
                    &format!("workspace/{name}"),
                    &bytes,
                    self.config.file_bytes.min(16 * 1024 * 1024),
                )?;
            }
            let mut command = remote.target.command(&format!(
                "{0}/hrns remote-run {0} {1} --parent-stdio --preset {2}",
                remote.base, remote.target.seconds, self.preset
            ));
            command
                .stdin(Stdio::piped())
                .stdout(Stdio::piped())
                .stderr(Stdio::null())
                .process_group(0);
            let deadline =
                Instant::now() + Duration::from_secs(remote.target.seconds.saturating_add(5));
            self.check_owner(deadline)?;
            let child = Guard(command.spawn().context("starting SSH child")?, false);
            let mut result =
                self.communicate(child, Vec::new(), task, child_config, before, deadline)?;
            result["cleanup_confirmed"] = json!(false);
            result["backend"] = json!("ssh");
            let receipt: Value = serde_json::from_slice(&remote.file(
                "receipt",
                "remote-launch.record",
                &[],
                32768,
            )?)?;
            if receipt["worker_reaped"] != true
                || receipt["status"] == "running"
                || receipt["status"] == "unknown"
            {
                bail!("remote worker termination unconfirmed");
            }
            result["remote_receipt"] = receipt;

            let mut gathered = Vec::new();
            if result["result"]["status"] == "completed" {
                let mut total = 0;
                for name in outputs {
                    let limit = self.config.file_bytes.min(16 * 1024 * 1024 - total);
                    let bytes = remote.file("get", &format!("workspace/{name}"), &[], limit)?;
                    total += bytes.len();
                    gathered.push((name, bytes));
                }
            }
            Ok((result, gathered))
        })();
        let cleaned = remote.cleanup();
        let (mut result, gathered) = work?;
        if !cleaned {
            bail!("remote cleanup unconfirmed; outputs not published");
        }
        result["cleanup_confirmed"] = json!(true);
        for (name, bytes) in gathered {
            self.check_grant()?;
            if self.cancelled.load(std::sync::atomic::Ordering::Relaxed) {
                bail!("SSH deployment cancelled before output publication");
            }
            self.workspace.confined.write(&name, &bytes)?;
        }
        Ok(result)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn queued_cancellation_prevents_ssh_step_but_allows_cleanup() {
        let directory = crate::supervisor::scoped::Directory::new().unwrap();
        let marker = directory.0.join("remote-step");
        let cancelled = AtomicBool::new(true);
        let command = || {
            let mut command = Command::new("/bin/sh");
            command.args(["-c", &format!("printf ran > {}", quote(marker.to_str().unwrap()))]);
            command
        };
        assert!(bounded(command(), &[], 128, 2, false, &cancelled).is_err());
        assert!(!marker.exists());
        bounded(command(), &[], 128, 2, true, &cancelled).unwrap();
        assert_eq!(std::fs::read_to_string(marker).unwrap(), "ran");
    }

    #[test]
    fn queued_cancellation_stops_an_active_ssh_transport() {
        use std::sync::atomic::Ordering;
        let directory = crate::supervisor::scoped::Directory::new().unwrap();
        let started = directory.0.join("started");
        let completed = directory.0.join("completed");
        let cancelled = AtomicBool::new(false);
        std::thread::scope(|scope| {
            let started_for_child = started.clone();
            let completed_for_child = completed.clone();
            let cancel_ref = &cancelled;
            let handle = scope.spawn(move || {
                let mut command = Command::new("/bin/sh");
                command.args(["-c", &format!("printf started > {}; sleep 2; printf done > {}",
                    quote(started_for_child.to_str().unwrap()),
                    quote(completed_for_child.to_str().unwrap()))]);
                bounded(command, &[], 128, 5, false, cancel_ref)
            });
            let deadline = Instant::now() + Duration::from_secs(2);
            while !started.exists() && Instant::now() < deadline {
                std::thread::sleep(Duration::from_millis(5));
            }
            assert!(started.exists());
            cancelled.store(true, Ordering::Relaxed);
            assert!(handle.join().unwrap().is_err());
        });
        assert!(!completed.exists());
    }
}
