use super::*;
use crate::{
    approvals::{
        interactive::Session,
        skill_ref::{grant_fixture_skill, verify_mcp_skill},
    },
    config::{Args, Config},
    mcp_client::{Binding, dispatcher::Caller},
    runtime::Runtime,
    storage::Storage,
};
use std::{
    fs,
    io::{BufRead, BufReader},
    path::{Path, PathBuf},
    process::{Child, Command, Stdio},
    sync::atomic::AtomicBool,
};

const ROOT: &str = "HRNS_TEST_MCP_SKILLS_ROOT";

#[cfg(test)]
fn isolated(test: &str) -> Option<PathBuf> {
    if let Some(root) = std::env::var_os(ROOT) {
        return Some(root.into());
    }
    let tree = crate::supervisor::scoped::Directory::new().unwrap();
    let output = Command::new(std::env::current_exe().unwrap())
        .args(["--exact", test, "--nocapture"])
        .env("HOME", &tree.0)
        .env(ROOT, &tree.0)
        .output()
        .unwrap();
    assert!(
        output.status.success(),
        "{}\n{}",
        String::from_utf8_lossy(&output.stdout),
        String::from_utf8_lossy(&output.stderr)
    );
    None
}

fn script() -> PathBuf {
    Path::new(env!("CARGO_MANIFEST_DIR")).join("eval/fixtures/mcp_skills_server.py")
}

fn stdio(root: &Path, flags: &[&str]) -> Value {
    let mut args = vec![json!(script()), json!("--scratch"), json!(root)];
    args.extend(flags.iter().map(|flag| json!(flag)));
    json!({"command":"python3","args":args})
}

fn declare(root: &Path, entries: Value) {
    fs::write(
        root.join(".test-user-mcp.json"),
        json!({"mcpServers":entries}).to_string(),
    )
    .unwrap();
}

fn connect(scope: &Scope, name: &str) -> Server {
    let binding = Binding::current(&scope.root, name, false).unwrap();
    Server::start(scope, binding).unwrap()
}

fn args(root: &Path, session: &str) -> Args {
    Args::parse_from(
        [
            "--root",
            root.to_str().unwrap(),
            "--preset",
            "full",
            "--access",
            "full",
            "--extensions",
            "+mcp_servers,+skills",
            "--session",
            session,
        ]
        .map(str::to_owned)
        .into_iter(),
    )
    .unwrap()
    .unwrap()
}

fn scope(root: &Path, session: &str) -> Scope {
    Scope::session(&args(root, session), Caller::Model).unwrap()
}

fn requests(root: &Path) -> Vec<Value> {
    fs::read_to_string(root.join("requests.jsonl"))
        .unwrap()
        .lines()
        .map(|line| serde_json::from_str(line).unwrap())
        .collect()
}

#[test]
fn mcp_skills_negotiates_pages_browses_and_declines_dynamic_without_reading() {
    let Some(root) = isolated(
        "mcp_client::skills::tests::mcp_skills_negotiates_pages_browses_and_declines_dynamic_without_reading",
    ) else {
        return;
    };
    declare(
        &root,
        json!({"fixture":stdio(&root, &["--scale-skills","20"]),
        "legacy":stdio(&root, &["--legacy"]), "plain":stdio(&root, &["--no-directory"])}),
    );
    let scope = scope(&root, "protocol");
    let mut server = connect(&scope, "fixture");
    let listed = server.skills_list(&scope).unwrap();
    assert_eq!(listed.skills.len(), 20);
    assert!(
        listed
            .warnings
            .iter()
            .any(|note| note.contains("dynamic_skill_declined"))
    );
    assert_eq!(
        server
            .skill_get(&scope, "skill://hidden/audit/SKILL.md")
            .unwrap()
            .manifest
            .skill_name(),
        "hidden/audit"
    );
    assert!(
        server
            .skill_get(&scope, "skill://dynamic/SKILL.md")
            .is_err()
    );
    assert_eq!(
        server
            .skill_directory(&scope, "skill://hidden/audit")
            .unwrap(),
        [("skill://hidden/audit/SKILL.md".into(), false)]
    );
    let calls = requests(&root);
    assert_eq!(
        calls
            .iter()
            .filter(|row| row["method"] == "skills/list")
            .count(),
        3
    );
    assert!(calls.iter().all(|row| row["method"] != "resources/read"));
    assert!(
        calls
            .iter()
            .filter(|row| row["method"] == "skills/list")
            .all(
                |row| row["params"]["_meta"]["io.modelcontextprotocol/protocolVersion"] == REVISION
            )
    );
    assert!(calls[0]["params"]["capabilities"]["extensions"][SKILLS_EXTENSION].is_object());

    let mut legacy = connect(&scope, "legacy");
    assert!(legacy.skills_list(&scope).is_err());
    // Base reads on a legacy server remain legal even with the skill scheme.
    let mut legacy_scope = scope.clone();
    legacy_scope.session = Some("legacy".into());
    assert!(
        legacy
            .read_resource(&legacy_scope, "skill://legacy/file.txt")
            .is_ok()
    );
    let mut plain = connect(&scope, "plain");
    assert!(
        plain
            .skill_directory(&scope, "skill://hidden/audit")
            .is_err()
    );
    assert!(
        plain
            .read_resource(&scope, "skill://hidden/audit/SKILL.md")
            .is_err()
    );
    let calls = requests(&root);
    assert_eq!(
        calls
            .iter()
            .filter(|row| row["method"] == "resources/directory/read")
            .count(),
        1
    );
    assert_eq!(
        calls
            .iter()
            .filter(|row| row["method"] == "skills/list")
            .count(),
        3
    );
}

