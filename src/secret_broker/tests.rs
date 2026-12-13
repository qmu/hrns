use super::*;
use std::{cell::Cell, fs, os::unix::fs::PermissionsExt, sync::atomic::AtomicBool};

struct Fixture {
    dir: crate::supervisor::scoped::Directory,
    workspace: Workspace,
}

impl Fixture {
    fn new() -> Self {
        static CANCEL: AtomicBool = AtomicBool::new(false);
        let dir = crate::supervisor::scoped::Directory::new().unwrap();
        let root = dir.0.canonicalize().unwrap().join("workspace");
        fs::create_dir(&root).unwrap();
        let workspace = Workspace {
            access: crate::config::Access::Full,
            full_groups: Default::default(),
            commands: Cell::new(0),
            mutations: Cell::new(0),
            max_commands: 32,
            executor_socket: None,
            executor_stdio: false,
            confined: Confined::open(&root).unwrap(),
            root,
            file_limit: 65536,
            output_limit: 65536,
            timeout_secs: 10,
            allow_exec: true,
            read_only: false,
            cancelled: &CANCEL,
            witness: None,
        };
        Self { dir, workspace }
    }

    fn script(&self, name: &str, body: &str) -> PathBuf {
        let path = self.dir.0.join(name);
        fs::write(&path, format!("#!/bin/sh\n{body}\n")).unwrap();
        fs::set_permissions(&path, fs::Permissions::from_mode(0o700)).unwrap();
        path
    }

    fn load(&self, secrets: Value, actions: Value) -> Result<Broker> {
        let path = self.dir.0.join("policy.json");
        fs::write(
            &path,
            json!({"version":1,"secrets":secrets,"actions":actions}).to_string(),
        )
        .unwrap();
        fs::set_permissions(&path, fs::Permissions::from_mode(0o600)).unwrap();
        Broker::load(&path, &self.workspace.root)
    }

    fn one(&self, entry: Value) -> Result<Broker> {
        self.load(json!({"test":entry}), json!({"run":action(&["test"])}))
    }

    fn prepare(&self, broker: &mut Broker, name: &str) -> Result<()> {
        broker.prepare_action(
            name,
            &self.workspace,
            Instant::now() + Duration::from_secs(5),
            &|| Ok(()),
        )
    }
}

fn action(secrets: &[&str]) -> Value {
    json!({"origins":["https://127.0.0.1:1"],"secrets":secrets})
}

#[test]
fn command_policy_bounds_and_exclusivity() {
    let f = Fixture::new();
    let program = f.script("safe", "printf good");
    let unsafe_program = f.script("unsafe", "printf bad");
    fs::set_permissions(&unsafe_program, fs::Permissions::from_mode(0o720)).unwrap();
    let inside = f.workspace.root.join("inside");
    fs::copy(&program, &inside).unwrap();
    let alias = f.dir.0.join("alias");
    std::os::unix::fs::symlink(&inside, &alias).unwrap();
    let mut long_argv = vec![json!(program)];
    long_argv.extend((0..16).map(|_| json!("")));
    let mut max_argv = vec![json!(program)];
    max_argv.extend((0..15).map(|_| json!("x".repeat(1024))));
    assert!(
        f.one(
            json!({"command":max_argv,"timeout_secs":300,"env":["A","B","C","D","E","F","G","H"]})
        )
        .is_ok()
    );
    for (entry, reason) in [
        (
            json!({"command":[program],"file":"private"}),
            "file and command are exclusive",
        ),
        (json!({"command":[]}), "command must have 1 to 16 arguments"),
        (
            json!({"command":long_argv}),
            "command must have 1 to 16 arguments",
        ),
        (
            json!({"command":[program,"x".repeat(1025)]}),
            "invalid command argument",
        ),
        (json!({"command":[program,0]}), "invalid command argument"),
        (
            json!({"command":[program,"\0"]}),
            "invalid command argument",
        ),
        (
            json!({"command":[program],"timeout_secs":0}),
            "command timeout must be 1 to 300 seconds",
        ),
        (
            json!({"command":[program],"timeout_secs":301}),
            "command timeout must be 1 to 300 seconds",
        ),
        (
            json!({"command":[program],"env":["A","B","C","D","E","F","G","H","I"]}),
            "command env must list at most 8 names",
        ),
        (
            json!({"command":[program],"env":["A=B"]}),
            "invalid command environment name",
        ),
        (
            json!({"command":[program],"env":["HRNS_API_KEY"]}),
            "invalid command environment name",
        ),
        (
            json!({"command":["relative"]}),
            "command program must be an absolute path",
        ),
        (
            json!({"command":[unsafe_program]}),
            "unsafe command program",
        ),
        (
            json!({"command":[inside]}),
            "command program must be outside workspace",
        ),
        (
            json!({"command":[alias]}),
            "command program must be outside workspace",
        ),
    ] {
        assert_eq!(
            f.one(entry).err().unwrap().to_string(),
            format!("secret test: {reason}")
        );
    }
    assert_eq!(
        f.one(json!({"file":"relative"})).err().unwrap().to_string(),
        "secret files must be absolute paths"
    );
    assert_eq!(
        f.one(json!({"file":"/unneeded","env":[]}))
            .err()
            .unwrap()
            .to_string(),
        "unsupported broker field"
    );
}

