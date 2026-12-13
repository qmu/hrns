//! Bounded host-side workspace snapshot for Docker Desktop, whose bind plus
//! nested private-state mask does not complete container creation on this host.
//! The staging directory never contains `.hrns`.
use crate::{
    confined::{Confined, WorkspaceEntry},
    error::Result,
};
use std::{
    collections::{BTreeMap, BTreeSet},
    fs,
    io::{Read, Write},
    os::unix::fs::{MetadataExt, PermissionsExt},
    path::{Component, Path, PathBuf},
    sync::atomic::AtomicBool,
};

pub(crate) const DEFAULT_STAGE_BYTES: u64 = 64 * 1024 * 1024;
const ARCHIVE_OVERHEAD_BYTES: u64 = 16 * 1024 * 1024;

fn archive_path(raw: &Path) -> Result<String> {
    let mut parts = Vec::new();
    for part in raw.components() {
        match part {
            Component::Normal(name) => {
                let name = name
                    .to_str()
                    .ok_or_else(|| crate::err!("non-UTF-8 Docker archive path"))?;
                if name == ".hrns" || name.is_empty() {
                    bail!("private Docker archive path");
                }
                parts.push(name);
            }
            Component::CurDir => {}
            _ => bail!("unsafe Docker archive path"),
        }
    }
    let path = parts.join("/");
    if path.is_empty() || path.len() > 1024 {
        bail!("invalid Docker archive path");
    }
    Ok(path)
}

#[derive(Clone, Debug, Eq, PartialEq)]
struct Snapshot {
    directory: bool,
    mode: u32,
    mtime: (i64, u32),
    bytes: u64,
    digest: Option<[u8; 32]>,
}

fn file_receipt(root: &Confined, path: &str, limit: usize, cancelled: &AtomicBool) -> Result<(u64, [u8; 32])> {
    let (bytes, sha256) = root.sha256_receipt(path, limit, cancelled)?;
    let mut digest = [0u8; 32];
    for (index, byte) in digest.iter_mut().enumerate() {
        *byte = u8::from_str_radix(&sha256[index * 2..index * 2 + 2], 16)?;
    }
    Ok((bytes as u64, digest))
}

fn snapshot(
    root: &Confined,
    skip_private: bool,
    cancelled: &AtomicBool,
    max_bytes: u64,
    max_entries: usize,
) -> Result<BTreeMap<String, Snapshot>> {
    let mut paths = BTreeMap::new();
    for WorkspaceEntry {
        path,
        directory,
        bytes,
        mode,
        mtime,
    } in root.workspace_inventory(skip_private, cancelled, max_bytes, max_entries)?
    {
        let digest = if directory {
            None
        } else {
            let (actual_bytes, digest) = file_receipt(root, &path, max_bytes as usize, cancelled)?;
            if actual_bytes != bytes {
                bail!("Docker workspace changed during staging");
            }
            Some(digest)
        };
        paths.insert(
            path,
            Snapshot {
                directory,
                mode,
                mtime,
                bytes: if directory { 0 } else { bytes },
                digest,
            },
        );
    }
    Ok(paths)
}

// PAX carries subsecond precision; rounding all entries to seconds can make Cargo
// accept a stale binary after an edit in the same second. Reject malformed or
// unrepresentable metadata rather than silently manufacture a timestamp.
fn parse_mtime(value: &[u8]) -> Result<(i64, u32)> {
    if value.is_empty() || value.len() > 32 { bail!("invalid archive mtime"); }
    let text = std::str::from_utf8(value)?;
    let (negative, text) = match text.strip_prefix('-') { Some(s) => (true, s), None => (false, text) };
    let (whole, fraction) = text.split_once('.').unwrap_or((text, ""));
    if whole.is_empty() || !whole.bytes().all(|b| b.is_ascii_digit())
        || fraction.len() > 9 || !fraction.bytes().all(|b| b.is_ascii_digit())
        || (text.contains('.') && fraction.is_empty()) { bail!("invalid archive mtime"); }
    let whole: i128 = whole.parse()?;
    let fraction: i128 = if fraction.is_empty() {0} else {
        fraction.parse::<i128>()? * 10_i128.pow(9 - fraction.len() as u32)
    };
    let nanos = whole.checked_mul(1_000_000_000).and_then(|n| n.checked_add(fraction))
        .ok_or("archive mtime out of range")? * if negative {-1} else {1};
    Ok((i64::try_from(nanos.div_euclid(1_000_000_000))?, nanos.rem_euclid(1_000_000_000) as u32))
}

