use super::external;
use crate::{
    config::{Args, Config},
    error::Result,
    skills::{Roots, discover},
};
use mlua::{Lua, LuaSerdeExt, Table};
use serde_json::json;
use std::rc::Rc;

pub(super) fn register(lua: &Lua, host: &Table, args: &Args, config: &Config) -> Result<()> {
    let discovery = Rc::new(discover(&Roots::for_args(args)?, &crate::CANCELLED));
    let catalog = Rc::clone(&discovery);
    // Only UI workers receive the `/NAME` shorthand from the human composer.
    let shorthand = args.ui_skills;
    host.set(
        "skills_catalog",
        lua.create_function(move |lua, ()| {
            let skills: Vec<_> = catalog
                .skills
                .iter()
                .map(|skill| {
                    json!({
                        "name": skill.name,
                        "description": skill.description,
                        "scope": skill.scope.as_str(),
                        "model": skill.model_invocable,
                    })
                })
                .collect();
            lua.to_value(&json!({"skills": skills, "shorthand": shorthand}))
        })?,
    )?;

    let activation = Rc::clone(&discovery);
    host.set(
        "skill_activate",
        lua.create_function(move |lua, name: String| {
            let skill = activation.activate(&name).map_err(external)?;
            lua.to_value(&json!({
                "name": skill.name,
                "scope": skill.scope.as_str(),
                "dir": skill.dir,
                "body": skill.body,
                "resources": skill.resources,
                "resources_truncated": skill.resources_truncated,
                "sha256": skill.sha256,
            }))
        })?,
    )?;

    let active = Rc::clone(&discovery);
    host.set(
        "skill_mark_active",
        lua.create_function(move |_, (name, sha256): (String, String)| {
            active.mark_active(&name, &sha256).map_err(external)?;
            Ok(true)
        })?,
    )?;

    let limit = config.tool_output_bytes.saturating_sub(128);
    host.set(
        "skill_read",
        lua.create_function(move |lua, (name, rel, options): (String, String, Table)| {
            let first: Option<u64> = options.get("start_line")?;
            let last: Option<u64> = options.get("end_line")?;
            let allocation: Option<usize> = options.get("limit")?;
            if let Some(offset) = options.get::<Option<u64>>("byte_offset")? {
                if first.is_some() || last.is_some() {
                    return Err(external("byte_offset cannot be combined with line ranges"));
                }
                let cap = limit.min(65536);
                let allocation = allocation.unwrap_or(cap);
                if allocation > cap {
                    return Err(external("page exceeds output allocation"));
                }
                let page = discovery
                    .read_page(&name, &rel, offset, allocation)
                    .map_err(external)?;
                let next = page.byte_offset + page.content.len() as u64;
                lua.to_value(&json!({
                    "content": page.content, "byte_offset": page.byte_offset,
                    "next_byte_offset": next, "file_bytes": page.file_bytes,
                    "eof": next == page.file_bytes, "bytes_read": page.bytes_read,
                }))
            } else {
                let allocation = allocation.unwrap_or(limit);
                if allocation < 128 || allocation > limit {
                    return Err(external("line read exceeds output allocation"));
                }
                let lines = discovery
                    .read_lines(&name, &rel, first.unwrap_or(1), last, allocation)
                    .map_err(external)?;
                lua.to_value(&json!({
                    "content": lines.content, "page_offset": lines.page_offset,
                    "next_line": lines.next_line, "bytes_read": lines.bytes_read,
                }))
            }
        })?,
    )?;
    Ok(())
}
