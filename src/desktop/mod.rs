//! Full parent only. Neither the decision model nor the text actor holds an OS handle.
use crate::{
    config::{Access, Args, Config},
    provider::Provider,
    secret_broker::Broker,
};
use serde_json::{Value, json};
use std::path::Path;

#[cfg(all(feature = "full", target_os = "macos"))]
mod macos;
#[cfg(target_os = "macos")]
pub(crate) mod live;
#[cfg(target_os = "macos")]
pub(crate) use macos::receive_frame;
#[cfg(any(target_os = "macos", test))]
pub(crate) mod voice;
#[cfg(target_os = "macos")]
pub(crate) use macos::overlay_main;
#[cfg(any(target_os = "macos", test))]
mod decider;
#[cfg(any(target_os = "macos", test))]
mod joint;
#[cfg(any(target_os = "macos", test))]
mod gate;
#[cfg(any(target_os = "macos", test))]
mod plan;
#[cfg(target_os = "macos")]
pub(crate) const PLAN_PREFIX: &str = plan::PREFIX;
pub(crate) mod pointer;
#[cfg(any(target_os = "macos", test))]
mod policy;
#[cfg(any(target_os = "macos", test))]
mod rename;
#[cfg(any(target_os = "macos", test))]
mod run;
#[cfg(any(target_os = "macos", test))]
mod spoken;
#[cfg(target_os = "macos")]
pub(crate) fn check_text(args: &Args, config: &Config) -> crate::error::Result<()> {
    if args.desktop_text.is_empty() {
        return Ok(());
    };
    if !enabled(args, config)
        || !args.print
        || args.prompt.as_deref().is_none_or(|p| p.trim().is_empty())
        || args.stdin_append
        || args.tui_ask_worker
        || args.launched_by_hrns
        || args.resume
        || args.rpc
        || args.desktop_text.iter().any(|app| {
            app.trim().is_empty() || app.len() > 256 || app.chars().any(char::is_control)
        })
    {
        bail!("--desktop-text APP requires a local Full desktop_use parent and -p TEXT")
    }
    Ok(())
}
#[cfg(target_os = "macos")]
pub(crate) fn direct_request(text: &str, apps: &[String], allow_drive: bool) -> Value {
    if let [app] = apps {
        spoken::request(text, app, allow_drive, macos::locked())
    } else {
        json!({"goal":text,"target_apps":apps,"mode":"background"})
    }
}
#[cfg(any(target_os = "macos", test))]
mod takeover;
#[cfg(test)]
mod tests;

#[cfg(target_os = "macos")]
#[derive(Clone, Copy, Debug, serde::Serialize, serde::Deserialize)]
pub(crate) struct WebGrant {
    pub parent: i32,
    pub deadline_ns: u64,
    pub tailnet: bool,
}

#[cfg(target_os = "macos")]
pub(crate) use run::clock_ns;
#[cfg(target_os = "macos")]
pub(crate) fn locked() -> bool { macos::locked() }

#[cfg(target_os = "macos")]
impl WebGrant {
    pub fn valid(self) -> bool {
        self.parent > 1 && self.parent == unsafe { libc::getppid() } && clock_ns() < self.deadline_ns
    }
}

pub(crate) fn enabled(args: &Args, config: &Config) -> bool {
    if args.web_worker {
        #[cfg(not(target_os = "macos"))]
        return false;
        #[cfg(target_os = "macos")]
        if !args.launched_by_hrns || !args.tui_ask_worker || args.resume || args.compact
            || args.tui_mcp_refresh || !args.followup_ids.is_empty()
            || !args.desktop_grant.is_some_and(|grant| grant.valid()
                && config.desktop_web_use && config.desktop_live_view
                && (!grant.tailnet || (config.desktop_web_use_tailnet && config.desktop_live_view_tailnet)))
        {
            return false;
        }
    }
    !args.web && eligible(args, config)
}

