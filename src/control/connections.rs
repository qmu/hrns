//! Parent-owned account profiles. Credentials and pauses never leave their store.
use super::store::Store;
use crate::error::{Context,Result};
use serde_json::{Value,json};
use std::{path::{Path,PathBuf},fs,os::unix::fs::DirBuilderExt};
#[derive(Clone)]
pub(crate) struct Account {pub id:String,pub label:String,pub provider:String,pub reauthentication_required:bool}
pub(crate) fn root(home:&Path)->PathBuf {home.join(".local/share/hrns-control/auth")}
fn valid(id:&str)->bool {id.len()==32 && id.bytes().all(|c|c.is_ascii_hexdigit() && !c.is_ascii_uppercase())}
fn directory(home:&Path,id:&str)->Result<PathBuf> {
    if id=="legacy" {return Ok(root(home));}
    if id=="claude-code" {return Ok(home.join(".local/share/hrns-control/connections/claude-code"));}
    if !valid(id) {bail!("invalid connection identity");}
    Ok(home.join(".local/share/hrns-control/connections").join(id))
}
pub(crate) fn selection(home:&Path)->Result<(String,PathBuf,Option<String>)> {
    let store=Store::open(&root(home))?;
    let saved=store.load("selected-connection.json")?;
    let id=match saved.as_ref() {Some(v)=>v["id"].as_str().context("invalid selected connection")?.to_owned(),None=>"legacy".into()};
    // Older default-startup account switches persisted an empty model. Treat it
    // as unset without changing the selected account or touching its credentials.
    let model=saved.as_ref().and_then(|v|v.get("model")).map(|v|v.as_str().filter(|v|v.len()<=128 && !v.chars().any(|c|c.is_control() || c.is_whitespace())).map(str::to_owned).context("invalid connection model")).transpose()?.filter(|v|!v.is_empty());
    let path=directory(home,&id)?;
    if id!="legacy" && !path.is_dir() {bail!("selected connection is missing");}
    Ok((id,path,model))
}
pub(crate) fn selected(home:&Path)->Result<(String,PathBuf)> {let (id,path,_)=selection(home)?;Ok((id,path))}
pub(crate) fn for_id(home:&Path,id:&str)->Result<PathBuf> {
    let path=directory(home,id)?;
    if id!="legacy" {let _parent=Store::open(&home.join(".local/share/hrns-control/connections"))?;if !path.is_dir(){bail!("connection is missing");}}
    let _profile=Store::open(&path)?;Ok(path)
}
pub(crate) fn validate_model(home:&Path,id:&str,model:&str)->Result<()> {
    let profile=Store::open(&for_id(home,id)?)?;
    let account=profile.load("account.json")?;let api=profile.load("anthropic.json")?;
    if id=="legacy" {
        let selected=if model.starts_with("claude-"){&api}else{&account};
        if selected.as_ref().is_some_and(|v|v["reauthentication_required"]==true){bail!("connection requires sign-in; no other account was tried");}
        return Ok(());
    }
    if account.as_ref().is_some_and(|v|v["reauthentication_required"]==true) || api.as_ref().is_some_and(|v|v["reauthentication_required"]==true) {bail!("connection requires sign-in; no other account was tried");}
    if id=="claude-code" {
        if !model.starts_with("claude-") || account.is_some() || api.is_some() {bail!("Claude Code connection cannot use another provider's credentials");}
    } else if account.is_some() && api.is_none() {
        if model.starts_with("claude-"){bail!("現在の接続は ChatGPT です。/model で OpenAI モデルを選ぶか、Claude を使うには /accounts で Anthropic または Claude Code に切り替えてください。");}
    } else if api.is_some() && account.is_none() {
        if !model.starts_with("claude-") || model=="claude-default" {bail!("Anthropic API connection requires its configured API model");}
    } else {bail!("connection credentials are missing or ambiguous");}
    Ok(())
}
pub(crate) fn logout(home:&Path,id:&str,model:&str)->Result<()> {
    if id=="claude-code" {bail!("Claude Code manages its own login");}
    let store=Store::open(&for_id(home,id)?)?;
    let account=store.load("account.json")?.is_some();let api=store.load("anthropic.json")?.is_some();
    let leaf=if id=="legacy" {if model.starts_with("claude-"){"anthropic.json"}else{"account.json"}}
        else if account && !api {"account.json"}else if api && !account {"anthropic.json"}else {bail!("connection credentials are missing or ambiguous");};
    let previous=store.load(leaf)?.unwrap_or(json!({}));
    let mut signed_out=json!({"reauthentication_required":true});
    if leaf=="account.json" {
        for key in ["issuer","subject","client_id","chatgpt_account_id","display_name"] {if let Some(value)=previous.get(key) {signed_out[key]=value.clone();}}
        if signed_out.get("display_name").is_none() {signed_out["display_name"]=json!(label(&previous));}
    }
    store.save(leaf,&signed_out)
}

