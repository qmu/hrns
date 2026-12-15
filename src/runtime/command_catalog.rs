//! Lock-free command inspection. No workspace functions, command runner or credentials.
use super::*;
pub(crate) fn inspect(args: &Args, config: &Config) -> Result<Value> {
    let input = forms::legacy::resolution_input(args, config, &HostServices::new());
    let (plan, catalogue) = forms::resolver::resolve(
        &input,
        &forms::builtin::runtime_plugins(),
        &args.bundle.profiles()?,
    )?;
    let locked = if crate::plugin_lock::applies(args, config) {
        crate::plugin_lock::load_verified(&crate::CANCELLED)?
    } else {
        vec![]
    };
    let owners: std::collections::BTreeSet<_> = catalogue
        .contributions
        .values()
        .filter(|(_, c)| c.kind == forms::ContributionKind::Command)
        .map(|(p, _)| p.as_str())
        .collect();
    if owners.is_empty() && locked.is_empty() && args.plugin.is_empty() && args.lua_dir.is_none() {
        return Ok(json!([]));
    }
    let lua = Lua::new_with(
        StdLib::TABLE | StdLib::STRING | StdLib::MATH | StdLib::UTF8,
        Default::default(),
    )?;
    lua.set_memory_limit(16 * 1024 * 1024)?;
    let count = Cell::new(0);
    lua.set_hook(
        HookTriggers::new().every_nth_instruction(1000),
        move |_, _| {
            count.set(count.get() + 1000);
            if count.get() > 5_000_000 {
                return Err(external("command inspection instruction limit"));
            }
            Ok(VmState::Continue)
        },
    )?;
    let host = lua.create_table()?;
    host.set("config", lua.create_table()?)?;
    host.set("extensions", lua.to_value(&args.selected_extensions())?)?;
    host.set("orchestrate_catalog", true)?;
    host.set(
        "external_agents",
        args.access == crate::config::Access::Full,
    )?;
    host.set(
        "array",
        lua.create_function(|lua, t: Table| {
            t.set_metatable(Some(lua.array_metatable()))?;
            Ok(t)
        })?,
    )?;
    host.set(
        "json_encode",
        lua.create_function(|lua, v| {
            serde_json::to_string(&crate::lua_json::snapshot(lua, v, 262144).map_err(external)?)
                .map_err(external)
        })?,
    )?;
    host.set(
        "json_decode",
        lua.create_function(|lua, s: String| {
            lua.to_value(&crate::lua_json::decode(s.as_bytes(), 262144).map_err(external)?)
        })?,
    )?;
    lua.globals().set("host", host)?;
    for key in ["dofile", "loadfile", "load", "collectgarbage", "print"] {
        lua.globals().set(key, mlua::Value::Nil)?;
    }
    install_turn_policy(&lua, plan.policies)?;
    for step in &plan.execution_steps {
        if let LoadAction::Builtin(module) = &step.action
            && (module.name == "core" || owners.contains(module.name.as_str()))
        {
            load_builtin(&lua, args, 0, &module.name, embedded_source(module)?)?;
        }
    }
    for (entry, text) in locked {
        load_declared_plugin(&lua, &text, &entry.name)?;
    }
    for path in &args.plugin {
        load_declared_plugin(
            &lua,
            &read_bounded(path, 256 * 1024)?,
            &path.to_string_lossy(),
        )?;
    }
    let f: mlua::Function = lua.globals().get::<Table>("hrns")?.get("command_catalog")?;
    crate::lua_json::snapshot(&lua, f.call(())?, 256 * 1024)
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn command_catalog_resolves_while_workspace_locked() {
        let root =
            std::env::temp_dir().join(format!("hrns-command-inspect-{}", std::process::id()));
        std::fs::create_dir(&root).unwrap();
        let plugin = root.join("sample.lua");
        std::fs::write(
            &plugin,
            r#"-- hrns-plugin: adds
assert(not host.exec and not host.write and not host.read)
hrns.command{name="sample",description="sample",prompt="hello"}
"#,
        )
        .unwrap();
        let mut args = Args::parse_from(
            [
                "--preset",
                "standard",
                "--extensions",
                "+project",
                "--root",
                root.to_str().unwrap(),
            ]
            .map(str::to_owned)
            .into_iter(),
        )
        .unwrap()
        .unwrap();
        let lock = Storage::open(&root).unwrap();
        let config = Config::default();
        let builtins = inspect(&args, &config).unwrap();
        assert!(
            builtins
                .as_array()
                .unwrap()
                .iter()
                .any(|v| v["name"] == "review")
        );
        args.plugin.push(plugin);
        let commands = inspect(&args, &config).unwrap();
        assert!(
            commands
                .as_array()
                .unwrap()
                .iter()
                .any(|v| v["name"] == "sample")
        );
        drop(lock);
        std::fs::remove_dir_all(root).unwrap();
    }
}
