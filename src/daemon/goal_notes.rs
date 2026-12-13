//! Bounded parent information for an existing goal; never changes authority/grants.
use super::*;
fn notes(job:&Value)->&[Value] {job["goal_notes"].as_array().map(Vec::as_slice).unwrap_or(&[])}
fn delivered(job:&Value)->u64 {job["goal_notes_delivered"].as_u64().unwrap_or(0)}
fn valid_note(note:&Value)->bool {
    note.as_object().is_some_and(|o|o.len()==2) && note["id"].as_str().is_some_and(id)
        && note["text"].as_str().is_some_and(|s|!s.trim().is_empty() && s.len()<=1024)
}
pub(super) fn validate(job:&Value)->Result<()> {
    if job.get("goal_notes").is_none() {
        if job.get("goal_notes_delivered").is_some() || job.get("goal_note_input").is_some() {bail!("goal note cursor without notes");}
        return Ok(());
    }
    let list=job["goal_notes"].as_array().context("goal notes must be an array")?;
    if job.get("goal").is_none() || list.is_empty() || list.len()>64 || job["goal_notes_delivered"].as_u64().is_none_or(|n|n>list.len() as u64) {bail!("goal notes outside bounds");}
    let mut ids=std::collections::BTreeSet::new();
    for note in list {if !valid_note(note) || !ids.insert(note["id"].as_str().unwrap()) {bail!("invalid or duplicate goal note");}}
    if let Some(input)=job.get("goal_note_input") {
        let index=input["index"].as_u64().context("goal note input index missing")?;
        if input.as_object().is_none_or(|o|o.len()!=2) || index!=delivered(job)+1
            || list.get((index-1) as usize)!=Some(&input["note"]) {bail!("goal note dispatch differs from pending input");}
    }
    Ok(())
}
pub(super) fn post(job:&mut Value,note:&Value,timestamp:u64)->Result<Value> {
    if job.get("goal").is_none() || !valid_note(note) {bail!("bounded id/text note for a goal required");}
    validate(job)?;
    if let Some((index,prior))=notes(job).iter().enumerate().find(|(_,v)|v["id"]==note["id"]) {
        if prior!=note {bail!("goal note id already has different content");}
        return Ok(json!({"id":note["id"],"duplicate":true,"delivered":(index as u64)<delivered(job)}));
    }
    if !matches!(job["status"].as_str(),Some("queued"|"running")) || job.get("cancel_requested_at").is_some()
        || !matches!(job["goal_progress"]["status"].as_str(),Some("active"|"waiting")) {bail!("goal does not accept new information");}
    if notes(job).len()>=64 {bail!("goal note count exhausted");}
    if job.get("goal_notes").is_none() {job["goal_notes"]=json!([]);job["goal_notes_delivered"]=json!(0);}
    job["goal_notes"].as_array_mut().unwrap().push(note.clone());
    if job["status"]=="queued" && job["goal_progress"]["iterations"].as_u64().unwrap_or(0)>0 {
        job["not_before"]=json!(timestamp);job["goal_progress"]["status"]=json!("active");
        job["goal_progress"]["reason"]=json!("Additional parent information is pending.");
    }
    Ok(json!({"id":note["id"],"duplicate":false,"delivered":false}))
}
pub(super) fn claim(job:&mut Value)->Result<()> {
    validate(job)?;job.as_object_mut().unwrap().remove("goal_note_input");
    if job["goal_progress"]["iterations"].as_u64().unwrap_or(0)>0
        && let Some(note)=notes(job).get(delivered(job) as usize).cloned() {
        job["goal_note_input"]=json!({"index":delivered(job)+1,"note":note});
    }
    Ok(())
}
pub(super) fn prompt(job:&Value)->Result<Option<String>> {
    validate(job)?;
    Ok(job.get("goal_note_input").map(|v|format!("Additional parent information for the existing goal ({}):\n{}",v["note"]["id"].as_str().unwrap(),v["note"]["text"].as_str().unwrap())))
}
pub(super) fn acknowledge(job:&mut Value)->Result<()> {
    validate(job)?;
    if let Some(input)=job.get("goal_note_input") {job["goal_notes_delivered"]=input["index"].clone();}
    job.as_object_mut().unwrap().remove("goal_note_input");Ok(())
}
pub(super) fn pending(job:&Value)->bool {delivered(job)<notes(job).len() as u64}
pub(super) fn redact(job:&mut Value) {
    if let Some(list)=job["goal_notes"].as_array_mut() {for note in list {note.as_object_mut().unwrap().remove("text");}}
    if let Some(input)=job.get_mut("goal_note_input")&& let Some(note)=input["note"].as_object_mut() {note.remove("text");}
}

#[cfg(test)]
mod tests {
    use super::*;
    fn job()->Value {json!({"goal":{},"prompt":"Original objective","status":"queued",
        "goal_progress":{"status":"waiting","iterations":1},"not_before":999999})}
    #[test]
    fn waiting_wakes_and_duplicates_do_not_change_dispatch_or_receipt_binding() {
        let mut j=job();let note=json!({"id":"fact-1","text":"New evidence"});
        post(&mut j,&note,42).unwrap();assert_eq!(j["not_before"],42);
        assert_eq!(j["prompt"],"Original objective");claim(&mut j).unwrap();
        let binding=goal_receipt::binding(&j).unwrap();let dispatch=j["goal_note_input"].clone();
        j["status"]=json!("running");post(&mut j,&json!({"id":"fact-2","text":"Another fact"}),43).unwrap();
        assert_eq!(goal_receipt::binding(&j).unwrap(),binding);assert_eq!(j["goal_note_input"],dispatch);
        assert_eq!(post(&mut j,&note,44).unwrap()["duplicate"],true);
        let before=j.clone();assert!(post(&mut j,&json!({"id":"fact-1","text":"Changed"}),45).is_err());assert_eq!(j,before);
        acknowledge(&mut j).unwrap();assert!(pending(&j));claim(&mut j).unwrap();
        assert_eq!(j["goal_note_input"]["note"]["id"],"fact-2");acknowledge(&mut j).unwrap();assert!(!pending(&j));
        j["status"]=json!("returned");assert_eq!(post(&mut j,&note,46).unwrap()["delivered"],true);
        assert!(post(&mut j,&json!({"id":"fact-3","text":"Late"}),46).is_err());
    }
    #[test]
    fn bounds_and_malformed_cursors_are_rejected_without_acceptance() {
        let mut j=job();assert!(post(&mut j,&json!({"id":"x","text":" "}),0).is_err());
        assert!(post(&mut j,&json!({"id":"x","text":"a".repeat(1025)}),0).is_err());
        for i in 0..64 {post(&mut j,&json!({"id":format!("n-{i}"),"text":"a".repeat(1024)}),0).unwrap();}
        assert!(post(&mut j,&json!({"id":"overflow","text":"x"}),0).is_err());
        j["goal_notes_delivered"]=json!(65);assert!(validate(&j).is_err());
        j["goal_notes_delivered"]=json!(0);j["goal_note_input"]=json!({"index":0,"note":{}});assert!(validate(&j).is_err());
        j.as_object_mut().unwrap().remove("goal");assert!(validate(&j).is_err());
    }
}