fn format_mtime(mtime: (i64, u32)) -> String {
    let nanos = i128::from(mtime.0) * 1_000_000_000 + i128::from(mtime.1);
    format!("{}{}.{:09}", if nanos < 0 {"-"} else {""}, nanos.abs() / 1_000_000_000, nanos.abs() % 1_000_000_000)
}

fn archive_mtime<R: Read>(entry: &mut tar::Entry<'_, R>) -> Result<(i64, u32)> {
    let mut mtime = None;
    if let Some(extensions) = entry.pax_extensions()? {
        for extension in extensions {
            let extension = extension?;
            if extension.key_bytes() == b"mtime" {
                if mtime.is_some() { bail!("duplicate archive mtime"); }
                mtime = Some(parse_mtime(extension.value_bytes())?);
            }
        }
    }
    match mtime {
        Some(time) => Ok(time),
        None => Ok((i64::try_from(entry.header().mtime()?)?, 0)),
    }
}

pub(crate) struct Stage {
    temp: crate::supervisor::scoped::Directory,
    contents: crate::supervisor::scoped::Directory,
    source: PathBuf,
    before: BTreeMap<String, Snapshot>,
    max_bytes: u64,
    max_entries: usize,
}

impl Stage {
    fn adopt(parent: &Path, mut contents: crate::supervisor::scoped::Directory) -> Result<crate::supervisor::scoped::Directory> {
        let path = parent.join(contents.0.file_name().ok_or("Docker stage name missing")?);
        fs::rename(&contents.0, &path)?;
        contents.0 = path;
        Ok(contents)
    }
    pub(crate) fn recorded_path(&self) -> &Path {
        &self.temp.0
    }
    pub(crate) fn archive_limit(&self) -> u64 {
        // Tar may need extension records for long (up to 1024-byte) paths.
        self.max_bytes + ARCHIVE_OVERHEAD_BYTES.max(self.max_entries as u64 * 4096)
    }
    pub(crate) fn discard_recorded(path: &Path) -> Result<()> {
        let actual = path.canonicalize()?;
        let temp = std::env::temp_dir().canonicalize()?;
        let name = actual.file_name().and_then(|name|name.to_str()).unwrap_or("");
        let suffix = name.strip_prefix("hrns-step-").unwrap_or("");
        let meta = fs::symlink_metadata(path)?;
        if actual.parent()!=Some(temp.as_path()) || suffix.len()!=6
            || !suffix.bytes().all(|byte|byte.is_ascii_alphanumeric())
            || !meta.is_dir() || meta.file_type().is_symlink()
            || meta.uid()!=unsafe {libc::geteuid()} || meta.mode() & 0o077 != 0 {
            bail!("recorded Docker stage is not an owned private temporary directory");
        }
        fs::remove_dir_all(path)?;
        Ok(())
    }
    pub(crate) fn export_archive<W: Write>(&self, writer: W, cancelled: &AtomicBool) -> Result<()> {
        let root = Confined::open(self.path())?;
        let mut builder = tar::Builder::new(writer);
        for (path, item) in snapshot(&root, false, cancelled, self.max_bytes, self.max_entries)? {
            let mut header = tar::Header::new_ustar();
            header.set_mode(item.mode);
            header.set_uid(0);
            header.set_gid(0);
            header.set_mtime(item.mtime.0.max(0) as u64);
            let mtime = format_mtime(item.mtime);
            builder.append_pax_extensions([("mtime", mtime.as_bytes())])?;
            header.set_entry_type(if item.directory {
                tar::EntryType::Directory
            } else {
                tar::EntryType::Regular
            });
            header.set_size(item.bytes);
            header.set_cksum();
            if item.directory {
                builder.append_data(&mut header, path, std::io::empty())?;
            } else {
                root.with_verified_reader(&path, self.max_bytes as usize,
                    (item.bytes, item.digest.as_ref().unwrap()), cancelled, |reader| {
                        builder.append_data(&mut header, &path, reader)?;
                        Ok(())
                    })?;
            }
        }
        builder.finish()?;
        Ok(())
    }

