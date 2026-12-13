//! Workspace pipeline documents. Execution/authority validation stays in Lua.
use crate::{
    config::{Args, Config},
    confined::Confined,
    controller::json::parse,
    error::{Context, Result},
};
use mlua::{Lua, LuaSerdeExt, StdLib};
use serde_json::{Value, json};
use sha2::{Digest, Sha256};
use std::{
    collections::BTreeSet,
    io,
    path::{Component, Path},
    sync::atomic::AtomicBool,
};

const LIMIT: usize = 32768;

fn path(name: &str) -> Result<()> {
    if name.is_empty()
        || name.len() > 512
        || !name.ends_with(".json")
        || name.bytes().any(|b| b < 32)
        || Path::new(name)
            .components()
            .any(|p| !matches!(p,Component::Normal(n) if n!=".hrns" && n!=".git"))
    {
        bail!("pipeline must be a relative workspace JSON path");
    }
    Ok(())
}
fn shape(value: &Value) -> bool {
    value["id"].is_string()
        && value["output_prefix"].is_string()
        && value["steps"]
            .as_array()
            .is_some_and(|steps| steps.len() <= 16 && steps.iter().all(Value::is_object))
}
fn hash(data: &[u8]) -> String {
    format!("{:x}", Sha256::digest(data))
}
pub fn report_preview(root:&Confined,name:&str) -> Result<Value> {
    path(name)?;
    if !name.ends_with("/report.json") {bail!("pipeline report path required");}
    let bytes=root.read_bytes(name,4*1024*1024)?;
    let report=parse(&bytes)?;
    if report["kind"]!="native_pipeline_v1" || report["run"].as_str()
        .is_none_or(|run|format!("{run}/report.json")!=name) {
        bail!("saved pipeline report identity is invalid");
    }
    Ok(json!({"path":name,"sha256":hash(&bytes),"status":report["status"],
        "stopped_at":report["stopped_at"],"steps":report["steps"].as_array().map(Vec::len)}))
}
pub(crate) fn source_paths(value: &Value) -> Result<BTreeSet<String>> {
    let mut paths = BTreeSet::new();
    for step in value["steps"].as_array().context("pipeline steps required")? {
        if let Some(plugins) = step.get("plugins") {
            for plugin in plugins.as_array().context("pipeline plugins must be an array")? {
                paths.insert(plugin.as_str().context("pipeline plugin path required")?.to_owned());
            }
        }
        if let Some(inputs) = step.get("inputs") {
            for input in inputs.as_array().context("pipeline inputs must be an array")? {
                if input.get("step").is_none_or(|step| step == false) {
                    paths.insert(input["from"].as_str().context("pipeline input path required")?.to_owned());
                }
            }
        }
    }
    if paths.len() > 320 { bail!("pipeline dependency count exceeds limit"); }
    Ok(paths)
}
fn document(root: &Confined, name: &str) -> Result<(Value, String)> {
    path(name)?;
    let data = root.read_bytes(name, LIMIT)?;
    let value = parse(&data)?;
    if !shape(&value) {
        bail!("not a native pipeline specification");
    }
    Ok((value, hash(&data)))
}

/// Compare only an allowed pipeline document, never private state or arbitrary files.
pub fn matches(root: &Confined, name: &str, expected: &Value) -> Option<bool> {
    document(root, name)
        .ok()
        .map(|(value, _)| value == *expected)
}

pub(crate) fn effective(args: &Args, config: &Config) -> Config {
    let mut config = config.clone();
    if config.model.is_empty()
        && config.broker_socket.is_none()
        && !config.base_url_explicit
        && !config.broker_stdio
        && !config.parent_stdio
        && args.fixture.is_none()
    {
        config.model = crate::config::DEFAULT_MODEL.into();
    }
    config
}

