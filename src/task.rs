//! Bounded parent/child protocol and host-observed effects. No model output is evidence.
use crate::{config::Config, error::Result, storage::read_bounded};
use serde_json::{Value, json};
use std::{
    fs::File,
    io::{self, Read},
    os::fd::FromRawFd,
    os::unix::fs::FileTypeExt,
    path::Path,
    time::{Duration, Instant},
};

pub const MAX_EFFECTS: usize = 128;

pub struct Task {
    pub id: String,
    pub invocation_id: String,
    pub objective: String,
    pub memory: Vec<String>,
    pub write: bool,
    pub exec: bool,
    pub preserve_git_edits: bool,
}

fn object<'a>(v: &'a Value, fields: &[&str]) -> Result<&'a serde_json::Map<String, Value>> {
    let obj = v
        .as_object()
        .ok_or_else(|| crate::err!("expected an object"))?;
    for key in obj.keys() {
        if !fields.contains(&key.as_str()) {
            bail!("unknown task protocol field: {key}");
        }
    }
    Ok(obj)
}

fn text(v: &Value, key: &str, limit: usize) -> Result<String> {
    let s = v[key]
        .as_str()
        .ok_or_else(|| crate::err!("{key} must be a string"))?;
    if s.trim().is_empty() || s.len() > limit {
        bail!("{key} outside byte limit");
    }
    Ok(s.to_owned())
}

impl Task {
    /// Takes ownership of an explicitly inherited read-only pipe. Keep stdin
    /// available for broker/executor replies and do not expose task text in argv.
    pub fn load_pipe(fd: i32, config: &mut Config) -> Result<Self> {
        Self::parse(
            read_task_pipe(fd, Instant::now() + Duration::from_secs(10))?,
            config,
        )
    }

    pub fn load(path: &Path, config: &mut Config) -> Result<Self> {
        Self::parse(
            crate::json_bounds::parse(read_bounded(path,32*1024)?.as_bytes())?,
            config,
        )
    }

    pub fn parse(v: Value, config: &mut Config) -> Result<Self> {
        object(
            &v,
            &[
                "version",
                "id",
                "invocation_id",
                "objective",
                "memory",
                "capabilities",
                "limits",
                "preserve_git_edits",
            ],
        )?;
        if v["version"] != 1 {
            bail!("unsupported task protocol version");
        }
        let id = text(&v, "id", 64)?;
        let invocation_id = text(&v, "invocation_id", 64)?;
        if !crate::storage::valid_name(&id) || !crate::storage::valid_name(&invocation_id) {
            bail!(
                "task identifiers must contain only ASCII letters, digits, hyphens or underscores"
            );
        }
        let objective = text(&v, "objective", 16 * 1024)?;
        let mut memory = Vec::new();
        if let Some(items) = v.get("memory") {
            let items = items
                .as_array()
                .ok_or_else(|| crate::err!("memory must be an array of strings"))?;
            if items.len() > 16 {
                bail!("too many memory entries");
            }
            let mut bytes = 0;
            for item in items {
                let s = item
                    .as_str()
                    .ok_or_else(|| crate::err!("memory must contain strings"))?;
                bytes += s.len();
                if bytes > 8192 {
                    bail!("memory exceeds 8192 bytes");
                }
                memory.push(s.to_owned());
            }
        }
        let mut write = false;
        let mut exec = false;
        if let Some(caps) = v.get("capabilities") {
            for (key, value) in object(caps, &["write", "exec"])? {
                let enabled = value
                    .as_bool()
                    .ok_or_else(|| crate::err!("capability must be boolean"))?;
                match key.as_str() {
                    "write" => write = enabled,
                    "exec" => exec = enabled,
                    _ => unreachable!(),
                }
            }
        }
        if let Some(limits) = v.get("limits") {
            for (key, value) in object(limits, &["max_turns", "max_requests", "max_total_tokens",
                "context_bytes", "tool_output_bytes", "max_tool_calls"])?
            {
                let n = value
                    .as_u64()
                    .and_then(|n| usize::try_from(n).ok())
                    .filter(|n| *n > 0)
                    .ok_or_else(|| crate::err!("task limits must be positive integers"))?;
                let ceiling = match key.as_str() {
                    "max_turns" => &mut config.max_turns,
                    "max_requests" => &mut config.max_requests,
                    "max_total_tokens" => &mut config.max_total_tokens,
                    "context_bytes" => &mut config.context_bytes,
                    "tool_output_bytes" => &mut config.tool_output_bytes,
                    "max_tool_calls" => &mut config.max_tool_calls,
                    _ => unreachable!(),
                };
                *ceiling = (*ceiling).min(n);
            }
            // A smaller context also narrows the tool-result envelope. Never
            // expand an inherited limit to make a requested plan fit.
            config.tool_output_bytes = config.tool_output_bytes.min(config.context_bytes / 2);
            config.validate()?;
        }
        let preserve_git_edits = match v.get("preserve_git_edits") {
            Some(value) => value.as_bool().ok_or_else(|| crate::err!("preserve_git_edits requires a boolean"))?,
            None => false,
        };
        let task = Self {
            preserve_git_edits,
            id,
            invocation_id,
            objective,
            memory,
            write,
            exec,
        };
        if task.prompt()?.len() > config.context_bytes / 2 {
            bail!("task objective and memory exceed prompt envelope");
        }
        Ok(task)
    }