fn label(record:&Value)->String {
    if let Some(value)=record["display_name"].as_str().filter(|v|!v.is_empty() && v.len()<=256 && !v.chars().any(char::is_control)) {return value.into();}
    {
        use base64::Engine;
        if let Some(bytes)=record["id_token"].as_str().and_then(|t|t.split('.').nth(1)).and_then(|p|base64::engine::general_purpose::URL_SAFE_NO_PAD.decode(p.trim_end_matches('=')).ok())
            && let Ok(value)=serde_json::from_slice::<Value>(&bytes)
            && let Some(email)=value["email"].as_str().filter(|s|!s.is_empty() && s.len()<=256 && !s.chars().any(char::is_control)) {return email.into();}
    }
    let id=record["chatgpt_account_id"].as_str().or(record["subject"].as_str()).unwrap_or("identity unavailable");
    let tail:String=id.chars().filter(|c|!c.is_control()).rev().take(12).collect::<String>().chars().rev().collect();format!("account …{tail}")
}
pub(crate) fn accounts(home:&Path)->Result<Vec<Account>> {
    let index=Store::open(&root(home))?;
    let mut ids=vec!["legacy".to_owned()];
    if let Some(saved)=index.load("connections.json")? {
        let rows=saved.as_array().context("invalid connection registry")?;
        if rows.len()>16 {bail!("connection limit reached");}
        for row in rows {let id=row.as_str().context("invalid connection id")?;if !valid(id)||ids.iter().any(|x|x==id){bail!("invalid duplicate connection");}ids.push(id.into());}
    }
    drop(index);
    let mut result=Vec::new();
    for id in ids {
        let path=directory(home,&id)?;let store=Store::open(&path)?;
        if let Some(record)=store.load("account.json")? {
            if !record.is_object() || (record["subject"].as_str().is_none_or(|s|s.is_empty()) && record["reauthentication_required"]!=true) {bail!("invalid saved account");}
            result.push(Account{id:id.clone(),label:format!("ChatGPT · {}",label(&record)),provider:"chatgpt".into(),reauthentication_required:record["reauthentication_required"]==true});
        }
        if let Some(record)=store.load("anthropic.json")? {result.push(Account{id:if id=="legacy" {"legacy-api".into()}else{id},label:"Anthropic API · 保存された接続".into(),provider:"anthropic".into(),reauthentication_required:record["reauthentication_required"]==true});}
    }
    Ok(result)
}
pub(crate) fn create(home:&Path)->Result<(String,PathBuf)> {
    let index=Store::open(&root(home))?;if index.load("connections.json")?.is_some_and(|v|v.as_array().is_none_or(|r|r.len()>=16)){bail!("connection limit reached");}drop(index);
    let mut bytes=[0u8;16];aws_lc_rs::rand::fill(&mut bytes)?;
    let id=bytes.iter().map(|b|format!("{b:02x}")).collect::<String>();
    let parent=home.join(".local/share/hrns-control/connections");let _parent=Store::open(&parent)?;
    let mut count=0;
    for (position,entry) in fs::read_dir(&parent)?.enumerate() {
        if position>=64 {bail!("connection profile retention bound reached; saved profiles preserved");}
        if entry?.file_type()?.is_dir() {count+=1;}
    }
    if count>=32 {bail!("connection profile retention bound reached; saved profiles preserved");}
    let path=directory(home,&id)?;fs::DirBuilder::new().mode(0o700).create(&path)?;Ok((id,path))
}
/// A new login owns this unpublished directory until its child returns.
pub(crate) fn discard_uncredentialed_attempt(path: &Path) -> Result<()> {
    for entry in fs::read_dir(path)? {
        let entry = entry?;
        if !entry.file_type()?.is_file()
            || !matches!(entry.file_name().to_str(), Some("lock" | "host.json")) {
            return Ok(());
        }
    }
    for name in ["host.json", "lock"] {
        match fs::remove_file(path.join(name)) {
            Ok(()) => {}
            Err(error) if error.kind() == std::io::ErrorKind::NotFound => {}
            Err(error) => return Err(error.into()),
        }
    }
    fs::remove_dir(path)?;
    Ok(())
}
pub(crate) fn register(home:&Path,id:&str)->Result<()> {
    if !valid(id) {bail!("invalid connection id");}
    let profile=Store::open(&directory(home,id)?)?;
    let account=profile.load("account.json")?;let api=profile.load("anthropic.json")?;
    if account.is_none() && api.is_none() {bail!("connection has no credentials");}
    drop(profile);
    // Serialize identity checks and publication, including concurrent logins.
    let index=Store::open(&root(home))?;
    let mut rows=index.load("connections.json")?.unwrap_or(json!([]));
    let rows=rows.as_array_mut().context("invalid connection registry")?;
    if rows.iter().any(|v|v==id) {return Ok(());}
    if rows.len()>=16 {bail!("connection limit reached");}
    let identity=|v:&Value|->Option<Value>{
        if let Some(id)=v["chatgpt_account_id"].as_str().filter(|v|!v.is_empty()) {Some(json!(["chatgpt",id]))}
        else {v["subject"].as_str().map(|subject|json!(["oidc",v["issuer"],v["client_id"],subject]))}
    };
    for known in std::iter::once("legacy").chain(rows.iter().map(|v|v.as_str().unwrap_or("invalid"))) {
        if known!="legacy" && !valid(known) {bail!("invalid connection registry id");}
        let (old_account,old_api)=if known=="legacy" {(index.load("account.json")?,index.load("anthropic.json")?)}
            else {let old=Store::open(&directory(home,known)?)?;(old.load("account.json")?,old.load("anthropic.json")?)};
        if let (Some(current),Some(old))=(&account,old_account)
            && identity(current).is_some() && identity(current)==identity(&old) {bail!("同じアカウントは接続済みです。別のアカウントでログインしてください。");}
        if let (Some(current),Some(old))=(&api,old_api)
            && current["api_key"].as_str().is_some() && current["api_key"]==old["api_key"] {bail!("同じAPI接続はすでに保存されています。");}
    }
    rows.push(json!(id));index.save("connections.json",&json!(rows))?;
    Ok(())
}
pub(crate) fn select(home:&Path,id:&str,model:&str)->Result<()> {
    if model.is_empty() || model.len()>128 || model.chars().any(|c|c.is_control() || c.is_whitespace()) {bail!("invalid connection model");}
    let found=accounts(home)?.into_iter().any(|a|a.id==id);
    if !found {bail!("connection not registered");}
    Store::open(&root(home))?.save("selected-connection.json",&json!({"id":if id=="legacy-api" {"legacy"}else{id},"model":model}))
}