    pub(crate) fn import_archive<R: Read>(
        &mut self,
        reader: R,
        cancelled: &AtomicBool,
    ) -> Result<()> {
        // Parse into a fresh directory. An invalid or interrupted archive must
        // never leave a partially imported result available for write-back.
        let imported = crate::supervisor::scoped::Directory::new()?;
        let root = Confined::open(&imported.0)?;
        let mut archive = tar::Archive::new(reader.take(self.archive_limit() + 1));
        let mut seen = BTreeSet::new();
        let mut regular_files = BTreeMap::new();
        let mut directories = Vec::new();
        let mut total = 0u64;
        for entry in archive.entries()? {
            if cancelled.load(std::sync::atomic::Ordering::Relaxed) {
                bail!("Docker archive import cancelled");
            }
            let mut entry = entry?;
            let raw_path = entry.path()?;
            if raw_path.as_ref() == Path::new(".") && entry.header().entry_type() == tar::EntryType::Directory {
                continue;
            }
            let path = archive_path(&raw_path)?;
            if !seen.insert(path.clone()) || seen.len() > self.max_entries {
                bail!("duplicate or oversized Docker archive");
            }
            let mode = entry.header().mode()? & 0o777;
            let mtime = archive_mtime(&mut entry)?;
            match entry.header().entry_type() {
                tar::EntryType::Directory => {
                    if !imported.0.join(&path).exists() {
                        root.create_workspace_dir(&path, 0o700)?;
                    }
                    directories.push((path, mode, mtime));
                }
                tar::EntryType::Regular => {
                    let bytes = entry.header().size()?;
                    total = total
                        .checked_add(bytes)
                        .ok_or("Docker archive byte overflow")?;
                    if total > self.max_bytes {
                        bail!("Docker archive exceeds workspace byte bound: {} > {}", total, self.max_bytes);
                    }
                    root.write_bounded_stream(&path, &mut entry, bytes, self.max_bytes as usize, cancelled)?;
                    root.set_workspace_mtime(&path, mtime, false)?;
                    root.set_workspace_mode(&path, mode, false)?;
                    regular_files.insert(path, bytes);
                }
                tar::EntryType::Link => {
                    // Cargo emits hardlinked build artifacts. Materialize only a
                    // previously imported regular file, never a host filesystem
                    // link. Count the expanded bytes against the staging quota.
                    if entry.header().size()? != 0 {
                        bail!("Docker archive hardlink carries data");
                    }
                    let target = archive_path(&entry.link_name()?.ok_or("Docker archive hardlink target missing")?)?;
                    let bytes = *regular_files.get(&target).ok_or("Docker archive hardlink target is not an earlier regular file")?;
                    total = total.checked_add(bytes).ok_or("Docker archive byte overflow")?;
                    if total > self.max_bytes {
                        bail!("Docker archive exceeds workspace bounds");
                    }
                    let (actual_bytes, digest) = file_receipt(&root, &target, self.max_bytes as usize, cancelled)?;
                    if actual_bytes != bytes {
                        bail!("Docker archive hardlink target changed");
                    }
                    root.write_verified_copy(&path, &root, &target, self.max_bytes as usize,
                        (bytes, &digest), cancelled)?;
                    root.set_workspace_mtime(&path, mtime, false)?;
                    root.set_workspace_mode(&path, mode, false)?;
                    regular_files.insert(path, bytes);
                }
                kind => bail!("unsupported Docker archive entry type {} at {}", kind.as_byte(), path),
            }
        }
        for (path, mode, mtime) in directories.into_iter().rev() {
            root.set_workspace_mtime(&path, mtime, true)?;
            root.set_workspace_mode(&path, mode, true)?;
        }
        root.workspace_inventory(false, cancelled, self.max_bytes, self.max_entries)?;
        // The journal owns the stable outer directory. Both old and new
        // contents remain beneath it even if interrupted during replacement.
        self.contents = Self::adopt(&self.temp.0, imported)?;
        Ok(())
    }

    pub(crate) fn new(source: &Path, cancelled: &AtomicBool, max_bytes: u64,
        max_entries: usize) -> Result<Self> {
        if max_bytes == 0 || max_bytes > crate::config::MAX_DOCKER_WORKSPACE_MIB*1024*1024 {bail!("invalid Docker staging byte limit");}
        if !(16..=1_048_576).contains(&max_entries) {bail!("invalid Docker staging entry limit");}
        let source = source.canonicalize()?;
        crate::task_roots::check(&source)?;
        let confined = Confined::open(&source)?;
        let before = snapshot(&confined, true, cancelled, max_bytes, max_entries)?;
        let temp = crate::supervisor::scoped::Directory::new()?;
        let contents = Self::adopt(&temp.0, crate::supervisor::scoped::Directory::new()?)?;
        let staged = Confined::open(&contents.0)?;
        for (path, item) in &before {
            let destination = contents.0.join(path);
            if item.directory {
                fs::create_dir(&destination)?;
            } else {
                confined.copy_verified(path, fs::File::create(&destination)?,
                    max_bytes as usize, item.bytes,
                    item.digest.as_ref().unwrap(), cancelled)?;
                staged.set_workspace_mtime(path, item.mtime, false)?;
                fs::set_permissions(destination, fs::Permissions::from_mode(item.mode))?;
            }
        }
        for (path, item) in before.iter().rev().filter(|(_, item)| item.directory) {
            staged.set_workspace_mtime(path, item.mtime, true)?;
            fs::set_permissions(contents.0.join(path), fs::Permissions::from_mode(item.mode))?;
        }
        Ok(Self {
            temp,
            contents,
            source,
            before,
            max_bytes,
            max_entries,
        })
    }

