//! An unresolved parent-owned event namespace cannot fall back to local sessions.
use crate::{
    confined::Confined,
    error::{Context, Result},
};
use std::path::Path;

pub(super) const MARKER: &str = "event-owner.pending";

pub(super) fn check(dir: &Confined) -> Result<()> {
    // Do not decode or trust status/PID fields: even an empty, stale or future
    // marker means ordinary startup has no authority to resume this namespace.
    match dir.private_file(MARKER, libc::O_RDONLY | libc::O_NONBLOCK) {
        Ok(_) => bail!(
            "workspace has unresolved parent-owned event state; local continuation is blocked"
        ),
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(()),
        Err(e) => {
            Err(e).context("cannot verify parent-owned event state; local continuation is blocked")
        }
    }
}

pub(crate) fn check_root(root: &Path) -> Result<()> {
    match Confined::open(root)?.open_private_state_existing() {
        Ok(dir) => check(&dir),
        Err(e)
            if e.downcast_ref::<std::io::Error>()
                .is_some_and(|e| e.kind() == std::io::ErrorKind::NotFound) =>
        {
            Ok(())
        }
        Err(e) => Err(e),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::storage::{
        Storage,
        tests::{Tree, reopen},
    };
    #[test]
    fn any_marker_blocks_durable_and_ephemeral_startup_without_modifying_evidence() {
        use std::os::unix::fs::{PermissionsExt, symlink};
        for kind in ["empty", "stale", "directory", "symlink", "fifo", "public"] {
            let tree = Tree::new();
            let state = Confined::private_state(&tree.0).unwrap();
            let path = tree.0.join(".hrns").join(MARKER);
            match kind {
                "empty" => {
                    state.write_private(MARKER, b"").unwrap();
                }
                "stale" => {
                    state
                        .write_private(MARKER, br#"{"pid":0,"state":"completed"}"#)
                        .unwrap();
                }
                "directory" => {
                    std::fs::create_dir(&path).unwrap();
                }
                "symlink" => {
                    symlink("absent-target", &path).unwrap();
                }
                "fifo" => {
                    use std::os::unix::ffi::OsStrExt;
                    let name = std::ffi::CString::new(path.as_os_str().as_bytes()).unwrap();
                    assert_eq!(unsafe { libc::mkfifo(name.as_ptr(), 0o600) }, 0);
                }
                "public" => {
                    state.write_private(MARKER, b"untrusted").unwrap();
                    std::fs::set_permissions(&path, std::fs::Permissions::from_mode(0o644))
                        .unwrap();
                }
                _ => unreachable!(),
            }
            state
                .write_private("main.json", br#"{"messages":[],"completed":true}"#)
                .unwrap();
            let before = std::fs::read(tree.0.join(".hrns/main.json")).unwrap();
            assert!(Storage::open(&tree.0).is_err(), "{kind}");
            assert!(Storage::ephemeral(&tree.0, "main", None).is_err(), "{kind}");
            assert!(check_root(&tree.0).is_err(), "{kind}");
            #[cfg(feature = "full")]
            assert!(Storage::load_snapshot(&tree.0, "main").is_err(), "{kind}");
            assert_eq!(
                std::fs::read(tree.0.join(".hrns/main.json")).unwrap(),
                before
            );
            assert!(std::fs::symlink_metadata(&path).is_ok(), "{kind}");
        }
    }
    #[test]
    fn absent_state_does_not_create_files_or_block_ordinary_sessions() {
        let tree = Tree::new();
        check_root(&tree.0).unwrap();
        assert_eq!(std::fs::read_dir(&tree.0).unwrap().count(), 0);
        let store = Storage::ephemeral(&tree.0, "main", None).unwrap();
        drop(store);
        let store = reopen(&tree.0);
        store.save("main", &serde_json::json!({"ok":true})).unwrap();
        drop(store);
        assert_eq!(reopen(&tree.0).load("main").unwrap().unwrap()["ok"], true);
    }
    #[test]
    fn unresolved_projection_cannot_be_reported_as_known_child_usage() {
        let tree = Tree::new();
        let store = Storage::open(&tree.0).unwrap();
        store
            .append(
                "main",
                &serde_json::json!({"type":"assistant","requests":1,"tokens":10}),
            )
            .unwrap();
        let cursor = crate::storage::child_usage::Cursor::start(&tree.0).unwrap();
        store
            .append(
                "main",
                &serde_json::json!({"type":"assistant","requests":2,"tokens":20}),
            )
            .unwrap();
        store
            .dir
            .as_ref()
            .unwrap()
            .write_private(MARKER, b"unresolved")
            .unwrap();
        assert!(
            cursor
                .read()
                .unwrap_err()
                .to_string()
                .contains("unresolved parent-owned event state")
        );
        assert!(crate::storage::child_usage::Cursor::start(&tree.0).is_err());
    }

}
