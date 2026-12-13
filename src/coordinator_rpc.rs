//! Parent-only authenticated service boundary. Intended for a pinned SSH forced
//! command; never a model tool. This does not enable remote daemon takeover.
use crate::{coordinator::Coordinator,error::{Context,Result}};
use serde_json::{Value,json};
use std::{io::Read,path::Path,time::{Duration,Instant}};
#[path="coordinator_client.rs"]
mod client;
pub(crate) use client::{RuntimeDeployment,EnrollmentGrant};
pub(crate) use client::validate_lease_policy;
#[path="coordinator_queue.rs"]
mod queue;
#[path="coordinator_binding.rs"]
mod binding;

#[path="registry_blueprint.rs"]
mod blueprint;
#[path="deployment_authority.rs"]
mod authority;
pub(crate) use authority::Grant as AuthorityGrant;

pub(crate) fn run_client(args:Vec<std::ffi::OsString>,initialize:bool)->Result<()> {
    client::run(args,initialize)
}

pub(crate) fn prepare_binding(path:&Path)->Result<Value> {client::prepare_binding(path)}

fn fields(value:&Value,names:&[&str])->Result<()> {
    if value.as_object().is_none_or(|object|object.len()!=names.len()
        || names.iter().any(|name|!object.contains_key(*name))) {bail!("invalid RPC shape");}
    Ok(())
}
fn identifier(value:&Value)->Result<&str> {
    value.as_str().filter(|s|crate::storage::valid_name(s) && s.len()<=64)
        .context("invalid RPC identity")
}
fn hex32(value:&Value)->Result<Vec<u8>> {
    let value=value.as_str().filter(|s|s.len()==64 && s.bytes().all(|b|
        b.is_ascii_digit() || (b'a'..=b'f').contains(&b))).context("invalid RPC digest")?;
    (0..64).step_by(2).map(|i|u8::from_str_radix(&value[i..i+2],16).map_err(Into::into)).collect()
}

fn request_shape(request:&Value)->Result<(&str,&str)> {
    let operation=request["operation"].as_str().context("RPC operation missing")?;
    let names:&[&str]=match operation {
        "acquire"=>&["operation","workspace_id","lease_ms","minimum_generation"],
        "renew"=>&["operation","workspace_id","generation","token","lease_ms"],
        "release"|"check"=>&["operation","workspace_id","generation","token"],
        "observe"|"queue_observe"|"queue_read"=>&["operation","workspace_id"],
        "queue_publication"=>&["operation","workspace_id","publication_id"],
        "queue_publish"=>&["operation","workspace_id","generation","token","expected_revision","publication_id","payload_bytes","payload_sha256"],
        _=>bail!("unsupported RPC operation"),
    };
    let mut names=names.to_vec();
    if matches!(operation,"acquire"|"renew") && request.get("profile_sha256").is_some() {
        names.push("profile_sha256");hex32(&request["profile_sha256"])?;
    }
    fields(request,&names)?;
    if matches!(operation,"acquire"|"renew")
        && !request["lease_ms"].as_u64().is_some_and(|n|(1000..=60000).contains(&n)) {bail!("invalid RPC lease");}
    if operation=="acquire" && !request["minimum_generation"].is_u64() {bail!("invalid RPC generation floor");}
    if operation=="queue_publish" {
        if !request["expected_revision"].is_u64() || !request["payload_bytes"].as_u64().is_some_and(|n|n>0 && n<=queue::PAYLOAD_LIMIT as u64) {bail!("invalid queue publication bounds");}
        hex32(&request["payload_sha256"])?;
    }
    if matches!(operation,"queue_publication"|"queue_publish") {identifier(&request["publication_id"])?;}
    if matches!(operation,"renew"|"release"|"check"|"queue_publish") {
        if request["generation"].as_u64().is_none_or(|n|n==0) {bail!("invalid RPC generation");}
        hex32(&request["token"])?;
    }
    Ok((operation,identifier(&request["workspace_id"])?))
}

