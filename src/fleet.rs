//! Offline entry into the same embedded Lua policy used by a Full parent.
use crate::{error::Result, storage};
use mlua::{Lua, LuaSerdeExt, Table};
use serde_json::Value;
use std::path::Path;

pub fn plan_file(path: &Path) -> Result<()> {
    let input: Value = serde_json::from_str(&storage::read_bounded(path, 32768)?)?;
    let object = input
        .as_object()
        .ok_or("fleet plan input must be an object")?;
    if object
        .keys()
        .any(|key| !["target", "purpose", "clones", "working_set_kib"].contains(&key.as_str()))
    {
        bail!("unknown fleet plan input field");
    }
    let target = object
        .get("target")
        .filter(|v| v.is_object())
        .ok_or("target object required")?;
    let purpose = object
        .get("purpose")
        .and_then(Value::as_str)
        .ok_or("purpose string required")?;
    for name in ["clones", "working_set_kib"] {
        if object.get(name).is_some_and(|v| !v.is_u64()) {
            bail!("{name} must be a positive integer when supplied");
        }
    }
    let lua = Lua::new();
    lua.set_memory_limit(2 * 1024 * 1024)?;
    let policy: Table = lua
        .load(include_str!("../lua/fleet.lua"))
        .set_name("fleet")
        .eval()?;
    let plan: Table = policy.get::<mlua::Function>("plan")?.call((
        lua.to_value(target)?,
        purpose,
        object.get("clones").and_then(Value::as_u64),
        object.get("working_set_kib").and_then(Value::as_u64),
    ))?;
    let mut result: Value = crate::lua_json::snapshot(&lua,mlua::Value::Table(plan),crate::lua_json::MAX_BYTES)?;
    // Standalone Lua has no host.array; preserve the public JSON array shape.
    if result["plugins"].as_object().is_some_and(|v| v.is_empty()) {
        result["plugins"] = serde_json::json!([]);
    }
    println!("{}", serde_json::to_string(&result)?);
    Ok(())
}
