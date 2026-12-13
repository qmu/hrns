//! Hash-pinned submission of a saved builder specification to the native parent.
use crate::{config::{Args,Config}, confined::Confined, controller::json::parse, daemon::WebQueue,
    error::{Context, Result}, storage::Storage};
use mlua::{Lua,LuaSerdeExt,StdLib};
use serde_json::{Value,json};
use sha2::{Digest,Sha256};
use std::{collections::BTreeSet,io,path::{Component,Path},sync::atomic::AtomicBool};

const LIMIT:usize=32768;
type QueueCheck<'a> = Option<&'a crate::daemon::QueuePublicationGuard<'a>>;
type QueuePin<'a> = (Option<&'a str>,Option<&'a str>,QueueCheck<'a>);

pub(crate) fn source_paths(root:&Confined,spec:&Value) -> Result<BTreeSet<String>> {
    let mut paths=BTreeSet::new();
    for case in spec["cases"].as_array().context("builder cases required")? {
        for input in case["inputs"].as_array().into_iter().flatten() {
            paths.insert(input["from"].as_str().context("builder input path required")?.to_owned());
        }
    }
    if let Some(revision)=spec.get("revision") {
        paths.insert(revision["source"].as_str().context("revision source required")?.to_owned());
        paths.insert(revision["feedback"].as_str().context("revision feedback required")?.to_owned());
    }
    if let Some(deployment)=spec.get("deployment") {
        let name=deployment["specification"].as_str().context("deployment specification required")?;
        paths.insert(name.to_owned());
        let document=parse(&root.read_bytes(name,LIMIT)?)?;
        for step in document["steps"].as_array().context("deployment steps required")? {
            if step["id"]!=deployment["step"] {
                for plugin in step["plugins"].as_array().into_iter().flatten() {
                    paths.insert(plugin.as_str().context("deployment plugin path required")?.to_owned());
                }
            }
            for input in step["inputs"].as_array().into_iter().flatten() {
                if input.get("step").is_none_or(|step|step==false) {
                    paths.insert(input["from"].as_str().context("deployment input path required")?.to_owned());
                }
            }
        }
    }
    if paths.len()>512 {bail!("builder dependency count exceeds limit");}
    Ok(paths)
}

fn specification(root:&Confined,path:&str) -> Result<(Vec<u8>,Value,String)> {
    if !valid_path(path) {bail!("builder specification must be a relative workspace JSON path");}
    let bytes=root.read_bytes(path,LIMIT)?;
    let spec:Value=parse(&bytes)?;
    if !spec.is_object()
        || spec["objective"].as_str().is_none_or(str::is_empty)
        || !matches!(spec["rounds"].as_u64(),Some(1..=4))
        || spec["cases"].as_array().is_none_or(|cases|cases.is_empty() || cases.len()>4)
        || spec["output_prefix"].as_str().is_none_or(str::is_empty)
    {bail!("not a native builder specification");}
    let sha=format!("{:x}",Sha256::digest(&bytes));
    Ok((bytes,spec,sha))
}

fn validate_builder(spec:&Value,args:&Args,config:&Config) -> Result<()> {
    let lua=Lua::new_with(StdLib::TABLE | StdLib::STRING | StdLib::MATH | StdLib::UTF8,
        Default::default())?;
    lua.set_memory_limit(4*1024*1024)?;
    lua.set_hook(mlua::HookTriggers::new().every_nth_instruction(100_000),|_,_| {
        Err(mlua::Error::RuntimeError("builder validation instruction limit".into()))
    })?;
    lua.load("hrns={delegate=true,tool=function()end,object=function()return{}end};host={}").exec()?;
    let h:mlua::Table=lua.globals().get("hrns")?;
    h.set("config",lua.to_value(&crate::web_pipeline::effective(args,config).to_json())?)?;
    h.set("encode",lua.create_function(|lua,value:mlua::Value| {
        let value:Value=crate::lua_json::snapshot(lua,value,crate::lua_json::MAX_BYTES).map_err(mlua::Error::external)?;
        serde_json::to_string(&value).map_err(mlua::Error::external)
    })?)?;
    h.set("decode",lua.create_function(|lua,source:mlua::LuaString| {
        let value=parse(source.as_bytes().as_ref()).map_err(mlua::Error::external)?;
        lua.to_value(&value)
    })?)?;
    h.set("array",lua.create_function(|lua,table:mlua::Table| {
        table.set_metatable(Some(lua.array_metatable()))?;
        Ok(table)
    })?)?;
    let host:mlua::Table=lua.globals().get("host")?;
    let workspace=Confined::open(&args.root)?;
    host.set("read",lua.create_function(move |_,path:String| {
        let bytes=workspace.read_bytes(&path,LIMIT).map_err(mlua::Error::external)?;
        String::from_utf8(bytes).map_err(mlua::Error::external)
    })?)?;
    host.set("read_only",true)?;
    host.set("allow_exec",args.allow_exec && !args.read_only)?;
    host.set("external_exec",config.executor_stdio || config.executor_socket.is_some())?;
    host.set("inspect_artifacts",!config.docker.is_null() && !config.parent_stdio)?;
    lua.load(include_str!("../lua/builder.lua")).exec()?;
    let function:mlua::Function=h.get("build_harness")?;
    let context=lua.create_table()?;
    context.set("depth",0)?;
    context.set("validate_only",true)?;
    function.call::<mlua::Value>((lua.to_value(spec)?,context))?;
    Ok(())
}

