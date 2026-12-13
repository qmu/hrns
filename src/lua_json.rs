//! Bounded Lua-to-JSON snapshots. Charge before copying or expanding aliases.
use crate::error::{Context,Result};
use mlua::{Lua,LuaSerdeExt,Value as LValue};
use serde_json::{Value,Map};
use std::collections::BTreeSet;

pub(crate) const MAX_BYTES:usize=8*1024*1024;
use crate::json_bounds::{MAX_NODES,MAX_DEPTH};
pub(crate) struct Budget {bytes:usize,nodes:usize,array_tag:usize,active:BTreeSet<usize>}
impl Budget {
    pub(crate) fn new(lua:&Lua,bytes:usize)->Self {
        Self{bytes:bytes.min(MAX_BYTES),nodes:MAX_NODES,array_tag:lua.array_metatable().to_pointer() as usize,active:BTreeSet::new()}
    }
    pub(crate) fn charge(&mut self,count:usize)->Result<()> {
        self.bytes=self.bytes.checked_sub(count).context("Lua JSON byte bound exceeded")?;Ok(())
    }
    fn node(&mut self)->Result<()> {
        self.nodes=self.nodes.checked_sub(1).context("Lua JSON node bound exceeded")?;Ok(())
    }
    fn string(&mut self,text:&str)->Result<String> {
        // Every UTF-8 byte appears at least once in JSON. Refuse before scanning
        // an overlarge Lua string or allocating a Rust copy.
        if text.len()>self.bytes {bail!("Lua JSON byte bound exceeded");}
        let escaped=text.bytes().map(|b|match b {b'"'|b'\\'|8|9|10|12|13=>2,0..=31=>6,_=>1}).sum::<usize>();
        self.charge(escaped+2)?;Ok(text.to_owned())
    }
    fn lua_string(&mut self,text:mlua::LuaString)->Result<String> {
        if text.as_bytes().len()>self.bytes {bail!("Lua JSON byte bound exceeded");}
        self.string(text.to_str()?.as_ref())
    }
    pub(crate) fn value(&mut self,value:LValue)->Result<Value> {self.walk(value,0)}
    fn walk(&mut self,value:LValue,depth:usize)->Result<Value> {
        if depth>MAX_DEPTH {bail!("Lua JSON depth bound exceeded");}
        self.node()?;
        Ok(match value {
            LValue::Nil=>{self.charge(4)?;Value::Null},
            LValue::LightUserData(pointer) if pointer.0.is_null()=>{self.charge(4)?;Value::Null},
            LValue::Boolean(v)=>{self.charge(if v {4}else{5})?;Value::Bool(v)},
            LValue::Integer(v)=>{self.charge(v.to_string().len())?;Value::Number(v.into())},
            LValue::Number(v)=>{
                let number=serde_json::Number::from_f64(v).context("Lua JSON requires finite numbers")?;
                self.charge(number.to_string().len())?;Value::Number(number)
            },
            LValue::String(text)=>Value::String(self.lua_string(text)?),
            LValue::Table(table)=>{
                self.charge(2)?;
                let pointer=table.to_pointer() as usize;
                if !self.active.insert(pointer) {bail!("cyclic Lua JSON data");}
                let tag=table.metatable().map(|t|t.to_pointer() as usize);
                if tag.is_some_and(|tag|tag!=self.array_tag) {bail!("Lua JSON metatable is not a data array");}
                let mut entries=Vec::new();
                for entry in table.pairs::<LValue,LValue>() {
                    self.node()?;entries.push(entry?);
                }
                self.charge(entries.len().saturating_sub(1))?;
                let array=tag==Some(self.array_tag) || entries.iter().any(|(key,_)|matches!(key,LValue::Integer(_)));
                let result=if array {
                    let mut rows=vec![Value::Null;entries.len()];
                    for (key,value) in entries {
                        let LValue::Integer(index)=key else {bail!("Lua JSON array requires integer keys");};
                        if index<1 || index as u64>rows.len() as u64 {bail!("sparse Lua JSON array");}
                        rows[index as usize-1]=self.walk(value,depth+1)?;
                    }
                    Value::Array(rows)
                } else {
                    let mut object=Map::new();
                    for (key,value) in entries {
                        let LValue::String(key)=key else {bail!("Lua JSON object requires string keys");};
                        let key=self.lua_string(key)?;self.charge(1)?;
                        object.insert(key,self.walk(value,depth+1)?);
                    }
                    Value::Object(object)
                };
                self.active.remove(&pointer);result
            },
            _=>bail!("Lua JSON requires finite data without executable values"),
        })
    }
}
pub(crate) fn snapshot(lua:&Lua,value:LValue,limit:usize)->Result<Value> {Budget::new(lua,limit).value(value)}

