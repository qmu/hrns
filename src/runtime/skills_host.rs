use super::external;
use crate::{
    config::{Args, Config},
    error::Result,
    skills::{Roots, discover},
};
use mlua::{Lua, LuaSerdeExt, Table};
use serde_json::json;
use std::{rc::Rc, sync::atomic::AtomicBool};

pub(super) fn register(lua: &Lua, host: &Table, args: &Args, _config: &Config) -> Result<()> {
    let discovery = Rc::new(discover(&Roots::for_args(args)?, &AtomicBool::new(false)));
    host.set(
        "skills_catalog",
        lua.create_function(move |lua, ()| {
            let skills: Vec<_> = discovery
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
            lua.to_value(&json!({"skills": skills}))
        })
        .map_err(external)?,
    )
    .map_err(external)?;
    Ok(())
}
