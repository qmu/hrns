//! Parent-side bundle loading. No workspace search and no executable configuration.
use super::*;
use crate::{
    config::{Args, Config},
    error::{Context, Result},
};
use serde_json::{Value, json};
use std::{
    fs::File,
    io::Read,
    os::unix::{
        ffi::OsStrExt,
        fs::MetadataExt,
        io::{AsRawFd, FromRawFd},
    },
    path::{Component, Path, PathBuf},
};

const BUILTINS: [&str; 4] = ["minimum", "standard", "full", "web"];
fn valid(s: &str) -> bool {
    (1..=48).contains(&s.len())
        && s.bytes().enumerate().all(|(i, c)| {
            c.is_ascii_lowercase() || c.is_ascii_digit() || i > 0 && matches!(c, b'-' | b'_')
        })
}
fn directory() -> Result<PathBuf> {
    Ok(
        PathBuf::from(std::env::var_os("HOME").context("HOME unavailable")?)
            .join(".config/hrns/bundles"),
    )
}
fn open(path: &Path, dir: bool) -> Result<File> {
    let absolute = std::env::current_dir()?.join(path);
    let mut file = File::open("/")?;
    let mut parts = absolute.components().peekable();
    while let Some(part) = parts.next() {
        let name = match part {
            Component::RootDir | Component::CurDir => continue,
            Component::Normal(n) => std::ffi::CString::new(n.as_bytes())?,
            _ => bail!("invalid bundle path"),
        };
        let directory = dir || parts.peek().is_some();
        let flags = libc::O_RDONLY
            | libc::O_NONBLOCK
            | libc::O_NOFOLLOW
            | libc::O_CLOEXEC
            | if directory { libc::O_DIRECTORY } else { 0 };
        let fd = unsafe { libc::openat(file.as_raw_fd(), name.as_ptr(), flags) };
        if fd < 0 {
            return Err(std::io::Error::last_os_error().into());
        }
        file = unsafe { File::from_raw_fd(fd) };
        let m = file.metadata()?;
        let owned = m.uid() == unsafe { libc::geteuid() };
        let sticky = directory && m.uid() == 0 && m.mode() & 0o1000 != 0;
        if (!owned && (!directory || m.uid() != 0))
            || (m.mode() & 0o022 != 0 && !sticky)
            || (!directory && (!m.is_file() || m.len() > 16384 || m.nlink() != 1))
        {
            bail!("unsafe bundle file or directory")
        }
    }
    Ok(file)
}

