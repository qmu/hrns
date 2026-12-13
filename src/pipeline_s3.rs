//! Deterministic pipeline effect: exactly one conditional-create dispatch per
//! private invocation binding. Recovery observes; it never replays a PUT.
use super::*;

impl Broker {
    pub(crate) fn journal_identity(&self) -> &str {self.record["journal_id"].as_str().unwrap()}

    pub(crate) fn pipeline_s3_effect(&mut self, workspace: &Workspace, mode: &str,
        report_path: &str, step_id: &str, check_owner: &dyn Fn() -> Result<()>) -> Result<Value> {
        if !matches!(mode,"create"|"read_back") || workspace.read_only || !workspace.allow_exec {
            bail!("native pipeline effect capability unavailable");
        }
        check_owner()?;
        let report=parse(&workspace.confined.read_bytes(report_path,workspace.file_limit.min(1024*1024))?)?;
        if report["kind"]!="native_pipeline_v1" || report["action_journal_id"]!=self.record["journal_id"]
            || report["run"].as_str().is_none_or(|run|format!("{run}/report.json")!=report_path) {
            bail!("pipeline report or action journal identity mismatch");
        }
        let specification=report["specification"]["document"]["steps"].as_array().context("pipeline steps missing")?;
        let rows=report["steps"].as_array().context("pipeline rows missing")?;
        if specification.len()!=rows.len() || specification.len()>16
            || specification.iter().filter(|step|step["id"]==step_id).count()!=1 {
            bail!("invalid native pipeline step binding");
        }
        let index=specification.iter().position(|step|step["id"]==step_id).context("pipeline step missing")?;
        let step=&specification[index];let row=&rows[index];
        let effect=&step["native_effect"];
        fields(effect,&["kind","action","url","input"])?;
        if effect["kind"]!="s3_create" || row["id"]!=step_id || !crate::storage::valid_name(step_id)
            || step_id.is_empty() || step_id.len()>48
            || ["outputs","plugins","external_effects"].iter().any(|key|
                !step[*key].is_null() && !step[*key].as_array().is_some_and(Vec::is_empty))
            || ["model","image","remote"].iter().any(|key|!step[*key].is_null())
            || step["exec"]==true {
            bail!("native S3 step requires one input, no child/exec/output effects");
        }
        let inputs=step["inputs"].as_array().filter(|rows|rows.len()==1).context("native S3 input required")?;
        let actual=row["inputs"].as_array().filter(|rows|rows.len()==1).context("native S3 input receipt missing")?;
        if inputs[0]["to"]!=effect["input"] || actual[0]["to"]!=effect["input"] {bail!("native S3 input binding differs");}
        if inputs[0]["step"].is_null() && actual[0]["from"]!=inputs[0]["from"] {bail!("native S3 source path differs");}
        let path=actual[0]["from"].as_str().context("native S3 input path missing")?;
        let (_,hash)=workspace.confined.sha256_receipt(path,workspace.file_limit,workspace.cancelled)?;
        if actual[0]["sha256"]!=hash {bail!("native S3 input changed");}
        let invocation=format!("{:x}",Sha256::digest(format!("{}:{step_id}:native-s3-create-v1",report["run"].as_str().unwrap()).as_bytes()));
        if row["invocation_id"]!=invocation {bail!("native pipeline invocation identity differs");}
        let scope=json!({"kind":"native_pipeline_effect_v1","task_id":step_id,"invocation_id":invocation});
        let intents=self.record["write_intents"].as_array().into_iter().flatten()
            .filter(|intent|intent["delegation"]==scope).collect::<Vec<_>>();
        if intents.len()>1 {bail!("ambiguous native S3 invocation; no replay");}
        let operation=intents.first().map(|intent|format!("{}:{}",self.journal_identity(),intent["sequence"]));
        if mode=="create" && operation.is_some() {
            return Ok(json!({"state":"already_issued","operation_id":operation,"verified":false,"automatic_replay":false}));
        }
        if mode=="read_back" && operation.is_none() {
            return Ok(json!({"state":"unavailable","verified":false,"automatic_replay":false}));
        }
        if mode=="create" && row["status"]!="running" {bail!("native create requires a saved running step");}
        let request=if mode=="create" {
            json!({"operation":"s3_create","action":effect["action"],"url":effect["url"],"method":"PUT",
                "body_file":path,"expected_body_sha256":hash})
        } else {
            json!({"operation":"s3_read_back","action":effect["action"],"url":effect["url"],
                "expected_sha256":hash,"expected_operation":operation})
        };
        let value=self.with_scope(scope,|broker|broker.execute(workspace,
            &["hrns-broker".into(),serde_json::to_string(&request)?],workspace.timeout_secs,65536,check_owner))?;
        check_owner()?;
        if value["exit_code"]!=0 || value["truncated"]!=false {
            return Ok(json!({"state":if value["outcome_unknown"]==false && value["action_receipt"].is_null() {"not_sent"} else {"unknown"},"verified":false,"error":value["stderr"],
                "action_receipt":value["action_receipt"],"automatic_replay":false}));
        }
        let result=parse(value["stdout"].as_str().context("native S3 response missing")?.as_bytes())?;
        if mode=="create" {
            return Ok(json!({"verified":false,"state":if result["status"]==200 {"created"} else {"conflict"},
                "status":result["status"],"operation_id":value["action_receipt"]["last_operation"],
                "action_receipt":value["action_receipt"],"automatic_replay":false}));
        }
        Ok(json!({"state":result["state"],"verified":result["verified"],"observation":result["observation"],
            "operation_id":operation,"action_receipt":value["action_receipt"],"automatic_replay":false}))
    }
}