/// Borrow Lua bytes through preflight; do not first create an owned Rust String.
pub(crate) fn decode(source:&[u8],limit:usize)->Result<Value> {
    crate::json_bounds::preflight(source,limit.min(MAX_BYTES))?;
    Ok(serde_json::from_slice(source)?)
}

/// Typed string sequences must be bounded before FromLua creates owned Strings.
pub(crate) fn strings(lua:&Lua,value:LValue,max_entries:usize,max_bytes:usize)->Result<Vec<String>> {
    let LValue::Table(table)=value else {bail!("Lua string vector requires a table");};
    if table.metatable().is_some_and(|m|m.to_pointer()!=lua.array_metatable().to_pointer()) {bail!("Lua string vector metatable is not an array");}
    let mut entries=Vec::new();
    for pair in table.pairs::<LValue,LValue>() {
        if entries.len()>=max_entries {bail!("Lua string vector entry bound exceeded");}
        let (key,value)=pair?;let LValue::Integer(index)=key else {bail!("Lua string vector requires integer keys");};
        if index<1 || index as u64>max_entries as u64 {bail!("Lua string vector index bound exceeded");}
        entries.push((index as usize,value));
    }
    let mut result=vec![String::new();entries.len()];let mut remaining=max_bytes;
    for (index,value) in entries {
        if index>result.len() {bail!("sparse Lua string vector");}
        let LValue::String(value)=value else {bail!("Lua string vector requires strings");};
        remaining=remaining.checked_sub(value.as_bytes().len()).context("Lua string vector byte bound exceeded")?;
        result[index-1]=value.to_str()?.to_owned();
    }
    Ok(result)
}

#[cfg(test)]
mod tests {
    use super::*;
    use mlua::LuaSerdeExt;
    #[test]
    fn snapshots_preserve_json_and_exact_encoded_byte_limits() {
        let lua=Lua::new();let source=serde_json::json!({"array":[null,true,false,1,-2,1.5,"\u{0000}\n\"\\日本"],"object":{}});
        let value=lua.to_value(&source).unwrap();let bytes=serde_json::to_vec(&source).unwrap().len();
        assert_eq!(snapshot(&lua,value.clone(),bytes).unwrap(),source);
        assert!(snapshot(&lua,value,bytes-1).is_err());
    }
    #[test]
    fn decode_keeps_parser_validation_and_runtime_duplicate_key_semantics() {
        let source=br#"{"text":"\u65e5\u672c[]{}","same":1,"same":2,"a":[null,true,false]}"#;
        assert_eq!(decode(source,source.len()).unwrap(),serde_json::json!({"text":"日本[]{}","same":2,"a":[null,true,false]}));
        for source in [b"[1,,2]".as_slice(),b"null false",br#""\uD800""#,b"{unquoted:1}",b"1e9999"] {assert!(decode(source,1024).is_err());}
        assert!(decode(source,source.len()-1).unwrap_err().to_string().contains("byte bound"));
    }

    #[test]
    fn string_vectors_charge_raw_bytes_and_entries_before_copy() {
        let lua=Lua::new();let value=lua.load("return {'abc','日本'}").eval::<LValue>().unwrap();
        assert_eq!(strings(&lua,value.clone(),2,9).unwrap(),vec!["abc","日本"]);
        assert!(strings(&lua,value.clone(),1,9).is_err());assert!(strings(&lua,value,2,8).is_err());
        assert!(strings(&lua,lua.load("return {[2]='gap'}").eval().unwrap(),2,9).is_err());
    }

    #[test]
    fn cycles_alias_expansion_depth_nodes_and_executable_data_are_bounded() {
        let lua=Lua::new();
        for (source,expected) in [
            ("local a={};a.self=a;return a","cyclic"),
            ("local a=string.rep('x',4096);for i=1,24 do a={a,a} end;return a","byte bound"),
            ("local a={};for i=1,70 do a={a} end;return a","depth bound"),
            ("local a={};for i=1,40000 do a[i]=true end;return a","node bound"),
            ("return {run=function() end}","executable"),
            ("return setmetatable({}, {__index=function() error('must not run') end})","metatable"),
        ] {
            let value=lua.load(source).eval::<LValue>().unwrap();
            let error=snapshot(&lua,value,1024*1024).unwrap_err();assert!(error.to_string().contains(expected),"{source}: {error}");
        }
    }
}
