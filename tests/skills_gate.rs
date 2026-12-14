#![cfg(feature = "standard")]

use serde_json::Value;
use std::{
    fs,
    path::PathBuf,
    process::{Command, Output},
    sync::atomic::{AtomicU64, Ordering},
};

const CAPTURE_PLUGIN: &str = r#"-- hrns-plugin: adds
print('SKILLS_HOST:'..type(host.skills_catalog))
hrns.on('harness_changed', function()
    print('HARNESS_CHANGED')
end)
hrns.on('request_ready', function(request)
    print('SHAPE:'..hrns.encode({tools=request.tools,messages=request.messages}))
end)
"#;

struct Fixture(PathBuf);

impl Fixture {
    fn new() -> Self {
        static NEXT: AtomicU64 = AtomicU64::new(0);
        let path = std::env::temp_dir().join(format!(
            "hrns-skills-gate-{}-{}",
            std::process::id(),
            NEXT.fetch_add(1, Ordering::Relaxed)
        ));
        fs::create_dir_all(path.join("workspace")).unwrap();
        fs::create_dir(path.join("home")).unwrap();
        fs::write(
            path.join("fixture.json"),
            r#"[{"role":"assistant","content":"ok"}]"#,
        )
        .unwrap();
        fs::write(path.join("capture.lua"), CAPTURE_PLUGIN).unwrap();
        Self(path)
    }

    fn command(&self, preset: &str) -> Command {
        let mut command = Command::new(env!("CARGO_BIN_EXE_hrns"));
        command
            .arg("--root")
            .arg(self.0.join("workspace"))
            .args(["--preset", preset, "--fixture"])
            .arg(self.0.join("fixture.json"))
            .arg("--plugin")
            .arg(self.0.join("capture.lua"))
            .env("HOME", self.0.join("home"))
            .env_remove("HRNS_MODEL")
            .env_remove("HRNS_API_KEY")
            .env_remove("HRNS_API_KEY_FILE")
            .env_remove("HRNS_EXTENSIONS")
            .env_remove("HRNS_LAUNCHED_BY_HRNS")
            .env_remove("HRNS_PARENT_PID");
        command
    }

    fn request(&self, command: &mut Command) -> (Value, String) {
        let text = stdout(command.args(["-p", "x"]));
        let request: Value = serde_json::from_str(field(&text, "SHAPE:")).unwrap();
        let root = self.0.join("workspace").canonicalize().unwrap();
        let normalized = request
            .to_string()
            .replace(root.to_str().unwrap(), "<workspace>")
            .replace(&format!("OS: {};", std::env::consts::OS), "OS: <os>;");
        (
            serde_json::from_str(&normalized).unwrap(),
            field(&text, "SKILLS_HOST:").to_owned(),
        )
    }
}

impl Drop for Fixture {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

fn stdout(command: &mut Command) -> String {
    let output = command.output().unwrap();
    assert!(output.status.success(), "{}", failure_text(&output));
    String::from_utf8(output.stdout).unwrap()
}

fn failure_text(output: &Output) -> String {
    String::from_utf8_lossy(&output.stderr).into_owned()
}

fn field<'a>(text: &'a str, prefix: &str) -> &'a str {
    text.lines()
        .find_map(|line| line.strip_prefix(prefix))
        .unwrap_or_else(|| panic!("missing {prefix} in {text:?}"))
}

#[test]
fn skills_with_no_catalog_keep_the_first_request_in_each_authority_shape() {
    for preset in ["standard", "full"] {
        if preset == "full" && !cfg!(feature = "full") {
            continue;
        }
        for flags in [&[][..], &["--read-only"][..], &["--no-exec"][..]] {
            let baseline = Fixture::new();
            let enabled = Fixture::new();
            let (ordinary, ordinary_host) = baseline.request(baseline.command(preset).args(flags));
            let (with_skills, skills_host) = enabled.request(
                enabled
                    .command(preset)
                    .args(flags)
                    .args(["--extensions", "+skills"]),
            );
            assert_eq!(ordinary_host, "nil");
            assert_eq!(skills_host, "function");
            for key in ["tools", "messages"] {
                assert_eq!(ordinary[key], with_skills[key], "{preset} {flags:?} {key}");
            }
        }
    }
}

#[test]
fn child_markers_disable_skill_discovery() {
    for marker in ["HRNS_LAUNCHED_BY_HRNS", "HRNS_PARENT_PID"] {
        let fixture = Fixture::new();
        let (_, host) = fixture.request(
            fixture
                .command("standard")
                .args(["--extensions", "+skills"])
                .env(
                    marker,
                    if marker == "HRNS_PARENT_PID" {
                        std::process::id().to_string()
                    } else {
                        "1".into()
                    },
                ),
        );
        assert_eq!(host, "nil", "{marker}");
    }
}

#[test]
fn tasks_cannot_select_skills() {
    let fixture = Fixture::new();
    let output = fixture
        .command("standard")
        .args([
            "--extensions",
            "+skills",
            "--task",
            "missing-task.json",
            "-p",
        ])
        .output()
        .unwrap();
    assert!(!output.status.success());
    let error = failure_text(&output);
    assert!(
        error.contains("child tasks cannot load the skills extension"),
        "{error}"
    );
}

#[test]
fn ui_skills_requires_the_launch_marker() {
    let fixture = Fixture::new();
    let output = fixture
        .command("standard")
        .args(["--ui-skills", "-p", "--json", "x"])
        .output()
        .unwrap();
    assert!(!output.status.success());
    let error = failure_text(&output);
    assert!(
        error.contains("invalid Full UI skills worker context"),
        "{error}"
    );
}

#[test]
fn minimum_does_not_register_skill_discovery() {
    let fixture = Fixture::new();
    let (_, host) = fixture.request(fixture.command("minimum").args(["--extensions", "+skills"]));
    assert_eq!(host, "nil");
}

#[cfg(feature = "full")]
#[test]
fn launched_ui_prompt_and_compact_workers_register_skills() {
    for selection in [None, Some("compaction")] {
        let fixture = Fixture::new();
        let command = || {
            let mut command = fixture.command("full");
            if let Some(selection) = selection {
                command.args(["--extensions", selection]);
            }
            command
                .args(["--ui-skills", "--json"])
                .env("HRNS_LAUNCHED_BY_HRNS", "1");
            command
        };
        let prompt = stdout(command().args(["--tui-ask-worker", "-p", "x"]));
        assert_eq!(field(&prompt, "SKILLS_HOST:"), "function");
        let compact = stdout(command().arg("--compact"));
        assert_eq!(field(&compact, "SKILLS_HOST:"), "function");
        assert!(
            !compact.lines().any(|line| line == "HARNESS_CHANGED"),
            "{compact}"
        );
    }
}
