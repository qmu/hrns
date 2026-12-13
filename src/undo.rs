//! What the recent runs changed through write/edit, so that `hrns undo` can put them back, the
//! newest run first (up to the last ten runs).
//!
//! The first write to a path in a process records the file's earlier text (or that it did not
//! exist) in the workspace's private state; every write records the hash of what it left. Undo
//! restores only files that still hold exactly what the run left, so a later edit by a person is
//! never overwritten. Command (exec) effects are not observed and are not undone.
use crate::confined::Confined;
use crate::error::Result;
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::io::Read;
use std::path::Path;
use std::sync::atomic::{AtomicBool, Ordering};

const RECORD: &str = "undo.json";
/// Earlier text kept for all files of one run together; beyond it a file is listed but not restorable.
const KEPT_BYTES: usize = 8 * 1024 * 1024;
/// Runs kept for undo, and earlier text kept across all of them; the oldest runs go first.
const KEPT_RUNS: usize = 10;
const KEPT_ALL_BYTES: usize = 32 * 1024 * 1024;

static STARTED: AtomicBool = AtomicBool::new(false);

/// Held while a record is read, changed and written back, so two runs in one workspace (a TUI turn
/// and a `-p` run, say) never drop each other's entries.
struct Lock(std::fs::File);
impl Lock {
    fn take(state: &Confined) -> Result<Lock> {
        let file = state.private_file("undo.lock", libc::O_RDWR | libc::O_CREAT)?;
        use std::os::fd::AsRawFd;
        if unsafe { libc::flock(file.as_raw_fd(), libc::LOCK_EX) } != 0 { bail!("cannot lock the undo record"); }
        Ok(Lock(file))
    }
}
impl Drop for Lock {
    fn drop(&mut self) { use std::os::fd::AsRawFd; unsafe { libc::flock(self.0.as_raw_fd(), libc::LOCK_UN); } }
}

fn sha(text: &str) -> String { format!("{:x}", Sha256::digest(text.as_bytes())) }

/// Earlier text lives in its own private file named by its hash, so recording a write rewrites only
/// the small list, and the same text kept by several runs is stored once.
fn blob_name(hash: &str) -> String { format!("undo-{hash}.txt") }

fn save_blob(state: &Confined, text: &str) -> Result<String> {
    let hash = sha(text);
    use std::io::Write;
    let mut file = state.private_file(&blob_name(&hash), libc::O_WRONLY | libc::O_CREAT | libc::O_TRUNC)?;
    file.write_all(text.as_bytes())?;
    Ok(hash)
}

fn load_blob(state: &Confined, hash: &str) -> Option<String> {
    let mut text = String::new();
    state.private_file(&blob_name(hash), libc::O_RDONLY).ok()?.read_to_string(&mut text).ok()?;
    (sha(&text) == hash).then_some(text)
}

/// Removes kept texts that no run refers to any more.
fn prune_blobs(root: &Path, record: &Value) {
    let used: std::collections::HashSet<&str> = record["runs"].as_array().into_iter().flatten()
        .flat_map(|run| run["files"].as_array().into_iter().flatten()).filter_map(|entry| entry["before_blob"].as_str()).collect();
    let Ok(entries) = std::fs::read_dir(root.join(".hrns")) else { return };
    for entry in entries.flatten() {
        let name = entry.file_name().to_string_lossy().into_owned();
        if let Some(hash) = name.strip_prefix("undo-").and_then(|n| n.strip_suffix(".txt"))
            && hash.len() == 64 && hash.bytes().all(|b| b.is_ascii_hexdigit()) && !used.contains(hash) {
            let _ = std::fs::remove_file(entry.path());
        }
    }
}

fn load(state: &Confined) -> Option<Value> {
    let mut file = state.private_file(RECORD, libc::O_RDONLY).ok()?;
    let mut bytes = Vec::new();
    file.by_ref().take(KEPT_ALL_BYTES as u64 * 2 + 1024 * 1024).read_to_end(&mut bytes).ok()?;
    let record: Value = serde_json::from_slice(&bytes).ok()?;
    // A record from before runs were kept holds one run's files at the top level.
    Some(if record.get("runs").is_some() { record } else { json!({"runs":[record]}) })
}

fn kept_bytes(run: &Value) -> usize {
    run["files"].as_array().into_iter().flatten()
        .map(|entry| entry["before"].as_str().map_or(0, str::len) + entry["before_bytes"].as_u64().unwrap_or(0) as usize).sum()
}

/// Files and their (size, modification time), skipping version-control and build directories;
/// `None` when the workspace holds more than a small project's worth, where a scan would be slow.
pub(crate) type Snapshot = std::collections::BTreeMap<String, (u64, std::time::SystemTime)>;
const SNAPSHOT_ENTRIES: usize = 5000;

