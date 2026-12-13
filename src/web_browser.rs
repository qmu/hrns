//! Saved browser control plans. The editor uses the native browser's execution schema.
use crate::{browser, confined::Confined, controller::json::parse, error::{Context, Result}};
use serde_json::{Value, json};
use sha2::{Digest, Sha256};
use std::{io, path::{Component, Path}};

const LIMIT: usize = 32768;

fn path(name: &str) -> Result<()> {
    if name.is_empty() || name.len() > 512 || !name.ends_with(".browser.json")
        || name.bytes().any(|b| b < 32)
        || Path::new(name).components().any(|component| !matches!(component,
            Component::Normal(part) if part != ".hrns" && part != ".git")) {
        bail!("browser plan must be a relative workspace .browser.json path");
    }
    Ok(())
}

fn sha(bytes: &[u8]) -> String { format!("{:x}", Sha256::digest(bytes)) }

fn document(root: &Confined, name: &str) -> Result<(Value, String)> {
    path(name)?;
    let bytes=root.read_bytes(name,LIMIT)?;
    let plan=parse(&bytes)?;
    browser::validate_workflow(&plan)?;
    Ok((plan,sha(&bytes)))
}

pub fn list(root: &Confined, read_only: bool) -> Result<Value> {
    let (paths,mut truncated)=root.files(".",&crate::CANCELLED)?;
    let mut plans=Vec::new();
    let mut candidates=0;
    for name in paths {
        if path(&name).is_err() {continue;}
        candidates+=1;
        if candidates>128 {truncated=true;break;}
        if let Ok((value,hash))=document(root,&name) {
            plans.push(json!({"path":name,"action":value["action"],
                "steps":value["steps"].as_array().unwrap().len(),"sha256":hash}));
        }
    }
    Ok(json!({"plans":plans,"truncated":truncated,"editable":!read_only}))
}

pub fn read(root: &Confined, name: &str) -> Result<Value> {
    let (plan,hash)=document(root,name)?;
    Ok(json!({"path":name,"plan":plan,"sha256":hash}))
}

pub fn save(root: &Confined, body: &Value, read_only: bool) -> Result<(u16,Value)> {
    if read_only {bail!("browser plan editing disabled by read-only invocation");}
    let name=body["path"].as_str().context("browser plan path required")?;
    path(name)?;
    let Some(_lock)=root.try_workspace_lock()? else {
        return Ok((409,json!({"error":"workspace is in use; browser plan not saved"})));
    };
    let current=match document(root,name) {
        Ok((_,hash))=>Some(hash),
        Err(error) if error.downcast_ref::<io::Error>()
            .is_some_and(|e| e.kind()==io::ErrorKind::NotFound)=>None,
        Err(error)=>return Err(error),
    };
    let expected=match body.get("sha256") {
        None | Some(Value::Null)=>None,
        Some(Value::String(s)) if s.len()==64 && s.bytes().all(|b|b.is_ascii_hexdigit())=>Some(s.clone()),
        _=>bail!("sha256 must be the loaded file hash or null for a new file"),
    };
    if expected!=current {
        return Ok((409,json!({"error":"browser plan changed elsewhere; reload before saving"})));
    }
    let plan=body.get("plan").context("browser plan required")?;
    browser::validate_workflow(plan)?;
    let mut bytes=serde_json::to_vec_pretty(plan)?;
    bytes.push(b'\n');
    if bytes.len()>LIMIT {bail!("browser plan exceeds 32 KiB");}
    root.write(name,&bytes)?;
    Ok((200,json!({"saved":true,"path":name,"sha256":sha(&bytes)})))
}
