//! Lockfile of person-approved Lua plugins: format, validation and verified loading.
//! Standard and Full only. Writing it belongs to `plugin_manager`, never to an ordinary run.
use crate::{
    config::{Args, Config},
    error::{Context, Result},
};
use serde_json::{Value, json};
use std::{
    io::Read,
    os::unix::fs::{MetadataExt, OpenOptionsExt},
    path::{Component, Path, PathBuf},
    sync::{OnceLock, atomic::AtomicBool},
};

/// A TUI or Web parent pins each turn's short-lived worker to what it read at startup.
const SNAPSHOT_ENV: &str = "HRNS_PLUGIN_LOCK_SNAPSHOT";
const LOCK_LIMIT: usize = 64 * 1024;
pub(crate) const MAX_ENTRIES: usize = 128;
pub(crate) const PLUGIN_LIMIT: u64 = 256 * 1024;

#[derive(Clone, Debug, PartialEq)]
pub(crate) struct Entry {
    pub name: String,
    pub repository: String,
    pub commit: String,
    pub entry: String,
    pub sha256: String,
}

impl Entry {
    pub(crate) fn to_json(&self) -> Value {
        json!({"name":self.name,"repository":self.repository,"commit":self.commit,
            "entry":self.entry,"sha256":self.sha256})
    }

    pub(crate) fn from_json(row: &Value) -> Result<Self> {
        let fields = ["name", "repository", "commit", "entry", "sha256"];
        if row.as_object().is_none_or(|v| v.len() != fields.len() || fields.iter().any(|key| !v.contains_key(*key))) {
            bail!("plugin lock entry must have exactly name, repository, commit, entry and sha256");
        }
        let text = |key: &str| row[key].as_str().map(str::to_owned).ok_or_else(|| crate::err!("plugin lock {key} must be a string"));
        let entry = Self { name: text("name")?, repository: text("repository")?, commit: text("commit")?,
            entry: text("entry")?, sha256: text("sha256")? };
        check_name(&entry.name)?;
        check_url(&entry.repository)?;
        check_commit(&entry.commit)?;
        check_entry_path(&entry.entry)?;
        if entry.sha256.len() != 64 || !lower_hex(&entry.sha256) {
            bail!("plugin lock sha256 must be 64 lowercase hex digits");
        }
        Ok(entry)
    }
}

fn lower_hex(text: &str) -> bool {
    text.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
}

pub(crate) fn check_name(name: &str) -> Result<()> {
    let bytes = name.as_bytes();
    if bytes.is_empty() || bytes.len() > 64 || !bytes[0].is_ascii_alphanumeric()
        || !bytes.iter().all(|b| b.is_ascii_alphanumeric() || *b == b'-' || *b == b'_') {
        bail!("plugin name must be 1-64 letters, digits, hyphens or underscores, starting with a letter or digit");
    }
    Ok(())
}

pub(crate) fn check_commit(commit: &str) -> Result<()> {
    if !matches!(commit.len(), 40 | 64) || !lower_hex(commit) {
        bail!("commit must be a full lowercase hexadecimal SHA");
    }
    Ok(())
}

/// One relative file path inside a repository. Never an option, traversal or private directory.
pub(crate) fn check_entry_path(path: &str) -> Result<()> {
    if path.is_empty() || path.len() > 1024 || path.starts_with('-') || path.contains('\\') || path.chars().any(char::is_control) {
        bail!("plugin entry must be a relative file path of at most 1024 bytes");
    }
    let parsed = Path::new(path);
    if path.ends_with('/') || path.contains("//") { bail!("plugin entry must be a plain relative file path"); }
    for part in parsed.components() {
        match part {
            Component::Normal(name) if name != ".git" && name != ".hrns" => {},
            Component::Normal(_) => bail!("plugin entry cannot be inside .git or .hrns"),
            Component::ParentDir => bail!("plugin entry cannot contain .."),
            _ => bail!("plugin entry must be a relative path without . or a leading /"),
        }
    }
    if path.split('/').any(|part| part == ".") { bail!("plugin entry must be a relative path without . or a leading /"); }
    Ok(())
}