    pub(crate) fn path(&self) -> &Path {
        &self.contents.0
    }

    #[cfg(test)]
    pub(crate) fn changed_paths(&self, cancelled: &AtomicBool) -> Result<Vec<String>> {
        let actual = Confined::open(&self.source)?;
        if snapshot(&actual, true, cancelled, self.max_bytes, self.max_entries)? != self.before {
            bail!("source workspace changed while Docker stage was active");
        }
        let staged = Confined::open(self.path())?;
        let after = snapshot(&staged, false, cancelled, self.max_bytes, self.max_entries)?;
        Ok(self
            .before
            .keys()
            .chain(after.keys())
            .filter(|path| self.before.get(*path) != after.get(*path))
            .cloned()
            .collect::<std::collections::BTreeSet<_>>()
            .into_iter()
            .collect())
    }

    pub(crate) fn commit(&self, cancelled: &AtomicBool) -> Result<usize> {
        let source = Confined::open(&self.source)?;
        if snapshot(&source, true, cancelled, self.max_bytes, self.max_entries)? != self.before {
            bail!("source workspace changed while Docker stage was active");
        }
        let staged = Confined::open(self.path())?;
        let after = snapshot(&staged, false, cancelled, self.max_bytes, self.max_entries)?;
        for (path, old) in &self.before {
            if let Some(new) = after.get(path) && old.directory != new.directory {
                bail!("Docker stage changed entry type");
            }
        }
        let changes = self
            .before
            .keys()
            .chain(after.keys())
            .filter(|path| self.before.get(*path) != after.get(*path))
            .cloned()
            .collect::<std::collections::BTreeSet<_>>();
        let mut removed: Vec<_> = self
            .before
            .iter()
            .filter(|(path, _)| !after.contains_key(*path))
            .collect();
        removed.sort_by_key(|(path, _)| std::cmp::Reverse(path.matches('/').count()));
        for (path, _) in removed.iter().filter(|(_, item)| !item.directory) {
            source.remove_workspace_entry(path, false)?;
        }
        for (path, _) in removed.iter().filter(|(_, item)| item.directory) {
            source.remove_workspace_entry(path, true)?;
        }
        for (path, _) in after
            .iter()
            .filter(|(path, item)| item.directory && !self.before.contains_key(*path))
        {
            source.create_workspace_dir(path, 0o700)?;
        }
        for (path, item) in after
            .iter()
            .filter(|(path, item)| !item.directory && self.before.get(*path) != Some(*item))
        {
            source.write_verified_copy(path, &staged, path, self.max_bytes as usize,
                (item.bytes, item.digest.as_ref().unwrap()), cancelled)?;
            source.set_workspace_mtime(path, item.mtime, false)?;
            source.set_workspace_mode(path, item.mode, false)?;
        }
        for (path, item) in after.iter().rev().filter(|(_, item)| item.directory) {
            // Children created/replaced above modify directory timestamps too.
            source.set_workspace_mtime(path, item.mtime, true)?;
            if self
                .before
                .get(path)
                .is_none_or(|old| old.mode != item.mode)
            {
                source.set_workspace_mode(path, item.mode, true)?;
            }
        }
        Ok(changes.len())
    }

