//! `hrns plugin`: trusted store primitives for lua/plugin_manager.lua in its own VM.
//! No user plugin loads here, and nothing else registers these functions. Policy is in the Lua.
use crate::{
    error::{Context, Result},
    plugin_lock::{self, Entry},
};
use mlua::{Lua, LuaOptions, LuaSerdeExt, StdLib};
use serde_json::{Value, json};
use std::{
    cell::{Cell, RefCell},
    ffi::CString,
    fs::{self, File},
    io::{BufRead, IsTerminal, Read, Write},
    os::unix::{
        ffi::{OsStrExt, OsStringExt},
        fs::{DirBuilderExt, OpenOptionsExt},
        process::CommandExt,
    },
    path::{Path, PathBuf},
    process::{Command, Stdio},
    rc::Rc,
    sync::atomic::AtomicBool,
    time::{Duration, Instant, SystemTime, UNIX_EPOCH},
};

const MANIFEST: &str = "hrns-plugin.json";
const MANIFEST_LIMIT: u64 = 4096;
const GIT_OUTPUT_LIMIT: usize = 1024 * 1024;
const GIT_TIMEOUT: Duration = Duration::from_secs(300);
static NOT_CANCELLED: AtomicBool = AtomicBool::new(false);

struct State {
    store: PathBuf,
    works: RefCell<Vec<PathBuf>>,
    error: RefCell<Option<String>>,
    approved: Cell<bool>,
    guard: RefCell<Option<File>>,
}

impl Drop for State {
    fn drop(&mut self) {
        for work in self.works.borrow().iter() { let _ = fs::remove_dir_all(work); }
    }
}

/// Repository text must not rewrite the terminal a person is reviewing it on.
fn printable(text: &str) -> String {
    let mut output = String::with_capacity(text.len());
    for c in text.chars() {
        let hidden = (c.is_control() && c != '\n' && c != '\t')
            || matches!(c, '\u{200e}' | '\u{200f}' | '\u{202a}'..='\u{202e}' | '\u{2066}'..='\u{2069}');
        if hidden { output.push_str(&format!("\\u{{{:x}}}", c as u32)); } else { output.push(c); }
    }
    output
}

struct GitOutput { success: bool, code: Option<i32>, stdout: Vec<u8>, stderr: Vec<u8>, truncated: bool }

fn drain(mut reader: impl Read + Send + 'static) -> std::thread::JoinHandle<(Vec<u8>, bool)> {
    std::thread::spawn(move || {
        let mut bytes = Vec::new();
        let _ = reader.by_ref().take(GIT_OUTPUT_LIMIT as u64 + 1).read_to_end(&mut bytes);
        let truncated = bytes.len() > GIT_OUTPUT_LIMIT;
        bytes.truncate(GIT_OUTPUT_LIMIT);
        let _ = std::io::copy(&mut reader, &mut std::io::sink());
        (bytes, truncated)
    })
}

/// Run git with the machine's credentials, no prompt, no terminal and a deadline.
fn git(cwd: Option<&Path>, args: &[&std::ffi::OsStr]) -> Result<GitOutput> {
    let mut command = Command::new("git");
    command.args(["--no-pager", "--literal-pathspecs", "-c", "protocol.ext.allow=never", "-c", "core.hooksPath=/dev/null",
        "-c", "core.fsmonitor=false", "-c", "submodule.recurse=false"])
        .args(args)
        .env("GIT_TERMINAL_PROMPT", "0").env("GIT_ASKPASS", "false").env_remove("SSH_ASKPASS")
        .stdin(Stdio::null()).stdout(Stdio::piped()).stderr(Stdio::piped());
    for key in ["GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY", "GIT_EXTERNAL_DIFF", "GIT_PAGER", "GIT_CONFIG_PARAMETERS"] {
        command.env_remove(key);
    }
    if let Some(cwd) = cwd { command.current_dir(cwd); }
    // A new session has no controlling terminal, so ssh cannot ask for a passphrase either.
    unsafe { command.pre_exec(|| { if libc::setsid() < 0 { Err(std::io::Error::last_os_error()) } else { Ok(()) } }); }
    let mut child = command.spawn().context("cannot run git")?;
    let stdout = drain(child.stdout.take().context("git stdout")?);
    let stderr = drain(child.stderr.take().context("git stderr")?);
    let deadline = Instant::now() + GIT_TIMEOUT;
    let status = loop {
        if let Some(status) = child.try_wait()? { break status; }
        if Instant::now() > deadline {
            unsafe { libc::kill(-(child.id() as i32), libc::SIGKILL); }
            let _ = child.wait();
            bail!("git exceeded {} seconds", GIT_TIMEOUT.as_secs());
        }
        std::thread::sleep(Duration::from_millis(10));
    };
    let (stdout, truncated) = stdout.join().map_err(|_| crate::err!("git stdout reader failed"))?;
    let (stderr, _) = stderr.join().map_err(|_| crate::err!("git stderr reader failed"))?;
    Ok(GitOutput { success: status.success(), code: status.code(), stdout, stderr, truncated })
}

