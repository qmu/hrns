use crate::{confined::Confined, error::{Context, Result}, storage};
use serde_json::{Value, json};
use std::{io::Read, path::Path, time::{SystemTime, UNIX_EPOCH}};

const MAX_RECORD: usize = 4096;
const MIN_LEASE_MS: u64 = 1_000;
const MAX_LEASE_MS: u64 = 60_000;

fn server_now_ms() -> Result<u64> {
    Ok(u64::try_from(SystemTime::now().duration_since(UNIX_EPOCH)?.as_millis())?)
}

fn token_matches(saved: &Value, token: &str) -> bool {
    saved.as_str().is_some_and(|value|
        aws_lc_rs::constant_time::verify_slices_are_equal(value.as_bytes(), token.as_bytes()).is_ok())
}

#[derive(Debug)]
pub(crate) struct LeaseLost(pub(crate) &'static str);

impl std::fmt::Display for LeaseLost {
    fn fmt(&self, formatter: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        formatter.write_str(self.0)
    }
}

impl std::error::Error for LeaseLost {}

pub struct Coordinator {
    dir: Confined,
    nonblocking: bool,
}

#[derive(Clone)]
pub(crate) struct LeaseFence {
    root: std::path::PathBuf,
    workspace: String,
    node: String,
    generation: u64,
    token: String,
    lost: Option<std::sync::Arc<std::sync::atomic::AtomicBool>>,
}
impl LeaseFence {
    pub(crate) fn new(root: &Path, workspace: &str, node: &str,
        generation: u64, token: &str,
        lost: Option<std::sync::Arc<std::sync::atomic::AtomicBool>>) -> Self {
        Self { root:root.to_path_buf(), workspace:workspace.to_owned(), node:node.to_owned(),
            generation, token:token.to_owned(), lost }
    }
    pub(crate) fn check(&self) -> Result<()> {
        if self.lost.as_ref().is_some_and(|lost| lost.load(std::sync::atomic::Ordering::Relaxed)) {
            return Err(LeaseLost("daemon coordinator lease lost").into());
        }
        Coordinator::open_existing(&self.root)?.check_current(&self.workspace, &self.node,
            self.generation, &self.token)
    }

    // Keep the grant lock through a local queue publication. A competing local
    // owner cannot acquire a newer generation between validation and save.
    pub(crate) fn with_current<T>(&self, action: impl FnOnce(&dyn Fn() -> Result<()>) -> Result<T>) -> Result<T> {
        Coordinator::open_existing(&self.root)?.with_current(&self.workspace, &self.node,
            self.generation, &self.token, |check| {
                let guarded = || {
                    if self.lost.as_ref().is_some_and(|lost| lost.load(std::sync::atomic::Ordering::Relaxed)) {
                        return Err(LeaseLost("daemon coordinator lease lost").into());
                    }
                    check()
                };
                guarded()?;
                action(&guarded)
            })
    }
}

impl Coordinator {
    pub fn open(root: &Path) -> Result<Self> {
        Ok(Self { dir: Confined::private_state(root)?, nonblocking:false })
    }

    pub fn open_existing(root: &Path) -> Result<Self> {
        Ok(Self { dir: Confined::private_state_existing(root)?, nonblocking:false })
    }

    pub(crate) fn open_service(root:&Path)->Result<Self> {
        Ok(Self {dir:Confined::private_state(root)?,nonblocking:true})
    }

    fn leaf(workspace: &str) -> Result<String> {
        if !storage::valid_name(workspace) || workspace.len() > 64 {
            bail!("invalid coordinator workspace identity");
        }
        Ok(format!("lease-{workspace}"))
    }

    fn read_record(&self, workspace: &str, leaf: &str) -> Result<Value> {
        let record = match self.dir.private_file(&format!("{leaf}.json"), libc::O_RDONLY) {
            Ok(file) => {
                let mut bytes = Vec::new();
                file.take(MAX_RECORD as u64 + 1).read_to_end(&mut bytes)?;
                if bytes.len() > MAX_RECORD { bail!("coordinator record exceeds limit"); }
                crate::json_bounds::parse(&bytes)?
            }
            Err(error) if error.kind() == std::io::ErrorKind::NotFound =>
                json!({"workspace_id":workspace,"generation":0,"node_id":null,
                    "deadline_ms":0,"token":null}),
            Err(error) => return Err(error.into()),
        };
        let valid_shape = record.as_object().is_some_and(|object| {
            object.len() == 5 && ["workspace_id", "generation", "node_id", "deadline_ms", "token"]
                .iter().all(|key| object.contains_key(*key))
        });
        let valid_lease = match (record["generation"].as_u64(), record["deadline_ms"].as_u64()) {
            (Some(0), Some(0)) => record["node_id"].is_null() && record["token"].is_null(),
            (Some(generation), Some(deadline)) if generation > 0 && deadline > 0 => {
                record["node_id"].as_str().is_some_and(|node| storage::valid_name(node) && node.len() <= 64)
                    && record["token"].as_str().is_some_and(|token| {
                        token.len() == 64 && token.bytes().all(|byte| byte.is_ascii_digit() || (b'a'..=b'f').contains(&byte))
                    })
            }
            _ => false,
        };
        if !valid_shape || record["workspace_id"] != workspace || !valid_lease {
            bail!("invalid coordinator record");
        }
        Ok(record)
    }

    fn transact<T>(&self, workspace: &str, f: impl FnOnce(&Value) -> Result<(T, Option<Value>)>) -> Result<T> {
        let leaf = Self::leaf(workspace)?;
        let lock = self.dir.private_file(&format!("{leaf}.lock"), libc::O_RDWR | libc::O_CREAT)?;
        if self.nonblocking {lock.try_lock().context("coordinator busy")?;} else {lock.lock()?;}
        let record = self.read_record(workspace, &leaf)?;
        let (result, replacement) = f(&record)?;
        if let Some(replacement) = replacement {
            let bytes = serde_json::to_vec(&replacement)?;
            if bytes.len() > MAX_RECORD { bail!("coordinator record exceeds limit"); }
            self.dir.write_private(&format!("{leaf}.json"), &bytes)?;
        }
        Ok(result)
    }

    pub(crate) fn with_current<T>(&self, workspace: &str, node: &str, generation: u64,
        token: &str, action: impl FnOnce(&dyn Fn() -> Result<()>) -> Result<T>) -> Result<T> {
        self.transact(workspace, |record| {
            let check = || {
                if record["node_id"] != node || record["generation"] != generation
                    || !token_matches(&record["token"], token)
                    || record["deadline_ms"].as_u64().unwrap() <= server_now_ms()? {
                    return Err(LeaseLost("coordinator lease no longer belongs to this owner").into());
                }
                Ok(())
            };
            check()?;
            Ok((action(&check)?, None))
        })
    }

    #[cfg(test)]
    pub fn acquire(&self, workspace: &str, node: &str, lease_ms: u64) -> Result<Value> {
        self.acquire_with_floor(workspace, node, lease_ms, 0)
    }

    pub fn acquire_with_floor(&self, workspace: &str, node: &str, lease_ms: u64,
        minimum_generation: u64) -> Result<Value> {
        self.try_acquire_with_clock(workspace, node, lease_ms, minimum_generation, server_now_ms)?
            .context("coordinator lease is still active")
    }

    pub fn try_acquire_with_floor(&self, workspace: &str, node: &str, lease_ms: u64,
        minimum_generation: u64) -> Result<Option<Value>> {
        self.try_acquire_with_clock(workspace, node, lease_ms, minimum_generation, server_now_ms)
    }

    #[cfg(test)]
    fn acquire_at(&self, workspace: &str, node: &str, now_ms: u64, lease_ms: u64,
        minimum_generation: u64) -> Result<Value> {
        self.try_acquire_at(workspace, node, now_ms, lease_ms, minimum_generation)?
            .context("coordinator lease is still active")
    }

    #[cfg(test)]
    fn try_acquire_at(&self, workspace: &str, node: &str, now_ms: u64, lease_ms: u64,
        minimum_generation: u64) -> Result<Option<Value>> {
        self.try_acquire_with_clock(workspace, node, lease_ms, minimum_generation, || Ok(now_ms))
    }

    fn try_acquire_with_clock(&self, workspace: &str, node: &str, lease_ms: u64,
        minimum_generation: u64, clock: impl FnOnce() -> Result<u64>) -> Result<Option<Value>> {
        if !storage::valid_name(node) || node.len() > 64 { bail!("invalid coordinator node identity"); }
        if !(MIN_LEASE_MS..=MAX_LEASE_MS).contains(&lease_ms) { bail!("invalid coordinator lease duration"); }
        self.transact(workspace, |record| {
            // Sample only after acquiring the grant lock: a blocked caller's
            // pre-lock timestamp cannot authorize an expired grant.
            let now_ms = clock()?;
            if record["deadline_ms"].as_u64().unwrap() > now_ms {
                return Ok((None, None));
            }
            let generation = record["generation"].as_u64().unwrap().max(minimum_generation).checked_add(1)
                .context("coordinator generation exhausted")?;
            let deadline = now_ms.checked_add(lease_ms).context("coordinator deadline overflow")?;
            let mut random = [0u8; 32];
            aws_lc_rs::rand::fill(&mut random).map_err(|_| crate::err!("coordinator randomness unavailable"))?;
            let token: String = random.iter().map(|byte| format!("{byte:02x}")).collect();
            let value = json!({"workspace_id":workspace,"generation":generation,"node_id":node,
                "deadline_ms":deadline,"token":token});
            Ok((Some(value.clone()), Some(value)))
        })
    }

    pub fn renew(&self, workspace: &str, node: &str, generation: u64, token: &str,
        lease_ms: u64) -> Result<Value> {
        self.renew_with_clock(workspace, node, generation, token, lease_ms, server_now_ms)
    }

    pub fn release(&self, workspace: &str, node: &str, generation: u64,
        token: &str) -> Result<()> {
        self.release_with_clock(workspace, node, generation, token, server_now_ms)
    }

    #[cfg(test)]
    fn release_at(&self, workspace: &str, node: &str, generation: u64,
        token: &str, now_ms: u64) -> Result<()> {
        self.release_with_clock(workspace, node, generation, token, || Ok(now_ms))
    }

    fn release_with_clock(&self, workspace: &str, node: &str, generation: u64,
        token: &str, clock: impl FnOnce() -> Result<u64>) -> Result<()> {
        self.transact(workspace, |record| {
            let now_ms = clock()?;
            if record["node_id"] != node || record["generation"] != generation
                || !token_matches(&record["token"], token)
                || record["deadline_ms"].as_u64().unwrap() <= now_ms {
                return Err(LeaseLost("coordinator lease no longer belongs to this owner").into());
            }
            let mut next = record.clone();
            next["deadline_ms"] = json!(now_ms.max(1));
            Ok(((), Some(next)))
        })
    }

    #[cfg(test)]
    fn renew_at(&self, workspace: &str, node: &str, generation: u64, token: &str,
        now_ms: u64, lease_ms: u64) -> Result<Value> {
        self.renew_with_clock(workspace, node, generation, token, lease_ms, || Ok(now_ms))
    }

    fn renew_with_clock(&self, workspace: &str, node: &str, generation: u64, token: &str,
        lease_ms: u64, clock: impl FnOnce() -> Result<u64>) -> Result<Value> {
        if !(MIN_LEASE_MS..=MAX_LEASE_MS).contains(&lease_ms) { bail!("invalid coordinator lease duration"); }
        self.transact(workspace, |record| {
            let now_ms = clock()?;
            if record["node_id"] != node || record["generation"] != generation
                || !token_matches(&record["token"], token)
                || record["deadline_ms"].as_u64().unwrap() <= now_ms {
                return Err(LeaseLost("coordinator lease no longer belongs to this owner").into());
            }
            let deadline = now_ms.checked_add(lease_ms).context("coordinator deadline overflow")?
                .max(record["deadline_ms"].as_u64().unwrap());
            let mut next = record.clone();
            next["deadline_ms"] = json!(deadline);
            Ok((next.clone(), Some(next)))
        })
    }

    pub fn observe(&self, workspace: &str) -> Result<Value> {
        let leaf = Self::leaf(workspace)?;
        let record = self.read_record(workspace, &leaf)?;
        Ok(json!({"workspace_id":record["workspace_id"],"generation":record["generation"],
            "node_id":record["node_id"],"deadline_ms":record["deadline_ms"]}))
    }

    pub fn active_generation(&self, workspace: &str, generation: u64) -> Result<bool> {
        let leaf = Self::leaf(workspace)?;
        let record = self.read_record(workspace, &leaf)?;
        Ok(generation > 0 && record["generation"].as_u64() == Some(generation)
            && record["deadline_ms"].as_u64().unwrap() > server_now_ms()?)
    }

    pub fn check_current(&self, workspace: &str, node: &str, generation: u64,
        token: &str) -> Result<()> {
        self.check_current_at(workspace, node, generation, token, server_now_ms()?)
    }

    fn check_current_at(&self, workspace: &str, node: &str, generation: u64,
        token: &str, now_ms: u64) -> Result<()> {
        let leaf = Self::leaf(workspace)?;
        let record = self.read_record(workspace, &leaf)?;
        if record["node_id"] != node || record["generation"] != generation
            || !token_matches(&record["token"], token)
            || record["deadline_ms"].as_u64().unwrap() <= now_ms {
            return Err(LeaseLost("coordinator lease no longer belongs to this owner").into());
        }
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn mutation_clock_is_sampled_under_grant_lock_and_expiry_is_not_revived() {
        let directory = crate::supervisor::scoped::Directory::new().unwrap();
        let coordinator = Coordinator::open(&directory.0).unwrap();
        let shared = &coordinator;
        let clock = |timestamp| move || {
            let contender = shared.dir.private_file("lease-workspace.lock", libc::O_RDWR).unwrap();
            assert!(matches!(contender.try_lock(), Err(std::fs::TryLockError::WouldBlock)));
            Ok(timestamp)
        };
        let first = coordinator.try_acquire_with_clock("workspace", "node_a", 1_000, 0,
            clock(1_000)).unwrap().unwrap();
        let token = first["token"].as_str().unwrap();
        let before = std::fs::read(directory.0.join(".hrns/lease-workspace.json")).unwrap();
        assert!(coordinator.renew_with_clock("workspace", "node_a", 1, token, 1_000,
            clock(2_000)).is_err());
        assert!(coordinator.release_with_clock("workspace", "node_a", 1, token,
            clock(2_000)).is_err());
        assert_eq!(std::fs::read(directory.0.join(".hrns/lease-workspace.json")).unwrap(), before);
        let second = coordinator.try_acquire_with_clock("workspace", "node_b", 1_000, 0,
            clock(2_000)).unwrap().unwrap();
        assert_eq!(second["generation"], 2);
        assert_eq!(second["deadline_ms"], 3_000);
    }

    #[test]
    fn public_renew_waiting_on_lock_cannot_resurrect_expired_lease() {
        let directory = crate::supervisor::scoped::Directory::new().unwrap();
        let coordinator = Coordinator::open(&directory.0).unwrap();
        let first = coordinator.acquire("workspace", "node_a", 1_000).unwrap();
        let lock = coordinator.dir.private_file("lease-workspace.lock", libc::O_RDWR).unwrap();
        lock.lock().unwrap();
        let root = directory.0.clone();
        let token = first["token"].as_str().unwrap().to_owned();
        let (started, received) = std::sync::mpsc::channel();
        let worker = std::thread::spawn(move || {
            let coordinator = Coordinator::open_existing(&root).unwrap();
            started.send(()).unwrap();
            coordinator.renew("workspace", "node_a", 1, &token, 5_000)
        });
        received.recv_timeout(std::time::Duration::from_secs(2)).unwrap();
        let deadline = first["deadline_ms"].as_u64().unwrap();
        while server_now_ms().unwrap() <= deadline {
            std::thread::sleep(std::time::Duration::from_millis(10));
        }
        drop(lock);
        assert!(worker.join().unwrap().is_err());
        assert_eq!(coordinator.observe("workspace").unwrap()["deadline_ms"], first["deadline_ms"]);
        assert_eq!(coordinator.acquire("workspace", "node_b", 1_000).unwrap()["generation"], 2);
    }

    #[test]
    fn durable_lease_increments_generation_and_rejects_old_owner() {
        let directory = crate::supervisor::scoped::Directory::new().unwrap();
        let coordinator = Coordinator::open(&directory.0).unwrap();
        let first = coordinator.acquire_at("workspace", "node_a", 1_000, 5_000, 0).unwrap();
        assert!(coordinator.try_acquire_at("workspace", "node_b", 5_999, 5_000, 0).unwrap().is_none());
        assert!(coordinator.check_current_at("workspace", "node_a", 1,
            first["token"].as_str().unwrap(), 2_000).is_ok());
        assert!(coordinator.check_current_at("workspace", "node_a", 1,
            "b", 2_000).is_err());
        assert!(coordinator.check_current_at("workspace", "node_a", 1,
            first["token"].as_str().unwrap(), 6_000).is_err());
        assert!(coordinator.acquire_at("workspace", "node_b", 5_999, 5_000, 0).is_err());
        assert!(coordinator.renew_at("workspace", "node_b", 1, first["token"].as_str().unwrap(), 2_000, 5_000).is_err());
        let renewed = coordinator.renew_at("workspace", "node_a", 1, first["token"].as_str().unwrap(), 2_000, 5_000).unwrap();
        assert_eq!(renewed["deadline_ms"], 7_000);
        assert!(coordinator.acquire_at("workspace", "node_b", 6_999, 5_000, 0).is_err());
        let reopened = Coordinator::open(&directory.0).unwrap();
        let second = reopened.acquire_at("workspace", "node_b", 7_000, 5_000, 0).unwrap();
        assert_eq!(second["generation"], 2);
        assert_ne!(second["token"], first["token"]);
        assert!(coordinator.check_current_at("workspace", "node_a", 1,
            first["token"].as_str().unwrap(), 7_000).is_err());
        assert!(coordinator.renew_at("workspace", "node_a", 1, first["token"].as_str().unwrap(), 7_000, 5_000).is_err());
        let observed = reopened.observe("workspace").unwrap();
        assert_eq!(observed["generation"], 2);
        assert!(observed.get("token").is_none());
    }

    #[test]
    fn grant_starts_after_existing_queue_generation_and_accepts_full_workspace_id() {
        let directory = crate::supervisor::scoped::Directory::new().unwrap();
        let coordinator = Coordinator::open(&directory.0).unwrap();
        let workspace = "w".repeat(64);
        let node = "n".repeat(64);
        let grant = coordinator.acquire_at(&workspace, &node, 1_000, 5_000, 41).unwrap();
        assert_eq!(grant["generation"], 42);
        assert_eq!(coordinator.observe(&workspace).unwrap()["generation"], 42);
        assert!(coordinator.check_current_at(&workspace, &node, 42,
            grant["token"].as_str().unwrap(), 5_999).is_ok());
        assert!(coordinator.check_current_at(&workspace, &node, 42,
            grant["token"].as_str().unwrap(), 6_000).is_err());
    }

    #[test]
    fn release_allows_immediate_takeover_only_for_current_owner() {
        let directory = crate::supervisor::scoped::Directory::new().unwrap();
        let coordinator = Coordinator::open(&directory.0).unwrap();
        let first = coordinator.acquire_at("workspace", "node_a", 1_000, 5_000, 0).unwrap();
        let token = first["token"].as_str().unwrap();
        assert!(coordinator.release_at("workspace", "node_b", 1, token, 2_000).is_err());
        assert!(coordinator.release_at("workspace", "node_a", 1, "bad", 2_000).is_err());
        assert!(coordinator.acquire_at("workspace", "node_b", 2_000, 5_000, 0).is_err());
        coordinator.release_at("workspace", "node_a", 1, token, 2_000).unwrap();
        assert!(coordinator.check_current_at("workspace", "node_a", 1, token, 2_000).is_err());
        assert!(coordinator.release_at("workspace", "node_a", 1, token, 2_000).is_err());
        let second = coordinator.acquire_at("workspace", "node_b", 2_000, 5_000, 0).unwrap();
        assert_eq!(second["generation"], 2);
        assert!(coordinator.release_at("workspace", "node_a", 1, token, 3_000).is_err());
        assert!(coordinator.check_current_at("workspace", "node_b", 2,
            second["token"].as_str().unwrap(), 3_000).is_ok());
    }

    #[test]
    fn durable_records_enforce_lease_invariants() {
        let directory = crate::supervisor::scoped::Directory::new().unwrap();
        let coordinator = Coordinator::open(&directory.0).unwrap();
        let empty = json!({"workspace_id":"workspace", "generation":0,
            "node_id":null, "deadline_ms":0, "token":null});
        let active = json!({"workspace_id":"workspace", "generation":1,
            "node_id":"node_a", "deadline_ms":1, "token":"0123456789abcdef".repeat(4)});
        for valid in [&empty, &active] {
            coordinator.dir.write_private("lease-workspace.json", &serde_json::to_vec(valid).unwrap()).unwrap();
            let status = coordinator.observe("workspace").unwrap();
            assert_eq!(status["generation"], valid["generation"]);
            assert!(status.get("token").is_none());
        }
        let mut corrupt = Vec::new();
        for (base, key, values) in [
            (&empty, "node_id", vec![json!("node_a")]),
            (&empty, "token", vec![json!("a".repeat(64))]),
            (&empty, "deadline_ms", vec![json!(1)]),
            (&active, "node_id", vec![Value::Null, json!(""), json!("../node"), json!("n".repeat(65)), json!(7)]),
            (&active, "token", vec![Value::Null, json!("a".repeat(63)), json!("a".repeat(65)), json!("A".repeat(64)), json!("g".repeat(64)), json!(7)]),
            (&active, "deadline_ms", vec![json!(0), json!(-1), Value::Null, json!("1")]),
            (&active, "generation", vec![json!(-1), Value::Null, json!("1")]),
            (&active, "workspace_id", vec![json!("other")]),
        ] {
            for value in values {
                let mut record = base.clone();
                record[key] = value;
                corrupt.push(record);
            }
        }
        for base in [&empty, &active] {
            let mut extra = base.clone();
            extra["extra"] = Value::Null;
            corrupt.push(extra);
            for key in ["workspace_id", "generation", "node_id", "deadline_ms", "token"] {
                let mut missing = base.clone();
                missing.as_object_mut().unwrap().remove(key);
                corrupt.push(missing);
            }
        }
        corrupt.extend([Value::Null, json!([]), json!(7)]);
        for record in corrupt {
            let bytes = serde_json::to_vec(&record).unwrap();
            coordinator.dir.write_private("lease-workspace.json", &bytes).unwrap();
            assert!(coordinator.observe("workspace").is_err(), "accepted {record}");
            assert!(coordinator.acquire_at("workspace", "node_a", 10_000, 5_000, 0).is_err());
            assert!(coordinator.renew_at("workspace", "node_a", 1, &"a".repeat(64), 1, 5_000).is_err());
            assert_eq!(std::fs::read(directory.0.join(".hrns/lease-workspace.json")).unwrap(), bytes);
        }
    }

    #[test]
    fn simultaneous_contenders_receive_one_grant() {
        let directory = crate::supervisor::scoped::Directory::new().unwrap();
        let barrier = std::sync::Arc::new(std::sync::Barrier::new(3));
        let mut contenders = Vec::new();
        for node in ["node_a", "node_b"] {
            let root = directory.0.clone();
            let barrier = barrier.clone();
            contenders.push(std::thread::spawn(move || {
                let coordinator = Coordinator::open(&root).unwrap();
                barrier.wait();
                coordinator.acquire_at("workspace", node, 1_000, 5_000, 0)
            }));
        }
        barrier.wait();
        let results: Vec<_> = contenders.into_iter().map(|thread| thread.join().unwrap()).collect();
        assert_eq!(results.iter().filter(|result| result.is_ok()).count(), 1);
        assert_eq!(Coordinator::open(&directory.0).unwrap().observe("workspace").unwrap()["generation"], 1);
    }

    #[test]
    fn status_read_never_creates_state_or_reveals_token() {
        let directory = crate::supervisor::scoped::Directory::new().unwrap();
        assert!(Coordinator::open_existing(&directory.0).is_err());
        assert!(!directory.0.join(".hrns").exists());
        let coordinator = Coordinator::open(&directory.0).unwrap();
        let granted = coordinator.acquire_at("workspace", "node_a", 1_000, 5_000, 0).unwrap();
        let record = directory.0.join(".hrns/lease-workspace.json");
        let before = std::fs::read(&record).unwrap();
        let status = Coordinator::open_existing(&directory.0).unwrap().observe("workspace").unwrap();
        assert_eq!(status["generation"], 1);
        assert!(status.get("token").is_none());
        assert_ne!(status.to_string(), granted.to_string());
        assert_eq!(std::fs::read(&record).unwrap(), before);
        assert!(!directory.0.join(".hrns/lease-missing.lock").exists());
        assert_eq!(coordinator.observe("missing").unwrap()["generation"], 0);
        assert!(!directory.0.join(".hrns/lease-missing.lock").exists());
    }
}
