use super::*;
use std::sync::mpsc;

struct Store(PathBuf);

impl Store {
    fn new() -> Self {
        let path = std::env::temp_dir().join(format!("hrns-oauth-test-{}", random(16).unwrap()));
        std::fs::create_dir(&path).unwrap();
        Self(path)
    }

    fn open(&self) -> Confined {
        Confined::private_state(&self.0).unwrap()
    }
}

impl Drop for Store {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.0);
    }
}

fn entry(store: &Store, name: &str) -> Entry {
    Entry::new(&store.0, name, "workspace", "https://mcp.example.invalid/mcp").unwrap()
}

fn record(entry: &Entry, token: &str) -> Value {
    let mut record = json!({"access_token":token,"refresh_token":"fixture-refresh",
        "token_endpoint":"https://mcp.example.invalid/token","client_id":"fixture","expires_at":1});
    entry.stamp(&mut record).unwrap();
    record
}

#[test]
fn logout_supersedes_pending_login() {
    let store = Store::new();
    let dir = store.open();
    let entry = entry(&store, "work");
    let pending = begin_login(&dir, &entry).unwrap();
    assert!(!logout_in(&dir, &entry).unwrap());
    let completion = finish_login(&dir, &entry, &pending, &record(&entry, "fixture-access"));
    assert!(completion.is_err(), "a pending login completed after logout");
    assert!(entry.load(&dir).unwrap().is_none());
    assert!(dir.private_leaf_exists(&entry.signed_out()).unwrap());
}

#[test]
fn later_login_supersedes_earlier_login() {
    let store = Store::new();
    let dir = store.open();
    let entry = entry(&store, "work");
    let earlier = begin_login(&dir, &entry).unwrap();
    let later = begin_login(&dir, &entry).unwrap();
    let latest = record(&entry, "fixture-latest");
    finish_login(&dir, &entry, &later, &latest).unwrap();
    let completion = finish_login(&dir, &entry, &earlier, &record(&entry, "fixture-earlier"));
    assert!(completion.is_err(), "an earlier login overwrote a later login");
    assert_eq!(entry.load(&dir).unwrap(), Some(latest));
}

#[test]
fn legacy_adoption_supersedes_pending_login() {
    let store = Store::new();
    let dir = store.open();
    let entry = entry(&store, "work");
    let pending = begin_login(&dir, &entry).unwrap();
    dir.write_private(&entry.legacy_files[0],
        &serde_json::to_vec(&json!({"server":entry.server,"access_token":"fixture-adopted"})).unwrap()).unwrap();
    let adopted = credential_in(&dir, &entry, true, true, |_, _| unreachable!()).unwrap().unwrap();
    let completion = finish_login(&dir, &entry, &pending, &record(&entry, "fixture-browser"));
    assert!(completion.is_err(), "a pending login overwrote a legacy adoption");
    assert_eq!(entry.load(&dir).unwrap().unwrap()["generation_id"], adopted.generation_id);
}

#[test]
fn refresh_serializes_requests_per_entry() {
    let store = Store::new();
    let dir = store.open();
    let work = entry(&store, "work");
    let oss = entry(&store, "oss");
    let original = record(&work, "fixture-work");
    work.save(&dir, &original).unwrap();
    oss.save(&dir, &record(&oss, "fixture-oss")).unwrap();
    let (first_started, first_request) = mpsc::channel();
    let (release, hold) = mpsc::channel();
    let (second_started, second_request) = mpsc::channel();
    let (other_finished, other_result) = mpsc::channel();
    let timeout = Duration::from_secs(5);

    std::thread::scope(|scope| {
        let first = scope.spawn(|| credential_in(&dir, &work, true, false, move |_, _| {
            first_started.send(()).unwrap();
            hold.recv_timeout(timeout).unwrap();
            Ok(json!({"access_token":"fixture-work-fresh","expires_in":3600}))
        }));
        first_request.recv_timeout(timeout).unwrap();
        let second = scope.spawn(|| credential_in(&dir, &work, true, false, move |_, _| {
            second_started.send(()).unwrap();
            Ok(json!({"access_token":"fixture-duplicate","expires_in":3600}))
        }));
        scope.spawn(|| {
            let result = credential_in(&dir, &oss, true, false, |_, _| {
                Ok(json!({"access_token":"fixture-oss-fresh","expires_in":3600}))
            });
            other_finished.send(result.unwrap().unwrap().token).unwrap();
        });
        let independent = other_result.recv_timeout(Duration::from_secs(2));
        let duplicate_request = second_request.recv_timeout(Duration::from_millis(400)).is_ok();
        release.send(()).unwrap();
        assert_eq!(independent.unwrap(), "fixture-oss-fresh");
        assert!(!duplicate_request, "a second refresh started for the same entry");
        let first = first.join().unwrap().unwrap().unwrap();
        let second = second.join().unwrap().unwrap().unwrap();
        assert_eq!(first.token, "fixture-work-fresh");
        assert_eq!(first.digest, second.digest);
        assert_eq!(Some(first.generation_id.as_str()), generation(&original));
    });
}