fn git_ok(cwd: Option<&Path>, what: &str, args: &[&std::ffi::OsStr]) -> Result<Vec<u8>> {
    let output = git(cwd, args)?;
    if !output.success {
        bail!("git {what} failed: {}", printable(String::from_utf8_lossy(&output.stderr).trim()));
    }
    if output.truncated { bail!("git {what} output exceeds its limit"); }
    Ok(output.stdout)
}

fn os(args: &[&str]) -> Vec<std::ffi::OsString> { args.iter().map(Into::into).collect() }
fn run_git(cwd: &Path, what: &str, args: &[&str]) -> Result<Vec<u8>> {
    let args = os(args);
    git_ok(Some(cwd), what, &args.iter().map(|arg| arg.as_os_str()).collect::<Vec<_>>())
}

fn temporary_directory() -> Result<PathBuf> {
    let template = std::env::temp_dir().join("hrns-plugin-XXXXXX");
    let mut bytes = CString::new(template.as_os_str().as_bytes())?.into_bytes_with_nul();
    if unsafe { libc::mkdtemp(bytes.as_mut_ptr().cast()) }.is_null() {
        return Err(std::io::Error::last_os_error().into());
    }
    bytes.pop();
    Ok(PathBuf::from(std::ffi::OsString::from_vec(bytes)))
}

impl State {
    fn work(&self, id: usize) -> Result<PathBuf> {
        self.works.borrow().get(id).cloned().context("unknown repository work area")
    }

    fn clone_repository(&self, url: &str) -> Result<usize> {
        plugin_lock::check_url(url)?;
        let work = temporary_directory()?;
        let id = { let mut works = self.works.borrow_mut(); works.push(work.clone()); works.len() - 1 };
        // No checkout: nothing from the repository reaches the filesystem as a file, link or filter.
        let dir = work.join("repository");
        let args = [std::ffi::OsStr::new("clone"), "--quiet".as_ref(), "--no-checkout".as_ref(), "--single-branch".as_ref(),
            "--no-tags".as_ref(), "--template=".as_ref(), "--".as_ref(), url.as_ref(), dir.as_os_str()];
        git_ok(None, "clone", &args)?;
        Ok(id)
    }

    fn repository(&self, id: usize) -> Result<PathBuf> { Ok(self.work(id)?.join("repository")) }

    fn head(&self, id: usize) -> Result<String> {
        let out = run_git(&self.repository(id)?, "rev-parse", &["rev-parse", "--verify", "HEAD^{commit}"])?;
        let commit = String::from_utf8(out)?.trim().to_owned();
        plugin_lock::check_commit(&commit)?;
        Ok(commit)
    }

