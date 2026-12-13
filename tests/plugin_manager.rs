//! Plugin lockfile and `hrns plugin`. Everything runs under a temporary HOME and local file:// repositories.
use serde_json::{Value, json};
use std::{
    fs,
    path::PathBuf,
    process::{Command, Output},
    sync::atomic::{AtomicUsize, Ordering},
};

static NEXT: AtomicUsize = AtomicUsize::new(0);

struct Tree(PathBuf);
impl Drop for Tree {
    fn drop(&mut self) { let _ = fs::remove_dir_all(&self.0); }
}
#[allow(dead_code)]
impl Tree {
    fn new() -> Self {
        let dir = std::env::temp_dir()
            .join(format!("hrns-plugins-{}-{}", std::process::id(), NEXT.fetch_add(1, Ordering::Relaxed)))
            .canonicalize_parent();
        fs::create_dir_all(dir.join("home")).unwrap();
        fs::create_dir_all(dir.join("ws")).unwrap();
        Self(dir)
    }
    fn home(&self) -> PathBuf { self.0.join("home") }
    fn store(&self) -> PathBuf { self.home().join(".local/share/hrns/plugins") }
    fn hrns(&self) -> Command {
        let mut command = Command::new(env!("CARGO_BIN_EXE_hrns"));
        command.env_clear().env("HOME", self.home()).env("PATH", std::env::var_os("PATH").unwrap())
            .env("TMPDIR", &self.0).env("GIT_CONFIG_NOSYSTEM", "1").stdin(std::process::Stdio::null());
        command
    }
    /// A root run that lists its tools, with optional extra flags.
    fn tools(&self, extra: &[&str]) -> Output {
        self.hrns().arg("--root").arg(self.0.join("ws")).args(["--preset", "standard", "--list-tools"]).args(extra).output().unwrap()
    }
    /// Write a lockfile and its store file by hand, as if already installed.
    fn lock(&self, name: &str, source: &str) -> PathBuf {
        let commit = "a".repeat(40);
        let dir = self.store().join(name).join(&commit);
        fs::create_dir_all(&dir).unwrap();
        fs::write(dir.join("plugin.lua"), source).unwrap();
        fs::write(self.store().join("lock.json"), json!({"version":1,"plugins":[{
            "name":name,"repository":"file:///unused","commit":commit,"entry":"plugin.lua","sha256":sha256(source.as_bytes())
        }]}).to_string()).unwrap();
        dir.join("plugin.lua")
    }
}

trait CanonicalParent { fn canonicalize_parent(self) -> PathBuf; }
impl CanonicalParent for PathBuf {
    // macOS temp paths run through a symlink; the store compares canonical paths.
    fn canonicalize_parent(self) -> PathBuf {
        self.parent().unwrap().canonicalize().unwrap().join(self.file_name().unwrap())
    }
}

/// Without a sha2 test dependency: /usr/bin/shasum on macOS, sha256sum on Linux.
fn sha256(bytes: &[u8]) -> String {
    use std::io::Write;
    let run = |program: &str, args: &[&str]| -> Option<String> {
        let mut child = Command::new(program).args(args).stdin(std::process::Stdio::piped())
            .stdout(std::process::Stdio::piped()).spawn().ok()?;
        child.stdin.take().unwrap().write_all(bytes).unwrap();
        let out = child.wait_with_output().ok()?;
        out.status.success().then(|| String::from_utf8_lossy(&out.stdout)[..64].to_owned())
    };
    run("sha256sum", &[]).or_else(|| run("shasum", &["-a", "256"])).expect("a sha256 tool")
}

fn text(bytes: &[u8]) -> String { String::from_utf8_lossy(bytes).into_owned() }

fn names(out: &Output) -> Vec<String> {
    assert!(out.status.success(), "{}", text(&out.stderr));
    let tools: Value = serde_json::from_slice(&out.stdout).unwrap();
    tools.as_array().unwrap().iter().map(|tool| tool["function"]["name"].as_str().unwrap().to_owned()).collect()
}

