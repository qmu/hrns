//! Pinned local deployment files. Active engine adoption remains an adapter gate.
use super::super::{fields,hex32};
use crate::{confined::Confined,error::{Context,Result}};
use serde_json::{json,Value};
use sha2::{Digest,Sha256};
use std::path::{Path,PathBuf};

const FILE_LIMIT:usize=4*1024*1024;
fn digest(bytes:&[u8])->String {format!("{:x}",Sha256::digest(bytes))}
fn path(value:&Value)->Result<PathBuf> {
    let path=PathBuf::from(value.as_str().context("material path missing")?);
    if !path.is_absolute() || path.as_os_str().len()>4096 {bail!("material path must be absolute and bounded");}
    Ok(path)
}
fn outside(path:&Path,workspace:&Path,state:&Path,directory:bool)->Result<PathBuf> {
    let actual=path.canonicalize()?;
    if actual!=path || actual.starts_with(workspace) || actual.starts_with(state)
        || directory && (workspace.starts_with(&actual) || state.starts_with(&actual)) {bail!("deployment material overlaps mutable workspace/state or aliases another path");}
    Ok(actual)
}
fn private(path:&Path,workspace:&Path,state:&Path,limit:usize)->Result<Vec<u8>> {
    outside(path,workspace,state,false)?;
    crate::secret_broker::private_bytes(path,workspace,limit)
}
struct Package {kind:&'static str,root:PathBuf,dir:Confined,manifest:PathBuf,bytes:Vec<u8>,files:Value}
struct Document {kind:&'static str,path:PathBuf,bytes:Vec<u8>}
pub(super) struct Materials {workspace:PathBuf,state:PathBuf,packages:Vec<Package>,documents:Vec<Document>}
impl Materials {
    pub(super) fn prepare(declaration:&Value,profile:&mut Value,workspace:&Path,state:&Path)->Result<Self> {
        fields(declaration,&["runtime_source_sha256","plugins_sha256","capabilities_sha256","actions_sha256"])?;
        for kind in ["runtime_source_sha256","plugins_sha256","capabilities_sha256","actions_sha256"] {
            let package=matches!(kind,"runtime_source_sha256"|"plugins_sha256");
            let entry=&declaration[kind];fields(entry,if package {&["root","manifest"]} else {&["path"]})?;
            let file=path(&entry[if package {"manifest"} else {"path"}])?;
            let bytes=private(&file,workspace,state,if package {256*1024} else {1024*1024})?;
            profile[kind]=json!(digest(&bytes));
        }
        Self::load(declaration,profile,workspace,state)
    }
    pub(super) fn load(declaration:&Value,profile:&Value,workspace:&Path,state:&Path)->Result<Self> {
        fields(declaration,&["runtime_source_sha256","plugins_sha256","capabilities_sha256","actions_sha256"])?;
        let mut result=Self{workspace:workspace.to_owned(),state:state.to_owned(),packages:vec![],documents:vec![]};
        for kind in ["runtime_source_sha256","plugins_sha256"] {
            let entry=&declaration[kind];fields(entry,&["root","manifest"])?;
            let root=outside(&path(&entry["root"])?,workspace,state,true)?;
            let manifest=path(&entry["manifest"])?;
            let bytes=private(&manifest,workspace,state,256*1024)?;
            let value=crate::controller::json::parse(&bytes)?;
            fields(&value,&["version","files"])?;
            if value["version"]!=1 || serde_json::to_vec(&value)?!=bytes || profile[kind]!=digest(&bytes) {bail!("deployment manifest differs from profile");}
            let files=value["files"].as_object().filter(|v|v.len()<=1024).context("invalid deployment file table")?;
            let mut total=0u64;
            for (name,receipt) in files {
                if name.is_empty() || name.len()>512 || name.chars().any(char::is_control)
                    || Path::new(name).is_absolute() || name.split('/').any(|p|p.is_empty() || p=="." || p==".." || p==".git" || p==".hrns") {bail!("invalid deployment member path");}
                fields(receipt,&["bytes","sha256"])?;hex32(&receipt["sha256"])?;
                let count=receipt["bytes"].as_u64().filter(|n|*n<=FILE_LIMIT as u64).context("invalid deployment member size")?;
                total=total.checked_add(count).context("deployment size overflow")?;
            }
            if total>64*1024*1024 {bail!("deployment package exceeds byte bound");}
            let dir=Confined::open(&root)?;
            result.packages.push(Package{kind,root,dir,manifest,bytes,files:value["files"].clone()});
        }
        for kind in ["capabilities_sha256","actions_sha256"] {
            let entry=&declaration[kind];fields(entry,&["path"])?;
            let path=path(&entry["path"])?;let bytes=private(&path,workspace,state,1024*1024)?;
            let value=crate::controller::json::parse(&bytes)?;
            if !value.is_object() || serde_json::to_vec(&value)?!=bytes || profile[kind]!=digest(&bytes) {bail!("deployment document differs from profile");}
            result.documents.push(Document{kind,path,bytes});
        }
        result.check()?;Ok(result)
    }
    // Future consumers must load indexed code with this verified-byte path, not
    // reopen a mutable filename after preflight has succeeded.
    fn read(&self,package:&Package,name:&str,receipt:&Value)->Result<Vec<u8>> {
        let hash=super::super::hex32(&receipt["sha256"])?;let hash:[u8;32]=hash.try_into().unwrap();
        package.dir.with_verified_reader(name,FILE_LIMIT,(receipt["bytes"].as_u64().unwrap(),&hash),&crate::CANCELLED,|reader| {
            let mut bytes=Vec::new();reader.read_to_end(&mut bytes)?;Ok(bytes)
        })
    }
    pub(super) fn watch_paths(&self)->Vec<PathBuf> {
        let mut paths=Vec::new();
        for package in &self.packages {
            paths.extend([package.root.clone(),package.manifest.clone()]);
            paths.extend(package.files.as_object().unwrap().keys().map(|name|package.root.join(name)));
        }
        paths.extend(self.documents.iter().map(|document|document.path.clone()));paths
    }
    pub(super) fn check(&self)->Result<()> {
        for package in &self.packages {
            package.dir.check_root_identity(&package.root)?;
            if private(&package.manifest,&self.workspace,&self.state,256*1024)?!=package.bytes {bail!("deployment manifest changed");}
            for (name,receipt) in package.files.as_object().unwrap() {self.read(package,name,receipt)?;}
            package.dir.check_root_identity(&package.root)?;
        }
        for document in &self.documents {
            if private(&document.path,&self.workspace,&self.state,1024*1024)?!=document.bytes {bail!("deployment document changed");}
        }
        Ok(())
    }
    pub(super) fn document(&self,kind:&str)->Result<Value> {
        let document=self.documents.iter().find(|document|document.kind==kind).context("deployment document missing")?;
        crate::controller::json::parse(&document.bytes)
    }
    pub(super) fn selected_plugins(&self,paths:&[PathBuf])->Result<Value> {
        let package=self.packages.iter().find(|package|package.kind=="plugins_sha256").context("plugin package missing")?;
        let mut selected=Vec::new();
        for path in paths {
            selected.push(path.canonicalize()?.strip_prefix(&package.root)?.to_str().context("plugin path is not UTF-8")?.to_owned());
        }
        Ok(json!(selected))
    }
    pub(super) fn plugin_sources(&self,paths:&[PathBuf],cancelled:&std::sync::atomic::AtomicBool)->Result<Vec<String>> {
        if paths.len()>256 {bail!("deployment plugin selection exceeds bound");}
        self.check()?;
        let package=self.packages.iter().find(|package|package.kind=="plugins_sha256").context("plugin package missing")?;
        let mut seen=std::collections::BTreeSet::new();let mut sources=Vec::new();
        for path in paths {
            let actual=path.canonicalize()?;
            let name=actual.strip_prefix(&package.root)?.to_str().context("plugin path is not UTF-8")?;
            if !seen.insert(name.to_owned()) {bail!("duplicate deployment plugin");}
            let receipt=package.files.get(name).context("selected plugin is not indexed by deployment")?;
            if receipt["bytes"].as_u64().unwrap()>256*1024 {bail!("deployment plugin exceeds Runtime byte bound");}
            let hash=hex32(&receipt["sha256"])?;let hash:[u8;32]=hash.try_into().unwrap();
            let bytes=package.dir.with_verified_reader(name,256*1024,(receipt["bytes"].as_u64().unwrap(),&hash),cancelled,|reader| {
                let mut bytes=Vec::new();reader.read_to_end(&mut bytes)?;Ok(bytes)
            })?;
            sources.push(String::from_utf8(bytes)?);
        }
        self.check()?;Ok(sources)
    }
    pub(super) fn identity(&self)->Result<Value> {
        let mut identity=json!({});
        for package in &self.packages {identity[package.kind]=json!({"root":package.dir.root_identity()?,"manifest":digest(&package.bytes)});}
        for document in &self.documents {identity[document.kind]=json!(digest(&document.bytes));}
        Ok(identity)
    }
}