    /// Exactly one regular file in the commit's tree: never a link, directory or submodule.
    fn blob(&self, id: usize, commit: &str, path: &str, limit: u64) -> Result<Vec<u8>> {
        plugin_lock::check_commit(commit)?;
        plugin_lock::check_entry_path(path)?;
        let repository = self.repository(id)?;
        let listing = run_git(&repository, "ls-tree", &["ls-tree", "-z", commit, "--", path])?;
        let rows: Vec<_> = listing.split(|byte| *byte == 0).filter(|row| !row.is_empty()).collect();
        let [row] = rows.as_slice() else { bail!("{} is not in commit {commit}", printable(path)); };
        let row = std::str::from_utf8(row).context("repository path is not UTF-8")?;
        let (meta, listed) = row.split_once('\t').context("unexpected git listing")?;
        let fields: Vec<_> = meta.split(' ').collect();
        let [mode, kind, object] = fields.as_slice() else { bail!("unexpected git listing"); };
        if listed != path { bail!("{} is not a single file in commit {commit}", printable(path)); }
        match (*mode, *kind) {
            ("100644" | "100755", "blob") => {},
            ("120000", _) => bail!("{} is a symbolic link; a plugin entry must be a regular file", printable(path)),
            ("040000", _) => bail!("{} is a directory; a plugin must be a single file", printable(path)),
            _ => bail!("{} is not a regular file", printable(path)),
        }
        let size: u64 = String::from_utf8(run_git(&repository, "cat-file", &["cat-file", "-s", object])?)?.trim().parse()?;
        if size > limit { bail!("{} is {size} bytes, over the {limit} byte limit", printable(path)); }
        let bytes = run_git(&repository, "cat-file", &["cat-file", "blob", object])?;
        if bytes.len() as u64 != size { bail!("git returned a different size for {}", printable(path)); }
        Ok(bytes)
    }

    fn manifest_entry(&self, id: usize, commit: &str) -> Result<String> {
        let bytes = self.blob(id, commit, MANIFEST, MANIFEST_LIMIT)
            .map_err(|error| crate::err!("no usable {MANIFEST} ({error}); name the file with --entry FILE"))?;
        let value = crate::json_bounds::parse(&bytes).context("hrns-plugin.json is not valid JSON")?;
        let entry = value.as_object().filter(|row| row.len() == 1).and_then(|row| row.get("entry")).and_then(Value::as_str)
            .context("hrns-plugin.json must be {\"entry\":\"FILE\"}; only single-file plugins are supported")?;
        plugin_lock::check_entry_path(entry)?;
        Ok(entry.to_owned())
    }

    /// The entry text, checked to be a compilable text chunk. It is not executed here.
    fn read_entry(&self, id: usize, commit: &str, path: &str) -> Result<String> {
        let source = String::from_utf8(self.blob(id, commit, path, plugin_lock::PLUGIN_LIMIT)?)
            .context("plugin entry is not UTF-8 text")?;
        Lua::new().load(&source).set_mode(mlua::chunk::ChunkMode::Text).into_function()
            .map_err(|error| crate::err!("plugin entry is not valid Lua: {}", printable(&error.to_string())))?;
        Ok(source)
    }

    fn receipt_path(&self, name: &str, commit: &str) -> PathBuf {
        self.store.join(name).join(format!("{commit}.receipt.json"))
    }

    /// Keep this commit under `<store>/<name>/<commit>/`. An existing copy must already match.
    fn put(&self, entry: &Entry, source: &str) -> Result<()> {
        self.held()?;
        let root = self.store.join(&entry.name);
        private_directories(&root)?;
        let final_dir = root.join(&entry.commit);
        if final_dir.exists() {
            plugin_lock::verified_source(&self.store, entry, &NOT_CANCELLED)
                .map_err(|error| crate::err!("retained copy of {} is unusable: {error}", entry.commit))?;
        } else {
            let staging = root.join(format!(".staging-{}-{}", entry.commit, std::process::id()));
            let _ = fs::remove_dir_all(&staging);
            let target = staging.join(&entry.entry);
            private_directories(target.parent().context("entry has no parent")?)?;
            write_private(&target, source.as_bytes())?;
            fs::rename(&staging, &final_dir).context("cannot publish the plugin store directory")?;
            File::open(&root)?.sync_all()?;
        }
        let receipt = self.receipt_path(&entry.name, &entry.commit);
        if !receipt.exists() {
            let installed = SystemTime::now().duration_since(UNIX_EPOCH)?.as_millis() as u64;
            let mut row = entry.to_json();
            row["installed_ms"] = json!(installed);
            write_atomically(&receipt, serde_json::to_string_pretty(&row)?.as_bytes())?;
        }
        Ok(())
    }