fn validate(value: &Value, args: &Args, config: &Config) -> Result<()> {
    if serde_json::to_vec(value)?.len() > LIMIT {
        bail!("pipeline exceeds 32 KiB");
    }
    let lua = Lua::new_with(
        StdLib::TABLE | StdLib::STRING | StdLib::MATH | StdLib::UTF8,
        Default::default(),
    )?;
    lua.set_memory_limit(4 * 1024 * 1024)?;
    lua.set_hook(
        mlua::HookTriggers::new().every_nth_instruction(100_000),
        |_, _| {
            Err(mlua::Error::RuntimeError(
                "pipeline validation instruction limit".into(),
            ))
        },
    )?;
    lua.load("hrns={delegate=true,tool=function()end,object=function()return{}end};host={}")
        .exec()?;
    let h: mlua::Table = lua.globals().get("hrns")?;
    h.set("config", lua.to_value(&effective(args, config).to_json())?)?;
    h.set(
        "encode",
        lua.create_function(|lua, v: mlua::Value| {
            let value: Value = crate::lua_json::snapshot(lua,v,crate::lua_json::MAX_BYTES).map_err(mlua::Error::external)?;
            serde_json::to_string(&value).map_err(mlua::Error::external)
        })?,
    )?;
    h.set(
        "decode",
        lua.create_function(|lua, s: mlua::LuaString| {
            let value = parse(s.as_bytes().as_ref()).map_err(mlua::Error::external)?;
            lua.to_value(&value)
        })?,
    )?;
    h.set(
        "array",
        lua.create_function(|lua, table: mlua::Table| {
            table.set_metatable(Some(lua.array_metatable()))?;
            Ok(table)
        })?,
    )?;
    let host: mlua::Table = lua.globals().get("host")?;
    let root = Confined::open(&args.root)?;
    host.set(
        "read",
        lua.create_function(move |_, name: String| {
            let bytes = root
                .read_bytes(&name, 16384)
                .map_err(mlua::Error::external)?;
            String::from_utf8(bytes).map_err(mlua::Error::external)
        })?,
    )?;
    host.set("allow_exec", args.allow_exec && !args.read_only)?;
    let has_effects=value["steps"].as_array().is_some_and(|steps|steps.iter().any(|step|
        !step["native_effect"].is_null()
        || step["external_effects"].as_array().is_some_and(|effects|!effects.is_empty())));
    let broker_path=config.secret_broker.as_ref().filter(|_|has_effects && args.allow_exec && !args.read_only);
    host.set("has_secret_broker",broker_path.is_some())?;
    if let Some(broker_path)=broker_path {
        let broker=crate::secret_broker::Broker::load(broker_path,&args.root)?;
        let catalog=broker.catalog()?;
        host.set("action_journal_id",broker.journal_identity())?;
        // Expose capability presence to the shared validator, never execution.
        host.set("pipeline_s3_effect",lua.create_function(|_,_: (String,String,String)| -> mlua::Result<()> {
            Err(mlua::Error::RuntimeError("native effects cannot execute during pipeline validation".into()))
        })?)?;
        let stdout=serde_json::to_string(&catalog)?;
        host.set("exec",lua.create_function(move |lua,(argv,_timeout):(Vec<String>,u64)| {
            if argv.len()!=2 || argv[0]!="hrns-broker"
                || parse(argv[1].as_bytes()).ok()!=Some(json!({"operation":"list_actions"})) {
                return Err(mlua::Error::RuntimeError("only broker action listing is available during pipeline validation".into()));
            }
            lua.to_value(&json!({"exit_code":0,"truncated":false,"stdout":stdout}))
        })?)?;
    }
    host.set(
        "external_exec",
        config.executor_stdio || config.executor_socket.is_some(),
    )?;
    let targets: Vec<_> = config
        .ssh
        .as_object()
        .map(|o| o.keys().cloned().collect())
        .unwrap_or_default();
    host.set("remote_targets", lua.to_value(&targets)?)?;
    lua.load(include_str!("../lua/pipeline.lua")).set_name("=pipeline").exec()?;
    let function: mlua::Function = h.get("validate_pipeline")?;
    function.call::<mlua::Value>(lua.to_value(value)?).map_err(|e| crate::err!("{}", reason(&e.to_string())))?;
    Ok(())
}

