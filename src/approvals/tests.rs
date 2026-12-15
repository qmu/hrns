use super::*;
use std::os::unix::fs::{PermissionsExt, symlink};

pub(super) struct Home(pub(super) std::path::PathBuf);
impl Home {
    pub(super) fn new() -> Self {
        let path = std::env::temp_dir()
            .canonicalize()
            .unwrap()
            .join(crate::execution_journal::owner().unwrap());
        std::fs::create_dir(&path).unwrap();
        Self(path)
    }
}
impl Drop for Home {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.0);
    }
}

#[test]
fn approval_store_rejects_unsafe_paths_and_leaves_missing_store_absent() {
    let home = Home::new();
    assert!(store::Store::at(&home.0, false).unwrap().is_none());
    assert!(!home.0.join(".local").exists());
    for (component, mode) in [
        (".local", 0o755),
        ("share", 0o755),
        ("hrns", 0o700),
        ("approvals", 0o700),
    ] {
        let suffix = crate::task_roots::APPROVAL_ROOT
            .split('/')
            .take_while(|part| *part != component);
        let path = suffix
            .fold(home.0.clone(), |path, part| path.join(part))
            .join(component);
        symlink(&home.0, &path).unwrap();
        assert!(store::Store::at(&home.0, true).is_err());
        std::fs::remove_file(&path).unwrap();
        std::fs::create_dir(&path).unwrap();
        std::fs::set_permissions(&path, std::fs::Permissions::from_mode(mode | 0o020)).unwrap();
        assert!(store::Store::at(&home.0, false).is_err());
        std::fs::set_permissions(path, std::fs::Permissions::from_mode(mode)).unwrap();
    }
    let directory = home.0.join(crate::task_roots::APPROVAL_ROOT);
    let records = directory.join("records.json");
    let outside = home.0.join("outside");
    std::fs::write(&outside, b"{}").unwrap();
    for symbolic in [true, false] {
        std::fs::set_permissions(&outside, std::fs::Permissions::from_mode(0o600)).unwrap();
        if symbolic {
            symlink(&outside, &records).unwrap();
        } else {
            std::fs::hard_link(&outside, &records).unwrap();
        }
        assert!(
            store::Store::at(&home.0, false)
                .unwrap()
                .unwrap()
                .records()
                .is_err()
        );
        std::fs::remove_file(&records).unwrap();
    }
    use std::os::unix::ffi::OsStrExt;
    let fifo = std::ffi::CString::new(records.as_os_str().as_bytes()).unwrap();
    assert_eq!(unsafe { libc::mkfifo(fifo.as_ptr(), 0o600) }, 0);
    assert!(
        store::Store::at(&home.0, false)
            .unwrap()
            .unwrap()
            .records()
            .is_err()
    );
    std::fs::remove_file(&records).unwrap();
    symlink(&outside, directory.join("lock")).unwrap();
    assert!(store::Store::at(&home.0, false).is_err());
}

#[test]
fn approval_store_serializes_grants_and_revocation_and_rotates_audit() {
    use std::os::unix::fs::OpenOptionsExt;
    let home = Home::new();
    let make = || {
        proposal(
            &home.0,
            "alpha",
            &serde_json::json!({
                "type":"http","url":"http://localhost:1/mcp","headers":{"X-Test":"audit-secret"}
            }),
        )
        .unwrap()
        .0
    };
    let path = home.0.join(crate::task_roots::APPROVAL_ROOT);
    let store = store::Store::at(&home.0, true).unwrap().unwrap();
    std::fs::OpenOptions::new()
        .create_new(true)
        .write(true)
        .mode(0o600)
        .open(path.join("audit.jsonl"))
        .unwrap()
        .set_len(4 * 1024 * 1024)
        .unwrap();
    std::thread::scope(|threads| {
        for _ in 0..4 {
            threads.spawn(|| {
                let store = store::Store::at(&home.0, true).unwrap().unwrap();
                let proposal = make();
                let scope = Scope::Persistent {
                    workspace_sha256: proposal.workspace_sha256.clone(),
                };
                let record = store.grant(proposal, scope, 60).unwrap();
                store
                    .revoke(|row| row.record_id == record.record_id)
                    .unwrap();
            });
        }
    });
    let records = store.records().unwrap().records;
    assert_eq!(records.len(), 4);
    for (i, record) in records.iter().enumerate() {
        assert_eq!(record.approval_generation, i as u64 + 1);
        assert!(!record.active(now()));
    }
    assert_eq!(
        path.join("audit.jsonl.1").metadata().unwrap().len(),
        4 * 1024 * 1024
    );
    let audit = std::fs::read_to_string(path.join("audit.jsonl")).unwrap();
    assert!(audit.contains("granted") && audit.contains("revoked"));
    assert!(!audit.contains("audit-secret"));
}

