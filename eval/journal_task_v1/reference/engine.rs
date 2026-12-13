use std::collections::BTreeMap;
use super::parser::Command;
fn apply(state:&mut BTreeMap<String,i64>,op:&Command)->Result<(),()> {
    match op {
        Command::Put(k,v)=>{state.insert(k.clone(),*v);},
        Command::Add(k,v)=>{let next=(*state.get(k).ok_or(())?).checked_add(*v).ok_or(())?;state.insert(k.clone(),next);},
        Command::Delete(k)=>{state.remove(k).ok_or(())?;},
        Command::Rename(a,b)=>{
            if a==b || state.contains_key(b) {return Err(());}
            let value=state.remove(a).ok_or(())?;state.insert(b.clone(),value);
        },
        _=>return Err(()),
    }
    Ok(())
}
pub fn execute(commands:Vec<Command>)->Result<String,()> {
    let mut state=BTreeMap::new();
    let mut committed:BTreeMap<String,Vec<Command>>=BTreeMap::new();
    let mut pending:Option<(String,Vec<Command>)>=None;
    let mut output=Vec::new();
    for cmd in commands {
        match cmd {
            Command::Begin(id)=>{if pending.is_some(){return Err(());} pending=Some((id,Vec::new()));},
            Command::Commit(id)=>{
                let (active,ops)=pending.take().ok_or(())?;if active!=id {return Err(());}
                if let Some(prior)=committed.get(&id) {if prior!=&ops {return Err(());} continue;}
                let mut staged=state.clone();for op in &ops {apply(&mut staged,op)?;}
                state=staged;committed.insert(id,ops);
            },
            Command::Abort(id)=>{let (active,_discarded)=pending.take().ok_or(())?;if active!=id {return Err(());}},
            Command::Get(k)=>{
                if pending.is_some(){return Err(());}
                output.push(format!("{}={}",k,state.get(&k).map(i64::to_string).unwrap_or("MISSING".into())));
            },
            Command::Dump=>{
                if pending.is_some(){return Err(());}
                let text=state.iter().map(|(k,v)|format!("{k}={v}")).collect::<Vec<_>>().join(",");
                output.push(if text.is_empty(){"-".into()}else{text});
            },
            op=>pending.as_mut().ok_or(())?.1.push(op),
        }
    }
    if pending.is_some(){return Err(());}
    Ok(output.join("\n"))
}