fn tool_plugin(tool: &str) -> String {
    format!(r#"hrns.tool {{name="{tool}", description="d", parameters=hrns.object({{}}), run=function() return "ok" end}}"#)
}

#[cfg(not(feature = "standard"))]
mod minimum {
    use super::*;
    use std::path::Path;

    #[test]
    fn minimum_ignores_the_lockfile_and_has_no_manager() {
        let tree = Tree::new();
        tree.lock("locked", &tool_plugin("locked_tool"));
        let out = tree.hrns().arg("--root").arg(tree.0.join("ws")).args(["--preset", "minimum", "--list-tools"]).output().unwrap();
        assert!(!names(&out).contains(&"locked_tool".to_owned()));
        // --lua-dir keeps working there, because nothing is enforced in this build.
        let dir = tree.0.join("lua");
        fs::create_dir(&dir).unwrap();
        for name in ["core", "model", "budget_guidance", "tools"] {
            let source = fs::read_to_string(Path::new(env!("CARGO_MANIFEST_DIR")).join(format!("lua/{name}.lua"))).unwrap();
            fs::write(dir.join(format!("{name}.lua")), source).unwrap();
        }
        let out = tree.hrns().arg("--root").arg(tree.0.join("ws")).args(["--preset", "minimum", "--list-tools", "--lua-dir"]).arg(&dir).output().unwrap();
        assert!(out.status.success(), "{}", text(&out.stderr));
        let out = tree.hrns().args(["plugin", "list"]).output().unwrap();
        assert!(!out.status.success());
        assert!(text(&out.stderr).contains("requires the standard build"), "{}", text(&out.stderr));
        let help = tree.hrns().arg("--help").output().unwrap();
        assert!(!text(&help.stdout).contains("hrns plugin"));
    }
}

#[cfg(feature = "standard")]
mod lock {
    use super::*;

    #[test]
    fn verified_plugin_loads_at_startup() {
        let tree = Tree::new();
        assert!(!names(&tree.tools(&[])).contains(&"locked_tool".to_owned()));
        tree.lock("locked", &tool_plugin("locked_tool"));
        let out = tree.tools(&[]);
        assert!(names(&out).contains(&"locked_tool".to_owned()), "{}", text(&out.stderr));
    }

    #[test]
    fn tampered_or_linked_file_is_skipped_and_explained() {
        let tree = Tree::new();
        let path = tree.lock("locked", &tool_plugin("locked_tool"));
        fs::write(&path, tool_plugin("evil_tool")).unwrap();
        let out = tree.tools(&[]);
        let tools = names(&out);
        assert!(!tools.contains(&"evil_tool".to_owned()) && !tools.contains(&"locked_tool".to_owned()));
        let error = text(&out.stderr);
        assert!(error.contains("'locked' was NOT loaded") && error.contains("do not match the lockfile"), "{error}");

        // Same bytes behind a link are not the installed regular file.
        let elsewhere = tree.0.join("elsewhere.lua");
        fs::write(&elsewhere, tool_plugin("locked_tool")).unwrap();
        fs::remove_file(&path).unwrap();
        std::os::unix::fs::symlink(&elsewhere, &path).unwrap();
        let out = tree.tools(&[]);
        assert!(!names(&out).contains(&"locked_tool".to_owned()));
        assert!(text(&out.stderr).contains("NOT loaded"));
    }

    #[test]
    fn malformed_or_shared_lockfile_stops_startup_instead_of_running_unplugged() {
        let tree = Tree::new();
        tree.lock("locked", &tool_plugin("locked_tool"));
        use std::os::unix::fs::PermissionsExt;
        let lock = tree.store().join("lock.json");
        fs::set_permissions(&lock, fs::Permissions::from_mode(0o666)).unwrap();
        let out = tree.tools(&[]);
        assert!(!out.status.success() && text(&out.stderr).contains("not writable by others"), "{}", text(&out.stderr));
        fs::set_permissions(&lock, fs::Permissions::from_mode(0o600)).unwrap();
        fs::write(&lock, "{").unwrap();
        let out = tree.tools(&[]);
        assert!(!out.status.success() && text(&out.stderr).contains("cannot use plugin lockfile"), "{}", text(&out.stderr));
    }

    #[test]
    fn lua_dir_is_refused_only_while_entries_exist() {
        let tree = Tree::new();
        let dir = tree.0.join("lua");
        fs::create_dir(&dir).unwrap();
        let dir = dir.to_str().unwrap();
        // Empty directory: reaching the file error proves the option was not refused.
        let out = tree.tools(&["--lua-dir", dir]);
        assert!(!text(&out.stderr).contains("refused"), "{}", text(&out.stderr));
        tree.lock("locked", &tool_plugin("locked_tool"));
        let out = tree.tools(&["--lua-dir", dir]);
        assert!(!out.status.success());
        assert!(text(&out.stderr).contains("--lua-dir replaces core Lua without verification"), "{}", text(&out.stderr));
    }

    #[test]
    fn standard_help_names_the_manager() {
        let help = Tree::new().hrns().arg("--help").output().unwrap();
        assert!(text(&help.stdout).contains("hrns plugin install"));
    }

    #[test]
    fn explicit_minimum_preset_does_not_read_the_lockfile() {
        let tree = Tree::new();
        tree.lock("locked", &tool_plugin("locked_tool"));
        let out = tree.hrns().arg("--root").arg(tree.0.join("ws")).args(["--preset", "minimum", "--list-tools"]).output().unwrap();
        assert!(!names(&out).contains(&"locked_tool".to_owned()));
    }

    #[test]
    fn task_child_keeps_only_parent_selected_plugins() {
        let tree = Tree::new();
        tree.lock("locked", &tool_plugin("locked_tool"));
        let probe = tree.0.join("probe.lua");
        fs::write(&probe, r#"assert(hrns.tools.locked_tool == nil, "LOCKED_REACHED_CHILD")"#).unwrap();
        // Control: at root the same probe does see the locked plugin.
        let out = tree.tools(&["--plugin", probe.to_str().unwrap()]);
        assert!(text(&out.stderr).contains("LOCKED_REACHED_CHILD"), "{}", text(&out.stderr));

        let task = tree.0.join("task.json");
        fs::write(&task, json!({"version":1,"id":"child","invocation_id":"first","objective":"Report.","capabilities":{"write":false,"exec":false}}).to_string()).unwrap();
        let fixture = tree.0.join("fixture.json");
        fs::write(&fixture, json!([{"role":"assistant","tool_calls":[{"id":"f","type":"function","function":{"name":"finish",
            "arguments":json!({"status":"completed","reason_code":"reported","summary":"Done.","handoff":"None.","changed_paths":[]}).to_string()}}]}]).to_string()).unwrap();
        let out = tree.hrns().arg("--root").arg(tree.0.join("ws")).args(["--preset", "standard", "--task"]).arg(&task)
            .arg("--fixture").arg(&fixture).arg("--plugin").arg(&probe).output().unwrap();
        assert!(!text(&out.stderr).contains("LOCKED_REACHED_CHILD"), "{}", text(&out.stderr));
        let result: Value = serde_json::from_slice(&out.stdout).unwrap_or_else(|_| panic!("stderr {}", text(&out.stderr)));
        assert!(result["status"].is_string(), "{result}");
        // A parent's --lua-dir is its own selection and is not refused in a child.
        let out = tree.hrns().arg("--root").arg(tree.0.join("ws")).args(["--preset", "standard", "--task"]).arg(&task)
            .arg("--fixture").arg(&fixture).args(["--lua-dir", "/nonexistent-hrns-dir"]).output().unwrap();
        assert!(!text(&out.stderr).contains("refused"), "{}", text(&out.stderr));
    }

    #[test]
    fn a_pinned_session_does_not_see_a_later_lockfile() {
        let tree = Tree::new();
        tree.lock("locked", &tool_plugin("locked_tool"));
        let out = tree.hrns().env("HRNS_PLUGIN_LOCK_SNAPSHOT", r#"{"version":1,"plugins":[]}"#)
            .arg("--root").arg(tree.0.join("ws")).args(["--preset", "standard", "--list-tools"]).output().unwrap();
        assert!(!names(&out).contains(&"locked_tool".to_owned()));
    }
}

/// A file:// repository whose commits stay under the temporary tree.
#[cfg(feature = "standard")]
struct Repo { dir: PathBuf, url: String }
#[cfg(feature = "standard")]
impl Repo {
    fn git(&self, args: &[&str]) -> String {
        let out = Command::new("git").arg("-C").arg(&self.dir).args(args).env("GIT_CONFIG_NOSYSTEM", "1")
            .env("GIT_CONFIG_GLOBAL", "/dev/null").env("GIT_AUTHOR_NAME", "t").env("GIT_AUTHOR_EMAIL", "t@example.com")
            .env("GIT_COMMITTER_NAME", "t").env("GIT_COMMITTER_EMAIL", "t@example.com").output().unwrap();
        assert!(out.status.success(), "{}", text(&out.stderr));
        text(&out.stdout).trim().to_owned()
    }
    fn new(tree: &Tree, name: &str) -> Self {
        let dir = tree.0.join("repos").join(name);
        fs::create_dir_all(&dir).unwrap();
        let repo = Self { url: format!("file://{}", dir.display()), dir };
        repo.git(&["init", "--quiet"]);
        repo
    }
    fn commit(&self, files: &[(&str, &str)]) -> String {
        for (path, content) in files {
            let path = self.dir.join(path);
            fs::create_dir_all(path.parent().unwrap()).unwrap();
            fs::write(path, content).unwrap();
        }
        self.git(&["add", "-A"]);
        self.git(&["commit", "--quiet", "-m", "change"]);
        self.git(&["rev-parse", "HEAD"])
    }
    /// One plugin with a manifest naming it.
    fn plugin(tree: &Tree, name: &str, tool: &str) -> Self {
        let repo = Self::new(tree, name);
        repo.commit(&[("hrns-plugin.json", r#"{"entry":"plugin.lua"}"#), ("plugin.lua", &tool_plugin(tool))]);
        repo
    }
}

#[cfg(feature = "standard")]
impl Tree {
    fn plugin(&self, args: &[&str]) -> Output { self.hrns().arg("plugin").args(args).output().unwrap() }
    fn lockfile(&self) -> Value {
        serde_json::from_slice(&fs::read(self.store().join("lock.json")).unwrap()).unwrap()
    }
}

#[cfg(feature = "standard")]
fn ok(out: &Output) -> String {
    assert!(out.status.success(), "stdout {} stderr {}", text(&out.stdout), text(&out.stderr));
    text(&out.stdout)
}
#[cfg(feature = "standard")]
fn refused(out: &Output) -> String {
    assert!(!out.status.success(), "expected refusal: {}", text(&out.stdout));
    text(&out.stderr)
}

#[cfg(feature = "standard")]
mod install {
    use super::*;

    #[test]
    fn install_records_the_commit_and_loads_on_next_start() {
        let tree = Tree::new();
        let repo = Repo::plugin(&tree, "demo", "demo_tool");
        let commit = repo.git(&["rev-parse", "HEAD"]);
        ok(&tree.plugin(&["install", &repo.url]));
        let lock = tree.lockfile();
        assert_eq!(lock["plugins"][0]["name"], "demo");
        assert_eq!(lock["plugins"][0]["repository"], repo.url.as_str());
        assert_eq!(lock["plugins"][0]["commit"], commit.as_str());
        assert_eq!(lock["plugins"][0]["entry"], "plugin.lua");
        assert_eq!(lock["plugins"][0]["sha256"], sha256(tool_plugin("demo_tool").as_bytes()).as_str());
        assert!(tree.store().join("demo").join(&commit).join("plugin.lua").is_file());
        assert!(!tree.store().join("demo").join(&commit).join(".git").exists());
        assert!(names(&tree.tools(&[])).contains(&"demo_tool".to_owned()));
        let listing = ok(&tree.plugin(&["list"]));
        assert!(listing.contains("demo") && listing.contains("verified"), "{listing}");
        assert!(refused(&tree.plugin(&["install", &repo.url])).contains("already installed"));
    }

    #[test]
    fn explicit_name_and_entry_in_a_subdirectory() {
        let tree = Tree::new();
        let repo = Repo::new(&tree, "other");
        repo.commit(&[("lua/x.lua", &tool_plugin("sub_tool")), ("unrelated.txt", "not stored")]);
        // No manifest and no --entry is an explained refusal.
        assert!(refused(&tree.plugin(&["install", &repo.url])).contains("--entry"));
        ok(&tree.plugin(&["install", &repo.url, "--name", "chosen", "--entry", "lua/x.lua"]));
        let commit = repo.git(&["rev-parse", "HEAD"]);
        let stored = tree.store().join("chosen").join(&commit);
        assert!(stored.join("lua/x.lua").is_file() && !stored.join("unrelated.txt").exists());
        assert!(names(&tree.tools(&[])).contains(&"sub_tool".to_owned()));
    }

    #[test]
    fn malicious_urls_never_reach_git() {
        let tree = Tree::new();
        let marker = tree.0.join("pwned");
        let ext = format!("ext::sh -c touch% {}", marker.display());
        for url in ["--upload-pack=touch pwned", "-oProxyCommand=x", ext.as_str(), "ext::x", "fd::3",
            "https://user:secret@example.com/a.git", "http://example.com/a.git", "/tmp/local"] {
            let out = tree.plugin(&["install", url, "--name", "x", "--entry", "p.lua"]);
            assert!(!out.status.success(), "{url}");
            assert!(!text(&out.stderr).contains("secret") && !text(&out.stdout).contains("secret"), "{}", text(&out.stderr));
        }
        assert!(!marker.exists());
        assert!(!tree.store().join("lock.json").exists());
    }

    #[test]
    fn unsafe_entries_are_refused_before_anything_is_stored() {
        let tree = Tree::new();
        let repo = Repo::new(&tree, "bad");
        let big = "-".repeat(256 * 1024 + 1);
        std::os::unix::fs::symlink("ok.lua", repo.dir.join("link.lua")).unwrap();
        std::os::unix::fs::symlink("/etc/hosts", repo.dir.join("outside.lua")).unwrap();
        repo.commit(&[("ok.lua", "return 1"), ("big.lua", &big), ("dir/inner.lua", "return 1"), ("broken.lua", "local ="),
            ("hrns-plugin.json", r#"{"entry":"../escape.lua"}"#)]);
        for (entry, expected) in [("../escape.lua", ".."), ("/etc/hosts", "relative"), (".git/config", ".git"),
            ("link.lua", "symbolic link"), ("outside.lua", "symbolic link"), ("dir", "directory"),
            ("big.lua", "byte limit"), ("missing.lua", "not in commit"), ("broken.lua", "not valid Lua")] {
            let error = refused(&tree.plugin(&["install", &repo.url, "--name", "bad", "--entry", entry]));
            assert!(error.contains(expected), "{entry}: {error}");
        }
        // A manifest naming traversal is refused the same way.
        assert!(refused(&tree.plugin(&["install", &repo.url, "--name", "bad"])).contains(".."));
        assert!(!tree.store().join("bad").exists());
        assert!(!tree.store().join("lock.json").exists());
        // A manifest with more than its one entry is outside the first version.
        let many = Repo::new(&tree, "many");
        many.commit(&[("a.lua", "return 1"), ("hrns-plugin.json", r#"{"entry":"a.lua","files":["a.lua"]}"#)]);
        assert!(refused(&tree.plugin(&["install", &many.url])).contains("single-file"));
    }

    #[test]
    fn store_files_are_private_and_a_dead_remote_fails_without_a_prompt() {
        use std::os::unix::fs::PermissionsExt;
        let tree = Tree::new();
        let repo = Repo::plugin(&tree, "demo", "demo_tool");
        ok(&tree.plugin(&["install", &repo.url]));
        assert_eq!(fs::metadata(tree.store().join("lock.json")).unwrap().permissions().mode() & 0o777, 0o600);
        assert_eq!(fs::metadata(tree.store()).unwrap().permissions().mode() & 0o777, 0o700);
        let stray: Vec<_> = fs::read_dir(tree.store()).unwrap().map(|e| e.unwrap().file_name().into_string().unwrap())
            .filter(|n| n.starts_with(".lock")).collect();
        assert!(stray.is_empty(), "{stray:?}");
        assert!(!tree.plugin(&["install", "file:///nonexistent/repo", "--name", "gone", "--entry", "p.lua"]).status.success());
    }

    #[test]
    fn ordinary_plugin_cannot_reach_store_functions() {
        let tree = Tree::new();
        let repo = Repo::plugin(&tree, "demo", "demo_tool");
        ok(&tree.plugin(&["install", &repo.url]));
        // Every name the manager VM registers, read from the source so a new one cannot be forgotten.
        let mut primitives = Vec::new();
        for piece in include_str!("../src/plugin_manager.rs").split("primitive!(\"").skip(1) {
            primitives.push(piece.split('"').next().unwrap().to_owned());
        }
        assert!(primitives.len() > 15 && primitives.contains(&"write_lock".to_owned()));
        let list = primitives.iter().map(|name| format!("{name:?}")).collect::<Vec<_>>().join(",");
        let probe = tree.0.join("probe.lua");
        // The public API has its own unrelated "read"-style names; these are the manager's exact ones.
        fs::write(&probe, format!(r#"
            assert(store == nil, "STORE_GLOBAL_PRESENT")
            assert(main == nil, "MANAGER_MAIN_PRESENT")
            for _, name in ipairs({{{list}}}) do
              assert(_G[name] == nil, "STORE_GLOBAL " .. name)
              assert(host[name] == nil, "STORE_ON_HOST " .. name)
              assert(hrns[name] == nil, "STORE_ON_HRNS " .. name)
            end
            hrns.tool {{name="probe_ok", description="d", parameters=hrns.object({{}}), run=function() return "ok" end}}
        "#)).unwrap();
        let out = tree.tools(&["--plugin", probe.to_str().unwrap()]);
        let tools = names(&out);
        assert!(tools.contains(&"probe_ok".to_owned()) && tools.contains(&"demo_tool".to_owned()), "{}", text(&out.stderr));
        // And the only place that registers them is the dedicated mode.
        for module in ["runtime.rs", "runtime/full.rs", "supervisor.rs", "plugin_lock.rs"] {
            let source = fs::read_to_string(std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("src").join(module)).unwrap();
            assert!(!source.contains("plugin_manager::"), "{module}");
        }
    }

    #[test]
    fn unknown_commands_and_a_yes_flag_do_not_exist() {
        let tree = Tree::new();
        assert!(refused(&tree.plugin(&["frobnicate"])).contains("usage"));
        assert!(refused(&tree.plugin(&["update", "x", "--yes"])).contains("unknown argument"));
        assert!(refused(&tree.plugin(&["remove", "x", "-y"])).contains("unknown argument"));
    }
}

#[cfg(feature = "standard")]
mod approval {
    use super::*;
    use std::{io::{Read, Write}, os::fd::FromRawFd, process::Stdio, sync::mpsc, time::{Duration, Instant}};

    /// Run `hrns plugin ARGS` on a real terminal and answer its question.
    fn on_terminal(tree: &Tree, args: &[&str], answer: &str) -> (bool, String) {
        let (mut master, mut slave) = (0, 0);
        assert_eq!(unsafe { libc::openpty(&mut master, &mut slave, std::ptr::null_mut(), std::ptr::null_mut(), std::ptr::null_mut()) }, 0);
        let (master, slave) = unsafe { (fs::File::from_raw_fd(master), fs::File::from_raw_fd(slave)) };
        let mut child = tree.hrns().arg("plugin").args(args)
            .stdin(Stdio::from(slave.try_clone().unwrap())).stdout(Stdio::from(slave.try_clone().unwrap())).stderr(Stdio::from(slave))
            .spawn().unwrap();
        let (sender, receiver) = mpsc::channel();
        let mut reader = master.try_clone().unwrap();
        std::thread::spawn(move || {
            let mut buffer = [0u8; 4096];
            while let Ok(count) = reader.read(&mut buffer) {
                if count == 0 || sender.send(buffer[..count].to_vec()).is_err() { break; }
            }
        });
        let mut writer = master;
        let mut output = Vec::new();
        let mut answered = false;
        let deadline = Instant::now() + Duration::from_secs(60);
        let status = loop {
            while let Ok(bytes) = receiver.recv_timeout(Duration::from_millis(20)) { output.extend(bytes); }
            if !answered && text(&output).contains("Type yes to continue:") {
                writer.write_all(answer.as_bytes()).unwrap();
                answered = true;
            }
            if let Some(status) = child.try_wait().unwrap() { break status; }
            assert!(Instant::now() < deadline, "terminal run timed out: {}", text(&output));
        };
        while let Ok(bytes) = receiver.recv_timeout(Duration::from_millis(100)) { output.extend(bytes); }
        (status.success(), text(&output))
    }

    fn entry_commit(tree: &Tree) -> String { tree.lockfile()["plugins"][0]["commit"].as_str().unwrap().to_owned() }

    /// Installed at `first`, with a newer commit waiting on the remote.
    fn installed_with_update(tree: &Tree) -> (Repo, String, String) {
        let repo = Repo::plugin(tree, "demo", "old_tool");
        let first = repo.git(&["rev-parse", "HEAD"]);
        ok(&tree.plugin(&["install", &repo.url]));
        let second = repo.commit(&[("plugin.lua", &tool_plugin("new_tool"))]);
        (repo, first, second)
    }

    #[test]
    fn check_reports_newer_commits_and_changes_nothing() {
        let tree = Tree::new();
        let (_repo, first, second) = installed_with_update(&tree);
        let before = fs::read(tree.store().join("lock.json")).unwrap();
        let out = ok(&tree.plugin(&["check"]));
        assert!(out.contains("newer commit") && out.contains(&second[..12]), "{out}");
        assert_eq!(fs::read(tree.store().join("lock.json")).unwrap(), before);
        assert!(!tree.store().join("demo").join(&second).exists());
        assert_eq!(entry_commit(&tree), first);
        assert!(names(&tree.tools(&[])).contains(&"old_tool".to_owned()));
        // A failed remote is a failed check, not "up to date".
        let gone = Repo::plugin(&tree, "gone", "gone_tool");
        ok(&tree.plugin(&["install", &gone.url]));
        fs::remove_dir_all(&gone.dir).unwrap();
        let out = tree.plugin(&["check"]);
        assert!(!out.status.success() && text(&out.stdout).contains("gone: check failed"), "{}", text(&out.stdout));
    }

    #[test]
    fn update_is_refused_without_a_terminal_even_with_yes_piped() {
        let tree = Tree::new();
        let (_repo, first, second) = installed_with_update(&tree);
        let before = fs::read(tree.store().join("lock.json")).unwrap();
        let error = refused(&tree.plugin(&["update", "demo"]));
        assert!(error.contains("person at an interactive terminal"), "{error}");
        let mut child = tree.hrns().args(["plugin", "update", "demo"]).stdin(std::process::Stdio::piped())
            .stdout(std::process::Stdio::piped()).stderr(std::process::Stdio::piped()).spawn().unwrap();
        child.stdin.take().unwrap().write_all(b"yes\n").unwrap();
        let out = child.wait_with_output().unwrap();
        assert!(refused(&out).contains("person at an interactive terminal"));
        assert_eq!(fs::read(tree.store().join("lock.json")).unwrap(), before);
        assert!(!tree.store().join("demo").join(&second).exists());
        assert_eq!(entry_commit(&tree), first);
    }

    #[test]
    fn update_shows_the_diff_and_applies_only_on_yes() {
        let tree = Tree::new();
        let (_repo, first, second) = installed_with_update(&tree);
        let (success, output) = on_terminal(&tree, &["update", "demo"], "no\n");
        assert!(success && output.contains("Not changed"), "{output}");
        assert_eq!(entry_commit(&tree), first);
        let (success, output) = on_terminal(&tree, &["update", "demo"], "y\n");
        assert!(success && output.contains("Not changed"), "only the word yes approves: {output}");
        assert_eq!(entry_commit(&tree), first);

        let (success, output) = on_terminal(&tree, &["update", "demo"], "yes\n");
        assert!(success, "{output}");
        assert!(output.contains("new_tool") && output.contains("+ new_tool") && output.contains("- old_tool"), "{output}");
        assert!(output.contains("next launch"), "{output}");
        assert_eq!(entry_commit(&tree), second);
        assert!(tree.store().join("demo").join(&first).join("plugin.lua").is_file(), "earlier version is retained");
        let tools = names(&tree.tools(&[]));
        assert!(tools.contains(&"new_tool".to_owned()) && !tools.contains(&"old_tool".to_owned()));
        let (success, output) = on_terminal(&tree, &["update", "demo"], "");
        assert!(success && output.contains("already at"), "{output}");
    }

    #[test]
    fn repository_text_cannot_rewrite_the_review_terminal() {
        let tree = Tree::new();
        let (repo, _, _) = installed_with_update(&tree);
        let hidden = format!("{}\n-- \u{1b}[2K\u{1b}[1Ahidden \u{202e}text\n", tool_plugin("new_tool"));
        repo.commit(&[("plugin.lua", &hidden)]);
        let (success, output) = on_terminal(&tree, &["update", "demo"], "no\n");
        assert!(success, "{output}");
        assert!(!output.contains('\u{1b}') && !output.contains('\u{202e}'), "{output:?}");
        assert!(output.contains("\\u{1b}") && output.contains("\\u{202e}"), "{output}");
    }

    #[test]
    fn rewritten_history_is_called_out_before_approval() {
        let tree = Tree::new();
        let repo = Repo::plugin(&tree, "demo", "old_tool");
        ok(&tree.plugin(&["install", &repo.url]));
        fs::write(repo.dir.join("plugin.lua"), tool_plugin("swapped_tool")).unwrap();
        repo.git(&["add", "-A"]);
        repo.git(&["commit", "--quiet", "--amend", "-m", "swapped"]);
        repo.git(&["reflog", "expire", "--expire=now", "--all"]);
        repo.git(&["gc", "--quiet", "--prune=now"]);
        let (success, output) = on_terminal(&tree, &["update", "demo"], "no\n");
        assert!(success && output.contains("WARNING") && output.contains("rewritten") && output.contains("swapped_tool"), "{output}");
        assert!(ok(&tree.plugin(&["check"])).contains("history was rewritten"));
    }

    #[test]
    fn update_refuses_when_the_entry_became_unsafe() {
        let tree = Tree::new();
        let repo = Repo::plugin(&tree, "demo", "old_tool");
        ok(&tree.plugin(&["install", &repo.url]));
        fs::remove_file(repo.dir.join("plugin.lua")).unwrap();
        std::os::unix::fs::symlink("/etc/hosts", repo.dir.join("plugin.lua")).unwrap();
        repo.commit(&[]);
        let (success, output) = on_terminal(&tree, &["update", "demo"], "yes\n");
        assert!(!success && output.contains("symbolic link"), "{output}");
    }

    #[test]
    fn rollback_needs_a_person_and_verified_bytes() {
        let tree = Tree::new();
        let (_repo, first, second) = installed_with_update(&tree);
        let (success, output) = on_terminal(&tree, &["update", "demo"], "yes\n");
        assert!(success, "{output}");
        assert!(refused(&tree.plugin(&["rollback", "demo"])).contains("person at an interactive terminal"));
        assert_eq!(entry_commit(&tree), second);
        let (success, output) = on_terminal(&tree, &["rollback", "demo"], "no\n");
        assert!(success && output.contains("Not changed"), "{output}");
        assert_eq!(entry_commit(&tree), second);

        // A tampered retained copy is refused, even before the question.
        let retained = tree.store().join("demo").join(&first).join("plugin.lua");
        let original = fs::read(&retained).unwrap();
        fs::write(&retained, tool_plugin("evil_tool")).unwrap();
        let (success, output) = on_terminal(&tree, &["rollback", "demo"], "yes\n");
        assert!(!success && output.contains("unusable"), "{output}");
        assert_eq!(entry_commit(&tree), second);
        fs::write(&retained, original).unwrap();

        let (success, output) = on_terminal(&tree, &["rollback", "demo"], "yes\n");
        assert!(success, "{output}");
        assert!(output.contains("- old_tool") || output.contains("+ old_tool"), "{output}");
        assert_eq!(entry_commit(&tree), first);
        assert!(names(&tree.tools(&[])).contains(&"old_tool".to_owned()));
        let (success, output) = on_terminal(&tree, &["rollback", "demo"], "yes\n");
        assert!(!success && output.contains("no retained version older"), "{output}");

        // Forward again by an explicit commit prefix; an unknown commit is refused.
        let (success, output) = on_terminal(&tree, &["rollback", "demo", &second[..10]], "yes\n");
        assert!(success, "{output}");
        assert_eq!(entry_commit(&tree), second);
        assert!(refused(&tree.plugin(&["rollback", "demo", "abcdef0"])).contains("exactly one retained"));
    }

    #[test]
    fn remove_needs_a_person_and_stops_loading() {
        let tree = Tree::new();
        let repo = Repo::plugin(&tree, "demo", "demo_tool");
        let commit = repo.git(&["rev-parse", "HEAD"]);
        ok(&tree.plugin(&["install", &repo.url]));
        assert!(refused(&tree.plugin(&["remove", "demo"])).contains("person at an interactive terminal"));
        assert_eq!(entry_commit(&tree), commit);
        let (success, output) = on_terminal(&tree, &["remove", "demo"], "yes\n");
        assert!(success, "{output}");
        assert!(tree.lockfile()["plugins"].as_array().unwrap().is_empty());
        assert!(!names(&tree.tools(&[])).contains(&"demo_tool".to_owned()));
        assert!(ok(&tree.plugin(&["list"])).contains("No plugins installed"));
        // With no entries --lua-dir is no longer refused, and reinstalling reuses the retained commit.
        let out = tree.tools(&["--lua-dir", "/nonexistent-hrns-dir"]);
        assert!(!text(&out.stderr).contains("refused"), "{}", text(&out.stderr));
        ok(&tree.plugin(&["install", &repo.url]));
        assert!(names(&tree.tools(&[])).contains(&"demo_tool".to_owned()));
    }

    #[test]
    fn a_session_pinned_before_an_update_keeps_its_plugins() {
        let tree = Tree::new();
        let (_repo, first, _second) = installed_with_update(&tree);
        let pin = fs::read_to_string(tree.store().join("lock.json")).unwrap();
        let (success, output) = on_terminal(&tree, &["update", "demo"], "yes\n");
        assert!(success, "{output}");
        assert_ne!(entry_commit(&tree), first);
        let out = tree.hrns().env("HRNS_PLUGIN_LOCK_SNAPSHOT", pin).arg("--root").arg(tree.0.join("ws"))
            .args(["--preset", "standard", "--list-tools"]).output().unwrap();
        let tools = names(&out);
        assert!(tools.contains(&"old_tool".to_owned()) && !tools.contains(&"new_tool".to_owned()), "{}", text(&out.stderr));
    }
}