#[test]
fn approval_store_matches_only_live_session_leases() {
    use std::io::Write;
    use std::os::{
        fd::AsRawFd,
        unix::fs::{DirBuilderExt, OpenOptionsExt},
    };
    let home = Home::new();
    let store = store::Store::at(&home.0, true).unwrap().unwrap();
    let (proposal, _) = proposal(
        &home.0,
        "alpha",
        &serde_json::json!({
            "type":"http","url":"http://localhost:1/mcp"
        }),
    )
    .unwrap();
    let workspace = proposal.workspace_sha256.clone().unwrap();
    let session = "main";
    let nonce = "e".repeat(32);
    let sessions = home
        .0
        .join(crate::task_roots::APPROVAL_ROOT)
        .join("sessions");
    std::fs::DirBuilder::new()
        .mode(0o700)
        .create(&sessions)
        .unwrap();
    let mut lease = std::fs::OpenOptions::new()
        .write(true)
        .create_new(true)
        .mode(0o600)
        .open(sessions.join(format!("{nonce}.json")))
        .unwrap();
    let expires = now() + 60;
    write!(
        lease,
        "{}",
        serde_json::json!({"workspace_sha256":workspace,"session_name":session,
        "session_nonce":nonce,"expires_unix":expires})
    )
    .unwrap();
    let scope = Scope::Session {
        workspace_sha256: workspace.clone(),
        session_name: session.into(),
        session_nonce: nonce.clone(),
    };
    assert!(store.grant(proposal.clone(), scope.clone(), 60).is_err());
    assert_eq!(unsafe { libc::flock(lease.as_raw_fd(), libc::LOCK_EX) }, 0);
    let row = store.grant(proposal.clone(), scope, 60).unwrap();
    assert!(!row.matches(&proposal, now()));
    assert!(
        store
            .live_session(&workspace, session, &nonce, now())
            .unwrap()
    );
    assert!(
        !store
            .live_session(&workspace, "other", &nonce, now())
            .unwrap()
    );
    assert!(
        !store
            .live_session(&workspace, session, &nonce, expires)
            .unwrap()
    );
    drop(lease);
    assert!(
        !store
            .live_session(&workspace, session, &nonce, now())
            .unwrap()
    );
}

#[test]
fn approval_store_distinguishes_matching_expiry_from_a_missing_binding() {
    let home = Home::new();
    let store = store::Store::at(&home.0, true).unwrap().unwrap();
    let (proposal, _) = proposal(
        &home.0,
        "alpha",
        &serde_json::json!({
            "type":"http","url":"http://localhost:1/mcp"
        }),
    )
    .unwrap();
    let scope = Scope::Persistent {
        workspace_sha256: proposal.workspace_sha256.clone(),
    };
    let record = store.grant(proposal.clone(), scope, 60).unwrap();
    assert!(matches!(
        store.persistent(&proposal, record.created_unix).unwrap(),
        PersistentApproval::Active(_)
    ));
    assert!(matches!(
        store.persistent(&proposal, record.expires_unix).unwrap(),
        PersistentApproval::Expired
    ));
    store
        .revoke(|row| row.record_id == record.record_id)
        .unwrap();
    assert!(matches!(
        store.persistent(&proposal, record.expires_unix).unwrap(),
        PersistentApproval::Missing
    ));
}

