//! Read-only trial of an extension source in a fresh, bounded Lua state.
//! It never activates code, writes files, runs commands or reaches a model.
use crate::workspace::Workspace;
use mlua::{HookTriggers, Lua, LuaSerdeExt, StdLib, Table, VmState};
use serde_json::{Value, json};
use std::{cell::Cell, rc::Rc};

const MEMORY: usize = 16 * 1024 * 1024;
const INSTRUCTIONS: u64 = 20_000_000;

fn external(e: impl std::fmt::Display) -> mlua::Error {
    mlua::Error::external(e.to_string())
}

fn bounded(text: &str) -> String {
    let mut end = text.len().min(512);
    while !text.is_char_boundary(end) {
        end -= 1;
    }
    text[..end].to_owned()
}

/// One fresh state per output budget, so tool state cannot leak between runs.
fn run_budget(
    workspace: &Rc<Workspace>,
    memory: Option<Rc<Fixture>>,
    source: &str,
    budget: usize,
) -> mlua::Result<Value> {
    let lua = Lua::new_with(
        StdLib::TABLE | StdLib::STRING | StdLib::MATH | StdLib::UTF8,
        Default::default(),
    )?;
    lua.set_memory_limit(MEMORY)?;
    let count = Rc::new(Cell::new(0_u64));
    let counter = count.clone();
    lua.set_hook(
        HookTriggers::new().every_nth_instruction(10_000),
        move |_, _| {
            counter.set(counter.get() + 10_000);
            if counter.get() > INSTRUCTIONS {
                return Err(external("trial instruction budget exhausted"));
            }
            Ok(VmState::Continue)
        },
    )?;
    for key in ["dofile", "loadfile", "load", "collectgarbage"] {
        lua.globals().set(key, mlua::Value::Nil)?;
    }
    let host = lua.create_table()?;
    host.set(
        "config",
        lua.to_value(&json!({"tool_output_bytes": budget, "max_requests": 1}))?,
    )?;
    host.set(
        "json_encode",
        lua.create_function(|lua, v: mlua::Value| {
            let value: Value = crate::lua_json::snapshot(lua,v,crate::lua_json::MAX_BYTES).map_err(external)?;
            serde_json::to_string(&value).map_err(external)
        })?,
    )?;
    host.set(
        "json_decode",
        lua.create_function(|lua, s: mlua::LuaString| {
            let value=crate::lua_json::decode(s.as_bytes().as_ref(),crate::lua_json::MAX_BYTES).map_err(external)?;
            lua.to_value(&value)
        })?,
    )?;
    host.set(
        "array",
        lua.create_function(|lua, t: Table| {
            t.set_metatable(Some(lua.array_metatable()))?;
            Ok(t)
        })?,
    )?;
    let w = workspace.clone();
    let files_memory = memory.clone();
    host.set(
        "files",
        lua.create_function(move |lua, path: String| match &files_memory {
            Some(files) => {
                let prefix = path.trim_start_matches("./").trim_end_matches('/');
                let paths: Vec<&String> = files
                    .keys()
                    .filter(|p| {
                        prefix.is_empty() || prefix == "." || p.starts_with(&format!("{prefix}/"))
                    })
                    .collect();
                lua.to_value(&json!({"paths": paths, "truncated": false}))
            }
            None => lua.to_value(&w.files(&path).map_err(external)?),
        })?,
    )?;
    let w = workspace.clone();
    let page_limit = budget.saturating_sub(128).min(65536);
    host.set(
        "read_page",
        lua.create_function(move |lua, (path, offset, limit): (String, u64, usize)| {
            if limit > page_limit {
                return Err(external("page exceeds output allocation"));
            }
            if let Some(files) = &memory {
                let text = files
                    .get(path.trim_start_matches("./"))
                    .ok_or_else(|| external("no such fixture file"))?;
                return lua.to_value(&memory_page(text, offset, limit).map_err(external)?);
            }
            let page = w
                .confined
                .text_page(&path, offset, limit, w.file_limit, w.cancelled)
                .map_err(external)?;
            let next = page.byte_offset + page.content.len() as u64;
            lua.to_value(
                &json!({"content":page.content,"byte_offset":page.byte_offset,
                "next_byte_offset":next,"file_bytes":page.file_bytes,"eof":next == page.file_bytes,
                "bytes_read":page.bytes_read}),
            )
        })?,
    )?;
    lua.globals().set("host", host)?;
    lua.load(crate::runtime::CORE_LUA).set_name("core").exec()?;
    if let Err(error) = lua
        .load(source)
        .set_name("trial-extension")
        .set_mode(mlua::chunk::ChunkMode::Text)
        .exec()
    {
        return Ok(json!({"budget":budget,"loaded":false,"error":bounded(&error.to_string())}));
    }
    let tools: Table = lua.globals().get::<Table>("hrns")?.get("tools")?;
    let mut results = Vec::new();
    for pair in tools.pairs::<String, Table>() {
        let (name, spec) = pair?;
        let required: Option<Table> = spec.get::<Table>("parameters")?.get("required")?;
        if required.is_some_and(|r| r.raw_len() > 0) {
            results.push(json!({"tool":name,"skipped":"requires arguments"}));
            continue;
        }
        let run: mlua::Function = spec.get("run")?;
        let context = lua.create_table()?;
        context.set("state", lua.create_table()?)?;
        context.set("depth", 0)?;
        context.set("finish", lua.create_function(|_, _: mlua::Value| Ok(()))?)?;
        let outcome = run
            .call::<mlua::Value>((lua.create_table()?, context))
            .and_then(|value| {
                let value: Value = crate::lua_json::snapshot(&lua,value,crate::lua_json::MAX_BYTES).map_err(external)?;
                serde_json::to_string(&value).map_err(external)
            });
        results.push(match outcome {
            Ok(text) => {
                json!({"tool":name,"encoded_bytes":text.len(),"within_budget":text.len() <= budget,
                "preview":bounded(&text)})
            }
            Err(error) => json!({"tool":name,"error":bounded(&error.to_string())}),
        });
        if results.len() >= 8 {
            break;
        }
    }
    Ok(json!({"budget":budget,"loaded":true,"tools":results}))
}

