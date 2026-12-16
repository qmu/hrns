//! Notes the person adds while a Full TUI or Web worker is running.
//!
//! The parent appends each note to a private per-session spool; the worker
//! takes the whole spool at its next model-request boundary and hands the notes
//! to the model as user text next to the latest tool results, without stopping
//! the work. Notes the worker never took are taken back by the parent when the
//! worker exits and sent as the next request in the same session.
use crate::error::{Context, Result};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::io::{Read, Seek, SeekFrom, Write};
use std::os::fd::AsRawFd;
use std::path::Path;

/// One note: at most 8 KiB of UTF-8.
pub(crate) const NOTE_BYTES: usize = 8 * 1024;
/// At most this many notes wait at once.
pub(crate) const MAX_NOTES: usize = 16;
const SPOOL_BYTES: u64 = 256 * 1024;

fn spool_name(session: &str) -> String {
    format!("steer-{:x}.jsonl", Sha256::digest(session.as_bytes()))
}

struct Locked(std::fs::File);
impl Locked {
    fn open(root: &Path, session: &str) -> Result<Self> {
        let state = crate::confined::Confined::private_state(root)?;
        let file = state.private_file(&spool_name(session), libc::O_RDWR | libc::O_CREAT)?;
        if unsafe { libc::flock(file.as_raw_fd(), libc::LOCK_EX) } != 0 {
            return Err(std::io::Error::last_os_error().into());
        }
        Ok(Self(file))
    }
    fn notes(&mut self) -> Result<Vec<String>> {
        self.0.seek(SeekFrom::Start(0))?;
        let mut bytes = Vec::new();
        (&self.0).take(SPOOL_BYTES + 1).read_to_end(&mut bytes)?;
        Ok(bytes
            .split(|b| *b == b'\n')
            .filter_map(|line| crate::json_bounds::parse(line).ok())
            .filter_map(|value: Value| value["text"].as_str().map(str::to_owned))
            .take(MAX_NOTES)
            .collect())
    }
}
impl Drop for Locked {
    fn drop(&mut self) {
        unsafe { libc::flock(self.0.as_raw_fd(), libc::LOCK_UN) };
    }
}

/// The person-facing reason a note cannot be queued, if any. A spool that cannot be read is not a
/// reason here: the caller falls back to stopping and resending.
pub(crate) fn check(root: &Path, session: &str, text: &str) -> std::result::Result<(), String> {
    let text = text.trim();
    if text.is_empty() {
        return Err("追記が空です。".into());
    }
    if text.len() > NOTE_BYTES {
        return Err(format!("追記は {} KiB までです。", NOTE_BYTES / 1024));
    }
    if Locked::open(root, session).and_then(|mut spool| spool.notes()).is_ok_and(|notes| notes.len() >= MAX_NOTES) {
        return Err(format!("追記は一度に {MAX_NOTES} 件までです。作業が次に区切るのを待つか、Esc で止めてください。"));
    }
    Ok(())
}

/// Queue one note for the running worker. Returns how many notes now wait.
pub(crate) fn append(root: &Path, session: &str, text: &str) -> Result<usize> {
    let text = text.trim();
    if text.is_empty() || text.len() > NOTE_BYTES {
        crate::bail!("note out of bounds");
    }
    let mut spool = Locked::open(root, session)?;
    let waiting = spool.notes()?.len();
    if waiting >= MAX_NOTES {
        crate::bail!("too many notes");
    }
    spool.0.seek(SeekFrom::End(0))?;
    let mut line = serde_json::to_vec(&json!({ "text": text }))?;
    line.push(b'\n');
    spool.0.write_all(&line)?;
    spool.0.sync_data()?;
    Ok(waiting + 1)
}

/// How many notes still wait for the worker (0 when the spool cannot be read).
pub(crate) fn waiting(root: &Path, session: &str) -> usize {
    snapshot(root, session).map_or(0, |notes| notes.len())
}

/// Inspect a running desktop turn without consuming the outer conversation's notes.
pub(crate) fn snapshot(root: &Path, session: &str) -> Result<Vec<String>> {
    Locked::open(root, session)?.notes()
}

/// Take every waiting note and leave the spool empty.
pub(crate) fn take(root: &Path, session: &str) -> Result<Vec<String>> {
    let mut spool = Locked::open(root, session).context("note spool unavailable")?;
    let notes = spool.notes()?;
    if spool.0.metadata()?.len() > 0 {
        spool.0.set_len(0)?;
        spool.0.sync_data()?;
    }
    Ok(notes)
}

/// The text a leftover set of notes becomes when it is sent as the next request.
pub(crate) fn as_request(notes: &[String]) -> Option<String> {
    (!notes.is_empty()).then(|| notes.join("\n\n"))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn notes_wait_in_order_and_are_taken_once() {
        let root = crate::supervisor::scoped::Directory::new().unwrap();
        assert_eq!(append(root.0.as_path(), "main", " first ").unwrap(), 1);
        assert_eq!(append(root.0.as_path(), "main", "second\nline").unwrap(), 2);
        append(root.0.as_path(), "other", "elsewhere").unwrap();
        assert_eq!(take(root.0.as_path(), "main").unwrap(), ["first", "second\nline"]);
        assert!(take(root.0.as_path(), "main").unwrap().is_empty());
        assert_eq!(take(root.0.as_path(), "other").unwrap(), ["elsewhere"]);
    }

    #[test]
    fn notes_are_bounded() {
        let root = crate::supervisor::scoped::Directory::new().unwrap();
        assert!(append(root.0.as_path(), "main", "   ").is_err());
        assert!(append(root.0.as_path(), "main", &"x".repeat(NOTE_BYTES + 1)).is_err());
        for _ in 0..MAX_NOTES {
            append(root.0.as_path(), "main", "n").unwrap();
        }
        assert!(append(root.0.as_path(), "main", "one too many").is_err());
        assert!(check(root.0.as_path(), "main", "one too many").unwrap_err().contains("16"));
        assert!(check(root.0.as_path(), "fresh", "fine").is_ok());
        assert_eq!(take(root.0.as_path(), "main").unwrap().len(), MAX_NOTES);
        assert_eq!(as_request(&["a".into(), "b".into()]).as_deref(), Some("a\n\nb"));
        assert_eq!(as_request(&[]), None);
    }
}
