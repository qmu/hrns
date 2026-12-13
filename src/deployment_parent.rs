//! Parent-selected publication observation and bounded local client setup.
//! Aliases carry no authority to register, dispatch or replay a remote deployment.
use crate::{confined::Confined,error::{Context,Result}};
use serde_json::{Value,json};
use std::{collections::BTreeMap,path::{Path,PathBuf}};

struct Entry {path:PathBuf,parent:Confined,client:Option<crate::coordinator_rpc::EnrollmentGrant>,authority:Option<crate::coordinator_rpc::AuthorityGrant>}
pub(crate) struct Observer {entries:BTreeMap<String,Entry>}
impl Observer {
    pub(crate) fn load(grant:&Value,workspace:&Path)->Result<Self> {
        let table=grant.as_object().filter(|v|!v.is_empty() && v.len()<=16)
            .context("parent_deployments must grant 1-16 named generations")?;
        let mut entries=BTreeMap::new();
        for (alias,value) in table {
            if !crate::storage::valid_name(alias) || alias.len()>48 {bail!("invalid parent deployment alias");}
            let (generation,reference)=if value.is_string() {(value,None)} else {
                let expected=if value.get("authority").is_some() {3} else {2};
                if value.as_object().is_none_or(|v|v.len()!=expected || !v.contains_key("generation") || !v.contains_key("client")) {bail!("invalid parent deployment enrollment grant");}
                (&value["generation"],Some(&value["client"]))
            };
            let path=PathBuf::from(generation.as_str().context("parent deployment generation path missing")?);
            if path.starts_with(workspace) || workspace.starts_with(&path) {bail!("parent deployment must be outside workspace");}
            // Checks canonical/private parent and the bounded generation path,
            // while permitting an absent, untracked or still-running operation.
            crate::deployment_publication::status(&path)?;
            let parent=Confined::open(path.parent().context("parent deployment directory missing")?)?;
            parent.check_root_identity(path.parent().unwrap())?;
            let client=reference.map(|value|crate::coordinator_rpc::EnrollmentGrant::load(value,&path,workspace)).transpose()?;
            let authority=value.get("authority").map(|reference|client.as_ref().context("authority requires local client")?.authority_grant(reference)).transpose()?;
            entries.insert(alias.clone(),Entry{path,parent,client,authority});
        }
        Ok(Self{entries})
    }
    pub(crate) fn aliases(&self)->Vec<&str> {self.entries.keys().map(String::as_str).collect()}
    pub(crate) fn client_aliases(&self)->Vec<&str> {self.entries.iter().filter(|(_,entry)|entry.client.is_some()).map(|(name,_)|name.as_str()).collect()}
    pub(crate) fn authority_aliases(&self)->Vec<&str> {self.entries.iter().filter(|(_,entry)|entry.authority.is_some()).map(|(name,_)|name.as_str()).collect()}
    pub(crate) fn authority(&self,alias:&str,initialize:bool,check_owner:&dyn Fn()->Result<()>)->Result<Value> {
        let entry=self.entries.get(alias).context("deployment alias unavailable")?;
        let client=entry.client.as_ref().context("local client unavailable")?;
        let authority=entry.authority.as_ref().context("authority grant unavailable")?;
        let outcome=client.authority(authority,initialize,check_owner)?;
        Ok(json!({"kind":"native_parent_deployment_authority_v1","version":1,"deployment":alias,
            "scope":"local_authority_readiness","outcome":outcome,"automatic_replay":false}))
    }
    pub(crate) fn client(&self,alias:&str,initialize:bool,check_owner:&dyn Fn()->Result<()>)->Result<Value> {
        let entry=self.entries.get(alias).context("deployment alias unavailable")?;
        let client=entry.client.as_ref().context("local client enrollment unavailable")?;
        let outcome=client.execute(initialize,check_owner)?;
        Ok(json!({"kind":"native_parent_deployment_client_v1","version":1,"deployment":alias,
            "scope":"local_client_readiness","outcome":outcome,"automatic_replay":false}))
    }
    pub(crate) fn observe(&self,alias:&str)->Result<Value> {
        let entry=self.entries.get(alias).context("deployment alias unavailable")?;
        let root=entry.path.parent().unwrap();
        entry.parent.check_root_identity(root)?;
        let result=crate::deployment_publication::status(&entry.path)?;
        entry.parent.check_root_identity(root)?;
        Ok(json!({"kind":"native_parent_deployment_status_v1","version":1,"deployment":alias,
            "scope":"material_publication","outcome":result["outcome"],"automatic_replay":false}))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::os::unix::fs::PermissionsExt;
    #[test]
    fn aliases_are_read_only_and_replaced_parent_cannot_inherit_observation_grant() {
        let directory=crate::supervisor::scoped::Directory::new().unwrap();let root=directory.0.canonicalize().unwrap();
        let private=root.join("private");std::fs::create_dir(&private).unwrap();
        std::fs::set_permissions(&private,std::fs::Permissions::from_mode(0o700)).unwrap();
        let workspace=root.join("workspace");std::fs::create_dir(&workspace).unwrap();
        let observer=Observer::load(&json!({"worker":private.join("generation")}),&workspace).unwrap();
        assert_eq!(observer.aliases(),["worker"]);
        let observed=observer.observe("worker").unwrap();
        assert_eq!(observed["outcome"],"unknown");assert_eq!(observed["automatic_replay"],false);
        assert!(!observed.to_string().contains(private.to_str().unwrap()));
        assert!(observer.observe("../other").is_err());assert_eq!(std::fs::read_dir(&private).unwrap().count(),0);
        std::fs::rename(&private,root.join("old")).unwrap();std::fs::create_dir(&private).unwrap();
        std::fs::set_permissions(&private,std::fs::Permissions::from_mode(0o700)).unwrap();
        assert!(observer.observe("worker").is_err());
        assert!(Observer::load(&json!({"bad":workspace.join("gen")}),&workspace).is_err());
    }
}