    /// Retained versions of one plugin, oldest first. A bad receipt is reported, not trusted.
    fn receipts(&self, name: &str) -> Result<Vec<Value>> {
        plugin_lock::check_name(name)?;
        let directory = self.store.join(name);
        let mut rows = Vec::new();
        let listing = match fs::read_dir(&directory) {
            Ok(listing) => listing,
            Err(error) if error.kind() == std::io::ErrorKind::NotFound => return Ok(rows),
            Err(error) => return Err(error.into()),
        };
        for item in listing.take(4096) {
            let path = item?.path();
            if !path.file_name().and_then(|v| v.to_str()).is_some_and(|v| v.ends_with(".receipt.json")) { continue; }
            let mut bytes = Vec::new();
            File::open(&path)?.take(16 * 1024).read_to_end(&mut bytes)?;
            let mut row = crate::json_bounds::parse(&bytes).map_err(|error| crate::err!("bad receipt {}: {error}", path.display()))?;
            let installed = row.as_object_mut().and_then(|v| v.remove("installed_ms")).and_then(|v| v.as_u64())
                .context("receipt has no installed_ms")?;
            let entry = Entry::from_json(&row)?;
            if entry.name != name { bail!("receipt {} names another plugin", path.display()); }
            let mut row = entry.to_json();
            row["installed_ms"] = json!(installed);
            rows.push(row);
        }
        rows.sort_by_key(|row| (row["installed_ms"].as_u64(), row["commit"].as_str().map(str::to_owned)));
        Ok(rows)
    }

    fn begin(&self) -> Result<()> {
        private_directories(&self.store)?;
        let file = fs::OpenOptions::new().create(true).truncate(false).write(true).mode(0o600)
            .custom_flags(libc::O_NOFOLLOW).open(self.store.join(".manager.lock"))?;
        if file.try_lock().is_err() { bail!("another hrns plugin command is running"); }
        *self.guard.borrow_mut() = Some(file);
        Ok(())
    }

    fn held(&self) -> Result<()> {
        if self.guard.borrow().is_none() { bail!("store changes require the manager lock"); }
        Ok(())
    }

    /// New names are an explicit install. Changing or dropping an entry needs a person's yes.
    fn write_lock(&self, rows: Value) -> Result<()> {
        self.held()?;
        // An emptied Lua table has no array shape left to serialize.
        let none = Vec::new();
        let rows = if rows.as_object().is_some_and(|row| row.is_empty()) { &none } else { rows.as_array().context("plugin rows must be an array")? };
        let entries = rows.iter()
            .map(Entry::from_json).collect::<Result<Vec<_>>>()?;
        let path = plugin_lock::lock_path(&self.store);
        let current = plugin_lock::read(&path)?;
        if current.iter().any(|old| !entries.contains(old)) && !self.approved.replace(false) {
            bail!("changing an installed plugin requires a person's confirmation");
        }
        let text = plugin_lock::render(&entries)?;
        plugin_lock::parse(text.as_bytes())?;
        write_atomically(&path, text.as_bytes())
    }

    /// A person at a terminal, no flag, no pipe. Without one this refuses instead of applying.
    fn confirm(&self, question: &str) -> Result<bool> {
        self.approved.set(false);
        if !std::io::stdin().is_terminal() || !std::io::stdout().is_terminal() {
            bail!("refused: this needs a person at an interactive terminal; nothing was changed");
        }
        let mut stdout = std::io::stdout();
        write!(stdout, "{} Type yes to continue: ", printable(question))?;
        stdout.flush()?;
        let mut answer = String::new();
        std::io::stdin().lock().take(64).read_line(&mut answer)?;
        let approved = answer.trim() == "yes";
        self.approved.set(approved);
        Ok(approved)
    }

    fn compare_files(&self, old: &Entry, new: &Entry) -> Result<String> {
        let path = |entry: &Entry| self.store.join(&entry.name).join(&entry.commit).join(&entry.entry);
        let (old, new) = (path(old), path(new));
        let args = [std::ffi::OsStr::new("diff"), "--no-index".as_ref(), "--no-color".as_ref(), "--no-ext-diff".as_ref(),
            "--no-textconv".as_ref(), "--".as_ref(), old.as_os_str(), new.as_os_str()];
        let output = git(None, &args)?;
        if !output.success && output.code != Some(1) {
            bail!("git diff failed: {}", printable(String::from_utf8_lossy(&output.stderr).trim()));
        }
        Ok(diff_text(output))
    }

