//! Immutable deployed tool definitions, independent of mutable Lua menus.
use crate::error::{Context,Result};
use mlua::{Lua,Table};
use serde_json::{Value,json};
use std::{cell::Cell,collections::{BTreeMap,BTreeSet}};

pub(crate) struct Tools {allowed:BTreeMap<String,Value>,registry:bool,checking:Cell<bool>}
fn name(value:&Value)->Result<&str> {
    if value["type"]!="function" {bail!("deployment permits only function tools");}
    value["function"]["name"].as_str().filter(|v|!v.is_empty() && v.len()<=128).context("invalid deployment tool name")
}
impl Tools {
    pub(crate) fn load(document:&Value)->Result<Self> {
        let rows=document["tools"].as_array().filter(|v|v.len()<=1024).context("invalid deployment tool table")?;
        let mut allowed=BTreeMap::new();
        for row in rows {
            if allowed.insert(name(row)?.to_owned(),row.clone()).is_some() {bail!("duplicate deployment tool definition");}
        }
        let tools=Self{allowed,registry:matches!(document["version"].as_u64(),Some(2|3)),checking:Cell::new(false)};
        if tools.registry {tools.subset(&document["initial_tools"])?;}
        Ok(tools)
    }
    pub(crate) fn one(&self,value:&Value)->Result<()> {
        if self.allowed.get(name(value)?)!=Some(value) {bail!("deployment tool definition is not admitted");}
        Ok(())
    }
    pub(crate) fn subset(&self,value:&Value)->Result<()> {
        let rows=value.as_array().filter(|v|v.len()<=1024).context("invalid deployment tool subset")?;
        let mut seen=BTreeSet::new();
        for row in rows {
            self.one(row)?;
            if !seen.insert(name(row)?) {bail!("duplicate tool in deployment subset");}
        }
        Ok(())
    }
    pub(crate) fn registry(lua:&Lua)->Result<Value> {
        let api:Table=lua.globals().get("hrns")?;let tools:Table=api.raw_get("tools")?;
        let mut rows=BTreeMap::new();let mut budget=crate::lua_json::Budget::new(lua,1024*1024);budget.charge(2)?;
        for entry in tools.pairs::<mlua::Value,Table>() {
            let (key,tool)=entry?;
            let mlua::Value::String(key)=key else {bail!("deployment registry key must be text");};
            if key.as_bytes().len()>128 {bail!("deployment registry name exceeds bound");}
            // Account for the Rust-created row envelope and its comma, as well
            // as each Lua value, using one aggregate budget for the registry.
            budget.charge(r#"{"type":"function","function":{"name":,"description":,"parameters":}},"#.len())?;
            let name=budget.value(mlua::Value::String(key))?;
            let description=budget.value(tool.raw_get("description")?)?;
            let parameters=budget.value(tool.raw_get("parameters")?)?;
            rows.insert(name.as_str().unwrap().to_owned(),json!({"type":"function","function":{"name":name,"description":description,"parameters":parameters}}));
            if rows.len()>1024 {bail!("deployment tool registry exceeds bound");}
        }
        Ok(json!(rows.into_values().collect::<Vec<_>>()))
    }
    pub(crate) fn dispatch(&self,lua:&Lua,value:&Value)->Result<()> {
        if self.registry {self.subset(&Self::registry(lua)?)?;}
        self.one(value)
    }
    pub(crate) fn current(&self,lua:&Lua,request:Option<&Value>)->Result<Value> {
        if self.checking.replace(true) {bail!("reentrant deployment catalog check");}
        struct Reset<'a>(&'a Cell<bool>);impl Drop for Reset<'_> {fn drop(&mut self){self.0.set(false);}}
        let _reset=Reset(&self.checking);
        if self.registry {self.subset(&Self::registry(lua)?)?;}
        let api:Table=lua.globals().get("hrns")?;let catalog:mlua::Function=api.get("catalog")?;
        let value=crate::lua_json::snapshot(lua,catalog.call::<mlua::Value>(())?,1024*1024)?;self.subset(&value)?;
        // Catalog hooks may mutate the registry after the first snapshot.
        if self.registry {self.subset(&Self::registry(lua)?)?;}
        if let Some(request)=request {
            if let Some(tools)=request.get("tools") {self.subset(tools)?;}
            if let Some(choice)=request.get("tool_choice").filter(|v|v.is_object()) {
                let selected=choice.get("function").and_then(|v|v.get("name")).or_else(||choice.get("name")).and_then(Value::as_str);
                if choice["type"]!="function" || !selected.is_some_and(|selected|self.allowed.contains_key(selected)
                    && request.get("tools").and_then(Value::as_array).is_some_and(|rows|rows.iter().any(|row|name(row).ok()==Some(selected)))) {
                    bail!("deployment tool choice is not admitted");
                }
            }
        }
        Ok(value)
    }
}
