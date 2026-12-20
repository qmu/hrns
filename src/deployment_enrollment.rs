//! Parent-only local client initialization. A generation-scoped external intent
//! prevents losing client state from silently resetting its transport counter.
use super::*;
use std::{io::Write,os::{fd::AsRawFd,unix::fs::PermissionsExt}};

pub(crate) struct Grant {
    root:PathBuf,config:PathBuf,bytes:Vec<u8>,value:Value,
    state:Confined,parent:Confined,generation:PathBuf,workspace:PathBuf,
    #[cfg(test)]
    fixture_executable:Option<PathBuf>,
}
fn canonical(value:&Value)->Result<PathBuf> {
    let path=PathBuf::from(value.as_str().context("enrollment path missing")?);
    if !path.is_absolute() || path.as_os_str().len()>4096 || path.canonicalize()?!=path {bail!("canonical enrollment path required");}
    Ok(path)
}
impl Grant {
    pub(crate) fn load(reference:&Value,generation:&Path,workspace:&Path)->Result<Self> {
        fields(reference,&["root","config","sha256"])?;hex32(&reference["sha256"])?;
        let root=canonical(&reference["root"])?;let config=canonical(&reference["config"])?;
        if root.starts_with(workspace) || workspace.starts_with(&root) || config.starts_with(workspace)
            || config.starts_with(&root) || root.starts_with(generation) || generation.starts_with(&root) {
            bail!("enrollment state/config must be disjoint from workspace and generation");
        }
        let state=Confined::open(&root)?;
        let bytes=crate::secret_broker::private_bytes(&config,workspace,16384)?;
        if reference["sha256"]!=digest(&bytes) {bail!("private enrollment config digest differs from parent grant");}
        let value=crate::controller::json::parse(&bytes)?;
        if value["version"]!=3 {bail!("parent enrollment requires a v3 private client");}
        fields(&value["local_binding"],&["workspace_id","profile","materials"])?;
        super::super::binding::profile(&value["local_binding"]["profile"])?;
        identifier(&value["local_binding"]["workspace_id"])?;
        let parent=Confined::open(generation.parent().context("generation parent missing")?)?;
        let grant=Self{root,config,bytes,value,state,parent,generation:generation.to_owned(),workspace:workspace.to_owned(),
            #[cfg(test)] fixture_executable:None};
        grant.check()?;Ok(grant)
    }
    fn load_client(&self)->Result<Client> {
        #[cfg(test)]
        if let Some(path)=&self.fixture_executable {
            return Client::load_with_executable(&self.root,&self.config,||Ok(path.clone()));
        }
        Client::load(&self.root,&self.config)
    }
    fn check(&self)->Result<()> {
        self.state.check_root_identity(&self.root)?;self.parent.check_root_identity(self.generation.parent().unwrap())?;
        let meta=std::fs::metadata(&self.root)?;
        if meta.uid()!=unsafe{libc::geteuid()} || meta.mode()&0o077!=0 {bail!("enrollment client root must be private and owned");}
        if crate::secret_broker::private_bytes(&self.config,&self.workspace,16384)?!=self.bytes {bail!("enrollment configuration changed");}
        for field in ["program","identity_file","known_hosts_file","key_file"] {
            let path=canonical(&self.value[field])?;
            if path.starts_with(&self.workspace) || path.starts_with(&self.root) {bail!("enrollment transport material overlaps workspace/state");}
        }
        let materials=&self.value["local_binding"]["materials"];
        fields(materials,&["runtime_source_sha256","plugins_sha256","capabilities_sha256","actions_sha256"])?;
        for (kind,file) in [("capabilities_sha256","capabilities.json"),("actions_sha256","actions.json")] {
            if materials[kind]!=json!({"path":self.generation.join(file)}) {bail!("enrollment material is outside selected generation");}
        }
        if materials["plugins_sha256"]["manifest"]!=json!(self.generation.join("plugins-manifest.json")) {bail!("enrollment plugin manifest differs");}
        for kind in ["runtime_source_sha256","plugins_sha256"] {
            let entry=&materials[kind];fields(entry,&["root","manifest"])?;
            let root=canonical(&entry["root"])?;
            if root.starts_with(&self.workspace) || self.workspace.starts_with(&root) {bail!("enrollment package overlaps parent workspace");}
            // Future publication files may not exist at parent startup.
            let manifest=Path::new(entry["manifest"].as_str().context("manifest path missing")?);
            if !manifest.is_absolute() || manifest.starts_with(&self.workspace) {bail!("enrollment manifest overlaps parent workspace");}
            if kind=="runtime_source_sha256" && (manifest.canonicalize()?!=manifest || manifest.canonicalize()?.starts_with(&self.workspace)) {bail!("enrollment source manifest aliases parent workspace");}
        }
        Ok(())
    }
    pub(crate) fn authority_grant(&self,reference:&Value)->Result<super::super::AuthorityGrant> {
        let materials=&self.value["local_binding"]["materials"];
        let source=Path::new(materials["runtime_source_sha256"]["root"].as_str().unwrap());
        let plugins=Path::new(materials["plugins_sha256"]["root"].as_str().unwrap());
        super::super::AuthorityGrant::load(reference,&self.workspace,&[&self.root,&self.config,&self.generation,source,plugins])
    }
    pub(crate) fn authority(&self,grant:&super::super::AuthorityGrant,initialize:bool,check_owner:&dyn Fn()->Result<()>)->Result<&'static str> {
        check_owner()?;self.check()?;let receipt=self.receipt()?;
        if initialize && self.execute(false,check_owner)?!="ready" {bail!("authority setup requires tracked ready local client");}
        let client=self.load_client()?;
        if client.config!=self.value {bail!("client configuration changed");}
        if initialize && client.initialized_status(&self.root)?!=Some("ready") {bail!("loaded client is not ready");}
        let outcome=grant.execute(initialize,&client.config,&client.key,&|| {check_owner()?;self.check()})?;
        client.check_workspace()?;self.check()?;
        if self.receipt()?!=receipt {bail!("publication changed during authority setup");}
        check_owner()?;Ok(outcome)
    }
    fn receipt(&self)->Result<Value> {
        let receipt=crate::deployment_publication::verified_receipt(&self.generation)?;
        let binding=&self.value["local_binding"];
        for kind in ["capabilities_sha256","actions_sha256","plugins_sha256"] {
            if binding["materials"][kind]!=receipt["materials"][kind] || binding["profile"][kind]!=receipt["digests"][kind] {
                bail!("enrollment differs from intended private publication");
            }
        }
        Ok(receipt)
    }
    pub(crate) fn execute(&self,initialize:bool,check_owner:&dyn Fn()->Result<()>)->Result<&'static str> {
        let check=|| {check_owner()?;self.check()};
        check()?;let receipt=self.receipt()?;
        let client=self.load_client()?;
        if client.config!=self.value {bail!("enrollment configuration changed during load");}
        let leaf=format!(".hrns-client-{}.json",self.generation.file_name().unwrap().to_str().unwrap());
        let record=json!({"kind":"native_deployment_client_attempt_v1","version":1,
            "generation":self.generation,"client_root":self.root,"state_root_identity":self.state.root_identity()?,
            "config_sha256":digest(&self.bytes),"client_identity":client.fingerprint});
        let encoded=serde_json::to_vec(&record)?;
        if encoded.len()>16384 {bail!("enrollment attempt exceeds bound");}
        let (mut file,fresh)=match self.parent.private_file(&leaf,libc::O_RDWR) {
            Ok(file)=>(file,false),
            Err(error) if error.kind()==std::io::ErrorKind::NotFound=> {
                if !initialize {return Ok("untracked");}
                check()?;
                match self.parent.private_file(&leaf,libc::O_RDWR|libc::O_CREAT|libc::O_EXCL) {
                    Ok(file)=>(file,true),Err(error) if error.kind()==std::io::ErrorKind::AlreadyExists=>(self.parent.private_file(&leaf,libc::O_RDWR)?,false),
                    Err(error)=>return Err(error.into()),
                }
            },Err(error)=>return Err(error.into()),
        };
        if unsafe {libc::flock(file.as_raw_fd(),libc::LOCK_EX|libc::LOCK_NB)}!=0 {
            let error=std::io::Error::last_os_error();
            if error.kind()==std::io::ErrorKind::WouldBlock {return Ok("in_progress");}
            return Err(error.into());
        }
        if fresh {
            check()?;file.set_permissions(std::fs::Permissions::from_mode(0o600))?;file.write_all(&encoded)?;file.sync_all()?;self.parent.sync_directory()?;
        } else {
            let mut bytes=Vec::new();Read::by_ref(&mut file).take(16385).read_to_end(&mut bytes)?;
            if bytes.len()>16384 || encoded!=bytes {return Ok("unknown");}
        }
        let verify_marker=||->Result<()> {
            let expected=file.metadata()?;let current=self.parent.private_file(&leaf,libc::O_RDONLY)?.metadata()?;
            if expected.dev()!=current.dev() || expected.ino()!=current.ino() {bail!("enrollment attempt replaced");}
            check()
        };
        verify_marker()?;
        if fresh && client.initialized_status(&self.root)?.is_none() {
            // Only this first durable attempt may initialize. An existing record
            // always observes, including after all client state files disappear.
            client.initialize_checked(&self.root,&verify_marker)?;
        }
        let status=client.initialized_status(&self.root)?.unwrap_or("unknown");
        client.check_workspace()?;verify_marker()?;
        if self.receipt()?!=receipt {bail!("publication changed during enrollment");}
        check_owner()?;Ok(status)
    }
}