pub(crate) fn snapshot(root: &Path) -> Option<Snapshot> {
    let mut files = Snapshot::new();
    let mut stack = vec![(root.to_path_buf(), String::new())];
    let mut seen = 0usize;
    while let Some((dir, prefix)) = stack.pop() {
        for entry in std::fs::read_dir(&dir).ok()?.flatten() {
            seen += 1;
            if seen > SNAPSHOT_ENTRIES { return None; }
            let name = entry.file_name().to_string_lossy().into_owned();
            if [".git", ".hrns", "target", "node_modules", ".venv", ".worktrees"].contains(&name.as_str()) { continue; }
            let path = if prefix.is_empty() { name } else { format!("{prefix}/{name}") };
            let Ok(kind) = entry.file_type() else { continue };
            if kind.is_dir() { stack.push((entry.path(), path)); }
            else if kind.is_file() && let Ok(meta) = entry.metadata() {
                files.insert(path, (meta.len(), meta.modified().unwrap_or(std::time::UNIX_EPOCH)));
            }
        }
    }
    Some(files)
}

/// Text kept before a command, for a small workspace: every UTF-8 file up to 256 KiB while the
/// total stays within 4 MiB. Beyond that nothing is kept and a command's changes are only named.
pub(crate) type Texts = std::collections::BTreeMap<String, String>;
const TEXT_FILE_BYTES: u64 = 256 * 1024;
const TEXT_TOTAL_BYTES: u64 = 4 * 1024 * 1024;

pub(crate) fn texts(root: &Path, listing: &Snapshot) -> Option<Texts> {
    if listing.values().map(|(len, _)| (*len).min(TEXT_FILE_BYTES + 1)).sum::<u64>() > TEXT_TOTAL_BYTES { return None; }
    let mut kept = Texts::new();
    for (path, (len, _)) in listing {
        if *len > TEXT_FILE_BYTES { continue; }
        if let Ok(text) = std::fs::read_to_string(root.join(path)) { kept.insert(path.clone(), text); }
    }
    Some(kept)
}

/// After a command: what it changed is recorded in the current run. With the text kept before it
/// (a small workspace), a changed, created or deleted text file can be put back; otherwise the file
/// is named as not restorable, so undo says what it cannot put back instead of staying silent.
pub(crate) fn note_command(root: &Path, before: &Snapshot, kept: Option<&Texts>) -> Result<()> {
    let Some(after) = snapshot(root) else { return Ok(()) };
    let changed: Vec<&String> = after.iter().filter(|(path, stamp)| before.get(*path) != Some(stamp)).map(|(path, _)| path)
        .chain(before.keys().filter(|path| !after.contains_key(*path))).collect();
    if changed.is_empty() { return Ok(()); }
    with_run(root, |state, files| {
        for path in changed {
            if let Some(entry) = files.iter_mut().find(|entry| entry["path"] == path.as_str()) {
                entry["also_changed_by_command"] = json!(true);
                continue;
            }
            let now = after.contains_key(path).then(|| std::fs::read_to_string(root.join(path)).ok()).flatten();
            let earlier = kept.and_then(|kept| kept.get(path));
            let existed = before.contains_key(path);
            let entry = match (existed, earlier, after.contains_key(path), now) {
                // Changed: the earlier text and what it holds now.
                (true, Some(text), true, Some(current)) => json!({"path":path,"after_sha256":sha(&current),
                    "before_blob":save_blob(state, text)?,"before_bytes":text.len(),"by_command":true}),
                // Created: removed again on undo.
                (false, _, true, Some(current)) if kept.is_some() =>
                    json!({"path":path,"after_sha256":sha(&current),"created":true,"by_command":true}),
                // Deleted: written back on undo.
                (true, Some(text), false, _) => json!({"path":path,"deleted":true,
                    "before_blob":save_blob(state, text)?,"before_bytes":text.len(),"by_command":true}),
                _ => json!({"path":path,"unrestorable":"changed by a command"}),
            };
            files.push(entry);
        }
        Ok(())
    })
}

/// Runs `change` on this process's run in the record, under the lock, and writes the record back.
fn with_run(root: &Path, change: impl FnOnce(&Confined, &mut Vec<Value>) -> Result<()>) -> Result<()> {
    let state = Confined::private_state(root)?;
    let _lock = Lock::take(&state)?;
    let mut record = load(&state).unwrap_or_else(|| json!({"runs":[]}));
    let runs = record["runs"].as_array_mut().ok_or_else(|| err!("invalid undo record"))?;
    if !STARTED.swap(true, Ordering::SeqCst) || runs.is_empty() {
        runs.push(json!({"files":[]}));
        while runs.len() > KEPT_RUNS { runs.remove(0); }
    }
    while runs.len() > 1 && runs.iter().map(kept_bytes).sum::<usize>() > KEPT_ALL_BYTES { runs.remove(0); }
    let files = runs.last_mut().and_then(|run| run["files"].as_array_mut()).ok_or_else(|| err!("invalid undo record"))?;
    change(&state, files)?;
    state.write_private(RECORD, &serde_json::to_vec(&record)?)?;
    prune_blobs(root, &record);
    Ok(())
}