struct Registry {
    config:Value,
    credentials:std::collections::BTreeMap<String,(Vec<u8>,std::collections::BTreeSet<String>)>,
    workspaces:std::collections::BTreeSet<String>,
}
impl Registry {
    fn load(root:&Path,config_path:&Path,expected_service:Option<&Value>)->Result<Self> {
        let config_bytes=crate::secret_broker::private_bytes(config_path,root,256*1024)?;
        Self::decode(root,&config_bytes,expected_service)
    }
    fn decode(root:&Path,config_bytes:&[u8],expected_service:Option<&Value>)->Result<Self> {
        let config:Value=crate::controller::json::parse(config_bytes)?;
        fields(&config,&["version","service_id","nodes"])?;
        let nodes=config["nodes"].as_object().filter(|n|!n.is_empty() && n.len()<=16).context("invalid RPC node registry")?;
        if !matches!(config["version"].as_u64(),Some(2|3)) || config["version"]==2 && config_bytes.len()>16384 {bail!("unsupported or oversized RPC registry");}
        let service=identifier(&config["service_id"])?;
        if expected_service.is_some_and(|value|value!=service) {bail!("RPC service identity differs");}
        let mut credentials=std::collections::BTreeMap::new();
        let mut unique_keys=std::collections::BTreeSet::new();
        for (registered,entry) in nodes {
            identifier(&json!(registered))?;
            fields(entry,if config["version"]==3 {&["key_file","workspaces","bindings"]} else {&["key_file","workspaces"]})?;
            let workspaces=entry["workspaces"].as_array().filter(|v|!v.is_empty() && v.len()<=16)
                .context("invalid workspace grants")?;
            let mut granted=std::collections::BTreeSet::new();
            for workspace in workspaces {
                if !granted.insert(identifier(workspace)?.to_owned()) {bail!("duplicate workspace grant");}
            }
            if config["version"]==3 {binding::entry(entry,&granted)?;}
            let key_path=Path::new(entry["key_file"].as_str().context("RPC key path missing")?);
            let key=crate::secret_broker::private_bytes(key_path,root,32)?;
            if key.len()!=32 || !unique_keys.insert(key.clone()) {bail!("RPC nodes require distinct 32-byte keys");}
            credentials.insert(registered.clone(),(key,granted));
        }
        let all_workspaces=credentials.values().flat_map(|(_,grants)|grants.iter().cloned()).collect::<std::collections::BTreeSet<_>>();
        if config["version"]==3 {for workspace in &all_workspaces {binding::profiles(&config,workspace)?;}}
        Ok(Self{config,credentials,workspaces:all_workspaces})
    }
    fn bootstrap(&self,root:&Path,path:&Path,check:&dyn Fn()->Result<()>)->Result<()> {
        bootstrap_checked(root,path,self,check)
    }
}