    pub fn prompt(&self) -> Result<String> {
        // Keep recalled data structurally separate from the current objective.
        Ok(serde_json::to_string(&json!({"objective":self.objective,
            "parent_memory":self.memory}))?)
    }

    pub fn result(&self, outcome: &Value, effects: &[Value], usage: Value) -> Value {
        json!({"type":"task_result", "version":1, "id":self.id,
            "invocation_id":self.invocation_id, "status":outcome["status"],
            "reason_code":outcome["reason_code"], "summary":outcome["summary"],
            "handoff":outcome["handoff"], "claimed_changed_paths":outcome["changed_paths"],
            "effects":effects, "usage":usage, "acceptance":"not_independently_evaluated"})
    }
}

pub fn read_task_pipe(fd: i32, deadline: Instant) -> Result<Value> {
    if fd < 3 {
        bail!("task pipe descriptor must be at least 3");
    }
    let flags = unsafe { libc::fcntl(fd, libc::F_GETFL) };
    if flags < 0 {
        return Err(io::Error::last_os_error().into());
    }
    // The caller explicitly transfers this descriptor's ownership. Closing it
    // on every return also prevents extensions or executed commands inheriting it.
    let mut file = unsafe { File::from_raw_fd(fd) };
    if !file.metadata()?.file_type().is_fifo() || flags & libc::O_ACCMODE != libc::O_RDONLY {
        bail!("task input must be a read-only pipe");
    }
    if unsafe { libc::fcntl(fd, libc::F_SETFD, libc::FD_CLOEXEC) } < 0
        || unsafe { libc::fcntl(fd, libc::F_SETFL, flags | libc::O_NONBLOCK) } < 0
    {
        return Err(io::Error::last_os_error().into());
    }
    let mut data = Vec::new();
    let mut buffer = [0_u8; 4096];
    loop {
        if Instant::now() >= deadline {
            bail!("task pipe deadline exceeded");
        }
        match file.read(&mut buffer) {
            Ok(0) => break,
            Ok(count) => {
                if data.len() + count > 32 * 1024 {
                    bail!("task pipe exceeds 32768 bytes");
                }
                data.extend_from_slice(&buffer[..count]);
            }
            Err(error) if error.kind() == io::ErrorKind::WouldBlock => {
                std::thread::sleep(Duration::from_millis(10));
            }
            Err(error) if error.kind() == io::ErrorKind::Interrupted => (),
            Err(error) => return Err(error.into()),
        }
    }
    crate::json_bounds::parse(&data)
}