    pub(crate) fn preserve(self) -> PathBuf {
        let path = self.temp.0.clone();
        std::mem::forget(self);
        path
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::sync::atomic::AtomicBool;
    #[test]
    fn recorded_stage_survives_import_and_cancelled_writeback() {
        let source = crate::supervisor::scoped::Directory::new().unwrap();
        fs::write(source.0.join("input"), b"before").unwrap();
        let cancelled = AtomicBool::new(false);
        let mut stage = Stage::new(&source.0, &cancelled, 1024, 16).unwrap();
        let recorded = stage.temp.0.clone();
        for bytes in [b"after".as_slice(), b"third".as_slice()] {
            let old = stage.path().to_path_buf();
            let mut archive = tar::Builder::new(Vec::new());
            let mut header = tar::Header::new_ustar();
            header.set_size(bytes.len() as u64);header.set_mode(0o644);header.set_cksum();
            archive.append_data(&mut header, "input", bytes).unwrap();
            let archive = archive.into_inner().unwrap();
            stage.import_archive(archive.as_slice(), &cancelled).unwrap();
            assert_eq!(stage.temp.0, recorded, "journal stage identity changed during import");
            assert!(stage.path().starts_with(&recorded));
            if old != recorded {assert!(!old.exists(), "superseded contents retained");}
            assert_eq!(fs::read(stage.path().join("input")).unwrap(), bytes);
            assert_eq!(fs::read(source.0.join("input")).unwrap(), b"before");
        }
        assert!(stage.import_archive(b"not a tar archive".as_slice(), &cancelled).is_err());
        let contents = stage.path().to_path_buf();
        assert_eq!(fs::read(contents.join("input")).unwrap(), b"third");
        cancelled.store(true, std::sync::atomic::Ordering::Relaxed);
        assert!(stage.commit(&cancelled).is_err());
        assert_eq!(stage.preserve(), recorded);
        assert_eq!(fs::read(contents.join("input")).unwrap(), b"third");
        assert_eq!(fs::read(source.0.join("input")).unwrap(), b"before");
        Stage::discard_recorded(&recorded).unwrap();
        assert!(!recorded.exists());
    }
    #[test]
    fn timestamp_parser_preserves_signed_nanoseconds_and_rejects_bad_metadata() {
        for time in [(0, 0), (0, 1), (-1, 750_000_000), (1_800_000_000, 987_654_321), (i64::MIN, 0), (i64::MAX, 999_999_999)] {
            assert_eq!(parse_mtime(format_mtime(time).as_bytes()).unwrap(), time);
        }
        assert_eq!(parse_mtime(b"-0.25").unwrap(), (-1, 750_000_000));
        for bad in ["", "+1", "1.", ".5", "1.0000000001", "1e3", "1.2.3", " 1", "9223372036854775808", "99999999999999999999999999999999"] {
            assert!(parse_mtime(bad.as_bytes()).is_err(), "{bad}");
        }
    }

    #[test]
    fn nanosecond_metadata_survives_staging_archive_and_metadata_only_commit() {
        let source = crate::supervisor::scoped::Directory::new().unwrap();
        fs::create_dir(source.0.join("src")).unwrap();
        fs::write(source.0.join("src/main.rs"), b"A").unwrap();
        let root = Confined::open(&source.0).unwrap();
        let first = (1_800_000_000, 123_456_789);
        root.set_workspace_mtime("src/main.rs", first, false).unwrap();
        root.set_workspace_mtime("src", first, true).unwrap();
        let cancelled = AtomicBool::new(false);
        let mut stage = Stage::new(&source.0, &cancelled, DEFAULT_STAGE_BYTES, 4096).unwrap();
        assert!(stage.changed_paths(&cancelled).unwrap().is_empty());
        let mut archive = Vec::new();
        stage.export_archive(&mut archive, &cancelled).unwrap();
        stage.import_archive(archive.as_slice(), &cancelled).unwrap();
        assert!(stage.changed_paths(&cancelled).unwrap().is_empty());
        let staged = Confined::open(stage.path()).unwrap();
        let second = (first.0, first.1 + 1);
        // Cargo's invoked.timestamp can change mtime without changing content.
        staged.set_workspace_mtime("src/main.rs", second, false).unwrap();
        staged.set_workspace_mtime("src", second, true).unwrap();
        assert_eq!(stage.changed_paths(&cancelled).unwrap(), vec!["src", "src/main.rs"]);
        assert_eq!(stage.commit(&cancelled).unwrap(), 2);
        assert_eq!(fs::read(source.0.join("src/main.rs")).unwrap(), b"A");
        for path in ["src", "src/main.rs"] {
            let meta = fs::metadata(source.0.join(path)).unwrap();
            assert_eq!((meta.mtime(), meta.mtime_nsec() as u32), second);
        }
        // An external touch is a conflict even if its bytes remain identical.
        let stage = Stage::new(&source.0, &cancelled, DEFAULT_STAGE_BYTES, 4096).unwrap();
        root.set_workspace_mtime("src/main.rs", first, false).unwrap();
        assert!(stage.commit(&cancelled).is_err());
    }

    #[test]
    fn timestamp_updates_refuse_links_wrong_types_and_invalid_nanoseconds() {
        let source = crate::supervisor::scoped::Directory::new().unwrap();
        fs::write(source.0.join("file"), b"safe").unwrap();
        fs::create_dir(source.0.join("dir")).unwrap();
        std::os::unix::fs::symlink("file", source.0.join("link")).unwrap();
        let root = Confined::open(&source.0).unwrap();
        let before = fs::metadata(source.0.join("file")).unwrap();
        assert!(root.set_workspace_mtime("link", (0, 0), false).is_err());
        assert!(root.set_workspace_mtime("file", (0, 1_000_000_000), false).is_err());
        assert!(root.set_workspace_mtime("file", (0, 0), true).is_err());
        assert!(root.set_workspace_mtime("dir", (0, 0), false).is_err());
        fs::hard_link(source.0.join("file"), source.0.join("hard")).unwrap();
        assert!(root.set_workspace_mtime("hard", (0, 0), false).is_err());
        let after = fs::metadata(source.0.join("file")).unwrap();
        assert_eq!((before.mtime(), before.mtime_nsec()), (after.mtime(), after.mtime_nsec()));
    }

    #[test]
    fn invalid_or_duplicate_pax_mtime_does_not_replace_stage() {
        let source = crate::supervisor::scoped::Directory::new().unwrap();
        fs::write(source.0.join("original"), b"keep").unwrap();
        let cancelled = AtomicBool::new(false);
        let mut stage = Stage::new(&source.0, &cancelled, DEFAULT_STAGE_BYTES, 4096).unwrap();
        for fields in [vec![("mtime", b"bad".as_slice())], vec![("mtime", b"1".as_slice()), ("mtime", b"2".as_slice())]] {
            let mut bytes = Vec::new();
            {
                let mut builder = tar::Builder::new(&mut bytes);
                builder.append_pax_extensions(fields).unwrap();
                let mut header = tar::Header::new_ustar();
                header.set_size(0); header.set_mode(0o600); header.set_mtime(0); header.set_cksum();
                builder.append_data(&mut header, "new", std::io::empty()).unwrap();
                builder.finish().unwrap();
            }
            assert!(stage.import_archive(bytes.as_slice(), &cancelled).is_err());
            assert!(stage.changed_paths(&cancelled).unwrap().is_empty());
        }
    }

    #[test]
    fn configured_entry_limit_applies_to_staging_and_archive_import() {
        let source = crate::supervisor::scoped::Directory::new().unwrap();
        for index in 0..17 {
            fs::write(source.0.join(format!("file-{index:02}")), b"").unwrap();
        }
        let cancelled = AtomicBool::new(false);
        assert!(Stage::new(&source.0, &cancelled, DEFAULT_STAGE_BYTES, 16).is_err());
        let stage = Stage::new(&source.0, &cancelled, DEFAULT_STAGE_BYTES, 32).unwrap();
        let mut archive = Vec::new();
        stage.export_archive(&mut archive, &cancelled).unwrap();
        let target = crate::supervisor::scoped::Directory::new().unwrap();
        let mut too_small = Stage::new(&target.0, &cancelled, DEFAULT_STAGE_BYTES, 16).unwrap();
        assert!(too_small.import_archive(archive.as_slice(), &cancelled).is_err());
        let mut large_enough = Stage::new(&target.0, &cancelled, DEFAULT_STAGE_BYTES, 32).unwrap();
        large_enough.import_archive(archive.as_slice(), &cancelled).unwrap();
        assert_eq!(fs::read_dir(large_enough.path()).unwrap().count(), 17);
    }

    #[test]
    fn staging_hides_private_state_and_detects_changes_without_touching_source() {
        let source = crate::supervisor::scoped::Directory::new().unwrap();
        fs::write(source.0.join("input.txt"), b"before").unwrap();
        fs::create_dir(source.0.join(".hrns")).unwrap();
        fs::write(source.0.join(".hrns/secret"), b"hidden").unwrap();
        let stage = Stage::new(&source.0, &AtomicBool::new(false), DEFAULT_STAGE_BYTES, 4096).unwrap();
        assert!(!stage.path().join(".hrns").exists());
        assert_eq!(fs::read(stage.path().join("input.txt")).unwrap(), b"before");
        fs::write(stage.path().join("input.txt"), b"after").unwrap();
        fs::write(stage.path().join("new.txt"), b"new").unwrap();
        assert_eq!(
            stage.changed_paths(&AtomicBool::new(false)).unwrap(),
            vec!["input.txt", "new.txt"]
        );
        assert_eq!(fs::read(source.0.join("input.txt")).unwrap(), b"before");
        assert_eq!(stage.commit(&AtomicBool::new(false)).unwrap(), 2);
        assert_eq!(fs::read(source.0.join("input.txt")).unwrap(), b"after");
        assert_eq!(fs::read(source.0.join("new.txt")).unwrap(), b"new");
    }
    #[test]
    fn staging_refuses_private_output_and_source_conflicts() {
        let source = crate::supervisor::scoped::Directory::new().unwrap();
        fs::write(source.0.join("file"), b"original").unwrap();
        let stage = Stage::new(&source.0, &AtomicBool::new(false), DEFAULT_STAGE_BYTES, 4096).unwrap();
        fs::write(stage.path().join("file"), b"candidate").unwrap();
        fs::write(source.0.join("file"), b"concurrent").unwrap();
        assert!(stage.commit(&AtomicBool::new(false)).is_err());
        assert_eq!(fs::read(source.0.join("file")).unwrap(), b"concurrent");
        fs::write(source.0.join("file"), b"original").unwrap();
        fs::create_dir(stage.path().join(".hrns")).unwrap();
        assert!(stage.commit(&AtomicBool::new(false)).is_err());
        assert_eq!(fs::read(source.0.join("file")).unwrap(), b"original");
    }
    #[test]
    fn large_artifact_streams_through_export_import_and_commit_within_aggregate_bound() {
        let source = crate::supervisor::scoped::Directory::new().unwrap();
        let target = crate::supervisor::scoped::Directory::new().unwrap();
        let transfer = crate::supervisor::scoped::Directory::new().unwrap();
        let cancelled = AtomicBool::new(false);
        let bytes = 17 * 1024 * 1024;
        fs::File::create(source.0.join("artifact")).unwrap().set_len(bytes).unwrap();
        let source_root = Confined::open(&source.0).unwrap();
        let expected = file_receipt(&source_root, "artifact", bytes as usize, &cancelled).unwrap();
        assert!(Stage::new(&source.0, &cancelled, bytes-1, 16).is_err());
        let stage = Stage::new(&source.0, &cancelled, bytes, 16).unwrap();
        let archive = transfer.0.join("workspace.tar");
        stage.export_archive(fs::File::create(&archive).unwrap(), &cancelled).unwrap();
        let mut imported = Stage::new(&target.0, &cancelled, bytes, 16).unwrap();
        imported.import_archive(fs::File::open(&archive).unwrap(), &cancelled).unwrap();
        assert_eq!(imported.commit(&cancelled).unwrap(), 1);
        let actual = Confined::open(&target.0).unwrap();
        assert_eq!(file_receipt(&actual, "artifact", bytes as usize, &cancelled).unwrap(), expected);

        // A large hardlink must also stream, and its expanded copy consumes quota.
        let links = transfer.0.join("hardlinks.tar");
        {
            let mut builder = tar::Builder::new(fs::File::create(&links).unwrap());
            // set_len creates a sparse fixture on some filesystems. This case
            // exercises regular-file streaming/hardlinks, not GNU sparse input.
            builder.sparse(false);
            builder.append_file("artifact", &mut fs::File::open(source.0.join("artifact")).unwrap()).unwrap();
            let mut header = tar::Header::new_ustar();
            header.set_entry_type(tar::EntryType::Link);
            header.set_link_name("artifact").unwrap();
            header.set_size(0);header.set_mode(0o600);header.set_cksum();
            builder.append_data(&mut header, "copy", std::io::empty()).unwrap();
            builder.finish().unwrap();
        }
        let empty = crate::supervisor::scoped::Directory::new().unwrap();
        let mut bounded = Stage::new(&empty.0, &cancelled, 2*bytes-1, 16).unwrap();
        assert!(bounded.import_archive(fs::File::open(&links).unwrap(), &cancelled).is_err());
        let mut expanded = Stage::new(&empty.0, &cancelled, 2*bytes, 16).unwrap();
        expanded.import_archive(fs::File::open(&links).unwrap(), &cancelled).unwrap();
        assert_eq!(expanded.commit(&cancelled).unwrap(), 2);
        assert_eq!(file_receipt(&Confined::open(&empty.0).unwrap(), "copy", bytes as usize, &cancelled).unwrap(), expected);
        assert_eq!(fs::metadata(empty.0.join("copy")).unwrap().nlink(), 1);
    }

    #[test]
    fn archive_materializes_bounded_prior_hardlinks_without_host_links() {
        fn archive(target: &str) -> Vec<u8> {
            let mut output = Vec::new();
            {
                let mut builder = tar::Builder::new(&mut output);
                for (path, link) in [("artifact", None), ("copy", Some(target))] {
                    let mut header = tar::Header::new_ustar();
                    header.set_mode(0o700);
                    header.set_entry_type(if link.is_some() {tar::EntryType::Link} else {tar::EntryType::Regular});
                    header.set_size(if link.is_some() {0} else {4});
                    if let Some(target) = link {header.set_link_name(target).unwrap();}
                    header.set_cksum();
                    let data = if link.is_some() {b"".as_slice()} else {b"code".as_slice()};
                    builder.append_data(&mut header, path, data).unwrap();
                }
                builder.finish().unwrap();
            }
            output
        }
        let source = crate::supervisor::scoped::Directory::new().unwrap();
        let cancelled = AtomicBool::new(false);
        let mut stage = Stage::new(&source.0, &cancelled, 8, 16).unwrap();
        stage.import_archive(archive("./artifact").as_slice(), &cancelled).unwrap();
        assert_eq!(fs::read(stage.path().join("copy")).unwrap(), b"code");
        assert_eq!(fs::metadata(stage.path().join("copy")).unwrap().nlink(), 1);
        assert_eq!(fs::metadata(stage.path().join("artifact")).unwrap().nlink(), 1);
        fs::write(stage.path().join("copy"), b"edit").unwrap();
        assert_eq!(fs::read(stage.path().join("artifact")).unwrap(), b"code");
        for target in ["../artifact", "/artifact", ".hrns/secret", "copy", "later", "."] {
            assert!(stage.import_archive(archive(target).as_slice(), &cancelled).is_err(), "{target}");
            // A rejected import cannot replace the last valid staging tree.
            assert_eq!(fs::read(stage.path().join("copy")).unwrap(), b"edit");
        }
        let mut too_small = Stage::new(&source.0, &cancelled, 7, 16).unwrap();
        assert!(too_small.import_archive(archive("artifact").as_slice(), &cancelled).is_err());
    }

    #[test]
    fn archive_round_trip_and_rejects_private_or_link_entries() {
        let source = crate::supervisor::scoped::Directory::new().unwrap();
        fs::create_dir(source.0.join("src")).unwrap();
        fs::write(source.0.join("src/main.rs"), b"fn main() {}\n").unwrap();
        let large = (0..200_000).map(|n| (n % 251) as u8).collect::<Vec<_>>();
        fs::write(source.0.join("src/large.bin"), &large).unwrap();
        let stage = Stage::new(&source.0, &AtomicBool::new(false), DEFAULT_STAGE_BYTES, 4096).unwrap();
        assert_eq!(stage.before["src"].bytes, 0);
        let mut bytes = Vec::new();
        stage
            .export_archive(&mut bytes, &AtomicBool::new(false))
            .unwrap();
        let target = crate::supervisor::scoped::Directory::new().unwrap();
        let mut imported = Stage::new(&target.0, &AtomicBool::new(false), DEFAULT_STAGE_BYTES, 4096).unwrap();
        fs::write(imported.path().join("stale"), b"old").unwrap();
        imported
            .import_archive(bytes.as_slice(), &AtomicBool::new(false))
            .unwrap();
        assert_eq!(
            fs::read(imported.path().join("src/main.rs")).unwrap(),
            b"fn main() {}\n"
        );
        assert_eq!(fs::read(imported.path().join("src/large.bin")).unwrap(), large);
        assert!(!imported.path().join("stale").exists());

        for (name, kind) in [
            (".hrns/secret", tar::EntryType::Regular),
            ("link", tar::EntryType::Symlink),
        ] {
            let mut bad = Vec::new();
            {
                let mut builder = tar::Builder::new(&mut bad);
                let mut header = tar::Header::new_ustar();
                header.set_entry_type(kind);
                header.set_size(0);
                header.set_mode(0o600);
                if kind == tar::EntryType::Symlink {
                    header.set_link_name("src/main.rs").unwrap();
                }
                header.set_cksum();
                builder
                    .append_data(&mut header, name, std::io::empty())
                    .unwrap();
                builder.finish().unwrap();
            }
            assert!(
                imported
                    .import_archive(bad.as_slice(), &AtomicBool::new(false))
                    .is_err()
            );
        }
    }
}