/// What the validator said, without Lua's source position and traceback.
fn reason(text: &str) -> &str {
    let line = text.lines().next().unwrap_or_default();
    let line = line.strip_prefix("runtime error: ").unwrap_or(line);
    match line.strip_prefix("pipeline:").and_then(|rest| rest.split_once(": ")) {
        Some((number, message)) if number.bytes().all(|b| b.is_ascii_digit()) => message,
        _ => line,
    }
}

fn policy(args: &Args, config: &Config) -> Value {
    let config = effective(args, config);
    json!({"editable":!args.read_only,"models":config.ceilings()["models"],
        "images":config.docker["images"],"remotes":config.ssh.as_object().map(|o|o.keys().collect::<Vec<_>>()).unwrap_or_default()})
}

pub fn list(root: &Confined, args: &Args, config: &Config) -> Result<Value> {
    let (paths, mut truncated) = root.files(".", &crate::CANCELLED)?;
    let mut items = Vec::new();
    let mut candidates = 0;
    for name in paths {
        if path(&name).is_err() {
            continue;
        }
        candidates += 1;
        if candidates > 128 {
            truncated = true;
            break;
        }
        if let Ok((value, sha)) = document(root, &name) {
            items.push(json!({"path":name,"id":value["id"],"steps":value["steps"].as_array().unwrap().len(),"sha256":sha}));
        }
    }
    let mut result = policy(args, config);
    result["pipelines"] = json!(items);
    result["truncated"] = json!(truncated);
    Ok(result)
}

pub fn read(root: &Confined, name: &str, args: &Args, config: &Config) -> Result<Value> {
    let (value, sha) = document(root, name)?;
    let error = validate(&value, args, config).err().map(|e| e.to_string());
    let mut result = policy(args, config);
    result["path"] = json!(name);
    result["specification"] = value;
    result["sha256"] = json!(sha);
    result["validation_error"] = json!(error);
    Ok(result)
}

pub fn save(root: &Confined, body: &Value, args: &Args, config: &Config) -> Result<(u16, Value)> {
    if args.read_only {
        bail!("pipeline editing disabled by read-only invocation");
    }
    let name = body["path"].as_str().context("pipeline path required")?;
    path(name)?;
    let Some(_lock) = root.try_workspace_lock()? else {
        return Ok((
            409,
            json!({"error":"workspace is in use; changes were not saved"}),
        ));
    };
    let current = match document(root, name) {
        Ok((_, sha)) => Some(sha),
        Err(e)
            if e.downcast_ref::<io::Error>()
                .is_some_and(|e| e.kind() == io::ErrorKind::NotFound) =>
        {
            None
        }
        Err(e) => return Err(e),
    };
    let expected = match body.get("sha256") {
        None | Some(Value::Null) => None,
        Some(Value::String(s)) if s.len() == 64 && s.bytes().all(|b| b.is_ascii_hexdigit()) => {
            Some(s.clone())
        }
        _ => bail!("sha256 must be the loaded file hash or null for a new file"),
    };
    if expected != current {
        return Ok((
            409,
            json!({"error":"pipeline changed elsewhere; reload before saving"}),
        ));
    }
    let value = body
        .get("specification")
        .context("pipeline specification required")?;
    if let Err(error) = validate(value, args, config) {
        let error = error.to_string();
        return Ok((400, json!({"error":error,"validation_error":error})));
    }
    let mut bytes = serde_json::to_vec_pretty(value)?;
    bytes.push(b'\n');
    if bytes.len() > LIMIT {
        bail!("pipeline exceeds 32 KiB");
    }
    root.write(name, &bytes)?;
    Ok((200, json!({"saved":true,"path":name,"sha256":hash(&bytes)})))
}