#[test]
fn approval_store_reserves_capacity_for_single_and_bulk_revocation() {
    let home = Home::new();
    let store = store::Store::at(&home.0, true).unwrap().unwrap();
    let make = |i, size| {
        let (mut proposal, _) = proposal(
            &home.0,
            &format!("server{i}"),
            &serde_json::json!({"type":"http","url":"http://localhost:1/mcp"}),
        )
        .unwrap();
        proposal
            .summary
            .fields
            .push(("tools".into(), "x".repeat(size)));
        proposal
    };
    let grant = |proposal: Proposal| {
        let scope = Scope::Persistent {
            workspace_sha256: proposal.workspace_sha256.clone(),
        };
        store.grant(proposal, scope, 300)
    };

    let accepted: Vec<_> = (0..128)
        .map(|i| make(i, 4096))
        .take_while(|proposal| grant(proposal.clone()).is_ok())
        .collect();
    assert!(accepted.len() > 100 && accepted.len() < 128);
    // Try shorter rows until even a minimal proposal no longer fits.
    for size in (0..4096).step_by(16).rev() {
        if grant(make(128, size)).is_ok() {
            break;
        }
    }
    assert!(grant(make(129, 0)).is_err());

    let path = home
        .0
        .join(crate::task_roots::APPROVAL_ROOT)
        .join("records.json");
    let bytes = std::fs::read(&path).unwrap();
    let mut fully_revoked: serde_json::Value = serde_json::from_slice(&bytes).unwrap();
    for row in fully_revoked["records"].as_array_mut().unwrap() {
        if row["revoked_unix"].is_null() {
            row["revoked_unix"] = serde_json::json!(u64::MAX);
            row["revoked_reason"] = serde_json::json!("user_revoked");
        }
    }
    assert!(serde_json::to_vec(&fully_revoked).unwrap().len() <= 512 * 1024);

    let first = &accepted[0];
    assert_eq!(
        store.revoke(|row| row.same_binding(first)).unwrap().len(),
        1
    );
    let reopened = store::Store::at(&home.0, false).unwrap().unwrap();
    assert!(matches!(
        reopened.persistent(first, now()).unwrap(),
        PersistentApproval::Missing
    ));
    assert!(matches!(
        reopened.persistent(&accepted[1], now()).unwrap(),
        PersistentApproval::Active(_)
    ));
    assert!(reopened.revoke(|_| true).unwrap().len() >= accepted.len() - 1);
    let reopened = store::Store::at(&home.0, false).unwrap().unwrap();
    for proposal in &accepted {
        assert!(matches!(
            reopened.persistent(proposal, now()).unwrap(),
            PersistentApproval::Missing
        ));
    }
}

#[test]
fn approval_store_parallel_inspectors_reject_a_killed_parent() {
    use std::{
        io::{BufRead, BufReader, Write},
        os::{
            fd::AsRawFd,
            unix::fs::{DirBuilderExt, OpenOptionsExt},
        },
        process::{Command, Stdio},
        sync::Barrier,
    };
    let home = Home::new();
    let store = store::Store::at(&home.0, true).unwrap().unwrap();
    let workspace = "a".repeat(64);
    let nonce = "b".repeat(32);
    let sessions = home
        .0
        .join(crate::task_roots::APPROVAL_ROOT)
        .join("sessions");
    std::fs::DirBuilder::new()
        .mode(0o700)
        .create(&sessions)
        .unwrap();
    let path = sessions.join(format!("{nonce}.json"));
    let mut lease = std::fs::OpenOptions::new()
        .write(true)
        .create_new(true)
        .mode(0o600)
        .open(&path)
        .unwrap();
    writeln!(
        lease,
        "{}",
        serde_json::json!({"workspace_sha256":workspace,
        "session_name":"main","session_nonce":nonce,"expires_unix":now() + 60})
    )
    .unwrap();
    drop(lease);
    let mut parent = Command::new("python3")
        .args(["-c", "import fcntl, signal, sys; lease = open(sys.argv[1]); fcntl.flock(lease, fcntl.LOCK_EX); print('locked', flush=True); signal.pause()"])
        .arg(&path).stdout(Stdio::piped()).spawn().unwrap();
    let mut ready = String::new();
    BufReader::new(parent.stdout.take().unwrap())
        .read_line(&mut ready)
        .unwrap();
    assert_eq!(ready.trim(), "locked");
    let live = store.live_session(&workspace, "main", &nonce, now());
    parent.kill().unwrap();
    parent.wait().unwrap();
    assert!(live.unwrap());

    // Hold a shared inspection lock across the concurrent checks to make the
    // overlap deterministic even when the checks themselves run serially.
    let inspecting = std::fs::File::open(&path).unwrap();
    assert_eq!(
        unsafe { libc::flock(inspecting.as_raw_fd(), libc::LOCK_SH | libc::LOCK_NB) },
        0
    );
    let start = Barrier::new(4);
    std::thread::scope(|threads| {
        for _ in 0..4 {
            threads.spawn(|| {
                start.wait();
                assert!(
                    !store
                        .live_session(&workspace, "main", &nonce, now())
                        .unwrap()
                );
            });
        }
    });
}

