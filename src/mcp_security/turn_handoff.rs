//! A short-lived handoff from the interactive parent to its turn worker.
use crate::confined::Confined;
use crate::error::{Context, Result};
use serde::{Deserialize, Serialize};
use std::{
    io::{Read, Write},
    path::Path,
    time::{Duration, SystemTime, UNIX_EPOCH},
};

const DIRECTORY: &str = "mcp-turn-input";
const PURPOSE: &str = "interactive-turn";
const LIMIT: usize = 128 * 1024;
const LIFETIME: Duration = Duration::from_secs(300);

#[derive(Serialize, Deserialize)]
pub(crate) struct DeferredTurn {
    pub(crate) original: Option<String>,
    pub(crate) input: DeferredInput,
}

#[derive(Serialize, Deserialize)]
pub(crate) enum DeferredInput {
    Text {
        user: String,
        attachments: Vec<String>,
    },
    Prompt(crate::mcp_client::PromptRequest),
}

impl DeferredTurn {
    pub(crate) fn external(original: Option<String>, text: String) -> Self {
        Self {
            original,
            input: DeferredInput::Text {
                user: String::new(),
                attachments: vec![text],
            },
        }
    }
}

#[derive(Serialize, Deserialize)]
struct Envelope {
    session: String,
    purpose: String,
    nonce: String,
    expires_at: u64,
    turn: DeferredTurn,
}

pub(crate) struct Handoff {
    dir: Confined,
    pub(crate) nonce: String,
}

impl Handoff {
    pub(crate) fn create(root: &Path, session: &str, turn: DeferredTurn) -> Result<Self> {
        if !crate::storage::valid_session(session) {
            bail!("invalid handoff session");
        }
        let dir = Confined::private_state(root)?.private_subdirectory(DIRECTORY, false)?;
        let mut random = [0u8; 16];
        getrandom::getrandom(&mut random).context("cannot allocate turn nonce")?;
        let nonce: String = random.iter().map(|byte| format!("{byte:02x}")).collect();
        let bytes = serde_json::to_vec(&Envelope {
            session: session.into(),
            purpose: PURPOSE.into(),
            nonce: nonce.clone(),
            expires_at: (SystemTime::now().duration_since(UNIX_EPOCH)? + LIFETIME).as_secs(),
            turn,
        })?;
        if bytes.len() > LIMIT {
            bail!("interactive turn handoff exceeds size limit");
        }
        let lock = lock(&dir)?;
        let mut file = dir.private_file(&nonce, libc::O_WRONLY | libc::O_CREAT | libc::O_EXCL)?;
        let handoff = Self { dir, nonce };
        let result = file.write_all(&bytes);
        drop(lock);
        result?;
        Ok(handoff)
    }

    pub(crate) fn consume(root: &Path, session: &str, nonce: &str) -> Result<DeferredTurn> {
        if !crate::storage::valid_session(session)
            || nonce.len() != 32
            || !nonce
                .bytes()
                .all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
        {
            bail!("invalid turn handoff identity");
        }
        let dir = Confined::private_state_existing(root)?.open_private_subdirectory(DIRECTORY)?;
        let _lock = lock(&dir)?;
        let file = dir.private_file(nonce, libc::O_RDONLY | libc::O_NONBLOCK)?;
        let mut bytes = Vec::new();
        let read = file.take((LIMIT + 1) as u64).read_to_end(&mut bytes);
        let envelope = read.map_err(Into::into).and_then(|_| {
            if bytes.len() > LIMIT {
                bail!("interactive turn handoff exceeds size limit");
            }
            let envelope: Envelope = serde_json::from_slice(&bytes)?;
            Ok(envelope)
        });
        // A different session cannot consume a valid handoff. Corrupt records
        // are removed so that a failed worker startup cannot leave them behind.
        if envelope
            .as_ref()
            .is_ok_and(|value| value.session != session)
        {
            bail!("interactive turn handoff belongs to another session");
        }
        dir.remove_workspace_entry(nonce, false)?;
        let envelope = envelope?;
        if envelope.purpose != PURPOSE || envelope.nonce != nonce {
            bail!("interactive turn handoff binding changed");
        }
        if SystemTime::now().duration_since(UNIX_EPOCH)?.as_secs() >= envelope.expires_at {
            bail!("interactive turn handoff expired");
        }
        Ok(envelope.turn)
    }
}

fn lock(dir: &Confined) -> Result<std::fs::File> {
    // Operations under this lock only read/write one bounded local record.
    // Wait briefly for a concurrent consumer or cleanup to finish.
    for _ in 0..100 {
        if let Some(lock) = dir.try_workspace_lock()? {
            return Ok(lock);
        }
        std::thread::sleep(std::time::Duration::from_millis(5));
    }
    bail!("interactive turn handoff directory is busy")
}

impl Drop for Handoff {
    fn drop(&mut self) {
        // The final unlink is also the consumer's linearization point. If
        // cleanup wins, even a consumer that read the file cannot return it.
        if let Err(error) = self.dir.remove_workspace_entry(&self.nonce, false)
            && !error.downcast_ref::<std::io::Error>()
                .is_some_and(|error| error.kind() == std::io::ErrorKind::NotFound)
        {
            eprintln!("hrns: could not revoke interactive turn handoff: {error}");
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn turn_provenance_handoff_is_revoked_while_directory_is_locked() {
        let tmp = std::env::temp_dir().join(format!("hrns-turn-revoke-{}", std::process::id()));
        std::fs::create_dir_all(&tmp).unwrap();
        for cancelled in [false, true] {
            let handoff = Handoff::create(&tmp, "main",
                DeferredTurn::external(None, "pending".into())).unwrap();
            let nonce = handoff.nonce.clone();
            if cancelled {
                let lock = handoff.dir.workspace_lock().unwrap();
                drop(handoff);
                drop(lock);
                assert!(Handoff::consume(&tmp, "main", &nonce).is_err());
            } else {
                assert!(Handoff::consume(&tmp, "main", &nonce).is_ok());
            }
        }
        std::fs::remove_dir_all(tmp).unwrap();
    }

    #[test]
    fn user_boundary_handoff_is_bound_to_session_and_single_use() {
        let tmp = std::env::temp_dir().join(format!("hrns-turn-boundary-{}", std::process::id()));
        std::fs::create_dir(&tmp).unwrap();
        let handoff = Handoff::create(
            &tmp,
            "main",
            DeferredTurn::external(Some("/command".into()), "data".into()),
        )
        .unwrap();
        assert!(Handoff::consume(&tmp, "other", &handoff.nonce).is_err());
        let consumed = std::thread::scope(|scope| {
            let take = || Handoff::consume(&tmp, "main", &handoff.nonce);
            let first = scope.spawn(take);
            let second = take();
            [first.join().unwrap(), second]
        });
        let turns: Vec<_> = consumed.into_iter().filter_map(Result::ok).collect();
        assert_eq!(turns.len(), 1);
        assert_eq!(turns[0].original.as_deref(), Some("/command"));
        let pending = Handoff::create(
            &tmp,
            "main",
            DeferredTurn::external(None, "cancelled".into()),
        )
        .unwrap();
        let nonce = pending.nonce.clone();
        drop(pending);
        assert!(Handoff::consume(&tmp, "main", &nonce).is_err());
        assert!(
            Handoff::create(
                &tmp,
                "main",
                DeferredTurn::external(None, "x".repeat(LIMIT))
            )
            .is_err()
        );
        drop(handoff);
        std::fs::remove_dir_all(tmp).unwrap();
    }
}
