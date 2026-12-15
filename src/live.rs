//! Managed Lua registration changes. Approval and scheduling remain Rust-owned.
use crate::{candidate::CandidateGate, error::Result};
use mlua::{Function, Lua, LuaSerdeExt, Table, Value as LValue};
use serde_json::{Value, json};
use std::{
    cell::{Cell, RefCell},
    collections::BTreeSet,
    rc::Rc,
};

fn error(e: impl std::fmt::Display) -> mlua::Error {
    mlua::Error::RuntimeError(e.to_string())
}

/// Copy JSON data without following cycles, unbounded depth or executable values.
fn data(lua: &Lua, value: LValue, limit: usize) -> mlua::Result<LValue> {
    if value.is_nil() {
        return Ok(LValue::Nil);
    }
    fn walk(
        value: LValue,
        depth: usize,
        bytes: &mut usize,
        nodes: &mut usize,
        seen: &mut BTreeSet<usize>,
        array_tag: usize,
    ) -> mlua::Result<Value> {
        if depth > 24 || *nodes == 0 {
            return Err(error("live state exceeds depth/node bound"));
        }
        *nodes -= 1;
        let mut charge = |count: usize| -> mlua::Result<()> {
            *bytes = bytes
                .checked_sub(count)
                .ok_or_else(|| error("live state exceeds byte bound"))?;
            Ok(())
        };
        match value {
            LValue::Nil => {
                charge(4)?;
                Ok(Value::Null)
            }
            LValue::LightUserData(v) if v.0.is_null() => {
                charge(4)?;
                Ok(Value::Null)
            }
            LValue::Boolean(v) => {
                charge(5)?;
                Ok(json!(v))
            }
            LValue::Integer(v) => {
                charge(24)?;
                Ok(json!(v))
            }
            LValue::Number(v) if v.is_finite() => {
                charge(32)?;
                Ok(json!(v))
            }
            LValue::String(v) => {
                let s = v.to_str()?;
                charge(s.len() + 2)?;
                Ok(json!(s.as_ref()))
            }
            LValue::Table(t) => {
                charge(2)?;
                let pointer = t.to_pointer() as usize;
                if !seen.insert(pointer) {
                    return Err(error("cyclic live state"));
                }
                let mut entries = Vec::new();
                for entry in t.pairs::<LValue, LValue>() {
                    if entries.len() >= 8192 {
                        return Err(error("live table exceeds entry bound"));
                    }
                    entries.push(entry?);
                }
                let is_array = t.metatable().is_some_and(|m| m.to_pointer() as usize == array_tag)
                    || (!entries.is_empty() && entries.iter().all(|(k,_)| matches!(k,LValue::Integer(i) if *i>0 && *i as usize<=entries.len())));
                let result = if is_array {
                    let mut array = vec![Value::Null; entries.len()];
                    for (key, value) in entries {
                        let LValue::Integer(i) = key else {
                            return Err(error("invalid live array key"));
                        };
                        if i < 1 || i as usize > array.len() {
                            return Err(error("sparse live array"));
                        }
                        array[i as usize - 1] =
                            walk(value, depth + 1, bytes, nodes, seen, array_tag)?;
                    }
                    Value::Array(array)
                } else {
                    let mut object = serde_json::Map::new();
                    for (key, value) in entries {
                        let LValue::String(key) = key else {
                            return Err(error("live object requires string keys"));
                        };
                        let key = key.to_str()?;
                        *bytes = bytes
                            .checked_sub(key.len() + 3)
                            .ok_or_else(|| error("live state exceeds byte bound"))?;
                        object.insert(
                            key.to_owned(),
                            walk(value, depth + 1, bytes, nodes, seen, array_tag)?,
                        );
                    }
                    Value::Object(object)
                };
                seen.remove(&pointer);
                Ok(result)
            }
            _ => Err(error("live state must contain only finite JSON data")),
        }
    }
    let mut bytes = limit;
    let mut nodes = 8192;
    let value = walk(
        value,
        0,
        &mut bytes,
        &mut nodes,
        &mut BTreeSet::new(),
        lua.array_metatable().to_pointer() as usize,
    )?;
    if serde_json::to_vec(&value).map_err(error)?.len() > limit {
        return Err(error("encoded live state exceeds byte bound"));
    }
    lua.to_value(&value)
}