fn serve(root:&Path,config_path:&Path,envelope:&Value,body:&[u8])->Result<(Value,Vec<u8>)> {
    fields(envelope,&["version","service_id","node_id","counter","request","mac"])?;
    if envelope["version"]!=2 {bail!("unsupported RPC version");}
    let node=identifier(&envelope["node_id"])?;
    let counter=envelope["counter"].as_u64().filter(|n|*n>0).context("invalid RPC counter")?;
    let registry=Registry::load(root,config_path,Some(&envelope["service_id"]))?;
    let config=&registry.config;let credentials=&registry.credentials;
    let service=identifier(&config["service_id"])?;
    let (key,workspaces)=credentials.get(node).context("unregistered RPC node")?;
    let request=&envelope["request"];
    let workspace=identifier(&request["workspace_id"])?;
    if !workspaces.contains(workspace) {bail!("workspace is not granted");}
    let signed=json!({"version":2,"service_id":service,"node_id":node,"counter":counter,"request":request});
    aws_lc_rs::hmac::verify(&aws_lc_rs::hmac::Key::new(aws_lc_rs::hmac::HMAC_SHA256,key),
        &serde_json::to_vec(&signed)?,&hex32(&envelope["mac"])?).map_err(|_|crate::err!("RPC authentication failed"))?;
    // Reject extra identity/authority fields instead of taking node_id from the
    // operation. A valid MAC authenticates exactly the registry principal.
    let (operation,_)=request_shape(request)?;
    let profiles=binding::profiles(config,workspace)?;
    if let Some(expected)=request.get("profile_sha256") {
        let profile=profiles.as_ref().and_then(|profiles|profiles.get(node)).context("profile-bound lease requires registry v3")?;
        if *expected!=queue::digest(&serde_json::to_vec(profile)?) {bail!("runtime lease profile differs from registered node binding");}
    }
    registry.bootstrap(root,config_path,&||Ok(()))?;
    let coordinator=Coordinator::open_service(root)?;
    let lock=coordinator_auth_file(root,&format!("rpc-counter-{node}.lock"),libc::O_RDWR|libc::O_CREAT)?;
    lock.try_lock().context("RPC principal busy")?;
    let leaf=format!("rpc-counter-{node}.json");
    let dir=crate::confined::Confined::private_state_existing(root)?;
    let last=read_counter(&dir,node)?;
    if counter<=last {bail!("RPC replay or out-of-order request");}
    // Persist consumption before any lease mutation. A lost response never
    // authorizes replay; the caller must inspect with a fresh counter or stop.
    dir.write_private(&leaf,&serde_json::to_vec(&json!({"version":1,"node_id":node,"counter":counter}))?)?;
    let number=|name:&str|request[name].as_u64().context("RPC integer missing");
    let token=||request["token"].as_str().context("RPC grant token missing");
    let mut reply_body=Vec::new();
    // After authentication and counter consumption, a lease decision refusal is a
    // known outcome for this counter. Return it on the same channel so the caller
    // can record it as settled instead of an unknown transport result. The refusal
    // carries no reason, grant or token.
    if matches!(operation,"acquire"|"renew"|"release"|"check") {
        let decided=match operation {
            "acquire"=>coordinator.acquire_with_floor(workspace,node,number("lease_ms")?,number("minimum_generation")?),
            "renew"=>coordinator.renew(workspace,node,number("generation")?,token()?,number("lease_ms")?),
            "release"=>coordinator.release(workspace,node,number("generation")?,token()?).map(|_|json!({"released":true})),
            _=>coordinator.check_current(workspace,node,number("generation")?,token()?).map(|_|json!({"current":true})),
        };
        return Ok((match decided {
            Ok(value)=>json!({"version":2,"service_id":service,"node_id":node,"counter":counter,"result":value}),
            Err(_)=>json!({"version":2,"service_id":service,"node_id":node,"counter":counter,"refused":true}),
        },reply_body));
    }
    let value=match operation {
        "observe"=>coordinator.observe(workspace)?,
        "queue_publish"=>queue::publish(&coordinator,&dir,node,request,body,profiles.as_ref())?,
        "queue_observe"|"queue_read"|"queue_publication"=>{
            let (value,bytes)=queue::read(&dir,workspace,request["publication_id"].as_str(),operation=="queue_read",profiles.as_ref())?;
            reply_body=bytes;value
        },
        _=>unreachable!(),
    };
    Ok((json!({"version":2,"service_id":service,"node_id":node,"counter":counter,"result":value}),reply_body))
}

fn read_counter(dir:&crate::confined::Confined,node:&str)->Result<u64> {
    let file=dir.private_file(&format!("rpc-counter-{node}.json"),libc::O_RDONLY)?;
    let mut bytes=Vec::new();file.take(1025).read_to_end(&mut bytes)?;
    if bytes.len()>1024 {bail!("RPC replay record exceeds bound");}
    let saved:Value=crate::controller::json::parse(&bytes)?;
    fields(&saved,&["version","node_id","counter"])?;
    if saved["version"]!=1 || saved["node_id"]!=node {bail!("invalid RPC replay record");}
    saved["counter"].as_u64().context("invalid saved RPC counter")
}

fn readiness(service:&str,nodes:&[&str],workspaces:&std::collections::BTreeSet<String>,grants:&Value,version:u64)->Value {
    json!({"version":if version==3 {4} else {3},"service_id":service,"nodes":nodes,"workspaces":workspaces,"grants":grants})
}