#[test]
fn lazy_cache_discovery_environment_and_redaction() {
    let f = Fixture::new();
    let program = f.script(
        "program",
        r#"
        [ "$PWD" = / ] || exit 2
        if read -r line; then exit 2; fi
        printf 'run\n' >> "$1"
        printf '  fake-secret  \r\n\n'
    "#,
    );
    let counter = f.dir.0.join("counter");
    let mut broker = f.load(json!({
        "test":{"command":[program,counter,"private-argv-canary"]},
        "unused":{"command":[program,f.dir.0.join("unused-counter")]}
    }), json!({"run":action(&["test"]), "unused":action(&["unused"]), "shared":action(&["test"])})).unwrap();
    let catalog = broker.catalog().unwrap();
    assert!(catalog.to_string().contains(r#""placeholders":["test"]"#));
    assert!(!catalog.to_string().contains("private-argv-canary"));
    assert!(!counter.exists());
    for action in ["run", "run", "shared"] {
        f.prepare(&mut broker, action).unwrap();
    }
    assert_eq!(fs::read_to_string(counter).unwrap(), "run\n");
    assert!(!f.dir.0.join("unused-counter").exists());
    assert_eq!(broker.secrets["test"], "  fake-secret  ");
    assert_eq!(
        broker.redact("echo:   fake-secret  !").unwrap(),
        "echo: [redacted]!"
    );

    // A script explicitly execs env; the shell's own exported variables are
    // avoided by running env directly to inspect the actual launch environment.
    let env = command::Source::parse(
        &json!({"command":["/usr/bin/env"],"env":["PATH"]}),
        &f.workspace.root,
    )
    .unwrap();
    let raw = env
        .fetch(
            &f.workspace.root,
            Instant::now() + Duration::from_secs(5),
            &|| Ok(()),
        )
        .unwrap();
    let actual = String::from_utf8(raw).unwrap();
    let mut expected = BTreeSet::from(["PATH=/usr/bin:/bin".to_owned()]);
    for key in ["HOME", "USER", "LOGNAME", "TMPDIR"] {
        if let Ok(value) = std::env::var(key) {
            expected.insert(format!("{key}={value}"));
        }
    }
    assert_eq!(
        actual.lines().collect::<BTreeSet<_>>(),
        expected.iter().map(String::as_str).collect()
    );
    let env = command::Source::parse(
        &json!({"command":["/usr/bin/env"],"env":["CARGO_MANIFEST_DIR"]}),
        &f.workspace.root,
    )
    .unwrap();
    let raw = env
        .fetch(
            &f.workspace.root,
            Instant::now() + Duration::from_secs(5),
            &|| Ok(()),
        )
        .unwrap();
    if let Ok(value) = std::env::var("CARGO_MANIFEST_DIR") {
        assert!(
            String::from_utf8(raw)
                .unwrap()
                .lines()
                .any(|line| line == format!("CARGO_MANIFEST_DIR={value}"))
        );
    }
}

fn execute(f: &Fixture, broker: &mut Broker) -> Value {
    broker
        .execute(
            &f.workspace,
            &[
                "hrns-broker".into(),
                json!({"action":"run","url":"https://127.0.0.1:1/"}).to_string(),
            ],
            5,
            65536,
            &|| Ok(()),
        )
        .unwrap()
}

#[test]
fn fetch_failures_are_fixed_and_leave_no_request_or_secret_state() {
    let f = Fixture::new();
    for (body, reason) in [
        ("printf '\\n\\n'", "empty output"),
        (
            "printf STDOUT_CANARY; printf STDERR_CANARY >&2; exit 9",
            "exited unsuccessfully",
        ),
        ("printf '\\377STDOUT_CANARY'", "output must be UTF-8"),
        (
            "printf STDOUT_CANARY; printf STDERR_CANARY >&2; sleep 30",
            "timed out",
        ),
        ("head -c 16385 /dev/zero", "output exceeds bound"),
    ] {
        let program = f.script("private-program", body);
        let mut broker = f
            // Only the timeout case gets a short limit: a freshly written script can
            // take over a second to start on a busy machine.
            .one(json!({"command":[program,"ARGV_CANARY"], "timeout_secs":if reason == "timed out" {1} else {30}}))
            .unwrap();
        let result = execute(&f, &mut broker);
        assert_eq!(result["exit_code"], 2);
        assert_eq!(result["stderr"], format!("secret test: {reason}"));
        assert_eq!(result["stdout"], "");
        assert_eq!(result["action_receipt"], Value::Null);
        assert_eq!(result["outcome_unknown"], false);
        assert_eq!(result["timed_out"], reason == "timed out");
        assert!(!broker.secrets.contains_key("test"));
        assert_eq!(broker.record["sequence"], 0);
        let journal =
            fs::read_to_string(f.workspace.root.join(".hrns/native-actions.record")).unwrap();
        for canary in [
            "STDOUT_CANARY",
            "STDERR_CANARY",
            "ARGV_CANARY",
            "private-program",
        ] {
            assert!(!result.to_string().contains(canary));
            assert!(!journal.contains(canary));
        }
    }
    assert_eq!(f.workspace.commands.get(), 0);
    // An executable with neither a binary format nor a shebang must not run via /bin/sh.
    let no_shebang = f.script("plain", "");
    fs::write(&no_shebang, "printf shell-fallback").unwrap();
    let mut broker = f.one(json!({"command":[no_shebang]})).unwrap();
    assert_eq!(
        execute(&f, &mut broker)["stderr"],
        "secret test: could not start"
    );
}

#[test]
fn failed_fetch_is_retried_then_cached() {
    let f = Fixture::new();
    let program = f.script(
        "retry",
        r#"
        if [ ! -f "$1" ]; then
            printf 'attempt\n' > "$1"
            exit 7
        fi
        printf 'retry-value'
    "#,
    );
    let marker = f.dir.0.join("attempt");
    let mut broker = f.one(json!({"command":[program,marker]})).unwrap();
    assert_eq!(
        execute(&f, &mut broker)["stderr"],
        "secret test: exited unsuccessfully"
    );
    f.prepare(&mut broker, "run").unwrap();
    assert_eq!(broker.secrets["test"], "retry-value");
    fs::remove_file(program).unwrap();
    f.prepare(&mut broker, "run").unwrap();
}

#[test]
fn timeout_and_cancellation_kill_descendants() {
    let f = Fixture::new();
    for cancel in [false, true] {
        let marker = f.dir.0.join(if cancel { "cancelled" } else { "timed-out" });
        let escaped = marker.with_extension("survived");
        let program = f.script(
            "process-group",
            r#"
            (sleep 4; printf survived > "$2") &
            printf started > "$1"
            wait
        "#,
        );
        let mut broker = f
            .one(json!({"command":[program,marker,escaped],"timeout_secs":3}))
            .unwrap();
        let check_owner = || {
            if cancel && marker.exists() {
                bail!("private owner diagnostic");
            }
            Ok(())
        };
        let error = broker
            .prepare_action(
                "run",
                &f.workspace,
                Instant::now() + Duration::from_secs(10),
                &check_owner,
            )
            .unwrap_err();
        assert_eq!(
            error.to_string(),
            if cancel {
                "secret test: cancelled"
            } else {
                "secret test: timed out"
            }
        );
        assert!(marker.exists());
        std::thread::sleep(Duration::from_millis(2100));
        assert!(!escaped.exists());
    }
}

#[test]
fn command_certificate_is_installed_in_each_granting_actions_tls_agent() {
    let f = Fixture::new();
    let pem = "-----BEGIN CERTIFICATE-----\nAQID\n-----END CERTIFICATE-----\n\
               -----BEGIN PRIVATE KEY-----\nBAUG\n-----END PRIVATE KEY-----";
    let script = f.script("pem", r#"printf '%s\n' "$1"; printf 'fetch\n' >> "$2""#);
    let counter = f.dir.0.join("pem-count");
    let mut entry = action(&["cert"]);
    entry["client_cert"] = json!("cert");
    let mut broker = f
        .load(
            json!({"cert":{"command":[script,pem,counter],"kind":"client_cert"}}),
            json!({"run":entry,"shared":entry}),
        )
        .unwrap();
    assert!(!counter.exists());
    assert!(broker.actions["run"].pending_tls.is_some());
    for name in ["run", "shared"] {
        f.prepare(&mut broker, name).unwrap();
        assert!(broker.actions[name].pending_tls.is_none());
        assert!(
            broker.actions[name].agents["https://127.0.0.1:1"]
                .config()
                .tls_config()
                .client_cert()
                .is_some()
        );
    }
    assert_eq!(fs::read_to_string(counter).unwrap(), "fetch\n");
    assert_eq!(broker.redact(pem).unwrap(), "[redacted]");
}

#[test]
fn queued_broker_reloads_keep_successful_fetches_only_for_the_same_policy() {
    let f = Fixture::new();
    let counter = f.dir.0.join("queue-count");
    let program = f.script("queued", r#"printf 'fetch\n' >> "$1"; printf '%s' "$2""#);
    let cache = SharedCommandCache::default();
    let entry = json!({"command":[program,counter,"first-value"]});
    for _ in 0..2 {
        let mut broker = f
            .one(entry.clone())
            .unwrap()
            .with_command_cache(cache.clone())
            .unwrap();
        f.prepare(&mut broker, "run").unwrap();
        assert_eq!(broker.redact("first-value").unwrap(), "[redacted]");
    }
    assert_eq!(fs::read_to_string(&counter).unwrap(), "fetch\n");

    let mut broker = f
        .one(json!({"command":[program,counter,"updated-value"]}))
        .unwrap()
        .with_command_cache(cache)
        .unwrap();
    f.prepare(&mut broker, "run").unwrap();
    assert_eq!(broker.secrets["test"], "updated-value");
    assert_eq!(fs::read_to_string(counter).unwrap(), "fetch\nfetch\n");
}

/// The real 1Password CLI, when installed, starts under the restricted
/// environment (fixed PATH, no shell, working directory "/"). Only
/// `--version` runs: it needs no account and reads no vault.
#[test]
fn installed_op_cli_runs_as_a_command_source() {
    let Some(op) = ["/opt/homebrew/bin/op", "/usr/local/bin/op", "/usr/bin/op"]
        .into_iter()
        .find(|path| std::path::Path::new(path).is_file())
    else {
        return;
    };
    let f = Fixture::new();
    let Ok(source) = command::Source::parse(&json!({"command":[op,"--version"],"timeout_secs":20}), &f.workspace.root) else {
        // An installation this policy would refuse (for example a group-writable file) is not this test's subject.
        return;
    };
    let value = source
        .fetch(&f.workspace.root, Instant::now() + Duration::from_secs(20), &|| Ok(()))
        .unwrap();
    let text = String::from_utf8(value).unwrap();
    assert!(text.split('.').count() >= 2 && text.bytes().all(|b| b.is_ascii_digit() || b == b'.' || b == b'-' || b.is_ascii_alphabetic()), "{text}");
}