/// Accept https, ssh, file and scp-style locations. The caller still passes `--` to git.
/// A rejected value is not echoed, because it may hold a credential.
pub(crate) fn check_url(url: &str) -> Result<()> {
    if url.is_empty() || url.len() > 2048 { bail!("repository URL must be 1-2048 bytes"); }
    if url.starts_with('-') { bail!("repository URL cannot start with '-'"); }
    if url.chars().any(|c| c.is_control() || c.is_whitespace()) { bail!("repository URL cannot contain spaces or control characters"); }
    // Covers ext::, fd:: and any other remote-helper form git would execute.
    if url.contains("::") { bail!("repository URL cannot use a remote helper form such as ext::"); }
    if url.contains(['?', '#']) { bail!("repository URL cannot contain a query or fragment"); }
    if let Some((scheme, rest)) = url.split_once("://") {
        let authority = rest.split('/').next().unwrap_or_default();
        match scheme {
            "https" => {
                if authority.contains('@') { bail!("repository URL cannot embed credentials; configure git credentials instead"); }
                host_ok(authority)?;
            },
            "ssh" => {
                let host = match authority.rsplit_once('@') {
                    Some((user, _)) if user.contains(':') => bail!("repository URL cannot embed credentials; configure git credentials instead"),
                    Some((_, host)) => host,
                    None => authority,
                };
                host_ok(host)?;
            },
            "file" => if !authority.is_empty() || !rest.starts_with('/') { bail!("file repository URL must be file:///absolute/path"); },
            _ => bail!("repository URL scheme must be https, ssh or file"),
        }
        if rest.len() <= authority.len() + 1 { bail!("repository URL has no path"); }
        return Ok(());
    }
    let Some((host, path)) = url.split_once(':') else {
        bail!("repository URL must be https://, ssh://, file:/// or user@host:path");
    };
    if host.contains('/') { bail!("repository URL must be https://, ssh://, file:/// or user@host:path"); }
    let host = match host.rsplit_once('@') {
        Some((user, host)) if !user.starts_with('-') && !user.is_empty() => host,
        Some(_) => bail!("repository URL has an invalid user"),
        None => host,
    };
    host_ok(host)?;
    if path.is_empty() || path.starts_with('-') { bail!("repository URL has an invalid path"); }
    Ok(())
}

fn host_ok(host: &str) -> Result<()> {
    if host.is_empty() || host.starts_with('-')
        || !host.bytes().all(|b| b.is_ascii_alphanumeric() || matches!(b, b'.' | b'-' | b'_' | b':')) {
        bail!("repository URL has an invalid host");
    }
    Ok(())
}

pub(crate) fn store_root() -> Option<PathBuf> {
    let home = PathBuf::from(std::env::var_os("HOME")?);
    home.is_absolute().then(|| home.join(".local/share/hrns/plugins"))
}

pub(crate) fn lock_path(store: &Path) -> PathBuf { store.join("lock.json") }

pub(crate) fn parse(bytes: &[u8]) -> Result<Vec<Entry>> {
    if bytes.len() > LOCK_LIMIT { bail!("plugin lockfile exceeds {LOCK_LIMIT} bytes"); }
    let value = crate::json_bounds::parse(bytes).context("plugin lockfile is not valid JSON")?;
    if value.as_object().is_none_or(|v| v.len() != 2) || value["version"] != 1 || !value["plugins"].is_array() {
        bail!("plugin lockfile must be {{\"version\":1,\"plugins\":[...]}}");
    }
    let rows = value["plugins"].as_array().unwrap();
    if rows.len() > MAX_ENTRIES { bail!("plugin lockfile exceeds {MAX_ENTRIES} entries"); }
    let entries = rows.iter().map(Entry::from_json).collect::<Result<Vec<_>>>()?;
    let mut names = std::collections::BTreeSet::new();
    if !entries.iter().all(|entry| names.insert(entry.name.as_str())) { bail!("plugin lockfile repeats a name"); }
    Ok(entries)
}