struct Http(Child);
impl Drop for Http {
    fn drop(&mut self) {
        let _ = self.0.kill();
        let _ = self.0.wait();
    }
}

#[test]
fn mcp_skills_streams_large_files_over_stdio() {
    let Some(root) =
        isolated("mcp_client::skills::tests::mcp_skills_streams_large_files_over_stdio")
    else {
        return;
    };
    verify_transports(&root, [("lines", None), ("many", None)]);
}

#[test]
fn mcp_skills_streams_large_files_over_live_http_and_sse() {
    let Some(root) = isolated(
        "mcp_client::skills::tests::mcp_skills_streams_large_files_over_live_http_and_sse",
    ) else {
        return;
    };
    verify_transports(&root, [("json", Some("json")), ("sse", Some("sse"))]);
}

fn verify_transports(root: &Path, transports: [(&str, Option<&str>); 2]) {
    for (name, mode) in transports {
        let mut http = None;
        let spec = if let Some(mode) = mode {
            let http = http.insert(Http(
                Command::new("python3")
                    .arg(script())
                    .args(["--http", mode, "--escaped-large", "--scratch"])
                    .arg(root)
                    .stdout(Stdio::piped())
                    .spawn()
                    .unwrap(),
            ));
            let mut port = String::new();
            BufReader::new(http.0.stdout.take().unwrap())
                .read_line(&mut port)
                .unwrap();
            assert!(
                port.trim().parse::<u16>().is_ok(),
                "MCP fixture could not start its loopback listener"
            );
            json!({"type":"http","url":format!("http://127.0.0.1:{}", port.trim())})
        } else {
            stdio(
                root,
                if name == "many" {
                    &["--scale-files-512"]
                } else {
                    &[]
                },
            )
        };
        declare(root, json!({name:spec}));
        let scope = scope(root, name);
        let mut server = connect(&scope, name);
        let skill = server
            .skill_get(&scope, "skill://ops/sample/SKILL.md")
            .unwrap();
        assert!(
            verify_mcp_skill(root, skill.manifest.clone(), None, approval_context(&scope))
                .unwrap()
                .is_none()
        );
        grant_fixture_skill(root, &skill.manifest).unwrap();
        let approved =
            verify_mcp_skill(root, skill.manifest.clone(), None, approval_context(&scope))
                .unwrap()
                .unwrap();
        let files = server
            .verify_skill_files(&scope, &skill, &approved)
            .unwrap();
        assert_eq!(
            files.files.len(),
            if name == "many" {
                512
            } else {
                skill.manifest.files().len()
            }
        );
        if mode.is_some() || name == "many" {
            assert_eq!(
                files.files
                    .iter()
                    .map(|file| file.binding.bytes())
                    .sum::<u64>(),
                mcp::MAX_BYTES
            );
        }
        if name != "lines" {
            continue;
        }
        let cache = root.join(".hrns/mcp-skill-cache/lines");
        let saved = fs::read(&cache).unwrap();
        let reads = requests(root)
            .iter()
            .filter(|row| row["method"] == "resources/read")
            .count();
        assert_eq!(
            server
                .verify_skill_files(&scope, &skill, &approved)
                .unwrap()
                .files.len(),
            files.files.len()
        );
        assert_eq!(
            requests(root)
                .iter()
                .filter(|row| row["method"] == "resources/read")
                .count(),
            reads
        );

        fs::write(root.join("mutate-version"), "").unwrap();
        let skill = server
            .skill_get(&scope, "skill://ops/sample/SKILL.md")
            .unwrap();
        grant_fixture_skill(root, &skill.manifest).unwrap();
        let approved =
            verify_mcp_skill(root, skill.manifest.clone(), None, approval_context(&scope))
                .unwrap()
                .unwrap();
        for fault in ["tamper-digest", "tamper-size-over", "tamper-size-under"] {
            fs::write(root.join(fault), "").unwrap();
            let mut server = connect(&scope, name);
            assert!(
                server
                    .verify_skill_files(&scope, &skill, &approved)
                    .is_err()
            );
            fs::remove_file(root.join(fault)).unwrap();
            assert_eq!(
                fs::read_dir(root.join(".hrns/mcp-skill-cache"))
                    .unwrap()
                    .count(),
                1
            );
            assert_eq!(fs::read(&cache).unwrap(), saved);
        }
        fs::remove_file(root.join("mutate-version")).unwrap();
        let audit = fs::read_to_string(root.join(".hrns/mcp-sessions/lines/audit.jsonl")).unwrap();
        assert!(audit.contains("verify_failed"));
    }
}

