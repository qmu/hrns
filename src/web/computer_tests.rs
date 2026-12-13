use super::{Confined, Request, computer_get, decode};
use crate::computer_evidence::{LOG_LIMIT, PNG_SIGNATURE};
use serde_json::{Value, json};
use std::{fs, io::Write, os::unix::fs::symlink, path::PathBuf, time::UNIX_EPOCH};

const ID: &str = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa";
const NEWER_ID: &str = "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb";

struct Fixture {
    root: PathBuf,
    state: Confined,
    run: Confined,
}

impl Fixture {
    fn new() -> Self {
        let mut nonce = [0; 8];
        getrandom::getrandom(&mut nonce).unwrap();
        let root =
            std::env::temp_dir().join(format!("hrns-computer-web-{:x}", u64::from_ne_bytes(nonce)));
        fs::create_dir(&root).unwrap();
        let state = Confined::private_state(&root).unwrap();
        let parent = state.private_subdirectory("computer-use", true).unwrap();
        let run = parent.private_subdirectory(ID, true).unwrap();
        run.write_private(
            "steps.jsonl",
            b"{\"step\":1,\"actions\":[],\"provider_status\":\"actions\",\"error\":null}\n\
              {\"step\":2,\"actions\":null,\"provider_status\":\"failed\",\"error\":\"fixture\"}\n",
        )
        .unwrap();
        run.write_private("last.png", PNG_SIGNATURE).unwrap();
        run.write_private("step-1.png", PNG_SIGNATURE).unwrap();
        Self { root, state, run }
    }

    fn get(
        &self,
        path: &str,
        query: &[(&str, &str)],
    ) -> crate::error::Result<(&'static str, Vec<u8>)> {
        let request = Request {
            method: "GET".into(),
            path: format!("/api/computer/{path}"),
            query: query
                .iter()
                .map(|(k, v)| (k.to_string(), decode(v).unwrap()))
                .collect(),
            headers: Default::default(),
            body: Vec::new(),
        };
        Ok(computer_get(&request, &self.state)?.unwrap())
    }

    fn path(&self, name: &str) -> PathBuf {
        self.root.join(".hrns/computer-use").join(ID).join(name)
    }
}

impl Drop for Fixture {
    fn drop(&mut self) {
        fs::remove_dir_all(&self.root).unwrap();
    }
}

fn json_body(response: (&str, Vec<u8>)) -> Value {
    assert_eq!(response.0, "application/json");
    serde_json::from_slice(&response.1).unwrap()
}

#[test]
fn lists_newest_first_and_serves_legacy_and_numbered_images() {
    let fixture = Fixture::new();
    let parent = fixture
        .state
        .open_private_subdirectory("computer-use")
        .unwrap();
    let newer = parent.private_subdirectory(NEWER_ID, true).unwrap();
    newer.write_private("steps.jsonl", b"").unwrap();
    newer.write_private("last.png", PNG_SIGNATURE).unwrap();
    fixture
        .run
        .private_file("steps.jsonl", libc::O_RDONLY)
        .unwrap()
        .set_modified(UNIX_EPOCH)
        .unwrap();

    let list = json_body(fixture.get("runs", &[]).unwrap());
    assert_eq!(list["runs"][0]["id"], NEWER_ID);
    assert_eq!(
        list["runs"][1],
        json!({
            "id": ID, "modified_ms": 0, "steps": 2, "provider_status": "failed",
            "error": "fixture", "has_screenshots": true
        })
    );
    let legacy = json_body(fixture.get("run", &[("id", NEWER_ID)]).unwrap());
    assert_eq!(legacy["screenshots"], json!([]));
    assert_eq!(legacy["has_last"], true);
    let detail = json_body(fixture.get("run", &[("id", ID)]).unwrap());
    assert_eq!(detail["steps"][1]["step"], 2);
    assert_eq!(detail["screenshots"], json!([1]));
    assert_eq!(detail["has_last"], true);

    for step in ["last", "1"] {
        let (mime, body) = fixture
            .get("screenshot", &[("id", ID), ("step", step)])
            .unwrap();
        assert_eq!(mime, "image/png");
        assert_eq!(body.as_slice(), PNG_SIGNATURE);
    }
}

#[test]
fn rejects_invalid_ids_unknown_runs_and_invalid_steps() {
    let fixture = Fixture::new();
    for id in [
        "bad",
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA",
        "..%2F..%2Foutside",
        NEWER_ID,
    ] {
        assert!(fixture.get("run", &[("id", id)]).is_err());
        assert!(
            fixture
                .get("screenshot", &[("id", id), ("step", "last")])
                .is_err()
        );
    }
    for step in ["0", "61", "%2B1", "-1", "..%2Flast", "2"] {
        assert!(
            fixture
                .get("screenshot", &[("id", ID), ("step", step)])
                .is_err()
        );
    }
    assert!(fixture.get("run", &[]).is_err());
    assert!(fixture.get("screenshot", &[("id", ID)]).is_err());
}

#[test]
fn rejects_linked_non_png_and_oversized_images() {
    let fixture = Fixture::new();
    let png = fixture.path("last.png");
    let numbered = fixture.path("step-1.png");
    let request = || fixture.get("screenshot", &[("id", ID), ("step", "1")]);
    fs::remove_file(&numbered).unwrap();
    symlink(&png, &numbered).unwrap();
    assert!(request().is_err());
    fs::remove_file(&numbered).unwrap();
    fs::hard_link(&png, &numbered).unwrap();
    assert!(request().is_err());
    fs::remove_file(&numbered).unwrap();
    fixture.run.write_private("step-1.png", b"not PNG").unwrap();
    assert!(request().is_err());
    let mut file = fixture
        .run
        .private_file("step-1.png", libc::O_WRONLY)
        .unwrap();
    file.write_all(PNG_SIGNATURE).unwrap();
    file.set_len(1536 * 1024 + 1).unwrap();
    assert!(request().is_err());
    let detail = json_body(fixture.get("run", &[("id", ID)]).unwrap());
    assert_eq!(detail["screenshots"], json!([]));
}

#[test]
fn rejects_linked_directories_and_unsafe_logs() {
    let fixture = Fixture::new();
    let log = fixture.path("steps.jsonl");
    let other = fixture.path("copy");
    let detail = || fixture.get("run", &[("id", ID)]);
    fs::rename(&log, &other).unwrap();
    symlink(&other, &log).unwrap();
    assert!(detail().is_err());
    fs::remove_file(&log).unwrap();
    fs::hard_link(&other, &log).unwrap();
    assert!(detail().is_err());
    fs::remove_file(&log).unwrap();
    fixture
        .run
        .write_private("steps.jsonl", &vec![b' '; LOG_LIMIT + 1])
        .unwrap();
    assert!(detail().is_err());
    let list = json_body(fixture.get("runs", &[]).unwrap());
    assert_eq!(list["runs"], json!([]));

    symlink(
        fixture.path("last.png").parent().unwrap(),
        fixture.root.join(".hrns/computer-use").join(NEWER_ID),
    )
    .unwrap();
    assert!(
        fixture
            .get("screenshot", &[("id", NEWER_ID), ("step", "last")])
            .is_err()
    );
}
