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
fn overlay_and_cursor_excluded() {
    let Some(name) = fixture() else { return };
    let target = Target::find(&CString::new(name.clone()).unwrap(), false).unwrap();
    let before = target.capture().unwrap();
    let mut ui =
        overlay::Overlay::start(Mode::Background, &name, "fixture", "fixture", &target).unwrap();
    let [x, y, w, h] = target.bounds;
    ui.draw(json!({"rect":[x+40.,y+40.,w/2.,h/2.],"text":"overlay sentinel"}))
        .unwrap();
    for (point, ripple) in [
        ([x + w / 2., y + h / 2.], 0.),
        ([x + w / 3., y + h / 3.], 0.5),
    ] {
        ui.move_to(point, ripple, true).unwrap();
        std::thread::sleep(Duration::from_millis(200));
        assert!(ui.alive());
        assert!(
            before == target.capture().unwrap(),
            "overlay cursor or ripple changed the captured JPEG"
        );
    }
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
        apps: vec![target_app],
        max_steps: Some(1),
    };
    let mut mac = Mac::open(
        &job,
        &crate::config::Config::default(),
        "fixture",
        Launch::Probe,
    )
    .unwrap();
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
    let sheet = mac.observe().unwrap();
    assert!(sheet.surface.sheet);
    assert!(!sheet.ax.iter().any(|e| e.label == "Next"));
    let cancel = sheet
        .ax
        .iter()
        .position(|e| e.label == "Cancel" && e.press)
        .unwrap();
    assert_eq!(
        mac.prepare(&Command::Press(cancel + 1), &sheet)
            .unwrap_err()
            .to_string(),
        "confirmation_required"
    );
    // Preparation only. Reuse the pinned parent and never inject input.
    mac.input = drive::InputMode::Other(Mode::Background);
    let sheet = mac.observe().unwrap();
    let press = |label: &str| {
        Command::Press(
            sheet
                .ax
                .iter()
                .position(|e| e.label == label && e.press)
                .unwrap()
                + 1,
        )
    };
    for label in ["Default action", "Confirm Export"] {
        assert_eq!(
            mac.prepare(&press(label), &sheet).unwrap_err().to_string(),
            "confirmation_required"
        );
    }
    let cmd = press("JSON");
    let choice = mac.prepare(&cmd, &sheet).unwrap();
    assert_eq!(choice.role, "AXRadioButton");
    mac.recheck(mac.prepared.as_ref().unwrap(), &cmd, &choice)
        .unwrap();
}

#[test]
#[ignore = "requires a visible English benchmark fixture, Accessibility and Screen Recording"]
fn benchmark_targets() {
    let Some(target_app) = fixture() else { return };
    if unsafe { AXIsProcessTrusted() } == 0 {
        println!("SKIP: Accessibility permission required");
        return;
    }
    let job = Job {
        apps: vec![target_app],
        goal: "test".into(),
        mode: Mode::DryRun,
        max_steps: Some(1),
    };
    let mut mac = Mac::open(
        &job,
        &crate::config::Config::default(),
        "fixture",
        Launch::Probe,
    )
    .unwrap();
    let view = mac.observe().unwrap();
    assert!(mac.complete_tree());
    for cmd in [
        Command::Set(1, "test".into()),
        Command::Press(2),
        Command::Press(3),
    ] {
        assert!(mac.prepare(&cmd, &view).is_ok(), "{cmd:?} not available");
    }
    assert_eq!(
        spoken::exact("Press next", &view.ax),
        Some(Command::Press(3))
    );
}

#[test]
fn frame_loop_stops_before_the_next_motion_and_instant_draws_once() {
    let mut frames = Vec::new();
    animate(Duration::ZERO, &|| true, |t| {
        frames.push(t);
        Ok(())
    })
    .unwrap();
    assert_eq!(frames, [1.]);

    let active = std::cell::Cell::new(true);
    let result = animate(Duration::from_millis(600), &|| active.get(), |t| {
        assert!(t < 1.);
        active.set(false);
        Ok(())
    });
    assert_eq!(result.unwrap_err().to_string(), "cancelled");
}

fn background_fixture() -> Option<Mac> {
    let job = Job {
        apps: vec![fixture()?],
        goal: "probe".into(),
        mode: Mode::Background,
        max_steps: Some(1),
    };
    let mac = Mac::open(
        &job,
        &crate::config::Config::default(),
        "fixture",
        Launch::Probe,
    )
    .unwrap();
    assert!(mac.input.drive().is_none());
    Some(mac)
}