/// Capture the saved specification before enqueueing; input/plugin files are read at execution.
pub fn enqueue(
    root: &Confined,
    body: &Value,
    args: &Args,
    config: &Config,
    queue: &crate::daemon::WebQueue,
) -> Result<(u16, Value)> {
    if args.read_only || !args.allow_exec {
        bail!("queue submission disabled by invocation restrictions");
    }
    let Some(_lock) = root.try_workspace_lock()? else {
        return Ok((409,json!({"error":"workspace is in use; pipeline was not queued"})));
    };
    enqueue_locked(root,body,args,config,queue,None,None)
}

/// Queue a typed pending-tail resume. The report is pinned while Web owns the
/// workspace; the daemon checks the binding again before opening Runtime.
pub fn enqueue_resume(root:&Confined,body:&Value,args:&Args,config:&Config,
    queue:&crate::daemon::WebQueue) -> Result<(u16,Value)> {
    if args.read_only || !args.allow_exec {bail!("pipeline resume disabled by invocation restrictions");}
    let Some(_lock)=root.try_workspace_lock()? else {
        return Ok((409,json!({"error":"workspace is in use; resume was not queued"})));
    };
    enqueue_resume_locked(root,body,args,config,queue,None,None)
}

pub(crate) fn enqueue_resume_owned_for_policy(root:&Confined,body:&Value,args:&Args,config:&Config,
    queue:&crate::daemon::WebQueue,owner_policy:(&crate::storage::Storage,&str),
    check:Option<&crate::daemon::QueuePublicationGuard<'_>>) -> Result<(u16,Value)> {
    if args.read_only || !args.allow_exec {bail!("pipeline resume disabled by invocation restrictions");}
    let (owner,parent_policy)=owner_policy;
    let _held=owner.workspace_lock_copy()?;
    enqueue_resume_locked(root,body,args,config,queue,Some(parent_policy),check)
}

fn enqueue_resume_locked(root:&Confined,body:&Value,args:&Args,config:&Config,
    queue:&crate::daemon::WebQueue,parent_policy:Option<&str>,
    check:Option<&crate::daemon::QueuePublicationGuard<'_>>) -> Result<(u16,Value)> {
    let report=body["report"].as_str().context("pipeline report required")?;
    path(report)?;
    if !report.ends_with("/report.json") {bail!("pipeline report path required");}
    let id=body["id"].as_str().context("job id required")?;
    if id.is_empty() || id.len()>40 || !id.bytes().all(|b|
        b.is_ascii_alphanumeric() || b==b'-' || b==b'_') {bail!("invalid job id");}
    let bytes=root.read_bytes(report,config.file_bytes.min(4*1024*1024))?;
    let sha=hash(&bytes);
    if body["sha256"].as_str()!=Some(&sha) {
        return Ok((409,json!({"error":"pipeline report changed; reload before queueing resume"})));
    }
    let value=parse(&bytes)?;
    if value["kind"]!="native_pipeline_v1" || value["run"].as_str()
        .is_none_or(|run|format!("{run}/report.json")!=report) {
        bail!("saved pipeline report identity is invalid");
    }
    let mut bindings=serde_json::Map::new();
    bindings.insert(report.to_owned(),json!({"bytes":bytes.len(),"sha256":sha}));
    let job=json!({"id":id,
        "prompt":format!("Reconcile the saved pipeline report {report} and resume only its verified pending tail."),
        "pipeline_resume":report,
        "input_bindings":bindings});
    let identity=match parent_policy {Some(value)=>value.to_owned(),
        None=>crate::daemon::policy_identity(args,config)?};
    let queued=if let Some(check)=check {queue.enqueue_for_active_policy_checked(&job,&identity,check)?}
        else if parent_policy.is_some() {queue.enqueue_for_active_policy(&job,&identity)?}
        else {queue.enqueue_for_policy(&job,&identity)?};
    Ok((200,json!({"queued":true,"id":id,"report":report,"sha256":sha,"result":queued})))
}

