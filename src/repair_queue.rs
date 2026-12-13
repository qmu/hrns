//! Hash-pinned native repair chain submission without a parent model loop.
use crate::{config::{Args,Config},confined::Confined,controller::json::parse,
    daemon::WebQueue,error::{Context,Result},storage::Storage};
use serde_json::{Value,json};
use sha2::{Digest,Sha256};
use std::{collections::BTreeSet,io,path::{Component,Path},sync::atomic::AtomicBool};

const LIMIT:usize=32768;

fn name(path:&str)->bool {
    !path.is_empty() && path.len()<=512 && !path.chars().any(char::is_control)
        && !path.split('/').any(|part|part.is_empty() || part=="." || part=="..")
        && Path::new(path).components().all(|part|matches!(part,Component::Normal(value)
            if value!=".hrns" && value!=".git"))
}

pub(crate) fn source_paths(root:&Confined,spec:&Value)->Result<BTreeSet<String>> {
    let pipeline=spec["pipeline_specification"].as_str().context("pipeline specification path required")?;
    let repair=spec["repair_specification"].as_str().context("repair specification path required")?;
    if !name(pipeline) || !pipeline.ends_with(".json") || !name(repair) || !repair.ends_with(".json") {
        crate::bail!("invalid repair chain source path");
    }
    let pipeline_doc=parse(&root.read_bytes(pipeline,LIMIT)?)?;
    let repair_doc=parse(&root.read_bytes(repair,LIMIT)?)?;
    if repair_doc.get("revision").is_some() || repair_doc.get("deployment").is_some() {
        crate::bail!("repair chain forbids prebound revision and automatic deployment");
    }
    let mut paths=crate::web_pipeline::source_paths(&pipeline_doc)?;
    paths.extend(crate::harness_queue::source_paths(root,&repair_doc)?);
    paths.insert(pipeline.to_owned());paths.insert(repair.to_owned());
    if paths.len()>512 {crate::bail!("repair chain dependency count exceeds 512");}
    Ok(paths)
}

pub(crate) fn enqueue_owned(root:&Confined,arguments:&Value,job_id:&str,args:&Args,
    config:&Config,queue:&WebQueue,owner_policy:(&Storage,&str,Option<&crate::daemon::QueuePublicationGuard<'_>>))->Result<Value> {
    let (owner,parent_policy,check)=owner_policy;
    let _held=owner.workspace_lock_copy()?;
    if args.read_only || !args.allow_exec {crate::bail!("repair chain queue disabled by invocation restrictions");}
    if job_id.is_empty() || job_id.len()>40 || !job_id.bytes().all(|byte|
        byte.is_ascii_alphanumeric() || byte==b'-' || byte==b'_') {crate::bail!("invalid repair job id");}
    let object=arguments.as_object().context("repair arguments must be an object")?;
    if object.len()!=6 || object.keys().any(|key|!matches!(key.as_str(),
        "pipeline_specification"|"repair_specification"|"step"|"plan_specification"|"id"|"output_prefix")) {
        crate::bail!("repair chain requires six fixed fields");
    }
    for key in ["plan_specification","output_prefix"] {
        if !arguments[key].as_str().is_some_and(name) {crate::bail!("invalid repair output path");}
    }
    if !arguments["plan_specification"].as_str().unwrap().ends_with(".json") {
        crate::bail!("repair plan must be a JSON path");
    }
    if arguments["step"].as_str().is_none_or(|step|step.is_empty() || step.len()>128)
        || arguments["id"].as_str().is_none_or(|id|id.is_empty() || id.len()>48 ||
            !id.bytes().all(|byte|byte.is_ascii_alphanumeric() || byte==b'-' || byte==b'_')) {
        crate::bail!("invalid repair step or pipeline id");
    }
    let paths=source_paths(root,arguments)?;
    let pipeline=crate::web_pipeline::read(root,arguments["pipeline_specification"].as_str().unwrap(),args,config)?;
    if !pipeline["validation_error"].is_null() {crate::bail!("pipeline validation failed before repair queueing");}
    if !pipeline["specification"]["steps"].as_array().is_some_and(|steps|steps.iter().any(|step|
        step["id"]==arguments["step"])) {crate::bail!("repair step is not declared in pipeline");}
    if root.read_bytes(arguments["plan_specification"].as_str().unwrap(),LIMIT).is_ok() {
        crate::bail!("repair plan destination already exists");
    }
    let mut bindings=serde_json::Map::new();let mut total=0usize;
    let cancelled=AtomicBool::new(false);
    for path in paths {
        let (bytes,sha256)=root.sha256_receipt(&path,config.file_bytes,&cancelled)?;
        total=total.checked_add(bytes).context("repair dependency bytes overflow")?;
        if total>64*1024*1024+65536 {crate::bail!("repair dependencies exceed 64 MiB");}
        bindings.insert(path,json!({"bytes":bytes,"sha256":sha256}));
    }
    if serde_json::to_vec(&bindings)?.len()>LIMIT {crate::bail!("repair receipts exceed 32 KiB");}
    let snapshot=format!("repair-jobs/{job_id}.json");
    match root.read_bytes(&snapshot,LIMIT) {
        Err(error) if error.downcast_ref::<io::Error>()
            .is_some_and(|error|error.kind()==io::ErrorKind::NotFound)=>{},
        _=>crate::bail!("repair job snapshot already exists or is inaccessible"),
    }
    let mut bytes=serde_json::to_vec_pretty(arguments)?;bytes.push(b'\n');
    if bytes.len()>LIMIT {crate::bail!("repair job snapshot exceeds 32 KiB");}
    root.write(&snapshot,&bytes)?;
    let sha=format!("{:x}",Sha256::digest(&bytes));
    let prompt=format!("Run saved native repair chain {snapshot}; source bytes must match their queued receipts.");
    let job=json!({"id":job_id,"prompt":prompt,
        "repair_start":{"path":snapshot,"sha256":sha,"bindings":bindings}});
    let result=if let Some(check)=check {queue.enqueue_for_active_policy_checked(&job,parent_policy,check)?}
        else {queue.enqueue_for_active_policy(&job,parent_policy)?};
    Ok(json!({"queued":true,"id":job_id,"snapshot":snapshot,"result":result}))
}