fn read_anchor(anchors:&crate::confined::Confined,root:&Path,service:&str)->Result<Option<Value>> {
    Ok(match anchors.private_file(&format!("coordinator-seal-{service}.json"),libc::O_RDONLY) {
        Ok(file)=>{
            let mut bytes=Vec::new();file.take(4097).read_to_end(&mut bytes)?;
            if bytes.len()>4096 {bail!("coordinator seal exceeds bound");}
            let value=crate::controller::json::parse(&bytes)?;
            fields(&value,&["version","service_id","authority_root","phase"])?;
            if value["version"]!=1 || value["service_id"]!=service || value["authority_root"]!=root.to_str().context("authority path is not UTF-8")?
                || !matches!(value["phase"].as_str(),Some("initializing"|"ready")) {bail!("coordinator seal differs");}
            Some(value)
        },
        Err(error) if error.kind()==std::io::ErrorKind::NotFound=>None,
        Err(error)=>return Err(error.into()),
    })
}

fn bootstrap_checked(root:&Path,config_path:&Path,registry:&Registry,check:&dyn Fn()->Result<()>)->Result<()> {
    let service=identifier(&registry.config["service_id"])?;
    let principals=registry.config["nodes"].as_object().unwrap().keys().map(String::as_str).collect::<Vec<_>>();
    let nodes=principals.as_slice();let workspaces=&registry.workspaces;let grants=&registry.config["nodes"];
    let registry_version=registry.config["version"].as_u64().unwrap();
    check()?;
    let dir=crate::confined::Confined::private_state(root)?;
    let lock=dir.private_file("rpc-bootstrap.lock",libc::O_RDWR|libc::O_CREAT)?;
    lock.try_lock().context("RPC bootstrap busy")?;
    let anchors=crate::confined::Confined::open(&config_path.parent().context("registry directory missing")?.canonicalize()?)?;
    let anchor_name=format!("coordinator-seal-{service}.json");
    check()?;
    let anchor_lock=anchors.private_file(&format!("coordinator-seal-{service}.lock"),libc::O_RDWR|libc::O_CREAT)?;
    anchor_lock.try_lock().context("coordinator seal busy")?;
    let anchor=read_anchor(&anchors,root,service)?;
    let expected=readiness(service,nodes,workspaces,grants,registry_version);
    match dir.private_file("rpc-ready.json",libc::O_RDONLY) {
        Ok(file)=>{
            let limit=if registry_version==3 {512*1024} else {65536};
            let mut bytes=Vec::new();file.take(limit+1).read_to_end(&mut bytes)?;
            if bytes.len() as u64>limit || crate::controller::json::parse(&bytes)?!=expected {
                bail!("RPC registry membership changed or readiness corrupt");
            }
            let mut seal=anchor.context("coordinator seal missing after initialization")?;
            if seal["phase"]=="initializing" {
                // No request can be issued before the ready seal is durable.
                for node in nodes {if read_counter(&dir,node)?!=0 {bail!("unfinished seal after service use");}}
                check()?;seal["phase"]=json!("ready");anchors.write_private(&anchor_name,&serde_json::to_vec(&seal)?)?;
            }
            check()?;return Ok(());
        },
        Err(error) if error.kind()==std::io::ErrorKind::NotFound=>{},
        Err(error)=>return Err(error.into()),
    }
    if anchor.as_ref().is_some_and(|value|value["phase"]=="ready") {bail!("coordinator state lost after initialization");}
    // Create every zero counter before publishing readiness and before issuing
    // any grant. A missing counter after readiness is never treated as zero.
    // Interrupted bootstrap may only resume while all counters are still zero.
    for name in dir.names(1024)? {
        let name=name.to_str().context("invalid authority file name")?;
        if let Some(workspace)=name.strip_prefix("rpc-queue-").and_then(|s|s.strip_suffix(".json")) {
            if !workspaces.contains(workspace) {bail!("unknown authority queue");}
            check()?;queue::initialize(&dir,workspace)?;
        } else if name.ends_with(".json") {
            let node=name.strip_prefix("rpc-counter-").and_then(|s|s.strip_suffix(".json"))
                .filter(|n|nodes.contains(n)).context("authority already contains lease or unknown replay state")?;
            if read_counter(&dir,node)?!=0 {bail!("RPC readiness missing after use");}
        }
    }
    let mut seal=anchor.unwrap_or(json!({"version":1,"service_id":service,"authority_root":root,"phase":"initializing"}));
    check()?;anchors.write_private(&anchor_name,&serde_json::to_vec(&seal)?)?;
    for node in nodes {
        check()?;
        if dir.private_file(&format!("rpc-counter-{node}.json"),libc::O_RDONLY).is_err() {
            // Recheck through the confined atomic writer, which refuses unsafe
            // existing entries rather than replacing them as absent.
            dir.write_private(&format!("rpc-counter-{node}.json"),&serde_json::to_vec(
                &json!({"version":1,"node_id":node,"counter":0}))?)?;
        }
    }
    for workspace in workspaces {check()?;queue::initialize(&dir,workspace)?;}
    check()?;dir.write_private("rpc-ready.json",&serde_json::to_vec(&expected)?)?;
    check()?;seal["phase"]=json!("ready");anchors.write_private(&anchor_name,&serde_json::to_vec(&seal)?)?;
    check()?;Ok(())
}

