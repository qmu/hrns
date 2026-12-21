//! Only an actual desktop request can prompt. Voice prefetch and fixture
//! probes check access silently, without consuming the process's first prompt.
use super::{AXIsProcessTrusted, CGPreflightScreenCaptureAccess, Launch, ancestry};
use crate::error::Result;
use std::sync::atomic::{AtomicU8, Ordering};

unsafe extern "C" {
    fn desktop_request_accessibility();
    fn CGRequestScreenCaptureAccess() -> bool;
    fn desktop_open_privacy(accessibility: bool);
    fn desktop_responsible_pid(pid: i32) -> i32;
}

const AX: u8 = 1;
const SCREEN: u8 = 2;
const BOTH: u8 = AX | SCREEN;

struct Request {
    permissions: u8,
    open_settings: bool,
}

fn first_requests(launch: Launch, missing: u8, requested: &AtomicU8) -> Option<Request> {
    if matches!(launch, Launch::Web | Launch::Probe) {
        return None;
    }
    let permissions = missing & !requested.fetch_or(missing, Ordering::Relaxed);
    (permissions != 0).then_some(Request {
        permissions,
        open_settings: launch == Launch::Tui,
    })
}

fn owner() -> &'static str {
    let pid = std::process::id() as i32;
    let reported = unsafe { desktop_responsible_pid(pid) };
    responsible(pid, reported, app, || ancestry(pid).unwrap_or_default())
}

pub(super) fn input_message() -> String {
    format!("Mac のシステム設定で{}に入力監視を許可してください。", owner())
}

pub(super) fn check(launch: Launch) -> Result<()> {
    static REQUESTED: AtomicU8 = AtomicU8::new(0);
    let mut missing = 0;
    if unsafe { AXIsProcessTrusted() } == 0 {
        missing |= AX;
    }
    if !unsafe { CGPreflightScreenCaptureAccess() } {
        missing |= SCREEN;
    }
    if missing == 0 {
        return Ok(());
    }

    if launch == Launch::Web {
        bail!("{}", web_message(missing, owner()))
    }
    if let Some(first) = first_requests(launch, missing, &REQUESTED) {
        eprintln!("hrns: {}", message(missing, owner()));
        for permission in [AX, SCREEN] {
            if first.permissions & permission == 0 {
                continue;
            }
            unsafe {
                if permission == AX {
                    desktop_request_accessibility();
                } else {
                    CGRequestScreenCaptureAccess();
                }
                if first.open_settings {
                    desktop_open_privacy(permission == AX);
                }
            }
        }
    }
    // A request is not a grant. Keep the existing tool reasons, and check
    // the actual OS permissions again on the next operation.
    if missing & AX != 0 {
        bail!("Accessibility permission required")
    }
    bail!("Screen Recording permission required")
}

// Never interpolate a process name, path, PID or window title into output.
fn app(pid: i32) -> Option<&'static str> {
    let mut path = [0u8; 4096];
    let n = unsafe { libc::proc_pidpath(pid, path.as_mut_ptr().cast(), path.len() as u32) };
    if n <= 0 {
        return None;
    }
    let name = std::str::from_utf8(&path[..n as usize])
        .ok()?
        .trim_end_matches('\0')
        .rsplit('/')
        .next()?;
    Some(match name {
        "hrns" => "hrns",
        "tmux" => "tmux",
        "Terminal" => "ターミナル (Terminal)",
        "iTerm2" | "iTerm" => "iTerm2",
        "ghostty" | "Ghostty" => "Ghostty",
        "WezTerm" | "wezterm-gui" => "WezTerm",
        "kitty" => "kitty",
        "Alacritty" | "alacritty" => "Alacritty",
        "Warp" | "stable" if path.starts_with(b"/Applications/Warp.app/") => "Warp",
        "Code" | "Code Helper" => "Visual Studio Code",
        "Codex" => "Codex",
        _ => return None,
    })
}

fn responsible(
    pid: i32,
    reported: i32,
    lookup: impl Fn(i32) -> Option<&'static str>,
    parents: impl FnOnce() -> Vec<i32>,
) -> &'static str {
    if reported == pid {
        return "hrns";
    }
    if reported > 1 {
        return lookup(reported).unwrap_or("起動元アプリ（システム設定で確認）");
    }
    // Without the optional OS symbol, skip shells and the TUI parent itself.
    parents()
        .into_iter()
        .filter(|&p| p != pid)
        .filter_map(lookup)
        .find(|&name| name != "hrns")
        .unwrap_or("システム設定に表示されたアプリ")
}

fn web_message(missing: u8, owner: &'static str) -> String {
    let permissions = match missing {
        BOTH => "アクセシビリティと画面収録",
        AX => "アクセシビリティ",
        SCREEN => "画面収録",
        _ => unreachable!(),
    };
    format!("システム設定で{owner}に{permissions}を許可し、再実行してください。")
}

fn message(missing: u8, owner: &'static str) -> String {
    let hint = if owner == "hrns" {
        ""
    } else {
        "hrns 自身を登録するには launchd から直接起動してください。"
    };
    format!("{}{hint}", web_message(missing, owner))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn prompts_are_once_per_permission_and_probes_are_silent() {
        let requested = AtomicU8::new(0);
        assert!(first_requests(Launch::Web, BOTH, &requested).is_none());
        assert!(first_requests(Launch::Probe, BOTH, &requested).is_none());
        let first = first_requests(Launch::Headless, AX, &requested).unwrap();
        assert_eq!(first.permissions, AX);
        assert!(!first.open_settings);
        let second = first_requests(Launch::Tui, BOTH, &requested).unwrap();
        assert_eq!(second.permissions, SCREEN);
        assert!(second.open_settings);
        assert!(first_requests(Launch::Tui, BOTH, &requested).is_none());
        let both = first_requests(Launch::Tui, BOTH, &AtomicU8::new(0)).unwrap();
        assert_eq!(both.permissions, BOTH);
    }

    #[test]
    fn reported_owner_wins_over_ancestry_and_unknown_names_stay_private() {
        let lookup = |pid| match pid {
            9 => Some("hrns"),
            7 => Some("tmux"),
            6 => Some("iTerm2"),
            _ => None,
        };
        let owner = |reported| responsible(10, reported, lookup, || vec![10, 9, 8, 7, 6]);
        assert_eq!(owner(10), "hrns");
        assert_eq!(owner(9), "hrns");
        assert_eq!(owner(6), "iTerm2");
        assert_eq!(owner(8), "起動元アプリ（システム設定で確認）");
        assert_eq!(owner(-1), "tmux");
        assert_eq!(
            responsible(10, 0, lookup, Vec::new),
            "システム設定に表示されたアプリ"
        );
    }

    #[test]
    fn one_line_names_only_missing_permissions_and_explains_external_attribution() {
        assert_eq!(web_message(SCREEN, "tmux"), "システム設定でtmuxに画面収録を許可し、再実行してください。");
        let ax = message(AX, "hrns");
        assert!(ax.contains("hrnsにアクセシビリティ"));
        assert!(!ax.contains("画面収録") && !ax.contains("launchd"));
        let screen = message(SCREEN, "tmux");
        assert!(screen.contains("tmuxに画面収録") && screen.contains("launchd"));
        assert!(!screen.contains("アクセシビリティ"));
        let both = message(BOTH, "iTerm2");
        assert_eq!(both.lines().count(), 1);
        assert!(both.contains("iTerm2にアクセシビリティと画面収録"));
    }
}
