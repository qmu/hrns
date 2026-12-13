//! Immutable registry construction from parent-pinned native binding artifacts.
//! Artifacts describe other nodes; this is not remote execution attestation.
use super::*;
use std::path::PathBuf;

struct Input {path:PathBuf,sha256:String,len:usize,limit:usize}
pub(super) struct Prepared {inputs:Vec<Input>,pub(super) bytes:Vec<u8>}
fn read(reference:&Value,workspace:&Path,protected:&[&Path],limit:usize)->Result<(Input,Vec<u8>)> {
    fields(reference,&["path","sha256"])?;hex32(&reference["sha256"])?;
    let path=PathBuf::from(reference["path"].as_str().context("registry input path missing")?);
    if !path.is_absolute() || path.as_os_str().len()>4096 || path.canonicalize()?!=path
        || path.starts_with(workspace) || protected.iter().any(|root|path.starts_with(root)) {
        bail!("registry input overlaps protected deployment data or aliases a path");
    }
    let bytes=crate::secret_broker::private_bytes(&path,workspace,limit)?;
    let sha256=queue::digest(&bytes);
    if reference["sha256"]!=sha256 {bail!("registry input digest differs");}
    let input=Input{path,sha256,len:bytes.len(),limit};
    Ok((input,bytes))
}
fn material_path(value:&Value)->Result<()> {
    let path=value.as_str().context("binding material path missing")?;
    if !path.starts_with('/') || path.len()>4096 || path.chars().any(char::is_control)
        || path.split('/').skip(1).any(|p|p.is_empty() || p=="." || p=="..") {bail!("invalid declared material path");}
    Ok(())
}
fn binding_document(value:&Value)->Result<(&str,&Value)> {
    fields(value,&["kind","version","local_binding"])?;
    if value["kind"]!="native_deployment_binding_v1" || value["version"]!=1 {bail!("unsupported registry binding artifact");}
    let binding=&value["local_binding"];fields(binding,&["workspace_id","profile","materials"])?;
    let workspace=identifier(&binding["workspace_id"])?;binding::profile(&binding["profile"])?;
    let materials=&binding["materials"];fields(materials,&["runtime_source_sha256","plugins_sha256","capabilities_sha256","actions_sha256"])?;
    for kind in ["runtime_source_sha256","plugins_sha256"] {
        fields(&materials[kind],&["root","manifest"])?;material_path(&materials[kind]["root"])?;material_path(&materials[kind]["manifest"])?;
    }
    for kind in ["capabilities_sha256","actions_sha256"] {fields(&materials[kind],&["path"])?;material_path(&materials[kind]["path"])?;}
    Ok((workspace,&binding["profile"]))
}
impl Prepared {
    pub(super) fn load(reference:&Value,workspace:&Path,protected:&[&Path])->Result<Self> {
        let (source,bytes)=read(reference,workspace,protected,256*1024)?;
        let document=crate::controller::json::parse(&bytes)?;
        fields(&document,&["version","service_id","nodes"])?;
        if document["version"]!=1 {bail!("unsupported registry blueprint");}identifier(&document["service_id"])?;
        let nodes=document["nodes"].as_object().filter(|n|!n.is_empty() && n.len()<=16).context("registry blueprint needs 1-16 nodes")?;
        let mut result=Self{inputs:vec![source],bytes:Vec::new()};
        let mut registry=json!({"version":3,"service_id":document["service_id"],"nodes":{}});
        let mut total=0usize;
        for (node,value) in nodes {
            identifier(&json!(node))?;fields(value,&["key_file","bindings"])?;
            material_path(&value["key_file"])?;
            let bindings=value["bindings"].as_array().filter(|v|!v.is_empty() && v.len()<=16).context("blueprint node needs 1-16 bindings")?;
            let mut profiles=json!({});let mut scopes=std::collections::BTreeSet::new();
            for reference in bindings {
                let (input,bytes)=read(reference,workspace,protected,16385)?;
                total=total.checked_add(bytes.len()).context("registry input size overflow")?;
                if total>4*1024*1024 {bail!("registry binding inputs exceed bound");}
                let value=crate::controller::json::parse(&bytes)?;
                let (scope,profile)=binding_document(&value)?;
                if !scopes.insert(scope.to_owned()) {bail!("duplicate registry workspace binding");}
                profiles[scope]=profile.clone();result.inputs.push(input);
            }
            registry["nodes"][node]=json!({"key_file":value["key_file"],"workspaces":scopes,"bindings":profiles});
        }
        result.bytes=serde_json::to_vec(&registry)?;
        crate::controller::json::parse_bounded(&result.bytes,256*1024)?;
        result.check(workspace)?;Ok(result)
    }
    pub(super) fn watch_paths(&self)->Vec<PathBuf> {self.inputs.iter().map(|input|input.path.clone()).collect()}
    pub(super) fn check(&self,workspace:&Path)->Result<()> {
        for input in &self.inputs {
            if input.path.canonicalize()?!=input.path {bail!("registry blueprint input aliases another path");}
            let bytes=crate::secret_broker::private_bytes(&input.path,workspace,input.limit)?;
            if bytes.len()!=input.len || queue::digest(&bytes)!=input.sha256 {bail!("registry blueprint input changed");}
        }
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::os::unix::fs::PermissionsExt;
    fn artifact()->Value {
        let mut profile=json!({"root":"/node/workspace","request_limit":100,"token_limit":1000});
        for kind in ["runtime_source_sha256","binary_sha256","plugins_sha256","capabilities_sha256","actions_sha256"] {profile[kind]=json!("a".repeat(64));}
        json!({"kind":"native_deployment_binding_v1","version":1,"local_binding":{"workspace_id":"workspace","profile":profile,
            "materials":{"runtime_source_sha256":{"root":"/node/source","manifest":"/node/source.json"},
                "plugins_sha256":{"root":"/node/plugins","manifest":"/node/plugins.json"},
                "capabilities_sha256":{"path":"/node/capabilities.json"},"actions_sha256":{"path":"/node/actions.json"}}}})
    }
    #[test]
    fn profiles_are_derived_from_pinned_artifacts_and_input_drift_or_duplicates_refuse() {
        let directory=crate::supervisor::scoped::Directory::new().unwrap();let root=directory.0.canonicalize().unwrap();
        let workspace=root.join("workspace");std::fs::create_dir(&workspace).unwrap();
        let binding=root.join("binding.json");let bytes=serde_json::to_vec(&artifact()).unwrap();std::fs::write(&binding,&bytes).unwrap();
        std::fs::set_permissions(&binding,std::fs::Permissions::from_mode(0o600)).unwrap();
        let input=json!({"path":binding,"sha256":queue::digest(&bytes)});
        let mut plan=json!({"version":1,"service_id":"service","nodes":{"node":{"key_file":"/private/node.key","bindings":[input]}}});
        let path=root.join("blueprint.json");let save=|plan:&Value| {let bytes=serde_json::to_vec(plan).unwrap();std::fs::write(&path,&bytes).unwrap();std::fs::set_permissions(&path,std::fs::Permissions::from_mode(0o600)).unwrap();json!({"path":path,"sha256":queue::digest(&bytes)})};
        let reference=save(&plan);let prepared=Prepared::load(&reference,&workspace,&[]).unwrap();
        let registry:Value=serde_json::from_slice(&prepared.bytes).unwrap();
        assert_eq!(registry["version"],3);assert_eq!(registry["nodes"]["node"]["bindings"]["workspace"],artifact()["local_binding"]["profile"]);
        std::fs::write(&binding,b"{}").unwrap();assert!(prepared.check(&workspace).is_err());
        assert!(Prepared::load(&reference,&workspace,&[]).is_err());std::fs::write(&binding,&bytes).unwrap();
        let duplicate=plan["nodes"]["node"]["bindings"][0].clone();plan["nodes"]["node"]["bindings"].as_array_mut().unwrap().push(duplicate);
        assert!(Prepared::load(&save(&plan),&workspace,&[]).err().unwrap().to_string().contains("duplicate"));
    }
}