pub fn install(
    lua: &Lua,
    controller_source: &str,
    gate: Rc<RefCell<CandidateGate>>,
    initial: &str,
    stamp: Function,
    instructions: Rc<Cell<u64>>,
    ceiling: Rc<Cell<Option<u64>>>,
) -> Result<()> {
    let host: Table = lua.globals().get("host")?;
    let api: Table = lua.globals().get("hrns")?;
    let copy = lua.create_function(|lua, (value, limit): (LValue, usize)| {
        if limit > 2 * 1024 * 1024 {
            return Err(error("live transfer limit exceeds 2 MiB"));
        }
        data(lua, value, limit)
    })?;
    let compile = lua.create_function(|lua, (source, env): (String, Table)| {
        lua.load(source)
            .set_name("managed-live-module")
            .set_environment(env)
            .set_mode(mlua::chunk::ChunkMode::Text)
            .exec()
    })?;
    let limited = lua.create_function(move |_, function: Function| {
        let previous = ceiling.replace(Some(instructions.get().saturating_add(1_000_000)));
        let result = function.call::<LValue>(());
        ceiling.set(previous);
        result
    })?;
    let policy_copy = {
        let api = api.clone();
        let copy = copy.clone();
        lua.create_function(move |lua, ()| match api.get::<LValue>("policy")? {
            LValue::UserData(value) if value.is::<crate::runtime::TurnPolicyView>() => {
                Ok(LValue::UserData(value.borrow::<crate::runtime::TurnPolicyView>()?
                    .live_copy(lua, &copy)?))
            }
            value => copy.call((value, 65_536)),
        })?
    };
    let controller: Table = lua
        .load(controller_source)
        .set_name("live-controller")
        .call((host.clone(), api.clone(), copy, compile, limited, stamp, policy_copy))?;
    let pending = Rc::new(RefCell::new(None::<Value>));
    let attempts = Rc::new(Cell::new(0_usize));
    let batches = Rc::new(Cell::new(0_usize));
    let nesting = batches.clone();
    host.set(
        "live_batch_begin",
        lua.create_function(move |_, ()| {
            if nesting.get() >= 16 {
                return Err(error("live batch nesting exhausted"));
            }
            nesting.set(nesting.get() + 1);
            Ok(())
        })?,
    )?;
    let nesting = batches.clone();
    host.set(
        "live_batch_end",
        lua.create_function(move |_, ()| {
            if nesting.get() == 0 {
                return Err(error("unbalanced live batch boundary"));
            }
            nesting.set(nesting.get() - 1);
            Ok(())
        })?,
    )?;
    let queue = pending.clone();
    let count = attempts.clone();
    let state = controller.clone();
    let activate = lua.create_function(move |lua, id: String| {
        let source = gate.borrow().source(&id).map_err(error)?.to_owned();
        let status: Table = state.get::<Function>("status")?.call(())?;
        if status.get::<String>("active")? == id && queue.borrow().is_none() {
            return lua.to_value(&json!({"queued":false,"reason":"already_active"}));
        }
        if queue.borrow().is_some() || count.get() >= 16 {
            return Err(error("live change pending or request budget exhausted"));
        }
        count.set(count.get() + 1);
        *queue.borrow_mut() = Some(json!({"kind":"activate","id":id,"source":source}));
        lua.to_value(&json!({"queued":true,"id":id,"activation":"next_completed_batch_boundary"}))
    })?;
    host.set("activate_candidate", activate.clone())?;
    api.set("activate_candidate", activate)?;
    let queue = pending.clone();
    let count = attempts.clone();
    let state = controller.clone();
    let rollback = lua.create_function(move |lua, ()| {
        let status: Table = state.get::<Function>("status")?.call(())?;
        if status.get::<LValue>("previous")?.is_nil() {
            return Err(error("no previous live version"));
        }
        if queue.borrow().is_some() || count.get() >= 16 {
            return Err(error("live change pending or request budget exhausted"));
        }
        count.set(count.get() + 1);
        *queue.borrow_mut() = Some(json!({"kind":"rollback"}));
        lua.to_value(&json!({"queued":true,"activation":"next_completed_batch_boundary"}))
    })?;
    host.set("rollback_candidate", rollback.clone())?;
    api.set("rollback_candidate", rollback)?;
    let state = controller.clone();
    let queue = pending.clone();
    let nesting = batches.clone();
    let status = lua.create_function(move |lua, ()| {
        let table: Table = state.get::<Function>("status")?.call(())?;
        table.set("requests_remaining", 16 - attempts.get())?;
        table.set("pending", queue.borrow().is_some())?;
        table.set("batch_depth", nesting.get())?;
        data(lua, LValue::Table(table), 16 * 1024)
    })?;
    host.set("live_status", status.clone())?;
    api.set("live_status", status)?;
    let state = controller.clone();
    host.set(
        "live_boundary",
        lua.create_function(move |lua, state_table: Table| {
            if batches.get() > 0
                || state_table.get::<Option<u64>>("depth")?.unwrap_or(0) > 0
                || state.get::<Function>("busy")?.call::<bool>(())?
            {
                return Ok(false);
            }
            let change = pending.borrow_mut().take();
            let change = match change {
                Some(value) => lua.to_value(&value)?,
                None => LValue::Nil,
            };
            state
                .get::<Function>("boundary")?
                .call::<bool>((state_table, change))
        })?,
    )?;
    controller
        .get::<Function>("initialize")?
        .call::<()>(initial.to_owned())?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn migration_copy_rejects_cycles_executable_values_depth_and_oversize() {
        let lua = Lua::new();
        let cyclic = lua.create_table().unwrap();
        cyclic.set("self", cyclic.clone()).unwrap();
        assert!(data(&lua, LValue::Table(cyclic), 8192).is_err());
        let f = lua.create_function(|_, ()| Ok(())).unwrap();
        assert!(data(&lua, LValue::Function(f), 8192).is_err());
        let value: LValue = lua
            .load("local t={} for i=1,26 do t={t=t} end return t")
            .eval()
            .unwrap();
        assert!(data(&lua, value, 8192).is_err());
        let value = lua.to_value(&json!({"text":"x".repeat(9000)})).unwrap();
        assert!(data(&lua, value, 8192).is_err());
        let good = lua
            .to_value(&json!({"counter":3,"items":[],"null":null}))
            .unwrap();
        assert_eq!(
            lua.from_value::<Value>(data(&lua, good, 8192).unwrap())
                .unwrap(),
            json!({"counter":3,"items":[],"null":null})
        );
        assert!(data(&lua, LValue::Nil, 8192).unwrap().is_nil());
    }
}