pub fn validate_outcome(v: &Value, effects: &[Value]) -> Result<()> {
    object(
        v,
        &[
            "status",
            "reason_code",
            "summary",
            "handoff",
            "changed_paths",
        ],
    )?;
    if !["completed", "partial", "blocked", "failed", "cancelled"]
        .contains(&v["status"].as_str().unwrap_or(""))
    {
        bail!("invalid task status");
    }
    let reason = text(v, "reason_code", 64)?;
    if !crate::storage::valid_name(&reason) {
        bail!("invalid reason_code");
    }
    text(v, "summary", 4096)?;
    let handoff = v["handoff"]
        .as_str()
        .ok_or_else(|| crate::err!("handoff must be a string"))?;
    if handoff.len() > 4096 {
        bail!("handoff exceeds byte limit");
    }
    let paths = v["changed_paths"]
        .as_array()
        .ok_or_else(|| crate::err!("changed_paths must be an array"))?;
    if paths.len() > 64 {
        bail!("too many claimed paths");
    }
    let mut unique = std::collections::HashSet::new();
    for path in paths {
        let path = path
            .as_str()
            .filter(|s| !s.is_empty() && s.len() <= 4096)
            .ok_or_else(|| crate::err!("invalid claimed path"))?;
        if !unique.insert(path) {
            bail!("duplicate claimed path");
        }
        if !effects.iter().any(|e| {
            e["kind"] == "write"
                && e["path"] == path
                && e["changed"] == true
                && e["outcome"] == "applied"
        }) {
            bail!(
                "no observed content-changing write for claimed path: {path}; omit command-created paths from changed_paths. Verified command work may return completed with changed_paths=[]. Do not rerun commands or rewrite files merely to populate this list"
            );
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::{io::Write, os::fd::IntoRawFd};

    #[test]
    fn resource_limits_only_narrow_and_revalidate_prompt_capacity() {
        let envelope = |limits| json!({"version":1,"id":"step","invocation_id":"one",
            "objective":"inspect", "limits":limits});
        let mut config = Config::default();
        Task::parse(envelope(json!({"context_bytes":4096})), &mut config).unwrap();
        assert_eq!(config.context_bytes, 4096);
        assert_eq!(config.tool_output_bytes, 2048);
        Task::parse(envelope(json!({"context_bytes":524288,"tool_output_bytes":65536,
            "max_tool_calls":64})), &mut config).unwrap();
        assert_eq!(config.context_bytes, 4096);
        assert_eq!(config.tool_output_bytes, 2048);
        assert_eq!(config.max_tool_calls, Config::default().max_tool_calls);
        for limits in [json!({"context_bytes":4095}), json!({"tool_output_bytes":255}),
            json!({"max_tool_calls":0}), json!({"context_bytes":-1}), json!({"max_tool_calls":1.5})] {
            assert!(Task::parse(envelope(limits), &mut Config::default()).is_err());
        }
        let mut large = envelope(json!({"context_bytes":4096}));
        large["memory"] = json!(["x".repeat(2048)]);
        assert!(Task::parse(large, &mut Config::default()).is_err());
    }

    fn pipe() -> (File, File) {
        let mut descriptors = [-1; 2];
        assert_eq!(unsafe { libc::pipe(descriptors.as_mut_ptr()) }, 0);
        unsafe {
            (
                File::from_raw_fd(descriptors[0]),
                File::from_raw_fd(descriptors[1]),
            )
        }
    }

    #[test]
    fn task_pipe_bounds_and_deadline_do_not_require_a_model_or_workspace() {
        let (read, mut write) = pipe();
        write
            .write_all(br#"{"version":1,"id":"pipe","invocation_id":"one","objective":"inspect"}"#)
            .unwrap();
        drop(write);
        let mut config = Config::default();
        let task = Task::load_pipe(read.into_raw_fd(), &mut config).unwrap();
        assert_eq!(task.id, "pipe");
        assert!(!task.write && !task.exec);

        let (read, mut write) = pipe();
        let writer = std::thread::spawn(move || {
            let mut body = br#"{"version":1}"#.to_vec();
            body.resize(32768, b' ');
            write.write_all(&body).unwrap();
        });
        let input =
            read_task_pipe(read.into_raw_fd(), Instant::now() + Duration::from_secs(2)).unwrap();
        writer.join().unwrap();
        assert_eq!(input["version"], 1);

        let (read, write) = pipe();
        let error = read_task_pipe(
            read.into_raw_fd(),
            Instant::now() + Duration::from_millis(30),
        )
        .err()
        .unwrap()
        .to_string();
        assert!(error.contains("deadline"));
        drop(write);

        let (read, mut write) = pipe();
        let writer = std::thread::spawn(move || {
            let _ = write.write_all(&vec![b' '; 32769]);
        });
        let error = read_task_pipe(read.into_raw_fd(), Instant::now() + Duration::from_secs(2))
            .err()
            .unwrap()
            .to_string();
        writer.join().unwrap();
        assert!(error.contains("32768 bytes"));
    }

    #[test]
    fn task_pipe_rejects_wrong_descriptor_types_and_invalid_input() {
        for fd in [-1, 0, 1, 2] {
            assert!(read_task_pipe(fd, Instant::now()).is_err());
        }
        // The test executable is a regular file even when libtest is deployed
        // without a checkout or launched from another working directory.
        let file = File::open(std::env::current_exe().unwrap()).unwrap();
        assert!(
            read_task_pipe(file.into_raw_fd(), Instant::now() + Duration::from_secs(1)).is_err()
        );
        let (read, write) = pipe();
        assert!(
            read_task_pipe(write.into_raw_fd(), Instant::now() + Duration::from_secs(1)).is_err()
        );
        drop(read);
        for body in [b"".as_slice(), b"{", b"\xff", b"{} trailing"] {
            let (read, mut write) = pipe();
            write.write_all(body).unwrap();
            drop(write);
            assert!(
                read_task_pipe(read.into_raw_fd(), Instant::now() + Duration::from_secs(1))
                    .is_err()
            );
        }
    }

    #[test]
    fn task_can_only_lower_limits_and_defaults_to_no_authority() {
        let mut config = Config::default();
        let v = json!({"version":1,"id":"task","invocation_id":"one","objective":"inspect",
            "memory":["prior finding"],"limits":{"max_requests":999,"max_total_tokens":17}});
        let task = Task::parse(v, &mut config).unwrap();
        assert!(!task.write && !task.exec);
        assert_eq!(config.max_requests, Config::default().max_requests);
        assert_eq!(config.max_total_tokens, 17);
        assert!(task.prompt().unwrap().contains("prior finding"));
    }

    #[test]
    fn absent_noop_and_failed_writes_cannot_support_change_claims() {
        let outcome = json!({"status":"completed","reason_code":"done","summary":"edited",
            "handoff":"","changed_paths":["a"]});
        for effects in [
            vec![],
            vec![json!({"kind":"write","path":"a","changed":false,"outcome":"applied"})],
            vec![json!({"kind":"write","path":"a","changed":true,"outcome":"failed"})],
        ] {
            assert!(validate_outcome(&outcome, &effects).is_err());
        }
        assert!(
            validate_outcome(
                &outcome,
                &[json!({"kind":"write","path":"a","changed":true,"outcome":"applied"})]
            )
            .is_ok()
        );
        let mut noop = outcome;
        noop["changed_paths"] = json!([]);
        assert!(validate_outcome(&noop, &[]).is_ok());
    }
}