#[test]
#[ignore = "requires inactive benchmark fixture behind a separate window"]
fn covered_ax_operations() {
    let Some(mut mac) = background_fixture() else {
        return;
    };
    let mut view = mac.observe().unwrap();
    assert!(!view.surface.frontmost);
    let area = view
        .ax
        .iter()
        .position(|e| e.role == "AXScrollArea")
        .unwrap();
    let point = view.ax[area].center();
    for cmd in [
        Command::Scroll(point, 0, -360),
        Command::Scroll(point, 0, 360),
        Command::Set(1, "apple".into()),
        Command::Press(2),
        Command::Key("cmd+f".into()),
    ] {
        let target = mac.prepare(&cmd, &view).unwrap();
        let mut input = Dispatch::default();
        assert!(!consequential(&target.label));
        mac.dispatch(&cmd, &target, None, &|| true, &mut input)
            .unwrap();
        assert!(matches!(input.first_input, Some(Input::Ax(_))));
        mac.tick();
        let after = mac.observe().unwrap();
        assert!(!after.surface.frontmost);
        match cmd {
            Command::Set(..) => assert!(mac.value_matches(&cmd, &target)),
            Command::Press(_) => assert!(mac.lines.iter().any(|line| line == "Results for apple")),
            Command::Key(_) => assert!(after.ax.iter().any(|e| e.label == "Find" && e.set)),
            _ => assert_ne!(view.surface.content, after.surface.content),
        }
        view = after;
    }
}

#[test]
#[ignore = "requires inactive fixture with a secure field"]
fn secure_field_is_never_an_edit_target() {
    let Some(mut mac) = background_fixture() else {
        return;
    };
    let view = mac.observe().unwrap();
    let secure = mac
        .window
        .as_ref()
        .unwrap()
        .children(32)
        .into_iter()
        .find(|e| {
            e.belongs(mac.target.pid) && e.text("AXSubrole").as_deref() == Some("AXSecureTextField")
        })
        .unwrap();
    assert!(
        !mac.elements
            .iter()
            .any(|e| unsafe { CFEqual(e.0, secure.0) != 0 })
    );
    assert!(mac.prepare(&Command::Type("test".into()), &view).is_err());
    // Even if a previously ordinary retained field becomes secure, recheck
    // the native subrole immediately before accepting a set or insertion.
    let field = view.ax.iter().find(|e| e.set).unwrap();
    for cmd in [Command::Set(1, "test".into()), Command::Type("test".into())] {
        assert!(mac.recheck(&secure, &cmd, field).is_err());
    }
}

// Use an inactive, disposable keypad fixture. Exercise observe -> prepare ->
// gate_screen, without dispatching a Press or injecting a NativePress record.
#[test]
#[ignore = "requires a pinned inactive standard window with unique digit keys"]
fn l3fix9_background_keypad_retains_native_snapshot() {
    let job = Job {
        apps: vec![fixture().expect("fixture with Screen Recording")],
        goal: "probe".into(),
        mode: Mode::Background,
        max_steps: Some(1),
    };
    let mut config = crate::config::Config::default();
    config.desktop_ax_targets = Some(crate::config::AxTargets::Flat(vec![[
        "AXButton".into(),
        "1".into(),
    ]]));
    config.desktop_unattended = true;
    let mut mac = Mac::open(&job, &config, "fixture", Launch::Probe).unwrap();
    let view = mac.observe().unwrap();
    assert!(!view.surface.frontmost);
    let index = view
        .ax
        .iter()
        .position(|e| e.role == "AXButton" && e.label == "1")
        .unwrap();
    let target = mac.prepare(&Command::Press(index + 1), &view).unwrap();
    let screen = mac.gate_screen(&target).unwrap();
    let snapshot = screen.native.expect("missing native keypad proof");
    assert!(snapshot.same_app && snapshot.standard_window && snapshot.no_modals);
    assert!(snapshot.native_ancestors);
    assert_eq!(snapshot.matches, 1);
}

#[test]
#[ignore = "requires an inactive disposable native editor with document body #6"]
fn l3fix9_native_document_prepare_rechecks_handle_and_metadata() {
    let job = Job {
        apps: vec![fixture().expect("fixture with Screen Recording")],
        goal: "probe".into(),
        mode: Mode::Background,
        max_steps: Some(1),
    };
    let mut config = crate::config::Config::default();
    config.desktop_ax_targets = Some(crate::config::AxTargets::Flat(vec![[
        "AXTextArea".into(),
        String::new(),
    ]]));
    config.desktop_unattended = true;
    let mut mac = Mac::open(&job, &config, "fixture", Launch::Probe).unwrap();
    let view = mac.observe().unwrap();
    assert!(!view.surface.frontmost);
    let field = &mac.elements[5];
    assert!(matches!(field.attr_status("AXEnabled"), Err(-25205)));
    assert!(field.writable("AXValue"));
    let cmd = Command::Set(6, "Status: Approved".into());
    let target = mac.prepare(&cmd, &view).unwrap();
    assert_eq!(target.role, "AXTextArea");
    assert!(target.label.is_empty());
    mac.recheck(mac.prepared.as_ref().unwrap(), &cmd, &target)
        .unwrap();
}