fn coordinator_auth_file(root:&Path,name:&str,flags:i32)->Result<std::fs::File> {
    Ok(crate::confined::Confined::private_state_existing(root)?.private_file(name,flags)?)
}

// The control header stays <=4 KiB. Only queue_publish may carry a separate
// bounded body; its length and digest are authenticated by that header.
fn frame()->Result<(Value,Vec<u8>)> {
    let deadline=Instant::now()+Duration::from_secs(5);let mut bytes=Vec::new();
    let mut header:Option<(Value,usize,usize)>=None;
    loop {
        let left=deadline.checked_duration_since(Instant::now()).context("RPC input timeout")?;
        let mut poll=libc::pollfd{fd:0,events:libc::POLLIN,revents:0};
        let ready=unsafe{libc::poll(&mut poll,1,left.as_millis().clamp(1,5000) as i32)};
        if ready<0 {let error=std::io::Error::last_os_error();if error.kind()==std::io::ErrorKind::Interrupted {continue;}return Err(error.into());}
        if ready==0 {bail!("RPC input timeout");}
        let mut buffer=[0u8;16384];
        let count=unsafe{libc::read(0,buffer.as_mut_ptr().cast(),buffer.len())};
        if count<0 {let error=std::io::Error::last_os_error();if error.kind()==std::io::ErrorKind::Interrupted {continue;}return Err(error.into());}
        if count==0 {
            if let Some((value,start,size))=header && bytes.len()==start+size {return Ok((value,bytes[start..].to_vec()));}
            bail!("RPC frame truncated");
        }
        bytes.extend_from_slice(&buffer[..count as usize]);
        if header.is_none() {
            if let Some(end)=bytes.iter().position(|b|*b==b'\n') {
                if end+1>4096 {bail!("RPC control frame exceeds bound");}
                let value=crate::controller::json::parse(&bytes[..end])?;
                let request=value.get("request").unwrap_or(&value);
                if request["operation"]!="queue_publish" {
                    if end+1!=bytes.len() {bail!("RPC accepts one frame");}
                    return Ok((value,Vec::new()));
                }
                request_shape(request)?;
                let size=request["payload_bytes"].as_u64().unwrap() as usize;
                header=Some((value,end+1,size));
            } else if bytes.len()>4096 {bail!("RPC control frame exceeds bound");}
        }
        if let Some((_,start,size))=&header && bytes.len()>start+size {bail!("RPC trailing bytes");}
    }
}
fn output(value:&Value,body:&[u8])->Result<()> {
    use std::io::Write;
    let mut out=std::io::stdout().lock();
    out.write_all(&serde_json::to_vec(value)?)?;out.write_all(b"\n")?;out.write_all(body)?;Ok(())
}

pub(crate) fn run(args:Vec<std::ffi::OsString>)->Result<()> {
    if args.len()!=2 {bail!("usage: hrns coordinator-rpc AUTHORITY_ROOT PRIVATE_REGISTRY");}
    let result:Result<(Value,Vec<u8>)>=(|| {
        let root=Path::new(&args[0]).canonicalize()?;
        let (header,body)=frame()?;
        serve(&root,Path::new(&args[1]),&header,&body)
    })();
    let result=result.map_err(|_|crate::err!("authenticated coordinator request refused"))?;
    output(&result.0,&result.1)
}
