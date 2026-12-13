//! Compare bounded, descriptor-relative receipts for files already dirty before a core task.
use super::HostContext;
use crate::error::{Context, Result};
use crate::workspace::Workspace;
use mlua::LuaSerdeExt;
use serde::{Deserialize, Serialize};
use std::{
    collections::BTreeMap,
    io,
    path::{Component, Path},
};

type Snapshot = BTreeMap<String, PathSnapshot>;

#[derive(Serialize, Deserialize)]
struct PathSnapshot {
    file: Option<FileReceipt>,
    staged: Option<String>,
    patch: Option<Patch>,
}

// The session stores a file receipt as [digest, executable].
#[derive(Serialize, Deserialize, PartialEq)]
struct FileReceipt(String, bool);

#[derive(Serialize, Deserialize)]
struct Patch {
    base: String,
    blocks: Vec<String>,
}

impl Patch {
    fn preserves(&self, original: &Self) -> bool {
        self.base == original.base
            && original
                .blocks
                .iter()
                .all(|block| self.blocks.contains(block))
    }
}
const MAX_FILES: usize = 256;
const GIT_TIMEOUT_SECS: u64 = 30;
const MAX_BYTES: usize = 16 * 1024 * 1024;

fn git(w: &Workspace, args: Vec<String>, allow_no_matches: bool) -> Result<String> {
    // A large checkout under load needs more than 5 s: this repository's 93k tracked
    // files took 1.5-8.2 s per status, and a timeout here stops the whole turn.
    let result = w.exec(args, Some(GIT_TIMEOUT_SECS))?;
    if (result["exit_code"] != 0 && !(allow_no_matches && result["exit_code"] == 1))
        || result["timed_out"] != false
        || result["truncated"] != false
        || result["background"] == true
    {
        bail!("Git inspection failed or exceeded the command limits");
    }
    let text = result["stdout"].as_str().context("missing Git output")?;
    if text.contains('\u{fffd}') {
        bail!("non-UTF-8 Git output");
    }
    Ok(text.into())
}

fn file_receipt(w: &Workspace, path: &str, bytes: &mut usize) -> Result<Option<FileReceipt>> {
    if path.is_empty()
        || Path::new(path)
            .components()
            .any(|c| !matches!(c, Component::Normal(_)))
    {
        bail!("expected a relative workspace path");
    }
    match w
        .confined
        .local_file_receipt(path, w.file_limit.min(MAX_BYTES - *bytes), w.cancelled)
    {
        Ok((size, hash, executable)) => {
            *bytes += size;
            Ok(Some(FileReceipt(hash, executable)))
        }
        Err(e)
            if e.downcast_ref::<io::Error>()
                .is_some_and(|e| e.kind() == io::ErrorKind::NotFound) =>
        {
            Ok(None)
        }
        // Too large to hash within the budget (a log or build output left untracked):
        // watch it by its metadata instead of stopping the run.
        Err(e) if e.to_string() == "file exceeds byte limit" => {
            let (stamp, executable) = w.confined.local_file_stamp(path)?;
            Ok(Some(FileReceipt(stamp, executable)))
        }
        Err(e) => Err(e),
    }
}

fn git_args() -> Vec<String> {
    [
        "/usr/bin/git",
        "--no-optional-locks",
        "--literal-pathspecs",
        "-c",
        "core.fsmonitor=false",
    ]
    .map(str::to_owned)
    .to_vec()
}

fn inspection_args(w: &Workspace) -> Result<Vec<String>> {
    // A status read must not start a configured external clean/process filter.
    let mut query = git_args();
    query.extend(
        [
            "config",
            "--null",
            "--name-only",
            "--get-regexp",
            r"^filter\..*\.(clean|process|required)$",
        ]
        .map(str::to_owned),
    );
    let mut args = git_args();
    for key in git(w, query, true)?.split_terminator('\0') {
        args.push("-c".into());
        args.push(format!(
            "{key}={}",
            if key.ends_with(".required") {
                "false"
            } else {
                ""
            }
        ));
    }
    Ok(args)
}

// Identify each changed block by its position in the original blob and its exact
// removed/added bytes. Edits in another block may shift new-side line numbers.
fn patch_blocks(w: &Workspace, options: &[String], path: &str) -> Option<Patch> {
    use sha2::{Digest, Sha256};
    let mut args = options.to_vec();
    args.extend(
        [
            "diff",
            "--full-index",
            "--no-ext-diff",
            "--no-textconv",
            "--no-color",
            "--no-renames",
            "--ignore-submodules=all",
            "--unified=0",
            "HEAD",
            "--",
            path,
        ]
        .map(str::to_owned),
    );
    let patch = git(w, args, false).ok()?;
    let (header, blocks) = patch.split_once("\n@@ -")?;
    let base = header
        .lines()
        .find_map(|line| line.strip_prefix("index "))?
        .split_once("..")?
        .0;
    let mut hashes = Vec::new();
    for block in blocks.split("\n@@ -") {
        let (position, body) = block.split_once('\n')?;
        let old_range = position.split_once(" +")?.0;
        let mut digest = Sha256::new();
        digest.update(old_range.as_bytes());
        digest.update([0]);
        digest.update(body.strip_suffix('\n').unwrap_or(body).as_bytes());
        hashes.push(format!("{:x}", digest.finalize()));
        if hashes.len() > 64 {
            return None;
        }
    }
    Some(Patch {
        base: base.to_owned(),
        blocks: hashes,
    })
}