    fn compare_commits(&self, id: usize, old: &str, new: &str, path: &str) -> Result<String> {
        plugin_lock::check_commit(old)?;
        plugin_lock::check_commit(new)?;
        plugin_lock::check_entry_path(path)?;
        let repository = self.repository(id)?;
        let args = os(&["diff", "--no-color", "--no-ext-diff", "--no-textconv", old, new, "--", path]);
        let output = git(Some(&repository), &args.iter().map(|arg| arg.as_os_str()).collect::<Vec<_>>())?;
        if !output.success { bail!("git diff failed: {}", printable(String::from_utf8_lossy(&output.stderr).trim())); }
        Ok(diff_text(output))
    }
}

fn diff_text(output: GitOutput) -> String {
    let mut text = String::from_utf8_lossy(&output.stdout).into_owned();
    if output.truncated { text.push_str("\n[diff truncated: it exceeds 1 MiB. Review the repository before approving.]\n"); }
    text
}

fn private_directories(path: &Path) -> Result<()> {
    fs::DirBuilder::new().recursive(true).mode(0o700).create(path)?;
    Ok(())
}

fn write_private(path: &Path, bytes: &[u8]) -> Result<()> {
    let mut file = fs::OpenOptions::new().create_new(true).write(true).mode(0o600).open(path)?;
    file.write_all(bytes)?;
    file.sync_all()?;
    Ok(())
}

/// Temporary file, fsync, rename, directory fsync: a crash leaves the old or the new file.
fn write_atomically(path: &Path, bytes: &[u8]) -> Result<()> {
    let parent = path.parent().context("file has no parent")?;
    let leaf = path.file_name().context("file has no name")?.to_string_lossy().into_owned();
    let temporary = parent.join(format!(".{leaf}.{}", std::process::id()));
    let _ = fs::remove_file(&temporary);
    write_private(&temporary, bytes)?;
    if let Err(error) = fs::rename(&temporary, path) {
        let _ = fs::remove_file(&temporary);
        return Err(error.into());
    }
    File::open(parent)?.sync_all()?;
    Ok(())
}