/// Caller-specified files kept only in memory; nothing is written anywhere.
type Fixture = std::collections::BTreeMap<String, String>;

/// Same UTF-8 page semantics as the workspace page primitive, over in-memory text.
fn memory_page(text: &str, offset: u64, limit: usize) -> crate::error::Result<Value> {
    let bytes = text.as_bytes();
    let length = bytes.len() as u64;
    if !(4..=65536).contains(&limit) {
        crate::bail!("page size outside limit");
    }
    if offset > length {
        crate::bail!("byte_offset beyond file");
    }
    let base = offset.saturating_sub(3) as usize;
    let window = &bytes[base..(base + limit + 6).min(bytes.len())];
    let mut leading = 0;
    if base > 0 {
        while leading < window.len() && leading < 3 && window[leading] & 0xc0 == 0x80 {
            leading += 1;
        }
    }
    let sample = std::str::from_utf8(&window[leading..]).unwrap_or_else(|error| {
        std::str::from_utf8(&window[leading..leading + error.valid_up_to()]).unwrap_or("")
    });
    let origin = (base + leading) as u64;
    let mut start = (offset - origin) as usize;
    while start < sample.len() && !sample.is_char_boundary(start) {
        start += 1;
    }
    let mut end = (start + limit).min(sample.len());
    while !sample.is_char_boundary(end) {
        end -= 1;
    }
    let next = origin + end as u64;
    Ok(
        json!({"content":&sample[start..end],"byte_offset":origin + start as u64,
        "next_byte_offset":next,"file_bytes":length,"eof":next == length,"bytes_read":window.len()}),
    )
}

pub fn trial(
    workspace: &Rc<Workspace>,
    path: &str,
    budgets: &[usize],
    fixture: Option<Vec<(String, String, Option<usize>)>>,
) -> crate::error::Result<Value> {
    // `count` expands `{n}` in a path to 1..=count, so many-path inputs stay compact.
    let fixture = match fixture {
        Some(entries) => {
            let mut files = Vec::new();
            for (path, content, count) in entries {
                match count {
                    None => files.push((path, content)),
                    Some(n) if (1..=1024).contains(&n) && path.contains("{n}") => {
                        for i in 1..=n {
                            files.push((path.replace("{n}", &i.to_string()), content.clone()));
                        }
                    }
                    Some(_) => crate::bail!("count must be 1-1024 with a {{n}} path placeholder"),
                }
                if files.len() > 1024 {
                    crate::bail!("fixture expands beyond 1024 files");
                }
            }
            Some(files)
        }
        None => None,
    };
    if budgets.is_empty() || budgets.len() > 4 || budgets.iter().any(|b| !(512..=65536).contains(b))
    {
        crate::bail!("one to four budgets between 512 and 65536 bytes required");
    }
    let source = workspace.read(path)?;
    if source.len() > 65536 {
        crate::bail!("extension source exceeds 64 KiB");
    }
    let memory: Option<Rc<Fixture>> = match &fixture {
        Some(files) => {
            let total: usize = files.iter().map(|(p, c)| p.len() + c.len()).sum();
            if files.is_empty() || total > 1024 * 1024 {
                crate::bail!("fixture requires 1-1024 files and at most 1 MiB");
            }
            Some(Rc::new(files.iter().cloned().collect()))
        }
        None => None,
    };
    let mut runs = Vec::new();
    for &budget in budgets {
        runs.push(
            run_budget(workspace, memory.clone(), &source, budget).unwrap_or_else(
                |error| json!({"budget":budget,"loaded":false,"error":bounded(&error.to_string())}),
            ),
        );
    }
    Ok(
        json!({"path":path,"activated":false,"fixture":fixture.is_some(),"runs":runs,
        "note":"Read-only trial in a fresh state; not validation, acceptance or activation."}),
    )
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::sync::atomic::AtomicBool;

    #[test]
    fn memory_pages_match_workspace_pages_on_multibyte_text() {
        static CANCELLED: AtomicBool = AtomicBool::new(false);
        let text = "日本語\n\"\\\u{1}abc".repeat(3);
        let dir = std::env::temp_dir().join(format!("hrns-trial-page-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        std::fs::write(dir.join("README.md"), &text).unwrap();
        let confined = crate::confined::Confined::open(&dir).unwrap();
        for offset in 0..=text.len() as u64 {
            for limit in [4, 5, 7, 64] {
                let disk = confined
                    .text_page("README.md", offset, limit, 1 << 20, &CANCELLED)
                    .unwrap();
                let memory = memory_page(&text, offset, limit).unwrap();
                assert_eq!(
                    memory["content"], disk.content,
                    "offset {offset} limit {limit}"
                );
                assert_eq!(memory["byte_offset"], disk.byte_offset);
                assert_eq!(memory["bytes_read"], disk.bytes_read);
            }
        }
        std::fs::remove_dir_all(dir).unwrap();
    }
}