/// Startup adoption of a parent-provisioned generation. This observes only;
/// losing initialized state must never turn runtime startup into setup/replay.
pub(super) struct RuntimeGrant {client:Grant,authority:Option<super::super::AuthorityGrant>}
impl RuntimeGrant {
    pub(super) fn load(workspace:&Path,reference:&Value,lease_required:bool)->Result<Self> {
        let local=reference.get("authority").is_some();
        fields(reference,if local {&["generation","client","authority"]} else {&["generation","client"]})?;
        if !local && !lease_required {bail!("remote adoption requires authenticated runtime lease policy");}
        let generation=canonical(&reference["generation"])?;
        if generation.starts_with(workspace) || workspace.starts_with(&generation) {bail!("runtime generation overlaps workspace");}
        let client=Grant::load(&reference["client"],&generation,workspace)?;
        let authority=reference.get("authority").map(|reference|client.authority_grant(reference)).transpose()?;
        let grant=Self{client,authority};grant.check()?;Ok(grant)
    }
    pub(super) fn watch_paths(&self)->Result<Vec<PathBuf>> {
        let mut paths=match &self.authority {Some(authority)=>authority.watch_paths()?,None=>Vec::new()};
        paths.extend(watch_state_paths(&self.client.root)?);
        paths.extend([self.client.generation.parent().unwrap().to_path_buf(),self.client.config.clone(),self.client.generation.clone(),
            self.client.generation.join("publication.json"),
            self.client.generation.parent().unwrap().join(format!(".hrns-publication-{}.json",self.client.generation.file_name().unwrap().to_str().unwrap())),
            self.client.generation.parent().unwrap().join(format!(".hrns-client-{}.json",self.client.generation.file_name().unwrap().to_str().unwrap()))]);
        for field in ["program","identity_file","known_hosts_file","key_file"] {paths.push(PathBuf::from(self.client.value[field].as_str().unwrap()));}
        Ok(paths)
    }
    pub(super) fn lease_request(&self,request:&Value,check:&dyn Fn()->Result<()>)->Result<Value> {
        // The caller checks complete grant integrity at its native gate. Reload
        // the pinned client here and refuse issued state under its counter lock.
        check()?;self.client.check()?;self.client.receipt()?;
        let client=self.client.load_client()?;
        if client.config!=self.client.value {bail!("runtime lease client configuration changed");}
        let (response,body)=client.invoke_with_policy(&self.client.root,request,&[],true,check)
            .map_err(|error| if error.to_string()=="coordinator refused request" {
                crate::err!("authenticated runtime lease refused by authority; no request replayed")
            } else {crate::err!("authenticated runtime lease outcome unknown; no request replayed")})?;
        if !body.is_empty() {bail!("unexpected runtime lease body");}
        Ok(response["result"].clone())
    }
    pub(super) fn requires_peer_proof(&self)->bool {self.authority.is_none()}
    pub(super) fn profile_digest(&self)->Result<String> {Ok(digest(&serde_json::to_vec(&self.client.value["local_binding"]["profile"])?))}
    pub(super) fn workspace_id(&self)->&str {self.client.value["local_binding"]["workspace_id"].as_str().unwrap()}
    pub(super) fn reference(&self)->Value {json!({"root":self.client.root,"config":self.client.config})}
    pub(super) fn check(&self)->Result<()> {
        if self.client.execute(false,&||Ok(()))?!="ready" {bail!("runtime requires tracked ready deployment client");}
        if let Some(authority)=&self.authority
            && self.client.authority(authority,false,&||Ok(()))?!="ready" {bail!("runtime requires ready deployment authority");}
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn fixture()->(crate::supervisor::scoped::Directory,Grant,PathBuf) {
        let directory=crate::supervisor::scoped::Directory::new().unwrap();let base=directory.0.canonicalize().unwrap();
        let workspace=base.join("workspace");let root=base.join("client");let plugins=base.join("plugins");let source=base.join("source");
        for path in [&workspace,&root,&plugins,&source] {std::fs::create_dir(path).unwrap();std::fs::set_permissions(path,std::fs::Permissions::from_mode(0o700)).unwrap();}
        let generation=base.join("generation");let cancelled=std::sync::atomic::AtomicBool::new(false);
        let document=json!({"capabilities":{"version":3},"actions":{"version":1},"plugins_manifest":{"version":1,"files":{}}});
        let destination=crate::deployment_publication::Destination::prepare(&generation,&workspace,&plugins).unwrap();
        let receipt=destination.publish(&document,&plugins,&cancelled,||Ok(())).unwrap();drop(destination);
        let save=|name:&str,bytes:&[u8]| {let path=base.join(name);std::fs::write(&path,bytes).unwrap();std::fs::set_permissions(&path,std::fs::Permissions::from_mode(0o600)).unwrap();path};
        let manifest_bytes=serde_json::to_vec(&json!({"version":1,"files":{}})).unwrap();
        let manifest=save("source-manifest.json",&manifest_bytes);
        // Both the installed client and the SSH program have real size limits.
        // Keep the debug test harness out of both fingerprints.
        let executable=save("client-fixture",b"#!/bin/sh\nexit 1\n");
        std::fs::set_permissions(&executable,std::fs::Permissions::from_mode(0o500)).unwrap();
        let profile=json!({"root":workspace,"runtime_source_sha256":digest(&manifest_bytes),"binary_sha256":executable_digest(&executable).unwrap(),
            "plugins_sha256":receipt["digests"]["plugins_sha256"],"capabilities_sha256":receipt["digests"]["capabilities_sha256"],
            "actions_sha256":receipt["digests"]["actions_sha256"],"request_limit":100,"token_limit":1000});
        let mut materials=receipt["materials"].clone();materials["runtime_source_sha256"]=json!({"root":source,"manifest":manifest});
        let config=json!({"version":3,"node_id":"node","service_id":"service","program":executable,"host":"test.invalid","port":22,"user":"test","seconds":3,
            "identity_file":save("identity",b"synthetic identity"),"known_hosts_file":save("pins",b"synthetic pins"),"key_file":save("key",&[0x71;32]),
            "local_binding":{"workspace_id":"workspace","profile":profile,"materials":materials}});
        let path=save("client.json",&serde_json::to_vec(&config).unwrap());
        let mut grant=Grant::load(&json!({"root":root,"config":path,"sha256":digest(&serde_json::to_vec(&config).unwrap())}),&generation,&workspace).unwrap();
        grant.fixture_executable=Some(executable);
        (directory,grant,root)
    }
    fn authority_fixture()->(crate::supervisor::scoped::Directory,Grant,super::super::super::AuthorityGrant,PathBuf) {
        let (directory,client,_)=fixture();let base=directory.0.canonicalize().unwrap();let root=base.join("authority");
        std::fs::create_dir(&root).unwrap();std::fs::set_permissions(&root,std::fs::Permissions::from_mode(0o700)).unwrap();
        let config=json!({"version":3,"service_id":client.value["service_id"],"nodes":{"node":{
            "key_file":client.value["key_file"],"workspaces":["workspace"],
            "bindings":{"workspace":client.value["local_binding"]["profile"]}}}});
        let bytes=serde_json::to_vec(&config).unwrap();let path=base.join("registry.json");std::fs::write(&path,&bytes).unwrap();
        std::fs::set_permissions(&path,std::fs::Permissions::from_mode(0o600)).unwrap();
        let authority=client.authority_grant(&json!({"root":root,"registry":path,"sha256":digest(&bytes)})).unwrap();
        client.execute(true,&||Ok(())).unwrap();
        (directory,client,authority,root)
    }
    #[test]
    fn authority_partial_zero_bootstrap_resumes_but_never_resets_a_counter() {
        let (_directory,client,authority,root)=authority_fixture();let counter=root.join(".hrns/rpc-counter-node.json");
        let ready=|| {
            let mut status=client.authority(&authority,true,&||Ok(())).unwrap();
            let deadline=std::time::Instant::now()+std::time::Duration::from_secs(5);
            // in_progress is a pending lock observation, not a terminal failure.
            // Initialize once; all subsequent observations are read-only.
            while status=="in_progress" && std::time::Instant::now()<deadline {
                std::thread::sleep(std::time::Duration::from_millis(2));
                status=client.authority(&authority,false,&||Ok(())).unwrap();
            }
            assert_eq!(status,"ready");
        };
        let lost=|| {if counter.exists() {bail!("owner lost after authority counter creation");}Ok(())};
        assert!(client.authority(&authority,true,&lost).unwrap_err().to_string().contains("owner lost"));
        assert!(!root.join(".hrns/rpc-ready.json").exists());let before=std::fs::read(&counter).unwrap();
        ready();assert_eq!(std::fs::read(&counter).unwrap(),before);
        let used=serde_json::to_vec(&json!({"version":1,"node_id":"node","counter":7})).unwrap();std::fs::write(&counter,&used).unwrap();
        ready();assert_eq!(std::fs::read(&counter).unwrap(),used);
        std::fs::remove_file(&counter).unwrap();
        let mut outcome=client.authority(&authority,true,&||Ok(()));
        let deadline=std::time::Instant::now()+std::time::Duration::from_secs(5);
        // A fork may retain a seal lock. Pending is neither ready nor a terminal
        // rejection; subsequent observations must not bootstrap or restore state.
        while outcome.as_ref().is_ok_and(|status|*status=="in_progress") && std::time::Instant::now()<deadline {
            assert!(!counter.exists());std::thread::sleep(std::time::Duration::from_millis(2));
            outcome=client.authority(&authority,false,&||Ok(()));
        }
        assert!(outcome.is_err(),"lost-counter observation: {outcome:?}");assert!(!counter.exists());
    }
    #[test]
    fn held_authority_seal_reports_pending_then_rejects_missing_counter_without_recreation() {
        let (directory,client,authority,root)=authority_fixture();
        let deadline=std::time::Instant::now()+std::time::Duration::from_secs(5);
        let mut status=client.execute(false,&||Ok(())).unwrap();
        while status=="in_progress"&&std::time::Instant::now()<deadline {std::thread::sleep(std::time::Duration::from_millis(2));status=client.execute(false,&||Ok(())).unwrap();}
        assert_eq!(status,"ready");
        let deadline=std::time::Instant::now()+std::time::Duration::from_secs(5);
        let mut status=client.authority(&authority,true,&||Ok(())).unwrap();
        while status=="in_progress"&&std::time::Instant::now()<deadline {std::thread::sleep(std::time::Duration::from_millis(2));status=client.authority(&authority,false,&||Ok(())).unwrap();}
        assert_eq!(status,"ready");
        let deadline=std::time::Instant::now()+std::time::Duration::from_secs(5);
        let anchors=Confined::open(&directory.0.canonicalize().unwrap()).unwrap();
        let lock=anchors.private_file("coordinator-seal-service.lock",libc::O_RDWR).unwrap();
        loop {match lock.try_lock(){Ok(())=>break,Err(std::fs::TryLockError::WouldBlock) if std::time::Instant::now()<deadline=>std::thread::sleep(std::time::Duration::from_millis(2)),Err(e)=>panic!("post-observation seal lock: {e}")}}
        let counter=root.join(".hrns/rpc-counter-node.json");std::fs::remove_file(&counter).unwrap();
        assert_eq!(client.authority(&authority,false,&||Ok(())).unwrap(),"in_progress");assert!(!counter.exists());drop(lock);
        let deadline=std::time::Instant::now()+std::time::Duration::from_secs(5);
        let mut outcome=client.authority(&authority,false,&||Ok(()));
        while outcome.as_ref().is_ok_and(|status|*status=="in_progress")&&std::time::Instant::now()<deadline {
            assert!(!counter.exists());std::thread::sleep(std::time::Duration::from_millis(2));outcome=client.authority(&authority,false,&||Ok(()));
        }
        assert!(outcome.is_err(),"post-seal lost-counter observation: {outcome:?}");assert!(!counter.exists());
    }
    #[test]
    fn authority_external_ready_seal_refuses_all_state_loss_without_counter_recreation() {
        let (directory,client,authority,root)=authority_fixture();
        let mut status=client.authority(&authority,true,&||Ok(())).unwrap();
        let deadline=std::time::Instant::now()+std::time::Duration::from_secs(5);
        // Initialization is issued once; a transient lock observation is pending.
        while status=="in_progress" && std::time::Instant::now()<deadline {
            std::thread::sleep(std::time::Duration::from_millis(2));
            status=client.authority(&authority,false,&||Ok(())).unwrap();
        }
        assert_eq!(status,"ready");
        let seal=directory.0.canonicalize().unwrap().join("coordinator-seal-service.json");let bytes=std::fs::read(&seal).unwrap();
        std::fs::remove_dir_all(root.join(".hrns")).unwrap();
        assert!(client.authority(&authority,false,&||Ok(())).is_err());assert!(!root.join(".hrns").exists());
        assert!(client.authority(&authority,true,&||Ok(())).is_err());
        assert!(!root.join(".hrns/rpc-counter-node.json").exists());assert!(!root.join(".hrns/rpc-ready.json").exists());
        assert_eq!(std::fs::read(&seal).unwrap(),bytes);
    }
    #[test]
    fn external_attempt_preserves_counter_unknown_transport_and_missing_state() {
        let (_directory,grant,root)=fixture();
        assert_eq!(grant.execute(false,&||Ok(())).unwrap(),"untracked");
        assert_eq!(grant.execute(true,&||Ok(())).unwrap(),"ready");
        let path=root.join(".hrns/coordinator-client.json");
        let mut saved:Value=serde_json::from_slice(&std::fs::read(&path).unwrap()).unwrap();
        saved["counter"]=json!(7);saved["outcome"]=json!("issued");saved["request_sha256"]=json!("a".repeat(64));
        let bytes=serde_json::to_vec(&saved).unwrap();std::fs::write(&path,&bytes).unwrap();
        assert_eq!(grant.execute(true,&||Ok(())).unwrap(),"transport_unknown");assert_eq!(std::fs::read(&path).unwrap(),bytes);
        std::fs::remove_dir_all(root.join(".hrns")).unwrap();
        assert_eq!(grant.execute(true,&||Ok(())).unwrap(),"unknown");assert!(!root.join(".hrns").exists());
    }
    #[test]
    fn owner_loss_after_initial_state_never_creates_readiness_or_replays_initialization() {
        let (_directory,grant,root)=fixture();let state=root.join(".hrns/coordinator-client.json");
        let check=|| {if state.exists() {bail!("injected owner loss after initial state");}Ok(())};
        assert!(grant.execute(true,&check).unwrap_err().to_string().contains("owner loss"));
        assert!(state.exists());assert!(!root.join(".hrns/coordinator-client-ready.json").exists());
        let bytes=std::fs::read(&state).unwrap();
        assert_eq!(grant.execute(true,&||Ok(())).unwrap(),"unknown");assert_eq!(std::fs::read(&state).unwrap(),bytes);
        assert!(!root.join(".hrns/coordinator-client-ready.json").exists());
    }
    #[test]
    fn lease_owner_loss_at_each_rpc_boundary_never_sends_or_replays() {
        // Boundaries: 1 lease entry, 2 before counter use, 3 after durable issued
        // record and before transport. No boundary may send, reset or replay.
        for boundary in 1..=3 {
            let (_directory,grant,root)=fixture();
            assert_eq!(grant.execute(true,&||Ok(())).unwrap(),"ready");
            let path=root.join(".hrns/coordinator-client.json");let before=std::fs::read(&path).unwrap();
            let runtime=RuntimeGrant{client:grant,authority:None};let calls=std::cell::Cell::new(0);
            let lost=|| {calls.set(calls.get()+1);if calls.get()==boundary {bail!("injected lease owner loss");}Ok(())};
            let request=json!({"operation":"acquire","workspace_id":"workspace","lease_ms":1000,"minimum_generation":0,"profile_sha256":runtime.profile_digest().unwrap()});
            assert!(runtime.lease_request(&request,&lost).is_err());assert_eq!(calls.get(),boundary);
            let saved:Value=serde_json::from_slice(&std::fs::read(&path).unwrap()).unwrap();
            let old:Value=serde_json::from_slice(&before).unwrap();
            if boundary<3 {assert_eq!(saved,old);continue;}
            assert_eq!(saved["outcome"],"issued");assert_eq!(saved["counter"].as_u64(),old["counter"].as_u64().map(|n|n+1));
            let issued=std::fs::read(&path).unwrap();
            assert!(runtime.lease_request(&request,&||Ok(())).is_err());assert_eq!(std::fs::read(&path).unwrap(),issued);
            assert_eq!(runtime.client.execute(true,&||Ok(())).unwrap(),"transport_unknown");
        }
    }
}