#[derive(Clone, Debug, Default)]
pub(crate) struct Bundle {
    pub explicit: bool,
    pub name: String,
    pub layers: Vec<Value>,
}
impl Bundle {
    pub fn load(spec: &str) -> Result<(Self, String)> {
        let mut layers = vec![];
        let explicit = spec.contains('/') || spec.ends_with(".json");
        let mut name = if explicit {
            Path::new(spec)
                .file_stem()
                .and_then(|p| p.to_str())
                .context("invalid bundle path")?
        } else {
            spec
        }
        .to_owned();
        if explicit && Path::new(spec).extension().is_none_or(|ext| ext != "json") {
            bail!("expected a .json bundle file")
        }
        let leaf = name.clone();
        loop {
            if !(explicit && layers.is_empty()) && BUILTINS.contains(&name.as_str()) {
                break;
            }
            if !valid(&name)
                || BUILTINS.contains(&name.as_str())
                || matches!(name.as_str(), "none" | "core" | "classic" | "default")
            {
                bail!("reserved or invalid bundle name '{name}'")
            }
            if layers.iter().any(|v: &Value| v["name"] == name) {
                bail!("bundle inheritance cycle at '{name}'")
            }
            if layers.len() == 4 {
                bail!("bundle '{leaf}' exceeds maximum extends depth (4)")
            }
            let path = if explicit && layers.is_empty() {
                PathBuf::from(spec)
            } else {
                directory()?.join(format!("{name}.json"))
            };
            let mut bytes = vec![];
            open(&path, false)
                .context(&format!(
                    "unknown bundle '{name}' or unsafe path {}",
                    path.display()
                ))?
                .take(16385)
                .read_to_end(&mut bytes)?;
            if bytes.len() > 16384 {
                bail!("bundle too large")
            }
            let v = crate::json_bounds::parse(&bytes)?;
            if v["schema_version"] != 1
                || v["name"] != name
                || v.as_object().context("invalid bundle")?.keys().any(|k| {
                    !matches!(
                        k.as_str(),
                        "name"
                            | "description"
                            | "extends"
                            | "schema_version"
                            | "plugins"
                            | "surfaces"
                            | "policies"
                            | "ceilings"
                            | "disclosure"
                    )
                })
                || v.get("description").is_some_and(|x| !x.is_string())
            {
                bail!("invalid bundle '{name}' or file stem mismatch")
            }
            name = v["extends"]
                .as_str()
                .context("bundle requires extends")?
                .to_owned();
            layers.push(v);
        }
        layers.reverse();
        Ok((
            Self {
                explicit: true,
                name: leaf,
                layers,
            },
            if name == "web" { "full".into() } else { name },
        ))
    }
    pub fn profiles(&self) -> Result<Vec<Profile>> {
        let mut profiles = builtin::builtin_profiles();
        for layer in &self.layers {
            let mut p = profiles
                .iter()
                .find(|p| p.name == layer["extends"])
                .context("unknown bundle ancestor")?
                .clone();
            // Selection was already normalized together with CLI selectors.
            p.extends = Some(p.name);
            p.name = layer["name"].as_str().context("bundle name")?.into();
            if let Some(surfaces) = layer.get("surfaces") {
                p.surfaces.clear();
                for entry in surfaces.as_array().context("expected surface array")? {
                    let id = entry.as_str().context("invalid surface")?;
                    if !cfg!(feature = "full") || !matches!(id, "tui" | "web") {
                        bail!("unknown or unavailable surface {id}")
                    }
                    if p.surfaces.iter().any(|s| s == id) {
                        bail!("duplicate surface {id}")
                    }
                    p.surfaces.push(id.into());
                }
            }
            p.selectors.clear();
            p.conditional_defaults.clear();
            for key in ["policies", "ceilings", "disclosure"] {
                let Some(items) = layer.get(key) else {
                    continue;
                };
                for (k, v) in items.as_object().context("expected bundle object")? {
                    match key {
                        "ceilings" => {
                            let (slot, cap) = match k.as_str() {
                                "max_eager_tools" => (&mut p.overrides.tools, 24),
                                "max_eager_tool_bytes" => (&mut p.overrides.bytes, 16384),
                                "max_system_prompt_bytes" => (&mut p.overrides.system, 12288),
                                _ => bail!("unknown bundle ceiling {k}"),
                            };
                            *slot = Some(
                                v.as_u64()
                                    .filter(|n| *n > 0 && *n <= cap)
                                    .context("invalid bundle ceiling")?
                                    as usize,
                            );
                        }
                        "disclosure" => {
                            if !Args::known_extension(k) {
                                bail!("unknown plugin {k}")
                            }
                            p.disclosure.insert(
                                k.clone(),
                                DisclosurePolicy::Mode(match v.as_str() {
                                    Some("eager") => DisclosureMode::Eager,
                                    Some("deferred") => DisclosureMode::Deferred,
                                    _ => bail!("invalid disclosure"),
                                }),
                            );
                        }
                        _ => match k.as_str() {
                            "plain_reply_status" => {
                                p.policies.plain_reply_status = match v.as_str() {
                                    Some("answered") => PlainReplyStatus::Answered,
                                    Some("completed") => PlainReplyStatus::Completed,
                                    _ => bail!("invalid reply status"),
                                }
                            }
                            "pace_context" | "rich_compaction" => {
                                let scope = match v.as_str() {
                                    Some("none") => PolicyScope::None,
                                    Some("root") => PolicyScope::Root,
                                    Some("all") => PolicyScope::All,
                                    _ => bail!("invalid policy scope"),
                                };
                                if k == "pace_context" {
                                    p.policies.pace_context = scope
                                } else {
                                    p.policies.rich_compaction = scope
                                }
                            }
                            "iteration_yield" => {
                                p.policies.iteration_yield =
                                    v.as_bool().context("expected boolean")?
                            }
                            "exec_middle_clip" => {
                                p.policies.exec_middle_clip =
                                    v.as_bool().context("expected boolean")?
                            }
                            "coding_budget_guidance" => {
                                p.policies.coding_budget_guidance =
                                    v.as_bool().context("expected boolean")?
                            }
                            "coding_search" => {
                                p.policies.coding_search =
                                    v.as_bool().context("expected boolean")?
                            }
                            "final_response_reserve" => {
                                p.policies.final_response_reserve =
                                    v.as_bool().context("expected boolean")?
                            }
                            "partial_nudge" => {
                                p.policies.partial_nudge =
                                    v.as_bool().context("expected boolean")?
                            }
                            "work_progress" => {
                                p.policies.work_progress =
                                    v.as_bool().context("expected boolean")?
                            }
                            "workflow_parent_tools" => {
                                p.policies.workflow_parent_tools =
                                    v.as_bool().context("expected boolean")?
                            }
                            "tool_routing" => {
                                p.policies.tool_routing = v.as_bool().context("expected boolean")?
                            }
                            "full_delegation" => {
                                p.policies.full_delegation =
                                    v.as_bool().context("expected boolean")?
                            }
                            "live_model_tools" => {
                                p.policies.live_model_tools =
                                    v.as_bool().context("expected boolean")?
                            }
                            "patch_tools" => {
                                p.policies.patch_tools = v.as_bool().context("expected boolean")?
                            }
                            "task_sleep_limit" => {
                                if !v.as_bool().context("expected boolean")? {
                                    bail!("bundle cannot disable task_sleep_limit");
                                }
                                p.policies.task_sleep_limit = true;
                            }

                            _ => bail!("unknown bundle policy {k}"),
                        },
                    }
                }
            }
            profiles.push(p);
        }
        Ok(profiles)
    }
}
#[cfg(feature = "full")]
pub(crate) fn interactive_plan(args: &Args, config: &Config) -> Result<SessionPlan> {
    let mut worker = args.clone();
    worker.ui_skills = args.skills_ui_wanted();
    worker.tui_ask_worker = true;
    worker.launched_by_hrns = true;
    resolve_current(&worker, config)
}