#[test]
fn approval_store_accepts_shared_hrns_state_that_others_cannot_write() {
    // ~/.local/share/hrns is commonly 0755 because other hrns state lives there.
    let home = Home::new();
    let shared = home.0.join(".local/share/hrns");
    std::fs::create_dir_all(&shared).unwrap();
    for path in [home.0.join(".local"), home.0.join(".local/share"), shared.clone()] {
        std::fs::set_permissions(&path, std::fs::Permissions::from_mode(0o755)).unwrap();
    }
    assert!(store::Store::at(&home.0, true).unwrap().is_some());
    let approvals = home.0.join(crate::task_roots::APPROVAL_ROOT);
    assert_eq!(std::fs::metadata(&approvals).unwrap().permissions().mode() & 0o777, 0o700);
    std::fs::set_permissions(&approvals, std::fs::Permissions::from_mode(0o750)).unwrap();
    assert!(store::Store::at(&home.0, false).is_err());
    std::fs::set_permissions(&approvals, std::fs::Permissions::from_mode(0o700)).unwrap();
    std::fs::set_permissions(&shared, std::fs::Permissions::from_mode(0o775)).unwrap();
    assert!(store::Store::at(&home.0, false).is_err());
}


#[test]
fn interactive_parent_lease_only_authorizes_its_own_session_and_lifetime() {
    let home = Home::new();
    let workspace = workspace_digest(&home.0).unwrap();
    let store = store::Store::at(&home.0, true).unwrap().unwrap();
    let lease = store.start_session(&workspace, "main").unwrap();
    let nonce = lease.nonce().to_owned();
    assert!(store.live_session(&workspace, "main", &nonce, now()).unwrap());
    assert!(!store.live_session(&workspace, "other", &nonce, now()).unwrap());
    drop(lease);
    assert!(!store.live_session(&workspace, "main", &nonce, now()).unwrap());
}

#[test]
fn interactive_dialog_rederives_the_cli_proposal_and_rejects_changed_content() {
    use crate::interactive::Question;
    use serde_json::json;

    let home = Home::new();
    let file = home.0.join(".mcp.json");
    let configure = |port| std::fs::write(&file, json!({"mcpServers":{"alpha":{
        "type":"http","url":format!("http://127.0.0.1:{port}/mcp")
    }}}).to_string()).unwrap();
    configure(12345);
    let proposal = cli::workspace_proposal(&home.0, "alpha").unwrap();
    let message = json!({"number":1,"kind":"approval","subject_kind":"workspace_mcp_server",
        "target_name":"alpha","expected_sha256":proposal.binding_sha256});
    let question = Question::parse(&home.0, &message, None).unwrap();
    assert!(question.text.contains(&proposal.binding_sha256));
    assert!(question.text.contains("http://127.0.0.1:12345/mcp"));
    let pending = question.approval.unwrap();
    let expected = serde_json::to_value(proposal).unwrap();
    assert_eq!(pending.display()["summary"], expected["summary"]);
    let store = store::Store::at(&home.0, true).unwrap().unwrap();
    let session = interactive::Session::start_in(&store, workspace_digest(&home.0).unwrap(), "main").unwrap();
    assert!(pending.decide_in(&store, &home.0, "other", &session, "persistent", "test").is_err());
    pending.decide_in(&store, &home.0, "main", &session, "deny", "test").unwrap();
    assert!(store.records().unwrap().records.is_empty());
    assert!(!session.can_prompt(pending.digest()));
    pending.decide_in(&store, &home.0, "main", &session, "session", "test").unwrap();
    pending.decide_in(&store, &home.0, "main", &session, "persistent", "test").unwrap();
    let rows = store.records().unwrap().records;
    assert_eq!(rows.iter().map(|row| row.scope.kind()).collect::<Vec<_>>(), ["session", "persistent"]);
    assert!(rows.iter().all(|row| row.binding_sha256 == pending.digest()));
    let mut forged = message.clone();
    forged["expected_sha256"] = json!("0".repeat(64));
    assert!(Question::parse(&home.0, &forged, None).is_err());
    configure(12346);
    assert!(pending.decide_in(&store, &home.0, "main", &session, "persistent", "test").is_err());
    assert_eq!(store.records().unwrap().records.len(), 2);
    assert!(Question::parse(&home.0, &message, None).is_err());
}