fn scripted(
    root: &Path,
    session: &str,
    lease: Option<&Session>,
    search: bool,
    deferred: bool,
) -> (Value, Vec<Value>) {
    static STOP: AtomicBool = AtomicBool::new(false);
    let mut args = args(root, session);
    args.tui_approval_session = lease
        .and_then(|lease| lease.nonce(session))
        .map(str::to_owned);
    let fixture = root.join("fixture.json");
    let plugin = root.join("shape.lua");
    args.fixture = Some(fixture.clone());
    args.plugin.push(plugin.clone());
    let done = json!({"role":"assistant","content":"Observed."});
    let mut replies = Vec::new();
    if search {
        replies.push(json!({"role":"assistant","content":null,"tool_calls":[{
            "type":"function","id":"lookup","function":{"name":"mcp_search","arguments":"{\"query\":\"skill-0\",\"server\":\"srv01\",\"limit\":1}"}
        }]}));
    }
    replies.push(done);
    fs::write(fixture, serde_json::to_vec(&replies).unwrap()).unwrap();
    fs::write(
        plugin,
        r#"-- hrns-plugin: adds
local outputs = {}
hrns.on("request_ready", function(r)
  outputs[#outputs+1] = {system=r.messages[1].content, tools=r.tools}
  host.save("p4a-shapes", outputs)
end)
"#,
    )
    .unwrap();
    let config = Config {
        mcp_disclosure: deferred.then(|| "deferred".into()),
        ..Config::default()
    };
    let runtime = Runtime::new(&args, config, &STOP).unwrap();
    assert_eq!(runtime.run("Observe the fixture.").unwrap(), "Observed.");
    let state = Storage::load_snapshot(root, session).unwrap().unwrap();
    let shapes = Storage::load_snapshot(root, "p4a-shapes").unwrap().unwrap();
    (state, shapes.as_array().unwrap().clone())
}

#[test]
fn mcp_skills_catalog_freezes_approved_visibility_and_searches_fifty_servers() {
    let Some(root) = isolated(
        "mcp_client::skills::tests::mcp_skills_catalog_freezes_approved_visibility_and_searches_fifty_servers",
    ) else {
        return;
    };
    declare(
        &root,
        json!({"srv01":stdio(&root, &[]),"srv02":stdio(&root, &[])}),
    );
    fs::create_dir_all(root.join(".skills/sample")).unwrap();
    fs::write(
        root.join(".skills/sample/SKILL.md"),
        "---\nname: sample\ndescription: Local skill.\n---\nLocal body.\n",
    )
    .unwrap();

    let (_, headless) = scripted(&root, "headless", None, false, false);
    assert!(!headless[0].to_string().contains("srv01:sample"));
    let approved_scope = scope(&root, "approved");
    let mut server = connect(&approved_scope, "srv01");
    let approved = server
        .skill_get(&approved_scope, "skill://ops/sample/SKILL.md")
        .unwrap();
    grant_fixture_skill(&root, &approved.manifest).unwrap();
    let (_, eager) = scripted(&root, "approved", None, false, false);
    let text = eager[0].to_string();
    assert!(text.contains("srv01:sample") && text.contains("Local skill."));
    assert!(!text.contains("srv02:sample") && !text.contains("MCP:srv02;"));
    assert!(!text.contains("Bash(*)"));
    assert!(text.contains("&lt;/skill_content&gt;") && text.contains("mcp-app&#58;"));
    assert!(!text.contains("[[hrns-x]]"));
    assert!(
        !eager[0]["system"]
            .to_string()
            .contains("Fixture: release safely")
    );
    assert!(
        McpConnectionManager::default()
            .skill_disclosure_matches(&approved_scope, &approved)
            .is_ok()
    );
    fs::write(root.join("mutate-version"), "").unwrap();
    assert!(
        McpConnectionManager::default()
            .skill_disclosure_matches(&approved_scope, &approved)
            .is_err()
    );
    fs::remove_file(root.join("mutate-version")).unwrap();
    drop(server);

    let mass: Map<_, _> = (1..=50)
        .map(|i| {
            (
                format!("srv{i:02}"),
                stdio(&root, &["--scale-skills", "20"]),
            )
        })
        .collect();
    declare(&root, json!(mass));
    let lease = Session::start(&root, "mass").unwrap();
    let (state, first) = scripted(&root, "mass", Some(&lease), false, false);
    assert_eq!(state["skills"]["mcp_mode"], "deferred");
    let mass_scope = scope(&root, "mass");
    let first_origins = crate::mcp_security::dispatcher::session_origins(&mass_scope).unwrap();
    assert!(first_origins.is_empty());
    let system = first[0]["system"].as_str().unwrap();
    assert!(system.contains("1000 skills") && !system.contains("Fixture: release safely"));
    assert!(state["mcp_disclosure"]["prompt"].as_str().unwrap().len() <= 1024);
    assert!(first[0]["tools"].to_string().contains("mcp_search"));
    assert!(!first[0]["tools"].to_string().contains("mcp_call"));
    let (_, resumed) = scripted(&root, "mass", Some(&lease), true, true);
    assert_eq!(first[0], resumed[0]);
    let origins = crate::mcp_security::dispatcher::session_origins(&mass_scope).unwrap();
    assert_eq!(
        origins
            .iter()
            .map(|origin| origin.server_id.as_str())
            .collect::<Vec<_>>(),
        ["srv01"]
    );
    let bindings = crate::mcp_security::dispatcher::tool_bindings(&mass_scope).unwrap();
    assert!(bindings.contains_key("mcp-skill:srv01:bulk/skill-0"));
}

#[test]
fn mcp_skills_frozen_interactive_catalog_requires_live_approval_on_headless_resume() {
    let Some(root) = isolated(
        "mcp_client::skills::tests::mcp_skills_frozen_interactive_catalog_requires_live_approval_on_headless_resume",
    ) else {
        return;
    };
    declare(
        &root,
        json!({"srv01":stdio(&root, &["--scale-skills","1"])}),
    );
    let lease = Session::start(&root, "frozen").unwrap();
    let (state, shapes) = scripted(&root, "frozen", Some(&lease), false, false);
    assert_eq!(state["skills"]["mcp_mode"], "eager");
    assert!(shapes[0].to_string().contains("srv01:skill-0"));
    drop(lease);

    static STOP: AtomicBool = AtomicBool::new(false);
    let mut headless = args(&root, "frozen");
    headless.fixture = Some(root.join("fixture.json"));
    let result = Runtime::new(&headless, Config::default(), &STOP)
        .and_then(|runtime| runtime.run("Continue from the catalog."));
    assert!(
        result
            .unwrap_err()
            .to_string()
            .contains("MCP skill catalogue approval unavailable")
    );

    let grant_scope = scope(&root, "grant");
    let skill = connect(&grant_scope, "srv01")
        .skill_get(&grant_scope, "skill://bulk/skill-0/SKILL.md")
        .unwrap();
    grant_fixture_skill(&root, &skill.manifest).unwrap();
    let runtime = Runtime::new(&headless, Config::default(), &STOP).unwrap();
    assert_eq!(
        runtime.run("Continue from the approved catalog.").unwrap(),
        "Observed."
    );
}

#[test]
fn p4_fix_deferred_history_requires_persistent_approval() {
    let Some(root) = isolated(
        "mcp_client::skills::tests::p4_fix_deferred_history_requires_persistent_approval",
    ) else {
        return;
    };
    declare(&root, json!({"srv01":stdio(&root, &["--scale-skills","2"])}));
    let lease = Session::start(&root, "deferred-history").unwrap();
    let (state, _) = scripted(&root, "deferred-history", Some(&lease), true, true);
    assert_eq!(state["skills"]["mcp_mode"], "deferred");
    assert!(state["messages"].to_string().contains("srv01:skill-0"));
    assert!(!state["messages"].to_string().contains("srv01:skill-1"));
    let session_scope = scope(&root, "deferred-history");
    let bindings = super::super::dispatcher::tool_bindings(&session_scope).unwrap();
    assert_eq!(
        bindings.get("skill-search-history:mcp-skill:srv01:bulk/skill-0"),
        bindings.get("mcp-skill:srv01:bulk/skill-0")
    );
    drop(lease);

    static STOP: AtomicBool = AtomicBool::new(false);
    let mut headless = args(&root, "deferred-history");
    headless.fixture = Some(root.join("fixture.json"));
    fs::write(&headless.fixture.as_ref().unwrap(), r#"[{"role":"assistant","content":"Observed."}]"#).unwrap();
    let resume = |args| Runtime::new(args, Config::default(), &STOP)
        .and_then(|runtime| runtime.run("Continue from the search."));
    let mut without_mcp = headless.clone();
    without_mcp.extensions = Some(vec!["skills".into()]);
    for args in [&headless, &without_mcp] {
        assert!(resume(args).unwrap_err().to_string().contains("MCP skill catalogue approval unavailable"));
    }

    let grant_scope = scope(&root, "grant");
    let skill = connect(&grant_scope, "srv01")
        .skill_get(&grant_scope, "skill://bulk/skill-0/SKILL.md").unwrap();
    grant_fixture_skill(&root, &skill.manifest).unwrap();
    assert_eq!(resume(&headless).unwrap(), "Observed.");
    assert_eq!(resume(&without_mcp).unwrap(), "Observed.");
    let listed = crate::approvals::interactive::list(&headless, "deferred-history").unwrap();
    let record = listed["records"][0]["record_id"].as_str().unwrap();
    crate::approvals::interactive::revoke(&headless, "deferred-history", record).unwrap();
    assert!(resume(&without_mcp).unwrap_err().to_string().contains("MCP skill catalogue approval unavailable"));
}

#[test]
fn p4_fix_old_tool_cache_rediscovers_skills_then_reuses_capabilities() {
    let Some(root) = isolated(
        "mcp_client::skills::tests::p4_fix_old_tool_cache_rediscovers_skills_then_reuses_capabilities",
    ) else {
        return;
    };
    declare(&root, json!({"srv01":stdio(&root, &["--scale-skills","1","--cache-list"]),
        "legacy":stdio(&root, &["--legacy"])}));
    let scope = scope(&root, "initial");
    let manager = McpConnectionManager::default();
    let (inventory, _) = manager.discover(&scope).unwrap();
    let root = scope.root.clone();
    let digest = super::super::declared_digest(&root).unwrap();
    let mut legacy = serde_json::to_value(&inventory.servers).unwrap();
    for server in legacy.as_array_mut().unwrap() {
        server.as_object_mut().unwrap().remove("offers_skills");
    }
    super::super::tool_cache(&root).unwrap().write_private("tools-v3.json",
        &serde_json::to_vec(&json!({"version":3,"digest":digest,"expanded":true,
            "servers":legacy,"tools":[],"limited":false})).unwrap()).unwrap();
    assert!(manager.cached_catalogue(&root).is_none());

    let lease = Session::start(&root, "rediscover").unwrap();
    let (_, shapes) = scripted(&root, "rediscover", Some(&lease), false, false);
    assert!(shapes[0].to_string().contains("srv01:skill-0"));
    let saved = manager.cached_catalogue(&root).unwrap();
    assert!(!saved.servers[0].offers_skills);
    assert!(saved.servers[1].offers_skills);
    let requests_after_discovery = requests(&root).len();
    let lease = Session::start(&root, "reuse").unwrap();
    let (_, shapes) = scripted(&root, "reuse", Some(&lease), false, false);
    assert!(shapes[0].to_string().contains("srv01:skill-0"));
    assert_eq!(requests(&root).len(), requests_after_discovery);
}

#[test]
fn p4_fix_verifies_512_files_with_256_descriptors() {
    let Some(root) = isolated(
        "mcp_client::skills::tests::p4_fix_verifies_512_files_with_256_descriptors",
    ) else {
        return;
    };
    // This is the subprocess dedicated to this test.
    let mut limit = libc::rlimit { rlim_cur: 0, rlim_max: 0 };
    assert_eq!(unsafe { libc::getrlimit(libc::RLIMIT_NOFILE, &mut limit) }, 0);
    assert!(limit.rlim_max >= 256);
    limit.rlim_cur = 256;
    assert_eq!(unsafe { libc::setrlimit(libc::RLIMIT_NOFILE, &limit) }, 0);
    declare(&root, json!({"srv01":stdio(&root, &["--scale-files-512"])}));
    let scope = scope(&root, "bounded");
    let mut server = connect(&scope, "srv01");
    let skill = server.skill_get(&scope, "skill://ops/sample/SKILL.md").unwrap();
    grant_fixture_skill(&root, &skill.manifest).unwrap();
    let approval = verify_mcp_skill(&root, skill.manifest.clone(), None, approval_context(&scope))
        .unwrap().unwrap();
    let reads = || requests(&root).iter().filter(|row| row["method"] == "resources/read").count();
    let first = server.verify_skill_files(&scope, &skill, &approval).unwrap();
    assert_eq!(first.files.len(), 512);
    let initial_reads = reads();
    assert_eq!(initial_reads, 512);
    let cached = server.verify_skill_files(&scope, &skill, &approval).unwrap();
    assert_eq!(cached.files.len(), 512);
    for batch in [&first, &cached] {
        let mut end = 0;
        for file in &batch.files {
            assert_eq!(file.offset, end);
            end += file.binding.bytes();
        }
        assert_eq!(batch.spool.metadata().unwrap().len(), end);
    }
    assert_eq!(reads(), initial_reads);
}

#[test]
fn p4_fix_skill_views_follow_grant_and_revocation() {
    let Some(root) = isolated(
        "mcp_client::skills::tests::p4_fix_skill_views_follow_grant_and_revocation",
    ) else {
        return;
    };
    declare(&root, json!({"srv01":stdio(&root, &["--scale-skills","1"])}));
    let lease = Session::start(&root, "skill-view").unwrap();
    scripted(&root, "skill-view", Some(&lease), false, false);
    let scope = scope(&root, "skill-view");
    let skill = connect(&scope, "srv01")
        .skill_get(&scope, "skill://bulk/skill-0/SKILL.md").unwrap();
    let args = args(&root, "skill-view");
    let mut conversation = crate::interactive::Conversation::for_test(args.clone());
    let mut check = |approved| {
        use crate::interactive::{Effect, View};
        let effects = conversation.submit("/skills", false).unwrap();
        let [Effect::View(View::Skills(data))] = effects.as_slice() else {
            panic!("missing skills view");
        };
        // This payload also backs the Web conversation-view endpoint.
        assert_eq!(data["skills"][0]["name"], "srv01:skill-0");
        assert_eq!(data["skills"][0]["approved"], approved);
        let lines = crate::terminal::test_skill_view_lines(data);
        let label = if approved { "承認済み" } else { "承認が必要" };
        assert!(lines.iter().any(|line| line.contains(label)), "{lines:?}");
    };
    check(false);
    grant_fixture_skill(&root, &skill.manifest).unwrap();
    check(true);
    let listed = crate::approvals::interactive::list(&args, "skill-view").unwrap();
    let record = listed["records"][0]["record_id"].as_str().unwrap();
    crate::approvals::interactive::revoke(&args, "skill-view", record).unwrap();
    check(false);
}
