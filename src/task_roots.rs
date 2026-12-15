//! Keep managed parent state out of task file tools and workspace snapshots.
//! This path-selection check is not a process sandbox for task commands.
use crate::error::{Context, Result};
use std::{ffi::CStr, path::{Component, Path, PathBuf}};

pub(crate) const APPROVAL_ROOT: &str = ".local/share/hrns/approvals";

const MANAGED_ROOTS: &[&str] = &[".local/share/hrns-control", ".local/share/hrns-ui", ".local/share/hrns/plugins", APPROVAL_ROOT, ".hrns", ".config/hrns"];

pub(crate) fn effective_user_home() -> Result<Option<PathBuf>> {
    // This home remains protected even when a worker clears or overrides HOME.
    let mut size = 4096;
    loop {
        let mut buffer = vec![0u8; size];
        let mut entry: libc::passwd = unsafe { std::mem::zeroed() };
        let mut found = std::ptr::null_mut();
        let code = unsafe { libc::getpwuid_r(libc::geteuid(), &mut entry,
            buffer.as_mut_ptr().cast(), buffer.len(), &mut found) };
        if code == libc::ERANGE && size < 65536 { size *= 2; continue; }
        if code != 0 { bail!("cannot establish managed parent home directory"); }
        // Containers can run a numeric UID with no passwd entry. An explicit
        // invocation HOME is still required below; missing identity never
        // disables every managed-root check.
        if found.is_null() { return Ok(None); }
        if entry.pw_dir.is_null() { bail!("cannot establish managed parent home directory"); }
        use std::os::unix::ffi::OsStrExt;
        return Ok(Some(PathBuf::from(std::ffi::OsStr::from_bytes(
            unsafe { CStr::from_ptr(entry.pw_dir) }.to_bytes()))));
    }
}

/// Resolve existing ancestors without creating a missing managed directory.
/// A dangling symlink must not turn into a lexical, apparently safe location.
pub(crate) fn resolve_managed(path: &Path) -> Result<PathBuf> {
    let mut cursor = path.to_owned();
    let mut missing = Vec::new();
    loop {
        match cursor.canonicalize() {
            Ok(mut resolved) => {
                for part in missing.iter().rev() { resolved.push(part); }
                return Ok(resolved);
            }
            Err(error) if error.kind() == std::io::ErrorKind::NotFound => {
                match std::fs::symlink_metadata(&cursor) {
                    Ok(meta) if meta.file_type().is_symlink() =>
                        bail!("cannot resolve managed parent directory symlink"),
                    Ok(_) => bail!("cannot resolve managed parent directory"),
                    Err(error) if error.kind() == std::io::ErrorKind::NotFound => {},
                    Err(error) => return Err(error.into()),
                }
                missing.push(cursor.file_name().context("invalid managed parent directory")?.to_owned());
                if !cursor.pop() { bail!("invalid managed parent directory"); }
            }
            Err(error) => return Err(error.into()),
        }
    }
}

fn check_with_home(root: &Path, home: &Path) -> Result<()> {
    if !home.is_absolute() || home.components().any(|part| matches!(part, Component::ParentDir)) {
        bail!("managed parent home must be an absolute path without parent traversal");
    }
    let root = root.canonicalize()?;
    if !root.is_dir() { bail!("workspace must be a directory"); }
    let home_resolved=home.canonicalize().unwrap_or_else(|_|home.to_path_buf());
    let home_inside_root=home_resolved.starts_with(&root);
    for suffix in MANAGED_ROOTS {
        let protected = resolve_managed(&home.join(suffix))?;
        if root.starts_with(&protected) || (!home_inside_root && protected.starts_with(&root)) {
            bail!("workspace overlaps managed parent authentication or control state");
        }
    }
    Ok(())
}

fn homes() -> Result<Vec<PathBuf>> {
    let mut homes = effective_user_home()?.into_iter().collect::<Vec<_>>();
    if let Some(home) = std::env::var_os("HOME").map(PathBuf::from)
        && !homes.contains(&home) { homes.push(home); }
    if homes.is_empty() { bail!("cannot establish managed parent home directory"); }
    Ok(homes)
}