fn resolve_current(args: &Args, config: &Config) -> Result<SessionPlan> {
    let mut services = HostServices::new();
    if args.tui_ask_worker {
        services.insert("steer".into());
    }
    if config.secret_broker.is_some() {
        services.insert("secret".into());
    }
    if args.flow.is_some() {
        services.insert("operator-flow".into());
    }
    let input = legacy::resolution_input(args, config, &services);
    let (plan, _) = resolver::resolve(
        &input,
        &builtin::runtime_plugins(),
        &args.bundle.profiles()?,
    )?;
    Ok(plan)
}
pub(crate) fn describe(args: &Args, config: &Config) -> Result<Value> {
    let plan = resolve_current(args, config)?;
    let mut value = snapshot(&plan);
    // Keep edition metadata out of persisted plans, worker grants and Lua load order.
    let profiles = args.bundle.profiles()?;
    let chain = resolver::profile_chain(&plan.profile_name, &profiles)?;
    let profile = chain.last().context("missing bundle profile")?;
    value["surfaces"] = json!(profile.surfaces);
    let mut available = Vec::new();
    for plugin in builtin::builtin_plugins() {
        if !Args::known_extension(&plugin.id) {
            continue;
        }
        let tier = if plugin.requires_features.contains(&Feature::Full) {
            Feature::Full
        } else {
            Feature::Standard
        };
        if matches!(profile.extension_tier, Some(Feature::Full))
            || profile.extension_tier == Some(tier)
            || plan.plugins.contains(&plugin.id)
        {
            available.push(plugin.id);
        }
    }
    value["available_plugins"] = json!(available);
    value["conditional_plugins"] = json!({});
    // Absolute selectors replace inherited conditional defaults as well.
    if args.extensions.is_none() {
        for (condition, ids) in chain.iter().flat_map(|p| &p.conditional_defaults) {
            let key = match condition {
                Condition::ReadOnlyOrNoExec => "read_only_or_no_exec",
                Condition::PolicyEnabled(key) => key.as_str(),
                _ => continue,
            };
            value["conditional_plugins"][key] = json!(ids);
        }
    }
    #[cfg(feature = "full")]
    if !profile.surfaces.is_empty() {
        value["ui_plugins"] = json!(interactive_plan(args, config)?.plugins);
    }
    value["eager_tools"] = json!(
        plan.tool_modes
            .iter()
            .filter_map(|(name, mode)| {
                if *mode != DisclosureMode::Eager {
                    return None;
                }
                match name.as_str() {
                    "write" | "edit" if args.read_only => None,
                    "exec"
                        if args.read_only
                            || (!args.allow_exec && !args.core_preserve_exec_schema) =>
                    {
                        None
                    }
                    "finish" if args.task.is_none() => None,
                    "try_extension" if !config.extension_trial => None,
                    _ => Some(name),
                }
            })
            .collect::<Vec<_>>()
    );
    Ok(value)
}
pub(crate) fn snapshot(plan: &SessionPlan) -> Value {
    let c = plan.budget.ceilings;
    let p = plan.policies;
    json!({
        "schema_version": 1,
        "bundle": plan.profile_name,
        "plugins": plan.plugins,
        "ordered_modules": plan.ordered_modules,
        "policies": {
            "pace_context": p.pace_context.as_str(),
            "rich_compaction": p.rich_compaction.as_str(),
            "plain_reply_status": if p.plain_reply_status==PlainReplyStatus::Answered{"answered"}else{"completed"},
            "iteration_yield": p.iteration_yield,
            "exec_middle_clip": p.exec_middle_clip,
            "coding_budget_guidance": p.coding_budget_guidance,
            "coding_search": p.coding_search,
            "final_response_reserve": p.final_response_reserve,
            "partial_nudge": p.partial_nudge,
            "work_progress": p.work_progress,
            "workflow_parent_tools": p.workflow_parent_tools,
            "tool_routing": p.tool_routing,
            "full_delegation": p.full_delegation,
            "live_model_tools": p.live_model_tools,
            "patch_tools": p.patch_tools,
            "task_sleep_limit": p.task_sleep_limit,
        },
        "ceilings": {
            "max_eager_tools": c.max_eager_tools,
            "max_eager_tool_bytes": c.max_eager_tool_bytes,
            "max_system_prompt_bytes": c.max_system_prompt_bytes
        }
    })
}
pub(crate) fn cli() -> Result<()> {
    let mut argv = std::env::args().skip(2);
    let action = argv.next().context("bundle list|show|validate")?;
    let mut names: Vec<_> = argv.filter(|a| a != "--json").collect();
    if names.first().is_some_and(|a| a == "--file") {
        if action != "validate" || names.len() != 2 {
            bail!("bundle validate --file PATH")
        }
        names.remove(0);
    }
    if action == "list" && !names.is_empty() {
        bail!("bundle list takes no arguments")
    }
    if action == "list" || (action == "validate" && names.is_empty()) {
        names = BUILTINS
            .iter()
            .filter(|n| match **n {
                "minimum" => true,
                "standard" => cfg!(feature = "standard"),
                _ => cfg!(feature = "full"),
            })
            .map(|n| n.to_string())
            .collect();
        let dir = directory()?;
        if dir.try_exists()? {
            let handle = open(&dir, true)?;
            let mut entries = crate::confined::Entries::open(&handle)?;
            while let Some(entry) = entries.next()? {
                if let Some(s) = entry.to_str().and_then(|s| s.strip_suffix(".json")) {
                    if !valid(s) || BUILTINS.contains(&s) {
                        bail!("invalid or reserved bundle name")
                    }
                    if names.len() >= 1024 {
                        bail!("bundle listing exceeds 1024 entries")
                    }
                    names.push(s.into())
                }
            }
        }
        names.sort();
    } else if !matches!(action.as_str(), "show" | "validate") || names.len() != 1 {
        bail!("bundle list|show NAME|validate [NAME]")
    }
    for name in names {
        let args = Args::parse_from(["--bundle".into(), name.clone()].into_iter())?
            .context("bundle required")?;
        let plan = describe(&args, &Config::load(&args)?)?;
        if action == "list" {
            println!(
                "{name} {} {} plugins available={} surface={}",
                args.preset,
                plan["plugins"].as_array().unwrap().len(),
                plan["available_plugins"].as_array().unwrap().len(),
                match plan["surfaces"].as_array().unwrap().as_slice() {
                    [] => "none".to_owned(),
                    ids => ids.iter().map(|id| id.as_str().unwrap()).collect::<Vec<_>>().join(","),
                }
            )
        } else {
            println!("{plan}")
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn config_exports_nondefault_bundle_only() {
        let mut args = Args::parse_from(["-p", "x"].map(str::to_owned).into_iter())
            .unwrap()
            .unwrap();
        assert!(
            Config::load(&args)
                .unwrap()
                .to_json()
                .get("bundle")
                .is_none()
        );
        args.bundle.name = "edge-verify".into();
        assert_eq!(
            Config::load(&args).unwrap().to_json()["bundle"],
            "edge-verify"
        );
    }

    #[cfg(feature = "full")]
    #[test]
    fn deferred_mcp_keeps_its_guarded_search_and_call_proxies() {
        let args = Args::parse_from(
            [
                "--access",
                "full",
                "--extensions",
                "+mcp_servers",
                "--mcp-disclosure",
                "deferred",
            ]
            .map(str::to_owned)
            .into_iter(),
        )
        .unwrap()
        .unwrap();
        let plan = resolve_current(&args, &Config::load(&args).unwrap()).unwrap();
        for name in ["mcp_search", "mcp_call"] {
            assert_ne!(plan.tool_modes.get(name), Some(&DisclosureMode::Deferred));
        }
    }
}
