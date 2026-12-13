//! Parent-only enrollment producer. This prints declarations, never a grant.
use crate::{config::{Args,Config},confined::Confined,error::{Context,Result}};
use serde_json::{Value,json};
use sha2::{Digest,Sha256};
use std::{collections::BTreeSet,path::{Path,PathBuf},sync::atomic::AtomicBool};

pub(crate) struct Prepared {
    root:PathBuf,dir:Confined,files:Value,selected:Vec<String>,
    native:Value,execution:Value,pub(crate) actions:Value,
    destination:Option<crate::deployment_publication::Destination>,
}
impl Prepared {
    pub(crate) fn load(args:&Args,config:&Config,workspace:&Path)->Result<(Self,Vec<String>)> {
        if !config.deployment_client.is_null() || !config.plugin_bindings.is_null() {
            bail!("deployment snapshot cannot combine with existing code bindings");
        }
        let root=args.deployment_snapshot.as_ref().context("deployment snapshot root missing")?.canonicalize()?;
        if root.starts_with(workspace) || workspace.starts_with(&root) {bail!("deployment plugin root must not overlap workspace");}
        if args.plugin.len()>256 {bail!("deployment snapshot plugin selection exceeds bound");}
        let destination=args.deployment_output.as_ref()
            .map(|path|crate::deployment_publication::Destination::prepare(path,workspace,&root)).transpose()?;
        let dir=Confined::open(&root)?;
        let mut files=json!({});let mut selected=Vec::new();let mut sources=Vec::new();let mut seen=BTreeSet::new();
        for path in &args.plugin {
            let actual=path.canonicalize()?;
            let name=actual.strip_prefix(&root)?.to_str().context("plugin path is not UTF-8")?;
            if name.is_empty() || name.len()>512 || name.chars().any(char::is_control)
                || name.split('/').any(|part|matches!(part,""|"."|".."|".git"|".hrns"))
                || !seen.insert(name.to_owned()) {bail!("invalid or duplicate deployment snapshot member");}
            let bytes=dir.read_bytes(name,256*1024)?;
            files[name]=json!({"bytes":bytes.len(),"sha256":format!("{:x}",Sha256::digest(&bytes))});
            selected.push(name.to_owned());sources.push(String::from_utf8(bytes)?);
        }
        let prepared=Self{root,dir,files,selected,native:config.deployment_native(args,false,None),
            execution:config.deployment_execution(),actions:Value::Null,destination};
        Ok((prepared,sources))
    }
    fn check(&self,cancelled:&AtomicBool)->Result<()> {
        self.dir.check_root_identity(&self.root)?;
        for (name,expected) in self.files.as_object().unwrap() {
            let (bytes,hash)=self.dir.sha256_receipt(name,256*1024,cancelled)?;
            if expected["bytes"]!=json!(bytes) || expected["sha256"]!=hash {
                bail!("deployment snapshot plugin changed during enrollment");
            }
        }
        Ok(())
    }
    pub(crate) fn document(&self,tools:Value,registry:Value,cancelled:&AtomicBool)->Result<Value> {
        self.check(cancelled)?;
        let capabilities=json!({"version":3,"native":self.native,"execution":self.execution,
            "plugins":self.selected,"tools":registry,"initial_tools":tools});
        let policy=crate::deployment_tools::Tools::load(&capabilities)?;
        policy.subset(&capabilities["initial_tools"])?;
        let manifest=json!({"version":1,"files":self.files});
        // Each artifact must already satisfy the actual material consumer.
        for value in [&capabilities,&self.actions] {
            crate::controller::json::parse(&serde_json::to_vec(value)?)?;
        }
        crate::controller::json::parse_bounded(&serde_json::to_vec(&manifest)?,256*1024)?;
        self.check(cancelled)?;
        let document=json!({"kind":"native_deployment_snapshot_v1","version":1,
            "capabilities":capabilities,"actions":self.actions,"plugins_manifest":manifest});
        // The combined envelope must also fit a native structural decode, not
        // merely its independently readable material documents.
        crate::controller::json::parse_bounded(&serde_json::to_vec(&document)?,3*1024*1024)?;
        if let Some(destination)=&self.destination {
            return destination.publish(&document,&self.root,cancelled,||self.check(cancelled));
        }
        Ok(document)
    }
}
