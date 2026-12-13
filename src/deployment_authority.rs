//! Explicit parent bootstrap of a pinned local authority registry. This never
//! acquires a lease, sends a request or claims physical remote policy adoption.
use super::*;
use crate::confined::Confined;
use std::{os::{fd::AsRawFd,unix::fs::MetadataExt},path::PathBuf};

pub(crate) struct Grant {root:PathBuf,registry:PathBuf,bytes:Vec<u8>,dir:Confined,parent:Confined,workspace:PathBuf,protected:Vec<PathBuf>,blueprint:Option<blueprint::Prepared>}
fn canonical(value:&Value)->Result<PathBuf> {
    let path=PathBuf::from(value.as_str().context("authority path missing")?);
    if !path.is_absolute() || path.as_os_str().len()>4096 || path.canonicalize()?!=path {bail!("canonical authority path required");}
    Ok(path)
}
impl Grant {
    pub(crate) fn load(reference:&Value,workspace:&Path,protected:&[&Path])->Result<Self> {
        let generated=reference.get("blueprint").is_some();
        fields(reference,if generated {&["root","registry","blueprint"]} else {&["root","registry","sha256"]})?;
        if !generated {hex32(&reference["sha256"])?;}
        let root=canonical(&reference["root"])?;
        let registry=if generated {
            let raw=reference["registry"].as_str().context("registry output path missing")?;
            if raw.chars().any(char::is_control) || raw.split('/').skip(1).any(|part|part.is_empty() || part=="." || part=="..") {bail!("normalized registry output path required");}
            let path=PathBuf::from(raw);
            if !path.is_absolute() || path.as_os_str().len()>=4096 || path.file_name().and_then(|v|v.to_str()).is_none()
                || path.parent().context("registry output parent missing")?.canonicalize()?!=path.parent().unwrap() {bail!("canonical registry output required");}
            if let Err(error)=std::fs::symlink_metadata(&path) {
                if error.kind()!=std::io::ErrorKind::NotFound {return Err(error.into());}
            } else if path.canonicalize()?!=path {bail!("registry output aliases another path");}
            path
        } else {canonical(&reference["registry"])?};
        if protected.iter().chain(std::iter::once(&workspace)).any(|path|root.starts_with(path) || path.starts_with(&root))
            || registry.starts_with(workspace) || registry.starts_with(&root)
            || protected.iter().any(|path|registry.starts_with(path)) {bail!("authority storage overlaps protected deployment paths");}
        let mut inputs=protected.to_vec();inputs.push(&root);inputs.push(&registry);
        let blueprint=if generated {Some(blueprint::Prepared::load(&reference["blueprint"],workspace,&inputs)?)} else {None};
        let bytes=if let Some(prepared)=&blueprint {prepared.bytes.clone()} else {
            let bytes=crate::secret_broker::private_bytes(&registry,workspace,256*1024)?;
            if reference["sha256"]!=queue::digest(&bytes) {bail!("authority registry differs from parent grant");}bytes
        };
        let config=crate::controller::json::parse(&bytes)?;
        if config["version"]!=3 {bail!("parent authority setup requires registry v3");}
        let grant=Self{dir:Confined::open(&root)?,parent:Confined::open(registry.parent().unwrap())?,root,registry,bytes,
            workspace:workspace.to_owned(),protected:protected.iter().map(|path|path.to_path_buf()).collect(),blueprint};
        grant.check()?;Ok(grant)
    }
    pub(crate) fn watch_paths(&self)->Result<Vec<PathBuf>> {
        let service=crate::controller::json::parse(&self.bytes)?["service_id"].as_str().context("service missing")?.to_owned();
        let parent=self.registry.parent().unwrap();
        let mut paths=vec![parent.to_path_buf(),self.root.clone(),self.registry.clone(),parent.join(format!("coordinator-seal-{service}.json")),parent.join(format!("coordinator-seal-{service}.lock"))];
        paths.extend(super::client::watch_state_paths(&self.root)?);
        if let Some(blueprint)=&self.blueprint {paths.extend(blueprint.watch_paths());}
        let config=crate::controller::json::parse(&self.bytes)?;
        for node in config["nodes"].as_object().unwrap().values() {paths.push(PathBuf::from(node["key_file"].as_str().unwrap()));}
        Ok(paths)
    }
    fn check(&self)->Result<()> {
        self.dir.check_root_identity(&self.root)?;self.parent.check_root_identity(self.registry.parent().unwrap())?;
        let meta=std::fs::metadata(&self.root)?;
        if meta.uid()!=unsafe{libc::geteuid()} || meta.mode()&0o077!=0 {bail!("authority root must be private and owned");}
        if let Some(prepared)=&self.blueprint {
            prepared.check(&self.workspace)?;
            let parent=std::fs::metadata(self.registry.parent().unwrap())?;
            if parent.uid()!=unsafe{libc::geteuid()} || parent.mode()&0o077!=0 {bail!("generated registry parent must be private and owned");}
        }
        match std::fs::symlink_metadata(&self.registry) {
            Ok(_)=>{if self.registry.canonicalize()?!=self.registry || crate::secret_broker::private_bytes(&self.registry,&self.workspace,256*1024)?!=self.bytes {bail!("authority registry changed");}},
            Err(error) if error.kind()==std::io::ErrorKind::NotFound && self.blueprint.is_some()=>{},
            Err(error)=>return Err(error.into()),
        }
        let config=crate::controller::json::parse(&self.bytes)?;
        for entry in config["nodes"].as_object().context("authority node table missing")?.values() {
            let key=canonical(&entry["key_file"])?;
            if key.starts_with(&self.workspace) || key.starts_with(&self.root)
                || self.protected.iter().any(|path|key.starts_with(path)) {bail!("authority key overlaps mutable/protected deployment data");}
        }
        Ok(())
    }
    pub(crate) fn execute(&self,initialize:bool,client:&Value,key:&[u8],check_owner:&dyn Fn()->Result<()>)->Result<&'static str> {
        let check=|| {check_owner()?;self.check()};check()?;
        let registry=if self.blueprint.is_some() {Registry::decode(&self.root,&self.bytes,None)?}
            else {Registry::load(&self.root,&self.registry,None)?};
        let config=&registry.config;
        if *config!=crate::controller::json::parse(&self.bytes)? {bail!("authority registry changed during load");}
        if config["version"]!=3 || config["service_id"]!=client["service_id"] {bail!("authority/client service differs");}
        let node=identifier(&client["node_id"])?;let workspace=identifier(&client["local_binding"]["workspace_id"])?;
        let (registered,grants)=registry.credentials.get(node).context("client node is not registered")?;
        if registered!=key || !grants.contains(workspace)
            || config["nodes"][node]["bindings"][workspace]!=client["local_binding"]["profile"] {bail!("authority/client identity or profile differs");}
        check()?;
        if self.blueprint.is_some() && !self.registry.try_exists()? {
            if !initialize {
                return Ok(match registry.observe(&self.root,&self.registry)? {"untracked"=>"untracked","in_progress"=>"in_progress",_=>"unknown"});
            }
            crate::deployment_publication::publish_private_file(&self.registry,&self.bytes,&check)?;
            check()?;
        }
        if initialize {registry.bootstrap(&self.root,&self.registry,&check)?;}
        let outcome=registry.observe(&self.root,&self.registry)?;
        check()?;Ok(outcome)
    }
}