#[test]
#[ignore = "requires the disposable Safari form and foreground Canary"]
fn background_safari_form() {
    let nonce = std::env::var("HRNS_TEST_SAFARI_FORM").unwrap();
    assert!(nonce.len() == 32 && nonce.bytes().all(|b| b.is_ascii_hexdigit()));
    let mut mac = background_fixture().unwrap();
    assert!(mac.background_safari());
    let mut view = mac.observe().unwrap();
    let fields = [
        ("Empty", "日本語😀"),
        ("Existing", "New"),
        ("Body", "one\ntwo"),
    ];
    for (i, (name, text)) in fields.iter().enumerate() {
        assert!(!view.surface.frontmost);
        let label = format!("{name}-{nonce}");
        let mut hits = view
            .ax
            .iter()
            .enumerate()
            .filter(|(_, e)| e.set && e.label == label);
        let n = hits.next().unwrap().0 + 1;
        assert!(hits.next().is_none());
        let cmd = Command::Set(n, text.to_string());
        let target = mac.prepare(&cmd, &view).unwrap();
        assert!(mac.gate_screen(&target).unwrap().in_web_area);
        let mut receipt = Dispatch::default();
        mac.dispatch(&cmd, &target, None, &|| true, &mut receipt)
            .unwrap();
        assert!(matches!(receipt.first_input, Some(Input::Ax(_))));
        assert_eq!(receipt.web_set.unwrap().readback, Some("match"));
        mac.tick();
        let after = mac.observe().unwrap();
        assert!(!after.surface.frontmost);
        assert_eq!(view.surface.generation, after.surface.generation);
        for (j, (name, value)) in fields.iter().enumerate() {
            let label = format!("{name}-{nonce}");
            let index = after
                .ax
                .iter()
                .position(|e| e.set && e.label == label)
                .unwrap();
            let expected = if j <= i {
                *value
            } else if j == 1 {
                "旧😀"
            } else {
                ""
            };
            assert!(mac.value_matches(&Command::Set(index + 1, expected.into()), &after.ax[index]));
        }
        view = after;
    }
}

pub(in crate::desktop) fn mac_with_scripted_overlay(
    mode: Mode,
) -> (Mac, std::os::unix::net::UnixStream) {
    let (mut overlay, peer) = overlay::scripted_overlay();
    overlay.cursor = Some([0., 0.]); // Exercise a draw timeout after startup.
    (
        Mac {
            apps: vec![],
            active: 0,
            tap: None,
            input: drive::InputMode::Other(mode),
            overlay: Some(overlay),
            overlay_lost: None,
            live_markers: None,
            restricted: false,
            chat_planner: false,
            joint_handles: Default::default(),
            joint_serial: 0,
            unattended_background: false,
            prepared: None,
            item_drag: None,
            rename: None,
            prepared_screen: None,
            web_set: None,
            interactive: true,
        },
        peer,
    )
}

#[test]
fn guide_drawing_timeout_is_fatal() {
    let (mut mac, _silent) = mac_with_scripted_overlay(Mode::Guide);
    let result = mac.preview(&Command::Say("test".into()), None);
    assert_eq!(result.unwrap_err().to_string(), "overlay_draw_timeout");
    assert!(mac.take_overlay_loss().is_none());
}

#[test]
fn background_cancel_during_draw_is_fatal() {
    use std::io::Read;

    let (mut mac, peer) = mac_with_scripted_overlay(Mode::Background);
    let result = mac.decorative(&|| true, |mac| {
        // Interrupt after the draw request is on the socket and before its reply.
        let requested = std::cell::Cell::new(false);
        peer.set_nonblocking(true).unwrap();
        let peer = std::cell::RefCell::new(peer);
        mac.overlay.as_mut().unwrap().draw_live(json!({"text":"test"}), &|| {
            if requested.get() {
                return false;
            }
            let mut byte = [0];
            peer.borrow_mut().read_exact(&mut byte).unwrap();
            assert_eq!(byte[0], b'{');
            requested.set(true);
            true
        })
    });
    assert_eq!(result.unwrap_err().to_string(), "cancelled");
    assert!(mac.take_overlay_loss().is_none());
    mac.dismiss();
}