pub(crate) fn check(root: &Path) -> Result<()> {
    for home in homes()? { check_with_home(root, &home)?; }
    Ok(())
}

#[cfg(any(target_os = "macos", target_os = "linux"))]
pub(crate) fn managed_paths() -> Result<Vec<PathBuf>> {
    let mut paths = Vec::new();
    for home in homes()? {
        if !home.is_absolute() || home.components().any(|part| matches!(part, Component::ParentDir)) {
            bail!("managed parent home must be an absolute path without parent traversal");
        }
        for suffix in MANAGED_ROOTS { paths.push(resolve_managed(&home.join(suffix))?); }
    }
    Ok(paths)
}

#[cfg(target_os = "linux")]
pub(crate) fn check_approval_mount(root: &Path) -> Result<()> {
    for home in homes()? {
        let store = home.join(APPROVAL_ROOT);
        if store.starts_with(root) || resolve_managed(&store)?.starts_with(root) {
            bail!("task command workspace contains protected approval state");
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::{ffi::CString, os::unix::{ffi::{OsStrExt, OsStringExt}, fs::symlink}};
    struct Tree(PathBuf);
    impl Tree {
        fn new() -> Self {
            let mut template = CString::new(std::env::temp_dir().join("hrns-parent-roots-XXXXXX")
                .as_os_str().as_bytes()).unwrap().into_bytes_with_nul();
            assert!(!unsafe { libc::mkdtemp(template.as_mut_ptr().cast()) }.is_null());
            template.pop();
            Self(PathBuf::from(std::ffi::OsString::from_vec(template)).canonicalize().unwrap())
        }
    }
    impl Drop for Tree { fn drop(&mut self) { let _ = std::fs::remove_dir_all(&self.0); } }

    #[test]
    fn managed_roots_reject_ancestors_and_descendants_but_allow_siblings() {
        let tree = Tree::new();
        let home = tree.0.join("home");
        std::fs::create_dir(&home).unwrap();
        for suffix in MANAGED_ROOTS {
            let protected = home.join(suffix);
            std::fs::create_dir_all(protected.join("child")).unwrap();
            assert!(check_with_home(&tree.0,&home).is_ok());
            assert!(check_with_home(&home,&home).is_ok());
            for path in [&protected,&protected.join("child")] {
                assert!(check_with_home(path,&home).is_err(),"{}",path.display());
            }
            let sibling = protected.with_file_name(format!("{}-public", protected.file_name().unwrap().to_str().unwrap()));
            std::fs::create_dir_all(&sibling).unwrap();
            check_with_home(&sibling, &home).unwrap();
        }
        assert!(check_with_home(&home, Path::new("relative-home")).is_err());
    }

    #[test]
    fn missing_and_symlinked_managed_roots_do_not_bypass_selection_boundary() {
        let tree = Tree::new();
        let home = tree.0.join("home");
        let work = tree.0.join("workspace");
        std::fs::create_dir_all(home.join(".local/share")).unwrap();
        std::fs::create_dir(&work).unwrap();
        check_with_home(&work, &home).unwrap();
        assert!(check_with_home(&home.join(".local"), &home).is_err());
        assert!(!home.join(".local/share/hrns-control").exists());
        let protected = home.join(".local/share/hrns-control");
        std::fs::create_dir(work.join("private")).unwrap();
        symlink(work.join("private"), &protected).unwrap();
        assert!(check_with_home(&work, &home).is_err());
        let alias = tree.0.join("alias");
        symlink(&home, &alias).unwrap();
        assert!(check_with_home(&work, &alias).is_err());
        std::fs::remove_file(&protected).unwrap();
        symlink(tree.0.join("missing-target"), &protected).unwrap();
        assert!(check_with_home(&work, &home).is_err());
        assert!(!tree.0.join("missing-target").exists());
    }
    #[test]
    fn task_roots_approval_store_is_protected_inside_home() {
        let tree = Tree::new();
        let store = tree.0.join(".local/share/hrns/approvals");
        std::fs::create_dir_all(&store).unwrap();
        assert!(check_with_home(&store, &tree.0).is_err());
        assert!(check_with_home(&tree.0, &tree.0).is_ok());
    }

}
