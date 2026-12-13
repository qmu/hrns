//! Best-effort usage from a child invocation's newly appended session events.
use crate::{confined::Confined, error::Result};
use std::{
    fs::File,
    io::{BufRead, BufReader, ErrorKind, Read, Seek, SeekFrom},
    os::unix::fs::{FileExt, MetadataExt},
    path::Path,
};

use super::{LOG_LIMIT, STATE_LIMIT};

pub(crate) struct Cursor {
    workspace: Confined,
    before: Option<(u64, u64, u64)>,
}

fn journal(workspace: &Confined) -> Result<Option<File>> {
    let result = workspace.open_private_state_existing()
        .and_then(|state| {
            super::event_owner::check(&state)?;
            Ok(state.private_file("main.jsonl", libc::O_RDONLY)?)
        });
    match result {
        Ok(file) => Ok(Some(file)),
        Err(error) if error.downcast_ref::<std::io::Error>().is_some_and(|error| error.kind() == ErrorKind::NotFound) => Ok(None),
        Err(error) => Err(error),
    }
}

impl Cursor {
    pub(crate) fn start(root: &Path) -> Result<Self> {
        let workspace = Confined::open(root)?;
        let before = if let Some(file) = journal(&workspace)? {
            let metadata = file.metadata()?;
            if metadata.len() > LOG_LIMIT {
                bail!("child journal exceeds its size bound");
            }
            if metadata.len() > 0 {
                let mut last = [0];
                file.read_exact_at(&mut last, metadata.len() - 1)?;
                if last[0] != b'\n' {
                    bail!("child journal ends in a partial record before launch");
                }
            }
            Some((metadata.dev(), metadata.ino(), metadata.len()))
        } else {
            None
        };
        Ok(Self { workspace, before })
    }

    pub(crate) fn read(&self) -> Result<(Option<u64>, Option<u64>)> {
        let Some(mut file) = journal(&self.workspace)? else { return Ok((None, None)) };
        let metadata = file.metadata()?;
        let from = if let Some((dev, ino, offset)) = self.before {
            if (metadata.dev(), metadata.ino()) != (dev, ino) || metadata.len() < offset {
                bail!("child journal changed identity or shrank");
            }
            offset
        } else {
            0
        };
        if metadata.len() > LOG_LIMIT {
            bail!("child journal exceeds its size bound");
        }
        file.seek(SeekFrom::Start(from))?;
        let mut reader = BufReader::new(file.take(metadata.len() - from));
        let mut line = Vec::new();
        let mut usage = (None, None);
        loop {
            line.clear();
            let mut bounded = (&mut reader).take(STATE_LIMIT as u64 + 1);
            if bounded.read_until(b'\n', &mut line)? == 0 {
                break;
            }
            if line.len() > STATE_LIMIT {
                bail!("child journal record exceeds its size bound");
            }
            if !line.ends_with(b"\n") {
                break; // Child may have stopped while appending its final record.
            }
            if let Ok(event) = crate::json_bounds::parse(&line)
                && event["type"] == "assistant"
            {
                usage = (event["requests"].as_u64(), event["tokens"].as_u64());
            }
        }
        Ok(usage)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::{fs, io::Write, os::unix::fs::symlink};

    #[test]
    fn reports_only_new_complete_events_and_rejects_linked_journals() {
        let tree = super::super::tests::Tree::new();
        let state = Confined::private_state(&tree.0).unwrap();
        state.write_private("main.jsonl", b"{\"type\":\"assistant\",\"requests\":9,\"tokens\":99}\n").unwrap();
        let cursor = Cursor::start(&tree.0).unwrap();
        assert_eq!(cursor.read().unwrap(), (None, None));

        let mut file = state.private_file("main.jsonl", libc::O_WRONLY | libc::O_APPEND).unwrap();
        file.write_all(b"{\"type\":\"assistant\",\"requests\":1,\"tokens\":42}\n{\"type\":\"assistant\"").unwrap();
        assert_eq!(cursor.read().unwrap(), (Some(1), Some(42)));
        assert!(Cursor::start(&tree.0).is_err());

        let path = tree.0.join(".hrns/main.jsonl");
        fs::rename(&path, tree.0.join(".hrns/old.jsonl")).unwrap();
        symlink(tree.0.join(".hrns/old.jsonl"), &path).unwrap();
        assert!(Cursor::start(&tree.0).is_err());
        assert!(cursor.read().is_err());
    }

    #[test]
    fn excludes_oversized_records_and_does_not_follow_a_replaced_workspace() {
        let tree = super::super::tests::Tree::new();
        let root = tree.0.join("workspace");
        fs::create_dir(&root).unwrap();
        let cursor = Cursor::start(&root).unwrap();
        let state = Confined::private_state(&root).unwrap();
        state.write_private("main.jsonl", &vec![b'x'; STATE_LIMIT + 1]).unwrap();
        assert!(cursor.read().is_err());

        state.write_private("main.jsonl", b"{\"type\":\"assistant\",\"requests\":1,\"tokens\":7}\n").unwrap();
        fs::rename(&root, tree.0.join("parked")).unwrap();
        fs::create_dir(&root).unwrap();
        Confined::private_state(&root).unwrap()
            .write_private("main.jsonl", b"{\"type\":\"assistant\",\"requests\":9,\"tokens\":99}\n").unwrap();
        assert_eq!(cursor.read().unwrap(), (Some(1), Some(7)));
    }
}
