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

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(crate) enum NoteOrigin {
    Typed,
    Microphone,
}

fn spool_name(session: &str) -> String {
    format!("steer-{:x}.jsonl", Sha256::digest(session.as_bytes()))
}

struct Locked(std::fs::File);
impl Locked {
    fn open(root: &Path, session: &str) -> Result<Self> {
        let state = crate::confined::Confined::private_state(root)?;
        let file = state.private_file(&spool_name(session), libc::O_RDWR | libc::O_CREAT)?;
        Self::lock(file)
    }
    fn lock(file: std::fs::File) -> Result<Self> {
        if unsafe { libc::flock(file.as_raw_fd(), libc::LOCK_EX) } != 0 {
            return Err(std::io::Error::last_os_error().into());
        }
        Ok(Self(file))
    }
    fn notes(&mut self, session:&str,take:bool) -> Result<Vec<(NoteOrigin, String)>> {
        Ok(self.entries()?.into_iter().filter_map(|entry|{
            #[cfg(any(target_os="macos",test))]
            if let Some(data)=entry["voice"].as_str() {
                return crate::desktop::voice::spool::read(session,data,take)
                    .map(|text| (NoteOrigin::Microphone, text));
            }
            let _=(session,take);
            entry["text"].as_str().map(|text| {
                let origin = if entry.get("voice").is_none() {
                    NoteOrigin::Typed
                } else {
                    NoteOrigin::Microphone
                };
                (origin, text.to_owned())
            })
        }).collect())
    }
    fn entries(&mut self) -> Result<Vec<Value>> {
        self.0.seek(SeekFrom::Start(0))?;
        let mut bytes = Vec::new();
        (&self.0).take(SPOOL_BYTES + 1).read_to_end(&mut bytes)?;
        Ok(bytes
            .split(|b| *b == b'\n')
            .filter_map(|line| crate::json_bounds::parse(line).ok())
            .filter(|v| v["text"].is_string() || v["voice"].is_string())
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
    if Locked::open(root, session).and_then(|mut spool| spool.entries()).is_ok_and(|notes| notes.len() >= MAX_NOTES) {
        return Err(format!("追記は一度に {MAX_NOTES} 件までです。作業が次に区切るのを待つか、Esc で止めてください。"));
    }
    Ok(())
}

/// Queue one note for the running worker. Returns how many notes now wait.
pub(crate) fn append(root: &Path, session: &str, text: &str) -> Result<usize> {
    enqueue(root,session,text,false)
}

/// An unclassified microphone note is visible only to Call C. Even on
/// cancellation or malformed model output it cannot escape as a user turn.
#[cfg(any(target_os="macos",test))]
pub(crate) fn voice(root:&Path,session:&str,text:&str)->Result<usize> {
    enqueue(root,session,text,true)
}

fn enqueue(root:&Path,session:&str,text:&str,voice:bool)->Result<usize> {
    let text = text.trim();
    if text.is_empty() || text.len() > NOTE_BYTES {
        crate::bail!("note out of bounds");
    }
    let mut spool = Locked::open(root, session)?;
    let waiting = spool.entries()?.len();
    if waiting >= MAX_NOTES {
        crate::bail!("too many notes");
    }
    spool.0.seek(SeekFrom::End(0))?;
    let entry=if voice {
        #[cfg(any(target_os="macos",test))]
        { json!({"voice":crate::desktop::voice::spool::seal(session,text)?}) }
        #[cfg(not(any(target_os="macos",test)))]
        bail!("macOS required")
    } else {json!({"text":text})};
    let mut line = serde_json::to_vec(&entry)?;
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
    Ok(Locked::open(root, session)?.notes(session,false)?.into_iter().map(|(_, text)| text).collect())
}

/// Inspect the same pending notes with their origin for desktop routing.
#[cfg(any(target_os = "macos", test))]
pub(crate) fn desktop_snapshot(root: &Path, session: &str) -> Result<Vec<(NoteOrigin, String)>> {
    Locked::open(root, session)?.notes(session, false)
}

#[cfg(any(target_os = "macos", test))]
fn desktop_spool(root: &Path, session: &str) -> Result<Locked> {
    // The probe already created this spool. Do not sync the workspace
    // directory again while polling for an interrupt.
    let state = crate::confined::Confined::private_state_existing(root)?;
    let file = state.private_file(&spool_name(session), libc::O_RDWR)?;
    Locked::lock(file)
}

#[cfg(any(target_os = "macos", test))]
pub(crate) fn desktop_pending(root: &Path, session: &str, seen: usize) -> Result<bool> {
    Ok(desktop_spool(root, session)?.notes(session, false)?.len() > seen)
}

/// Only explicitly typed, standalone stop commands preempt a desktop
/// request. Encrypted microphone notes still require speech classification.
#[cfg(any(target_os = "macos", test))]
pub(crate) fn typed_stop(root: &Path, session: &str) -> Result<Option<(usize, String)>> {
    let entries = desktop_spool(root, session)?.entries()?;
    for (index, entry) in entries.iter().enumerate() {
        let Some(text) = entry["text"].as_str() else { continue };
        let mut words = text.split(|c: char| c.is_whitespace() || "!,、。！.，".contains(c))
            .filter(|word| !word.is_empty()).peekable();
        if words.peek().is_some() && words.all(|word| {
            word.eq_ignore_ascii_case("stop") || matches!(word, "ストップ" | "止めて" | "とめて" | "やめて")
        }) {
            return Ok(Some((index, text.to_owned())));
        }
    }
    Ok(None)
}

/// The parent only appends while a desktop tool owns the turn. Poll the
/// pinned private file's size; take the lock and parse only on a change.
#[cfg(any(target_os = "macos", test))]
pub(crate) fn stop_probe(root: &Path, session: &str) -> Result<impl Fn() -> bool + use<>> {
    use std::{cell::Cell, os::unix::fs::MetadataExt};
    let state = crate::confined::Confined::private_state(root)?;
    let file = state.private_file(&spool_name(session), libc::O_RDWR | libc::O_CREAT)?;
    let (path, session) = (root.to_owned(), session.to_owned());
    let seen = Cell::new(Some(0));
    Ok(move || {
        let Some(previous) = seen.get() else { return true };
        if let Ok(meta) = file.metadata()
            && meta.nlink() == 1 && meta.len() >= previous && meta.len() <= SPOOL_BYTES
            && (meta.len() == previous || matches!(typed_stop(&path, &session), Ok(None)))
        {
            seen.set(Some(meta.len()));
            return false;
        }
        seen.set(None);
        true
    })
}

/// Promote only a validated redirection. Preserve ordering and notes that
/// arrived while the decision was in flight.
#[cfg(any(target_os="macos",test))]
pub(crate) fn accept_redirect(root:&Path,session:&str,index:usize,text:&str)->Result<()> {
    use crate::desktop::voice::spool;
    let entries=Locked::open(root,session)?.entries()?;
    let entry=entries.iter().filter(|entry| entry["text"].is_string() ||
        entry["voice"].as_str().is_some_and(|v|spool::read(session,v,false).is_some()))
        .nth(index).context("missing steer note")?;
    if let Some(data)=entry["voice"].as_str() {
        if spool::read(session,data,false).as_deref()!=Some(text) {bail!("steer note changed")}
        spool::accept(data.into())?;
    }
    Ok(())
}

/// Take every waiting note and leave the spool empty.
pub(crate) fn take(root: &Path, session: &str) -> Result<Vec<String>> {
    let mut spool = Locked::open(root, session).context("note spool unavailable")?;
    let notes = spool.notes(session,true)?;
    if spool.0.metadata()?.len() > 0 {
        spool.0.set_len(0)?;
        spool.0.sync_data()?;
    }
    Ok(notes.into_iter().map(|(_, text)| text).collect())
}

/// The text a leftover set of notes becomes when it is sent as the next request.
pub(crate) fn as_request(notes: &[String]) -> Option<String> {
    (!notes.is_empty()).then(|| notes.join("\n\n"))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn l6_stop_is_session_local_and_preserves_the_private_spool() {
        let root = crate::supervisor::scoped::Directory::new().unwrap();
        let probe = stop_probe(&root.0, "main").unwrap();
        append(&root.0, "other", "Stop!").unwrap();
        append(&root.0, "main", "Stop after saving").unwrap();
        assert!(!probe());
        append(&root.0, "main", "ストップ、止めて！").unwrap();
        assert!(probe());
        assert_eq!(take(&root.0, "main").unwrap(), ["Stop after saving", "ストップ、止めて！"]);
        assert!(probe());
    }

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
    fn background_speech_never_reaches_history_or_the_next_prompt() {
        let root = crate::supervisor::scoped::Directory::new().unwrap();
        crate::desktop::voice::spool::start().unwrap();
        voice(&root.0,"main","background").unwrap();
        voice(&root.0,"main","redirect").unwrap();
        append(&root.0,"main","typed").unwrap();
        let raw=std::fs::read_to_string(root.0.join(".hrns").join(spool_name("main"))).unwrap();
        assert!(!raw.contains("background") && !raw.contains("redirect"));
        assert_eq!(snapshot(&root.0,"main").unwrap().len(),3);
        assert_eq!(desktop_snapshot(&root.0, "main").unwrap(), [
            (NoteOrigin::Microphone, "background".into()),
            (NoteOrigin::Microphone, "redirect".into()),
            (NoteOrigin::Typed, "typed".into()),
        ]);
        accept_redirect(&root.0,"main",1,"redirect").unwrap();
        assert_eq!(take(&root.0,"main").unwrap(),["redirect","typed"]);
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
