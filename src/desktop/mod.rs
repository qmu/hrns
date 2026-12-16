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
#[cfg(any(target_os = "macos", test))]
mod policy;
#[cfg(any(target_os = "macos", test))]
mod run;
#[cfg(test)]
mod tests;

pub(crate) fn enabled(args: &Args, config: &Config) -> bool {
    args.preset == "full"
        && args.access == Access::Full
        && !args.read_only
        && args.allow_exec
        && args.task.is_none()
        && args.daemon.is_none()
        && (args.tui_queue_worker.is_none() || args.tui_ask_worker)
        && !args.web
        && !args.web_worker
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

pub(crate) fn operate(
    root: &Path,
    config: &Config,
    provider: &mut Provider,
    input: &str,
    broker: Option<&Broker>,
    active: &dyn Fn() -> bool,
) -> Value {
    #[cfg(not(target_os = "macos"))]
    {
        let _ = (root, config, provider, input, broker, active);
        stopped("unavailable", "macOS required")
    }
    #[cfg(target_os = "macos")]
    {
        let Ok(job) = policy::Job::parse(input, config) else {
            return stopped("blocked", "invalid_request");
        };
        if policy::denied(&job.target_app) {
            return stopped("blocked", "target_denied");
        }
        if !active() {
            return stopped("cancelled", "cancelled");
        }
        if !config.elastic["decision"]["models"]["clef-2"].is_string()
            || !config.decision_route("clef-2")
            || provider.budget_status()["decision_calls_remaining"]
                .as_u64()
                .unwrap_or(0)
                == 0
        {
            return stopped("blocked", "clef-2 decision grant unavailable or exhausted");
        }
        let mut backend = match macos::Mac::open(&job) {
            Ok(mac) => mac,
            Err(e) if e.to_string() == "target_denied" => {
                return stopped("blocked", "target_denied");
            }
            Err(e) => return stopped("unavailable", &e.to_string()),
        };
        run::execute(root, config, provider, &job, &mut backend, broker, active)
            .unwrap_or_else(|_| stopped("failed", "private_state_unavailable"))
    }
}