/// The caller already owns the workspace lock through its persistent Storage.
pub(crate) fn enqueue_owned_for_policy(root:&Confined,body:&Value,args:&Args,config:&Config,
    queue:&crate::daemon::WebQueue,owner_policy:(&crate::storage::Storage,&str),
    check:Option<&crate::daemon::QueuePublicationGuard<'_>>) -> Result<(u16,Value)> {
    let (owner,parent_policy)=owner_policy;
    let _held=owner.workspace_lock_copy()?;
    enqueue_locked(root,body,args,config,queue,Some(parent_policy),check)
}

fn enqueue_locked(root:&Confined,body:&Value,args:&Args,config:&Config,
    queue:&crate::daemon::WebQueue,parent_policy:Option<&str>,check:Option<&crate::daemon::QueuePublicationGuard<'_>>) -> Result<(u16,Value)> {
    if args.read_only || !args.allow_exec {
        bail!("queue submission disabled by invocation restrictions");
    }
    let name = body["path"].as_str().context("pipeline path required")?;
    let id = body["id"].as_str().context("job id required")?;
    if id.is_empty()
        || id.len() > 40
        || !id
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || b == b'-' || b == b'_')
    {
        bail!("invalid job id");
    }
    let (value, sha) = document(root, name)?;
    if body["sha256"].as_str() != Some(&sha) {
        return Ok((
            409,
            json!({"error":"pipeline changed elsewhere; reload before queueing"}),
        ));
    }
    if let Some(source)=body.get("repair_job") {
        let source=source.as_str().context("repair job id required")?;
        let job=queue.result(source)?;
        if job["status"]!="returned" || job["repair_chain_outcome"]!="plan_ready" {
            return Ok((409,json!({"error":"repair source has no completed, unrun suffix plan; inspect its effects"})));
        }
        if job["repair_suffix_may_have_started"]!=false {
            return Ok((409,json!({"error":"cannot confirm repair suffix unstarted; inspect saved reports and effects"})));
        }
        if job["repair_followups"].as_array().is_some_and(|rows|!rows.is_empty()) {
            return Ok((409,json!({"error":"repair followup already submitted for source job; inspect its effects"})));
        }
        if !recorded_repair_matches(&job,name,&sha) {
            return Ok((409,json!({"error":"recorded repair plan changed; inspect the source job before queueing"})));
        }
        let plan=job["repair_plans"].as_array().and_then(|plans|plans.last())
            .context("recorded repair plan missing")?;
        if let Err(error)=crate::daemon::verify_repair_stopped_plugins(root,plan) {
            return Ok((409,json!({"error":error.to_string()})));
        }
    }
    validate(&value, args, config)?;
    let mut bindings = serde_json::Map::new();
    let cancelled = AtomicBool::new(false);
    let mut total_bytes = 0usize;
    for path in source_paths(&value)? {
        let (bytes, sha256) = root.sha256_receipt(&path, config.file_bytes, &cancelled)?;
        total_bytes = total_bytes.checked_add(bytes).context("pipeline dependency bytes overflow")?;
        if total_bytes > 64*1024*1024+65536 { bail!("pipeline dependencies exceed byte limit"); }
        bindings.insert(path, json!({"bytes":bytes,"sha256":sha256}));
    }
    if serde_json::to_vec(&bindings)?.len() > LIMIT { bail!("pipeline dependency receipts exceed 32 KiB"); }
    let snapshot = format!("pipeline-jobs/{id}.json");
    match root.read_bytes(&snapshot, LIMIT) {
        Err(e)
            if e.downcast_ref::<io::Error>()
                .is_some_and(|e| e.kind() == io::ErrorKind::NotFound) => {}
        _ => bail!("pipeline job snapshot already exists or is inaccessible"),
    }
    let bytes = serde_json::to_vec_pretty(&value)?;
    if bytes.len() > LIMIT {
        bail!("pipeline snapshot exceeds 32 KiB");
    }
    root.write(&snapshot, &bytes)?;
    let snapshot_sha = hash(&bytes);
    let prompt = format!("Run the saved pipeline specification {snapshot}; input and plugin files must match their queued SHA-256 receipts.");
    // Keep the snapshot if queue publication fails; never silently overwrite or replay it.
    let mut job=json!({"id":id,"prompt":prompt,
        "pipeline_start":{"path":snapshot,"sha256":snapshot_sha,"bindings":bindings}});
    if let Some(source)=body.get("repair_job") {
        let source=source.as_str().context("repair job id required")?;
        job["repair_origin"]=json!({"job":source,"path":name,"sha256":sha});
    }
    let identity = match parent_policy {Some(value)=>value.to_owned(),
        None=>crate::daemon::policy_identity(args, config)?};
    let queued = if let Some(check)=check {queue.enqueue_for_active_policy_checked(&job,&identity,check)}
        else if parent_policy.is_some() {queue.enqueue_for_active_policy(&job,&identity)}
        else {queue.enqueue_for_policy(&job,&identity)};
    let result = match queued {
        Ok(result) => result,
        Err(error) if error.downcast_ref::<crate::daemon::RepairFollowupConflict>().is_some() => {
            return Ok((409,json!({"error":error.to_string()})));
        },
        Err(error) => return Err(error),
    };
    Ok((
        200,
        json!({"queued":true,"id":id,"snapshot":snapshot,"result":result}),
    ))
}