pub(crate) fn render(entries: &[Entry]) -> Result<String> {
    let rows: Vec<_> = entries.iter().map(Entry::to_json).collect();
    let text = serde_json::to_string_pretty(&json!({"version":1,"plugins":rows}))?;
    if text.len() > LOCK_LIMIT || entries.len() > MAX_ENTRIES { bail!("plugin lockfile would exceed its limit"); }
    Ok(text)
}

/// Read without following a link. Another user's or a group-writable file is not an approval.
pub(crate) fn read(path: &Path) -> Result<Vec<Entry>> {
    let file = std::fs::OpenOptions::new().read(true).custom_flags(libc::O_NOFOLLOW | libc::O_NONBLOCK).open(path);
    let mut file = match file {
        Ok(file) => file,
        Err(error) if error.kind() == std::io::ErrorKind::NotFound => return Ok(vec![]),
        Err(error) => return Err(error.into()),
    };
    let meta = file.metadata()?;
    if !meta.is_file() || meta.uid() != unsafe { libc::geteuid() } || meta.mode() & 0o022 != 0 {
        bail!("must be a regular file owned by this user and not writable by others");
    }
    let mut bytes = Vec::new();
    file.by_ref().take(LOCK_LIMIT as u64 + 1).read_to_end(&mut bytes)?;
    parse(&bytes)
}

static INHERITED: OnceLock<Option<String>> = OnceLock::new();
static PINNED: OnceLock<std::result::Result<Vec<Entry>, String>> = OnceLock::new();

/// Take the parent's pin before any thread starts, so commands never inherit it.
pub(crate) fn capture_environment() {
    let value = std::env::var(SNAPSHOT_ENV).ok();
    if std::env::var_os(SNAPSHOT_ENV).is_some() {
        // Safety: called first in `entry`, before this process starts a thread.
        unsafe { std::env::remove_var(SNAPSHOT_ENV) };
    }
    let _ = INHERITED.set(value);
}

/// What this process loads, read once: a later update cannot reach a running session.
fn pinned() -> Result<&'static [Entry]> {
    let pin = PINNED.get_or_init(|| {
        if let Some(Some(snapshot)) = INHERITED.get() {
            return parse(snapshot.as_bytes()).map_err(|error| format!("plugin lock snapshot: {error}"));
        }
        let Some(store) = store_root() else { return Ok(vec![]) };
        let path = lock_path(&store);
        read(&path).map_err(|error| format!("cannot use plugin lockfile {}: {error}", path.display()))
    });
    match pin {
        Ok(entries) => Ok(entries),
        Err(error) => bail!("{error}"),
    }
}

/// Parent-selected children and an explicit Minimum preset never read the global lockfile.
pub(crate) fn applies(args: &Args, config: &Config) -> bool {
    args.task.is_none() && !args.parent_stdio && !config.parent_stdio && !config.broker_stdio
        && !config.executor_stdio && matches!(args.preset.as_str(), "standard" | "full")
}

/// Pin at root startup, and refuse Lua replacements the lockfile cannot account for.
pub(crate) fn check_startup(args: &Args, config: &Config) -> Result<()> {
    if !applies(args, config) { return Ok(()); }
    let entries = pinned()?;
    if args.lua_dir.is_some() && !entries.is_empty() {
        bail!("--lua-dir replaces core Lua without verification, so it is refused while {} locked plugin(s) are installed; \
            run `hrns plugin list` and `hrns plugin remove NAME`, or use --preset minimum", entries.len());
    }
    Ok(())
}

/// The pin for a worker this parent spawns for one turn.
#[cfg(feature = "full")]
pub(crate) fn worker_environment() -> Option<(&'static str, String)> {
    let entries = PINNED.get()?.as_ref().ok()?;
    Some((SNAPSHOT_ENV, render(entries).ok()?))
}