/// Called just before a root run writes `path`. `before` is the file's text, `None` when it did
/// not exist, or `Err(())` when it could not be read as text (then the file is listed, not kept).
pub(crate) fn record(root: &Path, path: &str, before: std::result::Result<Option<String>, ()>, after: &str) -> Result<()> {
    with_run(root, |state, files| record_in(state, files, path, before, after))
}

fn record_in(state: &Confined, files: &mut Vec<Value>, path: &str, before: std::result::Result<Option<String>, ()>, after: &str) -> Result<()> {
    if let Some(entry) = files.iter_mut().find(|entry| entry["path"] == path) {
        entry["after_sha256"] = json!(sha(after));
    } else {
        let kept: usize = files.iter().map(|entry| entry["before"].as_str().map_or(0, str::len)
            + entry["before_bytes"].as_u64().unwrap_or(0) as usize).sum();
        let mut entry = json!({"path":path,"after_sha256":sha(after)});
        match before {
            Ok(Some(text)) if kept + text.len() <= KEPT_BYTES => {
                entry["before_blob"] = json!(save_blob(state, &text)?);
                entry["before_bytes"] = json!(text.len());
            }
            Ok(Some(_)) => entry["unrestorable"] = json!("too large to keep"),
            Ok(None) => entry["created"] = json!(true),
            Err(()) => entry["unrestorable"] = json!("not readable as text"),
        }
        files.push(entry);
    }
    Ok(())
}

/// The recorded runs, newest first: one line per run with its files and what undo would do.
pub(crate) fn list(root: &Path) -> Result<Vec<String>> {
    let state = Confined::private_state(root)?;
    let _lock = Lock::take(&state)?;
    let Some(record) = load(&state) else { return Ok(vec![]) };
    let mut lines = Vec::new();
    let runs: Vec<&Value> = record["runs"].as_array().into_iter().flatten()
        .filter(|run| run["files"].as_array().is_some_and(|files| !files.is_empty())).collect();
    for (number, run) in runs.iter().rev().enumerate() {
        let files: Vec<String> = run["files"].as_array().into_iter().flatten().map(|entry| {
            let path = entry["path"].as_str().unwrap_or("?");
            if entry["unrestorable"].is_string() { format!("{path} (not restorable)") }
            else if entry["created"] == true { format!("{path} (created)") }
            else { path.to_owned() }
        }).collect();
        lines.push(format!("{}: {}", number + 1, files.join(", ")));
    }
    Ok(lines)
}

