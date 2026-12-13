//! Bounded parent-owned attribution. A closed scope is not task acceptance.
use super::*;

pub(super) struct Scopes { value:Value }
fn now()->Result<u64> {Ok(std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH)?.as_secs())}
fn hex(value:&Value)->bool {value.as_str().is_some_and(|s|s.len()==64 && s.bytes().all(|b|b.is_ascii_digit()||(b'a'..=b'f').contains(&b)))}
impl Scopes {
    pub fn load(run:&Store,ledger:&str)->Result<Self> {
        let mut value=run.load("inference-scopes.json")?.unwrap_or_else(||json!({"kind":"hrns_inference_scopes_v1","ledger_id":ledger,"scopes":[]}));
        if value.as_object().is_none_or(|v|v.len()!=3) || value["kind"]!="hrns_inference_scopes_v1"
            || value["ledger_id"]!=ledger || value["scopes"].as_array().is_none_or(|v|v.len()>128) {bail!("invalid inference scope registry");}
        let mut ids=std::collections::HashSet::new();let mut openings=std::collections::HashSet::new();let mut changed=false;
        for row in value["scopes"].as_array_mut().unwrap() {
            let opening=row.get("opening_id");
            if row.as_object().is_none_or(|v|v.len()!=8+usize::from(opening.is_some()))
                || opening.is_some_and(|id|!hex(id) || !openings.insert(id.as_str().unwrap().to_owned()))
                || !hex(&row["scope_id"])
                || !ids.insert(row["scope_id"].as_str().unwrap().to_owned())
                || !matches!(row["state"].as_str(),Some("open"|"closing"|"closed"|"unknown"))
                || row["max_requests"].as_u64().is_none_or(|n|!(1..=1000).contains(&n))
                || row["max_tokens"].as_u64().is_none_or(|n|!(1..=100_000_000).contains(&n))
                || row["requests"].as_u64().is_none_or(|n|n>row["max_requests"].as_u64().unwrap_or(0))
                || row["tokens"].as_u64().is_none() || row["deadline"].as_u64().is_none()
                || row["in_flight"].as_u64().is_none_or(|n|n>row["requests"].as_u64().unwrap_or(0))
                || row["state"]=="closed" && row["in_flight"]!=0
                || row["state"]!="unknown" && row["tokens"].as_u64().unwrap_or(u64::MAX)>row["max_tokens"].as_u64().unwrap_or(0) {bail!("invalid inference scope entry");}
            // Tickets cannot survive an owner restart. Keep their reservations.
            if row["in_flight"]!=0 && row["state"]!="unknown" {row["state"]=json!("unknown");changed=true;}
        }
        if changed {run.save("inference-scopes.json",&value)?;}
        Ok(Self{value})
    }
    pub fn uncertain(&self)->bool {self.value["scopes"].as_array().unwrap().iter().any(|r|r["state"]=="unknown")}
    fn save(&self,run:&Store)->Result<()> {run.save("inference-scopes.json",&self.value)}
    fn index(&self,id:&str)->Result<usize> {self.value["scopes"].as_array().unwrap().iter().position(|r|r["scope_id"]==id).context("unknown inference scope")}
    pub fn control(&mut self,run:&Store,policy:&Value,usage:&Value,request:&Value)->Result<Option<Value>> {
        let Some(command)=request["hrns_control"].as_str().filter(|c|matches!(*c,"scope_open"|"scope_status"|"scope_close"|"scope_lookup")) else {return Ok(None)};
        if policy.get("input_token_bound").is_none() || super::super::messages::selected(policy) || super::super::portable::selected(policy) {
            bail!("inference scopes require registered native Responses");
        }
        if command=="scope_open" {
            let opening=request.get("opening_id");
            if request.as_object().is_none_or(|v|v.len()!=4+usize::from(opening.is_some())) || usage["halted"]==true
                || opening.is_some_and(|id|!hex(id) || self.value["scopes"].as_array().unwrap().iter().any(|r|r.get("opening_id")==Some(id))) {
                bail!("scope grant or opening identity unavailable");
            }
            let requests=request["max_requests"].as_u64().context("scope requests missing")?;
            let tokens=request["max_tokens"].as_u64().context("scope tokens missing")?;
            let deadline=request["deadline"].as_u64().context("scope deadline missing")?;
            if requests==0 || requests>policy["max_requests"].as_u64().unwrap_or(0).saturating_sub(usage["requests"].as_u64().unwrap_or(u64::MAX))
                || tokens==0 || tokens>policy["max_tokens"].as_u64().unwrap_or(0).saturating_sub(usage["tokens"].as_u64().unwrap_or(u64::MAX))
                || deadline<=now()? || deadline>now()?.saturating_add(3600) || self.value["scopes"].as_array().unwrap().len()>=128 {bail!("scope outside remaining parent grant");}
            let mut random=[0u8;32];aws_lc_rs::rand::fill(&mut random)?;
            let id:String=random.iter().map(|b|format!("{b:02x}")).collect();
            if self.index(&id).is_ok() {bail!("scope identity collision");}
            let mut row=json!({"scope_id":id,"state":"open","max_requests":requests,"max_tokens":tokens,"deadline":deadline,"requests":0,"tokens":0,"in_flight":0});
            if let Some(opening)=opening {row["opening_id"]=opening.clone();}
            self.value["scopes"].as_array_mut().unwrap().push(row);
            if let Err(error)=self.save(run) {self.value["scopes"].as_array_mut().unwrap().pop();return Err(error);}
            return Ok(Some(json!({"hrns_control":"scope_open","ledger_id":self.value["ledger_id"],"scope":self.value["scopes"].as_array().unwrap().last()})));
        }
        if request.as_object().is_none_or(|v|v.len()!=3) || request["ledger_id"]!=self.value["ledger_id"] {bail!("scope ledger mismatch");}
        if command=="scope_lookup" {
            if !hex(&request["opening_id"]) {bail!("invalid scope opening identity");}
            let row=self.value["scopes"].as_array().unwrap().iter().find(|r|r.get("opening_id")==Some(&request["opening_id"]));
            return Ok(Some(json!({"hrns_control":command,"ledger_id":self.value["ledger_id"],"opening_id":request["opening_id"],
                "found":row.is_some(),"scope":row,"usage_complete":row.is_some_and(|r|r["state"]=="closed"),
                "global_halted":usage["halted"]==true,"task_acceptance":"not_assessed"})));
        }
        let index=self.index(request["scope_id"].as_str().context("scope identity missing")?)?;
        if command=="scope_close" {
            let before=self.value["scopes"][index].clone();
            let row=&mut self.value["scopes"][index];
            if row["state"]=="open" {
                row["state"]=json!(if usage["halted"]==true {"unknown"} else if row["in_flight"]!=0 {"closing"} else {"closed"});
                if let Err(error)=self.save(run) {self.value["scopes"][index]=before;return Err(error);}
            }
        }
        let row=&self.value["scopes"][index];
        Ok(Some(json!({"hrns_control":command,"ledger_id":self.value["ledger_id"],"scope":row,
            "usage_complete":row["state"]=="closed","global_halted":usage["halted"]==true,"task_acceptance":"not_assessed"})))
    }
    pub fn preflight(&self,request:&Value,reservation:u64)->Result<String> {
        if request.as_object().is_none_or(|v|v.len()!=2) || request["ledger_id"]!=self.value["ledger_id"] {bail!("scope ledger mismatch");}
        let id=request["scope_id"].as_str().context("scope identity missing")?;let row=&self.value["scopes"][self.index(id)?];
        if row["state"]!="open" || row["deadline"].as_u64().unwrap()<=now()?
            || row["requests"].as_u64().unwrap()>=row["max_requests"].as_u64().unwrap()
            || row["tokens"].as_u64().unwrap().checked_add(reservation).is_none_or(|n|n>row["max_tokens"].as_u64().unwrap()) {bail!("scope closed, expired, unknown or exhausted");}
        Ok(id.to_owned())
    }
    pub fn reserve(&mut self,run:&Store,id:&str,estimate:u64,request_number:u64)->Result<()> {
        let index=self.index(id)?;let row=&mut self.value["scopes"][index];
        row["requests"]=json!(row["requests"].as_u64().unwrap()+1);
        row["tokens"]=json!(row["tokens"].as_u64().unwrap().checked_add(estimate).context("scope token overflow")?);
        row["in_flight"]=json!(row["in_flight"].as_u64().unwrap()+1);self.save(run)?;
        run.save(&format!("scope-reservation-{request_number}.json"),&json!({"ledger_id":self.value["ledger_id"],"scope_id":id,"request_number":request_number,"reservation_tokens":estimate}))
    }
    pub fn settle(&mut self,run:&Store,id:&str,estimate:u64,observed:Option<u64>,result:&Result<Value>)->Result<bool> {
        let index=self.index(id)?;let before=self.value["scopes"][index].clone();let row=&mut self.value["scopes"][index];
        let total=result.as_ref().ok().filter(|v|v["status"]=="completed" && v["output"].is_array() && v.get("error").is_none_or(Value::is_null))
            .and_then(|v|v.pointer("/usage/total_tokens")).and_then(Value::as_u64);
        row["in_flight"]=json!(row["in_flight"].as_u64().context("scope pending count")?.checked_sub(1).context("scope ticket missing")?);
        if let Some(actual)=total {row["tokens"]=json!(row["tokens"].as_u64().unwrap().checked_sub(estimate).and_then(|n|n.checked_add(actual)).context("scope token overflow")?);}
        else {
            row["tokens"]=json!(row["tokens"].as_u64().unwrap().checked_sub(estimate).and_then(|n|n.checked_add(estimate.max(observed.unwrap_or(0)))).context("scope exposure overflow")?);
            row["state"]=json!("unknown");
        }
        if row["state"]=="closing" && row["in_flight"]==0 {row["state"]=json!("closed");}
        let unknown=row["state"]=="unknown";
        if let Err(error)=self.save(run) {self.value["scopes"][index]=before;return Err(error);}
        Ok(unknown)
    }
}