/// Return the verified source, or why it must not load.
pub(crate) fn verified_source(store: &Path, entry: &Entry, cancelled: &AtomicBool) -> Result<String> {
    let declared = store.canonicalize().context("plugin store is unavailable")?
        .join(&entry.name).join(&entry.commit).join(&entry.entry);
    let meta = std::fs::symlink_metadata(&declared).context("installed file is unavailable")?;
    if !meta.is_file() { bail!("installed entry is not a regular file"); }
    if meta.len() > PLUGIN_LIMIT { bail!("installed file exceeds {PLUGIN_LIMIT} bytes"); }
    let path = declared.to_str().context("store path is not UTF-8")?;
    let binding = json!([{"path":path,"bytes":meta.len(),"sha256":entry.sha256}]);
    crate::plugin_binding::load(std::slice::from_ref(&declared), &binding, cancelled)
        .context("installed bytes do not match the lockfile")?
        .and_then(|mut sources| sources.pop())
        .context("verified plugin source is missing")
}

/// Load each pinned plugin whose bytes verify. A failure skips only that plugin and says why.
pub(crate) fn load_verified(cancelled: &AtomicBool) -> Result<Vec<(String, String)>> {
    let entries = pinned()?;
    let Some(store) = store_root() else { return Ok(vec![]) };
    let mut sources = Vec::with_capacity(entries.len());
    for entry in entries {
        match verified_source(&store, entry, cancelled) {
            Ok(source) => sources.push((entry.name.clone(), source)),
            Err(error) => eprintln!("hrns: locked plugin '{}' was NOT loaded: {error}. Check it with `hrns plugin list`; \
                `hrns plugin rollback` or a reinstall repairs it.", entry.name),
        }
    }
    Ok(sources)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn urls_cannot_inject_options_helpers_or_credentials() {
        for good in ["https://example.com/a/b.git", "ssh://git@example.com/a/b.git", "git@example.com:a/b.git",
            "example.com:a/b.git", "file:///tmp/repo"] {
            check_url(good).unwrap();
        }
        for bad in ["--upload-pack=x", "-oProxyCommand=x", "ext::sh -c x", "ext::x", "fd::3", "foo::bar",
            "https://token@example.com/a", "https://u:p@example.com/a", "ssh://u:p@example.com/a", "ssh://-oProxy/a",
            "-host:a", "host:-a", "http://example.com/a", "git://example.com/a", "file://host/a", "/tmp/repo", "./repo",
            "https://example.com", "https://example.com/a?token=x", "https://example.com/a b", "https://example.com/a\nb", ""] {
            assert!(check_url(bad).is_err(), "{bad}");
        }
    }

    #[test]
    fn entry_paths_stay_inside_the_repository() {
        for good in ["plugin.lua", "lua/plugin.lua", ".config/plugin.lua"] { check_entry_path(good).unwrap(); }
        for bad in ["", "/etc/passwd", "../x.lua", "a/../x.lua", "./x.lua", "a/./x.lua", ".git/config", "a/.hrns/x.lua",
            "-x.lua", "a//x.lua", "a/", "a\\x.lua", "a\nb.lua"] {
            assert!(check_entry_path(bad).is_err(), "{bad}");
        }
    }

    #[test]
    fn lockfile_rejects_unknown_fields_and_repeated_names() {
        let row = json!({"name":"a","repository":"file:///r","commit":"a".repeat(40),"entry":"p.lua","sha256":"b".repeat(64)});
        let good = json!({"version":1,"plugins":[row]}).to_string();
        assert_eq!(parse(good.as_bytes()).unwrap().len(), 1);
        let entries = parse(good.as_bytes()).unwrap();
        assert_eq!(parse(render(&entries).unwrap().as_bytes()).unwrap(), entries);
        for bad in [json!({"version":2,"plugins":[]}), json!({"version":1}), json!({"version":1,"plugins":[row,row]}),
            json!({"version":1,"plugins":[{"name":"a"}]})] {
            assert!(parse(bad.to_string().as_bytes()).is_err());
        }
        let mut extra = row.clone(); extra["x"] = json!(1);
        assert!(parse(json!({"version":1,"plugins":[extra]}).to_string().as_bytes()).is_err());
    }
}