/// Put back what the newest recorded run changed, and forget that run. Returns one line per file.
pub(crate) fn restore(root: &Path) -> Result<Vec<String>> {
    let state = Confined::private_state(root)?;
    let _lock = Lock::take(&state)?;
    let Some(mut record) = load(&state) else { return Ok(vec![]) };
    let runs = record["runs"].as_array_mut().ok_or_else(|| err!("invalid undo record"))?;
    let run = loop {
        match runs.pop() {
            Some(run) if run["files"].as_array().is_some_and(|files| files.is_empty()) => continue,
            other => break other,
        }
    };
    let Some(run) = run else { return Ok(vec![]) };
    let workspace = Confined::open(root)?;
    let mut lines = Vec::new();
    for entry in run["files"].as_array().into_iter().flatten() {
        let path = entry["path"].as_str().unwrap_or("");
        if let Some(reason) = entry["unrestorable"].as_str() {
            lines.push(format!("not restored: {path} ({reason})"));
            continue;
        }
        if entry["deleted"] == true {
            let missing = matches!(workspace.read(path, KEPT_BYTES * 2), Err(ref e)
                if e.downcast_ref::<std::io::Error>().is_some_and(|e| e.kind() == std::io::ErrorKind::NotFound));
            match entry["before_blob"].as_str().and_then(|hash| load_blob(&state, hash)) {
                Some(text) if missing => { workspace.write(path, text.as_bytes())?; lines.push(format!("restored: {path} (deleted by a command)")); }
                Some(_) => lines.push(format!("not restored: {path} (changed after the run)")),
                None => lines.push(format!("not restored: {path} (earlier text missing)")),
            }
            continue;
        }
        let now = workspace.read(path, KEPT_BYTES * 2);
        let unchanged = matches!(&now, Ok(text) if Some(sha(text).as_str()) == entry["after_sha256"].as_str());
        if !unchanged {
            lines.push(format!("not restored: {path} (changed after the run)"));
        } else if entry["created"] == true {
            workspace.remove_workspace_entry(path, false)?;
            lines.push(format!("removed: {path}"));
        } else if let Some(before) = entry["before"].as_str().map(str::to_owned)
            .or_else(|| entry["before_blob"].as_str().and_then(|hash| load_blob(&state, hash))) {
            workspace.write(path, before.as_bytes())?;
            lines.push(if entry["also_changed_by_command"] == true { format!("restored: {path} (a command's later change is undone too)") }
                else { format!("restored: {path}") });
        } else {
            lines.push(format!("not restored: {path} (earlier text missing)"));
        }
    }
    state.write_private(RECORD, &serde_json::to_vec(&record)?)?;
    prune_blobs(root, &record);
    Ok(lines)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn undo_restores_edits_removes_created_files_and_keeps_later_edits() {
        let dir = std::env::temp_dir().join(format!("hrns-undo-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();
        std::fs::write(dir.join("a.txt"), "old a\n").unwrap();
        std::fs::write(dir.join("b.txt"), "old b\n").unwrap();
        record(&dir, "a.txt", Ok(Some("old a\n".into())), "new a\n").unwrap();
        std::fs::write(dir.join("a.txt"), "new a\n").unwrap();
        record(&dir, "a.txt", Ok(Some("new a\n".into())), "newer a\n").unwrap();
        std::fs::write(dir.join("a.txt"), "newer a\n").unwrap();
        record(&dir, "c.txt", Ok(None), "c\n").unwrap();
        std::fs::write(dir.join("c.txt"), "c\n").unwrap();
        record(&dir, "b.txt", Ok(Some("old b\n".into())), "new b\n").unwrap();
        std::fs::write(dir.join("b.txt"), "a person's edit\n").unwrap();

        let lines = restore(&dir).unwrap();
        assert_eq!(std::fs::read_to_string(dir.join("a.txt")).unwrap(), "old a\n");
        assert!(!dir.join("c.txt").exists());
        assert_eq!(std::fs::read_to_string(dir.join("b.txt")).unwrap(), "a person's edit\n");
        assert_eq!(lines, ["restored: a.txt", "removed: c.txt", "not restored: b.txt (changed after the run)"]);
        assert!(restore(&dir).unwrap().is_empty(), "a second undo has nothing left to restore");

        // Two runs: each undo puts back one run, newest first.
        STARTED.store(false, Ordering::SeqCst);
        record(&dir, "a.txt", Ok(Some("old a\n".into())), "run 1\n").unwrap();
        std::fs::write(dir.join("a.txt"), "run 1\n").unwrap();
        STARTED.store(false, Ordering::SeqCst);
        record(&dir, "a.txt", Ok(Some("run 1\n".into())), "run 2\n").unwrap();
        std::fs::write(dir.join("a.txt"), "run 2\n").unwrap();
        assert_eq!(restore(&dir).unwrap(), ["restored: a.txt"]);
        assert_eq!(std::fs::read_to_string(dir.join("a.txt")).unwrap(), "run 1\n");
        assert_eq!(restore(&dir).unwrap(), ["restored: a.txt"]);
        assert_eq!(std::fs::read_to_string(dir.join("a.txt")).unwrap(), "old a\n");
        assert!(restore(&dir).unwrap().is_empty());
        let blobs = || std::fs::read_dir(dir.join(".hrns")).unwrap().flatten()
            .filter(|e| e.file_name().to_string_lossy().starts_with("undo-")).count();
        assert_eq!(blobs(), 0, "kept texts nobody refers to are removed");
        // A kept text that went missing is said so, not skipped silently.
        STARTED.store(false, Ordering::SeqCst);
        record(&dir, "a.txt", Ok(Some("old a\n".into())), "lost\n").unwrap();
        std::fs::write(dir.join("a.txt"), "lost\n").unwrap();
        for entry in std::fs::read_dir(dir.join(".hrns")).unwrap().flatten() {
            if entry.file_name().to_string_lossy().starts_with("undo-") { std::fs::remove_file(entry.path()).unwrap(); }
        }
        assert_eq!(restore(&dir).unwrap(), ["not restored: a.txt (earlier text missing)"]);
        STARTED.store(false, Ordering::SeqCst);
        record(&dir, "new.txt", Ok(None), "n\n").unwrap();
        assert_eq!(list(&dir).unwrap(), ["1: new.txt (created)"]);
        std::fs::remove_dir_all(&dir).unwrap();
    }
}