fn recorded_repair_matches(job:&Value,path:&str,sha:&str)->bool {
    job["status"]=="returned" && job["repair_plans"].as_array().and_then(|plans|plans.last())
        .is_some_and(|plan|plan["path"].as_str()==Some(path) && plan["sha256"].as_str()==Some(sha))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn web_repair_requires_latest_returned_source_receipt() {
        let sha="a".repeat(64);
        let job=json!({"status":"returned","repair_plans":[
            {"path":"old.json","sha256":"b".repeat(64)},
            {"path":"repair.json","sha256":sha}]});
        assert!(recorded_repair_matches(&job,"repair.json",&sha));
        assert!(!recorded_repair_matches(&job,"old.json",&"b".repeat(64)));
        assert!(!recorded_repair_matches(&job,"repair.json",&"c".repeat(64)));
        let mut running=job.clone();running["status"]=json!("running");
        assert!(!recorded_repair_matches(&running,"repair.json",&sha));
        assert!(!recorded_repair_matches(&json!({"status":"returned"}),"repair.json",&sha));
    }

    #[test]
    fn validation_reason_drops_position_and_traceback() {
        assert_eq!(reason("runtime error: pipeline:42: unsupported pipeline step field: depends_on\nstack traceback:\n\t[C]: in ?"),
            "unsupported pipeline step field: depends_on");
        assert_eq!(reason("runtime error: step model exceeds parent grant"), "step model exceeds parent grant");
        assert_eq!(reason("pipeline: not a position"), "pipeline: not a position");
    }

    #[test]
    fn validation_names_the_step_with_an_unsupported_field() {
        let args = Args::parse_from(["--preset", "full"].into_iter().map(str::to_owned)).unwrap().unwrap();
        let spec = json!({"id":"demo","output_prefix":"runs","steps":[
            {"id":"first","objective":"check","depends_on":[]}
        ]});
        let error = validate(&spec, &args, &Config::default()).unwrap_err();
        assert_eq!(error.to_string(), "unsupported pipeline step field: depends_on (step first)");
    }

    #[test]
    fn queued_source_paths_match_external_input_semantics() {
        let spec=json!({"steps":[
            {"plugins":["plugin.lua"],"inputs":[
                {"from":"source.txt","to":"source.txt"},
                {"from":"optional.txt","to":"optional.txt","step":false},
                {"from":"result.txt","to":"result.txt","step":"prior"}]}
        ]});
        assert_eq!(source_paths(&spec).unwrap(),
            BTreeSet::from(["plugin.lua".into(),"source.txt".into(),"optional.txt".into()]));
    }
}