pub(crate) fn select_claude(home:&Path)->Result<()> {
    let parent=home.join(".local/share/hrns-control/connections");let _parent=Store::open(&parent)?;
    let profile=Store::open(&directory(home,"claude-code")?)?;
    if profile.load("account.json")?.is_some() || profile.load("anthropic.json")?.is_some() {bail!("Claude Code connection must use its own credentials");}
    drop(profile);
    Store::open(&root(home))?.save("selected-connection.json",&json!({"id":"claude-code","model":"claude-default"}))
}

#[cfg(test)]
mod tests {
    use super::*;
    struct Home(PathBuf);
    impl Home {fn new()->Self {static NEXT:std::sync::atomic::AtomicUsize=std::sync::atomic::AtomicUsize::new(0);let path=std::env::temp_dir().join(format!("hrns-accounts-{}-{}",std::process::id(),NEXT.fetch_add(1,std::sync::atomic::Ordering::Relaxed)));fs::create_dir(&path).unwrap();Self(path)}}
    impl Drop for Home {fn drop(&mut self){let _=fs::remove_dir_all(&self.0);}}
    fn save(home:&Path,subject:&str)->(String,PathBuf) {let (id,path)=create(home).unwrap();Store::open(&path).unwrap().save("account.json",&json!({"subject":subject,"display_name":format!("{subject}@example.invalid"),"access_token":"synthetic-secret","refresh_token":"synthetic-refresh"})).unwrap();register(home,&id).unwrap();(id,path)}
    #[test]
    fn abandoned_login_only_removes_its_own_setup_files() {
        let home = Home::new();
        let (_, path) = create(&home.0).unwrap();
        Store::open(&path).unwrap().save("host.json", &json!({"id":"test"})).unwrap();
        discard_uncredentialed_attempt(&path).unwrap();
        assert!(!path.exists());

        for keep in ["account.json", "anthropic.json", "unexpected"] {
            let (_, path) = create(&home.0).unwrap();
            fs::write(path.join("lock"), b"").unwrap();
            fs::write(path.join(keep), b"keep").unwrap();
            discard_uncredentialed_attempt(&path).unwrap();
            assert_eq!(fs::read(path.join(keep)).unwrap(), b"keep");
            assert!(path.join("lock").exists());
        }
    }
    #[test]
    fn account_switch_keeps_credentials_and_usage_pauses_separate() {
        let home=Home::new();let (one,a)=save(&home.0,"one");let (two,b)=save(&home.0,"two");
        Store::open(&a).unwrap().save("inference-pause.json",&json!({"paused":true})).unwrap();
        select(&home.0,&one,"gpt-configured").unwrap();assert_eq!(selected(&home.0).unwrap().1,a);
        select(&home.0,&two,"gpt-configured").unwrap();assert_eq!(selection(&home.0).unwrap(),(two,b.clone(),Some("gpt-configured".into())));
        assert_eq!(Store::open(&a).unwrap().load("inference-pause.json").unwrap(),Some(json!({"paused":true})));
        assert!(Store::open(&b).unwrap().load("inference-pause.json").unwrap().is_none());
        let listed=accounts(&home.0).unwrap();assert_eq!(listed.len(),2);assert!(listed.iter().all(|a|!a.label.contains("secret") && !a.label.contains("refresh")));
    }
    #[test]
    fn old_empty_model_keeps_account_and_invalid_selection_cannot_overwrite_it() {
        let home=Home::new();let (id,path)=save(&home.0,"one");
        let saved=json!({"id":id,"model":""});
        Store::open(&root(&home.0)).unwrap().save("selected-connection.json",&saved).unwrap();
        assert_eq!(selection(&home.0).unwrap(),(id.clone(),path,None));
        for invalid in ["", " ", "gpt bad", "gpt\n"] {assert!(select(&home.0,&id,invalid).is_err());}
        assert_eq!(Store::open(&root(&home.0)).unwrap().load("selected-connection.json").unwrap(),Some(saved));
        select(&home.0,&id,"gpt-configured").unwrap();
        assert_eq!(selection(&home.0).unwrap().2.as_deref(),Some("gpt-configured"));
    }
    #[test]
    fn duplicate_identity_is_not_presented_as_a_different_account() {
        let home=Home::new();save(&home.0,"same");let (id,path)=create(&home.0).unwrap();Store::open(&path).unwrap().save("account.json",&json!({"subject":"same"})).unwrap();
        assert!(register(&home.0,&id).is_err());assert_eq!(accounts(&home.0).unwrap().len(),1);
    }
    #[test]
    fn unknown_malformed_and_symlink_profiles_do_not_fall_back() {
        use std::os::unix::fs::symlink;
        let home=Home::new();assert!(select(&home.0,"../bad","gpt-x").is_err());
        Store::open(&root(&home.0)).unwrap().save("selected-connection.json",&json!({"id":false})).unwrap();assert!(selected(&home.0).is_err());
        let id="1".repeat(32);let parent=home.0.join(".local/share/hrns-control/connections");fs::create_dir(&parent).unwrap();
        symlink(root(&home.0),parent.join(&id)).unwrap();assert!(Store::open(&directory(&home.0,&id).unwrap()).is_err());
    }
    #[test]
    fn claude_code_uses_an_isolated_store_and_client_default() {
        let home=Home::new();let root=Store::open(&root(&home.0)).unwrap();root.save("anthropic.json",&json!({"api_key":"synthetic-private-key"})).unwrap();drop(root);
        select_claude(&home.0).unwrap();let (id,path,model)=selection(&home.0).unwrap();assert_eq!(id,"claude-code");assert_eq!(model.as_deref(),Some("claude-default"));
        assert!(Store::open(&path).unwrap().load("anthropic.json").unwrap().is_none());
        assert_eq!(accounts(&home.0).unwrap()[0].provider,"anthropic");
    }
    #[test]
    fn logging_out_legacy_chatgpt_keeps_the_other_api_connection() {
        let home=Home::new();let store=Store::open(&root(&home.0)).unwrap();
        store.save("account.json",&json!({"subject":"legacy","access_token":"synthetic"})).unwrap();
        let key=json!({"api_key":"synthetic-other-connection"});store.save("anthropic.json",&key).unwrap();drop(store);
        logout(&home.0,"legacy","gpt-configured").unwrap();let store=Store::open(&root(&home.0)).unwrap();
        let signed_out=store.load("account.json").unwrap().unwrap();assert_eq!(signed_out["reauthentication_required"],true);
        for key in ["access_token","refresh_token","id_token"] {assert!(signed_out.get(key).is_none());}
        assert_eq!(store.load("anthropic.json").unwrap(),Some(key));
    }
    #[test]
    fn legacy_connection_is_preserved_and_profile_can_be_pinned() {
        let home=Home::new();Store::open(&root(&home.0)).unwrap().save("account.json",&json!({"subject":"legacy","access_token":"synthetic"})).unwrap();
        let (id,path)=save(&home.0,"new");select(&home.0,&id,"gpt-x").unwrap();let pinned=for_id(&home.0,&id).unwrap();
        select(&home.0,"legacy","gpt-y").unwrap();assert_eq!(pinned,path);assert_eq!(for_id(&home.0,&id).unwrap(),pinned);
        assert_eq!(accounts(&home.0).unwrap().len(),2);
    }
}
