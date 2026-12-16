//! Opt-in macOS fixture probes driven by eval/test_native_desktop_safety.py.
//! No production bypass for approval and no keyboard or click injection.
use super::*;

fn fixture() -> Option<String> {
    if !unsafe { CGPreflightScreenCaptureAccess() } {
        println!("SKIP: Screen Recording permission required");
        return None;
    }
    Some(std::env::var("HRNS_TEST_FIXTURE_APP").unwrap())
}

#[test]
#[ignore = "requires visible Swift fixture and Screen Recording"]
fn overlay_excluded() {
    let Some(name) = fixture() else { return };
    let target = Target::find(&CString::new(name.clone()).unwrap()).unwrap();
    let before = target.capture().unwrap();
    let mut ui =
        overlay::Overlay::start(Mode::Guide, &name, "fixture", "fixture", target.bounds).unwrap();
    let [x, y, w, h] = target.bounds;
    ui.draw(json!({"rect":[x+40.,y+40.,w/2.,h/2.],"text":"overlay sentinel"}))
        .unwrap();
    std::thread::sleep(Duration::from_millis(200));
    assert!(ui.alive());
    assert!(
        before == target.capture().unwrap(),
        "overlay changed the captured JPEG"
    );
}

#[test]
#[ignore = "requires visible Swift fixture, Accessibility and Screen Recording"]
fn modal_invalidates() {
    let Some(target_app) = fixture() else { return };
    if unsafe { AXIsProcessTrusted() } == 0 {
        println!("SKIP: Accessibility permission required");
        return;
    }
    let job = Job {
        mode: Mode::DryRun,
        goal: "test".into(),
        target_app,
        max_steps: Some(1),
    };
    let mut mac = Mac::open(&job, &crate::config::Config::default(), "fixture", false).unwrap();
    let view = mac.observe().unwrap();
    let cmd = Command::Press(view.ax.iter().position(|e| e.label == "Next").unwrap() + 1);
    let e = mac.prepare(&cmd, &view).unwrap();
    let element = mac.prepared.as_ref().unwrap();
    let binding = cmd.approval(&e, &view.jpeg);
    mac.validate_approval(element, &cmd, &e, binding).unwrap();
    let swap = std::env::var("HRNS_TEST_FIXTURE_SWAP").unwrap();
    std::fs::write(&swap, []).unwrap();
    let ready = std::path::PathBuf::from(format!("{swap}.ready"));
    let start = Instant::now();
    while !ready.exists() {
        assert!(start.elapsed() < Duration::from_secs(5));
        std::thread::sleep(Duration::from_millis(25));
    }
    std::thread::sleep(Duration::from_millis(500));
    assert_eq!(
        mac.validate_approval(element, &cmd, &e, binding)
            .unwrap_err()
            .to_string(),
        "target_changed"
    );
}