fn capture(w: &Workspace, prefix: &Path) -> Result<Snapshot> {
    let options = inspection_args(w)?;
    let mut args = options.clone();
    args.extend(
        [
            "status",
            "--porcelain=v2",
            "-z",
            "--no-renames",
            "--ignore-submodules=all",
            "--untracked-files=all",
            "--",
            ".",
        ]
        .map(str::to_owned),
    );
    let output = git(w, args, false)?;
    let mut files = BTreeMap::new();
    let mut bytes = 0;
    for record in output.split_terminator('\0') {
        // An untracked entry ending in '/' is a nested repository (for example a
        // linked worktree under the project). It is another repository's work, not
        // a file of this one, so it is neither fingerprinted nor guarded here.
        if record.strip_prefix("? ").is_some_and(|path| path.ends_with('/')) {
            continue;
        }
        let (path, staged) = if let Some(path) = record.strip_prefix("? ") {
            (path, None)
        } else {
            let fields: Vec<_> = record.splitn(9, ' ').collect();
            if fields.len() != 9 || fields[0] != "1" || fields[1].len() != 2 || fields[2] != "N..."
            {
                bail!("unsupported or conflicted Git status");
            }
            let staged =
                (!fields[1].starts_with('.')).then(|| format!("{} {}", fields[4], fields[7]));
            (fields[8], staged)
        };
        if files.len() >= MAX_FILES {
            bail!("more than 256 existing changes");
        }
        let name = Path::new(path)
            .strip_prefix(prefix)?
            .to_str()
            .context("non-UTF-8 filename")?;
        let receipt = file_receipt(w, name, &mut bytes)?;
        let blocks = if files.len() < 8 && record.starts_with("1 ") && receipt.is_some() {
            patch_blocks(w, &options, name)
        } else {
            None
        };
        files.insert(
            name.into(),
            PathSnapshot {
                file: receipt,
                staged,
                patch: blocks,
            },
        );
    }
    Ok(files)
}

#[cfg(feature="full")]
pub(super) fn implementation_snapshot(w:&Workspace)->Result<std::collections::BTreeMap<String,serde_json::Value>>{
    let repo=w.root.ancestors().find(|p|p.join(".git").symlink_metadata().is_ok()).context("workspace has no Git repository")?;
    capture(w,w.root.strip_prefix(repo)?)?.into_iter().map(|(name,row)|Ok((name,serde_json::to_value((&row.file,&row.staged))?))).collect()
}

#[cfg(feature="full")]
pub(super) fn implementation_stat(w:&Workspace,paths:&[String])->Result<String>{
    if paths.is_empty(){return Ok(String::new());}
    let options=inspection_args(w)?;
    let mut others=options.clone();
    others.extend(["ls-files","--others","--exclude-standard","-z","--"].map(String::from));
    others.extend_from_slice(paths);
    let untracked=git(w,others,false)?;
    let mut stat=String::new();
    let mut tracked=options;
    tracked.extend(["diff","--no-ext-diff","--no-textconv","--stat","HEAD","--"].map(String::from));
    let options_len=tracked.len();
    for path in paths {
        if untracked.split_terminator('\0').any(|p|p==path) {
            let bytes=w.confined.read_bytes(path,w.file_limit.min(MAX_BYTES))?;
            if bytes.contains(&0) {
                stat.push_str(&format!("{path} | Bin 0 -> {} bytes (new)\n",bytes.len()));
            } else {
                let lines=bytes.iter().filter(|b| **b==b'\n').count()+usize::from(!bytes.is_empty() && !bytes.ends_with(b"\n"));
                stat.push_str(&format!("{path} | {lines} insertions (new)\n"));
            }
        } else {
            tracked.push(path.clone());
        }
    }
    if tracked.len()>options_len {
        stat.push_str(&git(w,tracked,false)?);
    }
    Ok(stat)
}