fn register(lua: &Lua, state: &Rc<State>) -> Result<()> {
    let api = lua.create_table()?;
    macro_rules! primitive {
        ($name:literal, |$s:ident, $lua:ident, $args:tt : $ty:ty| $body:expr) => {{
            let $s = state.clone();
            api.set($name, lua.create_function(move |$lua, $args: $ty| {
                let result: Result<_> = (|| $body)();
                result.map_err(|error| {
                    let text = error.to_string();
                    *$s.error.borrow_mut() = Some(text.clone());
                    mlua::Error::RuntimeError(text)
                })
            })?)?;
        }};
    }
    primitive!("fail", |s, _l, message: String| { let _ = &s; if true { bail!("{}", printable(&message)); } Ok(()) });
    primitive!("take_error", |s, _l, _a: ()| Ok(s.error.borrow_mut().take()));
    primitive!("out", |s, _l, text: mlua::LuaString| {
        let _ = &s;
        let mut stdout = std::io::stdout();
        stdout.write_all(printable(&text.to_string_lossy()).as_bytes())?;
        stdout.write_all(b"\n")?;
        stdout.flush()?;
        Ok(())
    });
    primitive!("check_name", |s, _l, name: String| { let _ = &s; plugin_lock::check_name(&name) });
    primitive!("check_entry", |s, _l, path: String| { let _ = &s; plugin_lock::check_entry_path(&path) });
    primitive!("begin", |s, _l, _a: ()| s.begin());
    primitive!("read_lock", |s, l, _a: ()| {
        let rows: Vec<_> = plugin_lock::read(&plugin_lock::lock_path(&s.store))?.iter().map(Entry::to_json).collect();
        Ok(l.to_value(&rows)?)
    });
    primitive!("write_lock", |s, l, rows: mlua::Value| { s.write_lock(l.from_value(rows)?) });
    primitive!("clone", |s, _l, url: String| s.clone_repository(&url));
    primitive!("head", |s, _l, id: usize| s.head(id));
    primitive!("manifest_entry", |s, _l, (id, commit): (usize, String)| s.manifest_entry(id, &commit));
    primitive!("read_entry", |s, _l, (id, commit, path): (usize, String, String)| s.read_entry(id, &commit, &path));
    primitive!("has_commit", |s, _l, (id, commit): (usize, String)| {
        plugin_lock::check_commit(&commit)?;
        let target = format!("{commit}^{{commit}}");
        Ok(run_git(&s.repository(id)?, "cat-file", &["cat-file", "-e", &target]).is_ok())
    });
    primitive!("is_ancestor", |s, _l, (id, old, new): (usize, String, String)| {
        plugin_lock::check_commit(&old)?;
        plugin_lock::check_commit(&new)?;
        Ok(run_git(&s.repository(id)?, "merge-base", &["merge-base", "--is-ancestor", &old, &new]).is_ok())
    });
    primitive!("log", |s, _l, (id, old, new): (usize, String, String)| {
        plugin_lock::check_commit(&old)?;
        plugin_lock::check_commit(&new)?;
        let range = format!("{old}..{new}");
        let bytes = run_git(&s.repository(id)?, "log", &["log", "--no-color", "--max-count=200", "--format=%h %s", &range, "--"])?;
        Ok(String::from_utf8_lossy(&bytes).into_owned())
    });
    primitive!("log_head", |s, _l, (id, new): (usize, String)| {
        plugin_lock::check_commit(&new)?;
        let bytes = run_git(&s.repository(id)?, "log", &["log", "--no-color", "--max-count=20", "--format=%h %s", &new, "--"])?;
        Ok(String::from_utf8_lossy(&bytes).into_owned())
    });
    primitive!("diff", |s, _l, (id, old, new, path): (usize, String, String, String)| s.compare_commits(id, &old, &new, &path));
    primitive!("diff_retained", |s, l, (old, new): (mlua::Value, mlua::Value)| {
        let old = Entry::from_json(&l.from_value(old)?)?;
        let new = Entry::from_json(&l.from_value(new)?)?;
        s.compare_files(&old, &new)
    });
    primitive!("put", |s, l, (row, source): (mlua::Value, String)| {
        let mut row: Value = l.from_value(row)?;
        use sha2::Digest;
        row["sha256"] = json!(format!("{:x}", sha2::Sha256::digest(source.as_bytes())));
        let entry = Entry::from_json(&row)?;
        s.put(&entry, &source)?;
        Ok(l.to_value(&entry.to_json())?)
    });
    primitive!("verify", |s, l, row: mlua::Value| {
        let entry = Entry::from_json(&l.from_value(row)?)?;
        Ok(match plugin_lock::verified_source(&s.store, &entry, &NOT_CANCELLED) {
            Ok(source) => (true, Some(source), None),
            Err(error) => (false, None, Some(error.to_string())),
        })
    });
    primitive!("receipts", |s, l, name: String| Ok(l.to_value(&s.receipts(&name)?)?));
    primitive!("confirm", |s, _l, question: String| s.confirm(&question));
    lua.globals().set("store", api)?;
    Ok(())
}

pub(crate) fn run(args: Vec<String>) -> Result<()> {
    let store = plugin_lock::store_root().context("hrns plugin requires an absolute HOME")?;
    // The base library has loaders; the manager is embedded text and does not need them.
    let lua = Lua::new_with(StdLib::TABLE | StdLib::STRING | StdLib::MATH | StdLib::UTF8, LuaOptions::default())?;
    lua.set_memory_limit(64 * 1024 * 1024)?;
    for name in ["load", "loadfile", "dofile", "require", "print", "collectgarbage"] {
        lua.globals().set(name, mlua::Value::Nil)?;
    }
    let state = Rc::new(State { store, works: RefCell::default(), error: RefCell::default(),
        approved: Cell::new(false), guard: RefCell::default() });
    register(&lua, &state)?;
    lua.load(include_str!("../lua/plugin_manager.lua")).set_name("plugin_manager")
        .set_mode(mlua::chunk::ChunkMode::Text).exec()?;
    let main: mlua::Function = lua.globals().get("main")?;
    match main.call::<()>(lua.to_value(&args)?) {
        Ok(()) => Ok(()),
        Err(error) => match state.error.borrow_mut().take() {
            Some(message) => bail!("{message}"),
            None => Err(error.into()),
        },
    }
}