pub fn preview(root:&Confined,path:&str,args:&Args,config:&Config) -> Result<Value> {
    let (_,spec,sha)=specification(root,path)?;
    validate_builder(&spec,args,config)?;
    Ok(json!({"path":path,"sha256":sha,"objective":spec["objective"],
        "rounds":spec["rounds"],"cases":spec["cases"].as_array().unwrap().len(),
        "output_prefix":spec["output_prefix"],"deployment":spec["deployment"]}))
}

fn valid_path(name:&str) -> bool {
    !name.is_empty() && name.len()<=512 && name.ends_with(".json")
        && !name.bytes().any(|byte|byte<32)
        && Path::new(name).components().all(|part|
            matches!(part,Component::Normal(value) if value!=".hrns" && value!=".git"))
}

fn valid_id(id:&str) -> bool {
    !id.is_empty() && id.len()<=40 && id.bytes().all(|byte|
        byte.is_ascii_alphanumeric() || byte==b'-' || byte==b'_')
}

pub(crate) fn enqueue_owned_for_policy(root:&Confined,path:&str,id:&str,args:&Args,config:&Config,
    queue:&WebQueue,owner_policy:(&Storage,&str,QueueCheck<'_>)) -> Result<Value> {
    let (owner,parent_policy,check)=owner_policy;
    let _held=owner.workspace_lock_copy()?;
    enqueue_locked(root,path,id,args,config,queue,(None,Some(parent_policy),check))
}

pub fn enqueue(root:&Confined,path:&str,id:&str,args:&Args,config:&Config,queue:&WebQueue) -> Result<Value> {
    let _held=root.try_workspace_lock()?.context("workspace is in use; harness was not queued")?;
    enqueue_locked(root,path,id,args,config,queue,(None,None,None))
}

pub fn enqueue_checked(root:&Confined,path:&str,id:&str,expected_sha:&str,args:&Args,config:&Config,queue:&WebQueue) -> Result<Value> {
    let _held=root.try_workspace_lock()?.context("workspace is in use; harness was not queued")?;
    let (_,_,sha)=specification(root,path)?;
    if expected_sha!=sha {bail!("builder specification changed since preview; preview it again");}
    enqueue_locked(root,path,id,args,config,queue,(Some(expected_sha),None,None))
}

fn enqueue_locked(root:&Confined,path:&str,id:&str,args:&Args,config:&Config,queue:&WebQueue,
    pinned:QueuePin<'_>) -> Result<Value> {
    let (expected_sha,parent_policy,check)=pinned;
    if args.read_only || !args.allow_exec {bail!("harness queue submission disabled by invocation restrictions");}
    if !valid_id(id) {bail!("invalid job id");}
    let (bytes,spec,sha)=specification(root,path)?;
    if expected_sha.is_some_and(|expected|expected!=sha.as_str()) {
        bail!("builder specification changed since preview; preview it again");
    }
    validate_builder(&spec,args,config)?;
    let mut bindings=serde_json::Map::new();
    let cancelled=AtomicBool::new(false);
    let mut total=0usize;
    for name in source_paths(root,&spec)? {
        let (bytes,sha256)=root.sha256_receipt(&name,config.file_bytes,&cancelled)?;
        total=total.checked_add(bytes).context("builder dependency bytes overflow")?;
        if total>64*1024*1024+65536 {bail!("builder dependencies exceed byte limit");}
        bindings.insert(name,json!({"bytes":bytes,"sha256":sha256}));
    }
    if serde_json::to_vec(&bindings)?.len()>LIMIT {bail!("builder dependency receipts exceed 32 KiB");}
    let snapshot=format!("harness-jobs/{id}.json");
    match root.read_bytes(&snapshot,LIMIT) {
        Err(error) if error.downcast_ref::<io::Error>()
            .is_some_and(|error|error.kind()==io::ErrorKind::NotFound)=>{},
        _=>bail!("harness job snapshot already exists or is inaccessible"),
    }
    root.write(&snapshot,&bytes)?;
    let prompt=format!("Build the saved harness specification {snapshot}; training inputs and deployment sources must match queued SHA-256 receipts.");
    let identity=match parent_policy {Some(value)=>value.to_owned(),
        None=>crate::daemon::policy_identity(args,config)?};
    let job=json!({"id":id,"prompt":prompt,
        "harness_start":{"path":snapshot,"sha256":sha,"bindings":bindings}});
    let result=(if let Some(check)=check {queue.enqueue_for_active_policy_checked(&job,&identity,check)}
        else if parent_policy.is_some() {queue.enqueue_for_active_policy(&job,&identity)}
        else {queue.enqueue_for_policy(&job,&identity)})
        .context("harness snapshot saved but queue publication failed")?;
    Ok(json!({"queued":true,"id":id,"snapshot":snapshot,"result":result}))
}