fn tracked_changes(w: &Workspace, prefix: &Path) -> Result<BTreeMap<String, String>> {
    let mut args = inspection_args(w)?;
    args.extend(
        ["status", "--porcelain=v2", "-z", "--no-renames", "--ignore-submodules=all", "--untracked-files=no", "--", "."]
            .map(str::to_owned),
    );
    let output = git(w, args, false)?;
    let mut rows = BTreeMap::new();
    let mut bytes = 0;
    for record in output.split_terminator('\0') {
        let fields: Vec<_> = record.splitn(9, ' ').collect();
        if fields.len() != 9 || fields[0] != "1" {
            continue;
        }
        if rows.len() >= MAX_FILES {
            break;
        }
        let Ok(name) = Path::new(fields[8]).strip_prefix(prefix) else { continue };
        let Some(name) = name.to_str() else { continue };
        let stamp = match file_receipt(w, name, &mut bytes) {
            Ok(Some(FileReceipt(digest, _))) => digest,
            Ok(None) => "missing".into(),
            Err(_) => "unreadable".into(),
        };
        rows.insert(name.to_owned(), stamp);
    }
    Ok(rows)
}

fn verify(w: &Workspace, baseline: &Snapshot) -> Result<Option<String>> {
    if baseline.len() > MAX_FILES {
        bail!("invalid worktree baseline");
    }
    let mut bytes = 0;
    let mut staged = Vec::new();
    for (path, original) in baseline {
        let current = file_receipt(w, path, &mut bytes)?;
        if original.file != current {
            let preserved = match (&original.file, &current, &original.patch) {
                (Some(FileReceipt(_, old_mode)), Some(FileReceipt(_, new_mode)), Some(patch))
                    if old_mode == new_mode =>
                {
                    patch_blocks(w, &inspection_args(w)?, path)
                        .is_some_and(|now| now.preserves(patch))
                }
                _ => false,
            };
            if !preserved {
                return Ok(Some(path.clone()));
            }
        }
        if let Some(sig) = original.staged.as_deref() {
            staged.push((path, sig));
        }
    }
    // Read only index entries that the user had staged. A commit preserving those blobs is fine.
    for group in staged.chunks(64) {
        let mut args = git_args();
        args.extend(["ls-files", "--stage", "-z", "--"].map(str::to_owned));
        args.extend(group.iter().map(|(p, _)| (*p).clone()));
        let output = git(w, args, false)?;
        let mut entries = BTreeMap::new();
        for record in output.split_terminator('\0') {
            let (meta, path) = record
                .split_once('\t')
                .context("malformed Git index entry")?;
            entries.insert(
                path,
                meta.strip_suffix(" 0").context("unmerged index entry")?,
            );
        }
        for &(path, expected) in group {
            // Git represents a staged deletion with a zero mode and object id.
            let matches = match entries.get(path.as_str()) {
                Some(actual) => *actual == expected,
                None => expected.starts_with("000000 "),
            };
            if !matches {
                return Ok(Some(path.clone()));
            }
        }
    }
    Ok(None)
}

pub(super) fn register(ctx: &HostContext<'_>, tool_image: bool) -> Result<()> {
    let args = ctx.args;
    let w = ctx.workspace;
    if !args.task_preserve_git_edits && ctx.child {
        return Ok(());
    }
    if args.read_only
        || !args.allow_exec
        || tool_image
        || w.executor_stdio
        || w.executor_socket.is_some()
        || w.confined.environment().is_some()
    {
        if args.task_preserve_git_edits {
            bail!("preserve_git_edits requires a local workspace and executor");
        }
        return Ok(());
    }
    let Some(root) = w
        .root
        .ancestors()
        .find(|p| p.join(".git").symlink_metadata().is_ok())
    else {
        return Ok(());
    };
    let prefix = w.root.strip_prefix(root)?.to_owned();
    let workspace = w.clone();
    let owner = ctx.owner.clone();
    ctx.host.set(
        "worktree_inventory",
        ctx.lua.create_function(move |lua, ()| {
            owner.check().map_err(super::external)?;
            let captured = capture(&workspace, &prefix).map_err(super::external)?;
            owner.check().map_err(super::external)?;
            lua.to_value(&captured)
        })?,
    )?;
    // Tracked files that differ from the index or HEAD, each with a content receipt: cheap
    // enough to take around every command, so a command that rewrites a tracked file it was
    // not asked to touch (a project-wide formatter) is named in its own result.
    let workspace = w.clone();
    let tracked_prefix = w.root.strip_prefix(root)?.to_owned();
    ctx.host.set(
        "tracked_changes",
        ctx.lua.create_function(move |lua, ()| {
            let rows = tracked_changes(&workspace, &tracked_prefix).map_err(super::external)?;
            lua.to_value(&rows)
        })?,
    )?;
    let workspace = w.clone();
    let owner = ctx.owner.clone();
    ctx.host.set(
        "verify_worktree",
        ctx.lua.create_function(move |lua, table: mlua::Table| {
            owner.check().map_err(super::external)?;
            let snapshot = lua.from_value(mlua::Value::Table(table))?;
            let changed = verify(&workspace, &snapshot).map_err(super::external)?;
            owner.check().map_err(super::external)?;
            Ok(changed)
        })?,
    )?;
    Ok(())
}