pub(crate) fn eligible(args: &Args, config: &Config) -> bool {
    args.preset == "full"
        && args.access == Access::Full
        && !args.read_only
        && args.allow_exec
        && args.task.is_none()
        && args.daemon.is_none()
        && (args.web || args.tui_queue_worker.is_none() || args.tui_ask_worker)
        && !args.parent_pid_marker
        && std::env::var_os("HRNS_IN_COMMAND").is_none()
        && (!args.launched_by_hrns || args.tui_ask_worker)
        && !config.parent_stdio
        && !config.executor_stdio
        && config.executor_socket.is_none()
        && config.environment_command.is_empty()
        && args.selected_extensions().contains(&"desktop_use")
}

fn stopped(status: &str, reason: &str) -> Value {
    json!({"status":status,"reason":reason,"stop_reason":reason,"answer":null,"verified":false,
        "steps":0,"decision_calls":0,"actor_calls":0,"usage":null,"log_path":null})
}

#[cfg_attr(not(target_os = "macos"), allow(dead_code))]
pub(crate) struct Interaction<'a> {
    pub direct: bool,
    pub web: bool,
    pub session: Option<&'a str>,
    pub prompt: &'a str,
}

pub(crate) fn operate(
    root: &Path,
    config: &Config,
    provider: &mut Provider,
    input: &str,
    ui: Interaction<'_>,
    broker: Option<&Broker>,
    active: &dyn Fn() -> bool,
) -> Value {
    #[cfg(not(target_os = "macos"))]
    {
        let _ = (root, config, provider, input, ui, broker, active);
        stopped("unavailable", "macOS required")
    }
    #[cfg(target_os = "macos")]
    {
        let job = match policy::Job::parse(input, config) {
            Ok(job) => job,
            Err(e)
                if matches!(
                    e.to_string().as_str(),
                    "drive_disabled"
                        | "app_not_bound"
                        | "duplicate_target_app"
                        | "unsupported_mode_for_multi_app"
                ) =>
            {
                return stopped("blocked", &e.to_string());
            }
            Err(_) => return stopped("blocked", "invalid_request"),
        };
        if ui.web && !matches!(job.mode, policy::Mode::DryRun | policy::Mode::Background) {
            return stopped("blocked", "unsupported_web_mode");
        }
        if job.apps.iter().any(|app| gate::authorization(app)) {
            return stopped("blocked", "confirmation_required");
        }
        if !job.can_observe(config, &job.goal) {
            return stopped("blocked", "target_denied");
        }
        if ui.web && locked() {
            return stopped("blocked", "screen_locked");
        }
        if !active() {
            return stopped("cancelled", "cancelled");
        }
        if !decider::available(config, &provider.budget_status()) {
            return stopped("blocked", "desktop decider grant unavailable or exhausted");
        }
        let _lock = match run::lock(root) {
            Ok(Some(lock)) => lock,
            Ok(None) => return stopped("blocked", "desktop_busy"),
            Err(_) => return stopped("failed", "private_state_unavailable"),
        };
        let mut backend = match macos::Mac::open(
            &job,
            config,
            &provider.provider_name(),
            if ui.web {
                macos::Launch::Web
            } else if ui.session.is_some() {
                macos::Launch::Tui
            } else {
                macos::Launch::Headless
            },
        ) {
            Ok(mac) => mac,
            Err(e) if e.to_string() == "confirmation_required" => {
                return stopped("blocked", "confirmation_required");
            }
            Err(e)
                if matches!(
                    e.to_string().as_str(),
                    "target_denied"
                        | "duplicate_target_app"
                        | "app_not_bound"
                        | "target_changed"
                        | "unsupported_in_background"
                ) =>
            {
                return stopped("blocked", &e.to_string());
            }
            Err(e) => return stopped("unavailable", &e.to_string()),
        };
        let result = run::execute(
            root,
            config,
            provider,
            &job,
            &mut backend,
            ui,
            broker,
            active,
        )
        .unwrap_or_else(|_| stopped("failed", "private_state_unavailable"));
        if result["status"] == "cancelled" {
            backend.dismiss();
        }
        result
    }
}
