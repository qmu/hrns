//! Recording pipeline and harness reports and intents on a job.
use super::*;

pub(crate) fn record_repair_plan(queue_path:&Path,root:&Path,key:&str,session:&str,epoch:&str,
    plan:&Value,fence:Option<&LeaseFence>) -> Result<()> {
    if !repair_plan(plan) {bail!("invalid repair plan receipt");}
    let path=plan["path"].as_str().unwrap();
    let bytes=Confined::open(root)?.read_bytes(path,32768)?;
    if format!("{:x}",Sha256::digest(&bytes))!=plan["sha256"] {
        bail!("repair plan bytes changed before recording");
    }
    let document=parse(&bytes)?;
    if !document["steps"].is_array() || !document["id"].is_string() {
        bail!("repair plan is not a pipeline specification");
    }
    let workspace=Confined::open(root)?;
    let mut recorded=plan.clone();
    for (field,digest,kind) in [("pipeline_report","pipeline_report_sha256","native_pipeline_v1"),
        ("harness_report","harness_report_sha256","native_harness_training_v1")] {
        let report_path=plan[field].as_str().unwrap();
        let report_bytes=workspace.read_bytes(report_path,LIMIT)?;
        let report=parse(&report_bytes)?;
        if report["kind"]!=kind || report["run"].as_str()
            .is_none_or(|run|format!("{run}/report.json")!=report_path) {
            bail!("repair source report identity differs");
        }
        recorded[digest]=json!(format!("{:x}",Sha256::digest(&report_bytes)));
    }
    Queue::open(queue_path)?.update_with_guard(fence,|state| {
        if state["root"]!=json!(root) {bail!("queue workspace binding differs");}
        let generation=state["owner_generation"].as_u64().unwrap_or(0);
        let job=state["jobs"].as_array_mut().unwrap().iter_mut().find(|job|job["id"]==key)
            .context("repair job missing")?;
        if !owned(job,epoch,generation) || job["session"]!=session {bail!("repair queue owner differs");}
        for (field,report) in [("pipeline_reports",&plan["pipeline_report"]),("harness_reports",&plan["harness_report"])] {
            if !job[field].as_array().is_some_and(|paths|paths.contains(report)) {
                bail!("repair plan report is not linked to this job");
            }
        }
        if job.get("repair_plans").is_none() {job["repair_plans"]=json!([]);}
        let plans=job["repair_plans"].as_array_mut().context("invalid repair plan list")?;
        if let Some(previous)=plans.iter().find(|row|row["path"]==plan["path"]) {
            if previous!=&recorded {bail!("repair plan path already recorded with different bytes");}
        } else {
            if plans.len()>=16 {bail!("repair plan limit reached");}
            plans.push(recorded.clone());
        }
        Ok(())
    })
}
pub(crate) fn record_pipeline(queue_path:&Path,root:&Path,key:&str,session:&str,epoch:&str,
    report:&str,fence:Option<&LeaseFence>) -> Result<()> {
    record_report(queue_path,root,key,session,epoch,report,("native_pipeline_v1","pipeline_reports",fence))
}
pub(crate) fn record_pipeline_intent(queue_path:&Path,root:&Path,key:&str,session:&str,epoch:&str,
    report:&str,fence:Option<&LeaseFence>) -> Result<()> {
    record_intent(queue_path,root,key,session,epoch,report,("pipeline_intents",false,fence))
}
pub(crate) fn record_harness_intent(queue_path:&Path,root:&Path,key:&str,session:&str,epoch:&str,
    report:&str,fence:Option<&LeaseFence>) -> Result<()> {
    record_intent(queue_path,root,key,session,epoch,report,("harness_intents",true,fence))
}
pub(super) fn record_intent(queue_path:&Path,root:&Path,key:&str,session:&str,epoch:&str,report:&str,
    (field,harness,fence):(&str,bool,Option<&LeaseFence>)) -> Result<()> {
    let leaf=report.trim_end_matches("/report.json").rsplit('/').next().unwrap_or("");
    if !pipeline_report_path(report) ||
        !(if harness {leaf.starts_with(&format!("{session}-"))}
          else {leaf.contains(&format!("-{session}-"))}) {
        bail!("invalid run intent path");
    }
    Queue::open(queue_path)?.update_with_guard(fence,|state| {
        if state["root"]!=json!(root) {bail!("queue workspace binding differs");}
        let generation=state["owner_generation"].as_u64().unwrap_or(0);
        let job=state["jobs"].as_array_mut().unwrap().iter_mut().find(|job|job["id"]==key).context("pipeline job missing")?;
        if !owned(job,epoch,generation) || job["session"]!=session {
            bail!("pipeline queue owner differs");
        }
        if job.get(field).is_none() {job[field]=json!([]);}
        let intents=job[field].as_array_mut().context("invalid run intent list")?;
        if !intents.iter().any(|path|path==report) {
            if intents.len()>=16 {bail!("run intent limit reached");}
            intents.push(json!(report));
        }
        Ok(())
    })
}
pub(crate) fn record_harness(queue_path:&Path,root:&Path,key:&str,session:&str,epoch:&str,
    report:&str,fence:Option<&LeaseFence>) -> Result<()> {
    record_report(queue_path,root,key,session,epoch,report,("native_harness_training_v1","harness_reports",fence))
}
pub(super) fn record_report(queue_path:&Path,root:&Path,key:&str,session:&str,epoch:&str,report:&str,
    (kind,field,fence):(&str,&str,Option<&LeaseFence>)) -> Result<()> {
    if !pipeline_report_path(report) {bail!("invalid pipeline report path");}
    let value=parse(Confined::open(root)?.read(report,LIMIT)?.as_bytes())?;
    if value["kind"]!=kind || value["run"].as_str().is_none_or(|run|format!("{run}/report.json")!=report) {
        bail!("pipeline report identity differs");
    }
    Queue::open(queue_path)?.update_with_guard(fence,|state| {
        if state["root"]!=json!(root) {bail!("queue workspace binding differs");}
        let generation=state["owner_generation"].as_u64().unwrap_or(0);
        let job=state["jobs"].as_array_mut().unwrap().iter_mut().find(|job|job["id"]==key).context("pipeline job missing")?;
        if !owned(job,epoch,generation) || job["session"]!=session {
            bail!("pipeline queue owner differs");
        }
        if job.get(field).is_none() {job[field]=json!([]);}
        let reports=job[field].as_array_mut().context("invalid pipeline report list")?;
        if !reports.iter().any(|path|path==report) {
            if reports.len()>=16 {bail!("pipeline job report limit reached");}
            reports.push(json!(report));
        }
        Ok(())
    })
}
pub(super) fn reconcile_intents(job:&mut Value, workspace:&Confined, intent_field:&str, report_field:&str, kind:&str) -> Result<()> {
    let intents=job[intent_field].as_array().cloned().unwrap_or_default();
    for intent in intents {
        let path=intent.as_str().context("invalid run intent")?;
        let content=match workspace.read(path,LIMIT) {
            Ok(content)=>content,
            Err(error) if error.downcast_ref::<std::io::Error>().is_some_and(|e|e.kind()==std::io::ErrorKind::NotFound)=>continue,
            Err(error)=>return Err(error),
        };
        let report=parse(content.as_bytes())?;
        if report["kind"]!=kind || report["run"].as_str().is_none_or(|run|format!("{run}/report.json")!=path) {
            bail!("run intent report identity differs");
        }
        if job.get(report_field).is_none() {job[report_field]=json!([]);}
        let reports=job[report_field].as_array_mut().context("invalid run report list")?;
        if !reports.iter().any(|existing|existing==path) {
            if reports.len()>=16 {bail!("run job report limit reached");}
            reports.push(intent);
        }
    }
    Ok(())
}