impl Registry {
    fn observe(&self,root:&Path,path:&Path)->Result<&'static str> {
        let service=identifier(&self.config["service_id"])?;
        let anchors=Confined::open(path.parent().context("registry parent missing")?)?;
        let lock=match anchors.private_file(&format!("coordinator-seal-{service}.lock"),libc::O_RDONLY) {
            Ok(lock)=>lock,Err(error) if error.kind()==std::io::ErrorKind::NotFound=>return Ok("untracked"),Err(error)=>return Err(error.into()),
        };
        if unsafe {libc::flock(lock.as_raw_fd(),libc::LOCK_SH|libc::LOCK_NB)}!=0 {
            let error=std::io::Error::last_os_error();
            if error.kind()==std::io::ErrorKind::WouldBlock {return Ok("in_progress");}
            return Err(error.into());
        }
        let Some(seal)=read_anchor(&anchors,root,service)? else {return Ok("untracked");};
        if seal["phase"]!="ready" {return Ok("unknown");}
        let dir=Confined::private_state_existing(root)?;
        let nodes=self.config["nodes"].as_object().unwrap().keys().map(String::as_str).collect::<Vec<_>>();
        let expected=readiness(service,&nodes,&self.workspaces,&self.config["nodes"],3);
        let mut bytes=Vec::new();dir.private_file("rpc-ready.json",libc::O_RDONLY)?.take(512*1024+1).read_to_end(&mut bytes)?;
        if bytes.len()>512*1024 || crate::controller::json::parse(&bytes)?!=expected {bail!("authority readiness differs");}
        for node in nodes {read_counter(&dir,node)?;}
        for workspace in &self.workspaces {
            let profiles=binding::profiles(&self.config,workspace)?;
            queue::read(&dir,workspace,None,false,profiles.as_ref())?;
        }
        Ok("ready")
    }
}
