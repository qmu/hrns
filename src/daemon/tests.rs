use super::*;

/// True, after printing why, when this host cannot build the native task boundary.
/// The note goes to stderr directly so that libtest's output capture does not hide it.
fn skip_without_task_boundary()->bool {
    let Some(reason)=crate::task_sandbox::test_boundary_unavailable() else {return false};
    use std::io::Write as _;
    let test=std::thread::current().name().unwrap_or("test").to_owned();
    let _=writeln!(std::io::stderr(),"skipped {test}: this host cannot build the native task boundary ({reason})");
    true
}
#[test]
fn queue_shape_limits_refuse_before_replacing_readable_state() {
    let directory=crate::supervisor::scoped::Directory::new().unwrap();
    let queue=Queue::open(&directory.0.join("queue")).unwrap();let original=queue.load().unwrap();
    for size in [5000,40000] {
        let mut state=original.clone();state["padding"]=json!(vec![false;size]);
        assert!(queue.save(&state).is_err());assert_eq!(queue.load().unwrap(),original);
    }
}

#[test]
fn full_queue_byte_limit_round_trips_and_refuses_oversize_without_change() {
    let directory=crate::supervisor::scoped::Directory::new().unwrap();
    let queue=Queue::open(&directory.0.join("queue")).unwrap();
    let mut state=json!({"version":1,"root":null,"jobs":[],"padding":""});
    let overhead=serde_json::to_vec(&state).unwrap().len();
    state["padding"]=json!("x".repeat(LIMIT-overhead));
    assert_eq!(serde_json::to_vec(&state).unwrap().len(),LIMIT);
    queue.save(&state).unwrap();
    assert_eq!(queue.load().unwrap(),state);
    let before=std::fs::read(queue.root.join(".hrns/queue.record")).unwrap();
    state["padding"]=json!("x".repeat(LIMIT-overhead+1));
    assert!(queue.save(&state).is_err());
    assert_eq!(std::fs::read(queue.root.join(".hrns/queue.record")).unwrap(),before);
}

#[test]
fn owner_status_requires_current_coordinator_generation() {
    let directory=crate::supervisor::scoped::Directory::new().unwrap();
    let queue=Queue::open(&directory.0.join("queue")).unwrap();
    let lock=queue.lock("daemon.lock").unwrap();lock.lock().unwrap();
    queue.update(|state| {state["workspace_id"]=json!("workspace");
        state["owner_generation"]=json!(1);Ok(())}).unwrap();
    assert!(!queue.owner_active().unwrap());
    assert!(!queue.lease_active(&queue.load().unwrap()).unwrap());
    let coordinator=Coordinator::open(&queue.root).unwrap();
    let grant=coordinator.acquire("workspace","node",OWNER_LEASE_MS).unwrap();
    assert!(queue.owner_active().unwrap());
    assert!(queue.lease_active(&queue.load().unwrap()).unwrap());
    coordinator.release("workspace","node",1,grant["token"].as_str().unwrap()).unwrap();
    assert!(!queue.owner_active().unwrap());
    assert!(!queue.lease_active(&queue.load().unwrap()).unwrap());
}
#[test]
fn guarded_queue_update_serializes_grant_changes_with_publication() {
    let directory=crate::supervisor::scoped::Directory::new().unwrap();
    let queue=Queue::open(&directory.0.join("queue")).unwrap();
    let coordinator=Coordinator::open(&queue.root).unwrap();
    let grant=coordinator.acquire("workspace","node",OWNER_LEASE_MS).unwrap();
    let token=grant["token"].as_str().unwrap();
    let fence=LeaseFence::new(&queue.root,"workspace","node",1,token,None);
    let competing=std::fs::OpenOptions::new().read(true).write(true)
        .open(queue.root.join(".hrns/lease-workspace.lock")).unwrap();
    queue.update_with_guard(Some(&fence),|state| {
        state["policy_state"]=json!({"changed":true});
        assert!(matches!(competing.try_lock(),Err(std::fs::TryLockError::WouldBlock)));
        Ok(())
    }).unwrap();
    assert_eq!(queue.load().unwrap()["policy_state"],json!({"changed":true}));
    competing.try_lock().unwrap();
    drop(competing);
    coordinator.release("workspace","node",1,token).unwrap();
    let before=queue.load().unwrap();
    let result=queue.update_with_guard(Some(&fence),|state| {
        state["policy_state"]=json!({"stale":true});
        Ok(())
    });
    assert!(result.is_err());
    assert_eq!(queue.load().unwrap(),before);
}
#[test]
fn queue_workspace_identity_is_stable_and_does_not_replace_path_binding() {
    let directory=crate::supervisor::scoped::Directory::new().unwrap();
    let root=directory.0.join("workspace");fs::create_dir(&root).unwrap();
    let other=directory.0.join("other");fs::create_dir(&other).unwrap();
    let path=directory.0.join("queue");
    let legacy=Queue::open(&path).unwrap();
    legacy.save(&json!({"version":1,"root":root.canonicalize().unwrap(),"jobs":[]})).unwrap();
    let queue=WebQueue::open(&path,&root,Some("project_one")).unwrap();
    assert_eq!(queue.load().unwrap()["workspace_id"],"project_one");
    assert!(WebQueue::open(&path,&root,Some("project_two")).err().unwrap().to_string()
        .contains("different logical workspace"));
    assert!(WebQueue::open(&path,&other,Some("project_one")).err().unwrap().to_string()
        .contains("different workspace"));
    assert_eq!(WebQueue::open(&path,&root,Some("project_one")).unwrap().load().unwrap()["workspace_id"],"project_one");
}
#[test]
fn explicit_node_workspace_binding_is_stable_and_bounded() {
    let directory=crate::supervisor::scoped::Directory::new().unwrap();
    let root=directory.0.join("workspace");fs::create_dir(&root).unwrap();
    let other=directory.0.join("other");fs::create_dir(&other).unwrap();
    let queue=Queue::open(&directory.0.join("queue")).unwrap();
    let mut state=queue.load().unwrap();
    state["workspace_id"]=json!("project_one");
    record_node_binding(&mut state,"node_a",&root).unwrap();
    queue.save(&state).unwrap();
    let saved=queue.load().unwrap();
    assert_eq!(saved["node_bindings"]["node_a"],json!(root));
    assert!(check_node_binding(&saved,"node_a",&root).is_ok());
    assert!(check_node_binding(&saved,"node_a",&other).err().unwrap().to_string()
        .contains("binding differs"));
    let mut changed=saved.clone();
    assert!(record_node_binding(&mut changed,"node_a",&other).is_err());
    assert_eq!(changed,saved);
    for invalid in [json!({"node_a":"relative/path"}),json!({"../node":root}),
        json!({"node_a":7})] {
        let mut corrupt=saved.clone();corrupt["node_bindings"]=invalid;
        queue.save(&corrupt).unwrap();
        assert!(queue.load().is_err());
    }
}
#[test]
fn typed_tui_jobs_keep_the_verified_parent_policy() {
    let directory=crate::supervisor::scoped::Directory::new().unwrap();
    let root=directory.0.join("workspace");fs::create_dir(&root).unwrap();
    let queue=WebQueue::open(&directory.0.join("queue"),&root,None).unwrap();
    let confined=crate::confined::Confined::open(&root).unwrap();
    let owner=crate::storage::Storage::open(&root).unwrap();
    let mut args=Args::parse_from(std::iter::empty()).unwrap().unwrap();
    args.root=root.clone();args.preset="full".into();
    let config=Config::load(&args).unwrap();
    let parent_policy="a".repeat(64);
    assert_ne!(policy_identity(&args,&config).unwrap(),parent_policy);
    let daemon_lock=queue.queue.lock("daemon.lock").unwrap();daemon_lock.lock().unwrap();
    let coordinator=Coordinator::open(&queue.queue.root).unwrap();
    let workspace=queue.workspace_id.clone();
    let grant=coordinator.acquire(&workspace,"node",OWNER_LEASE_MS).unwrap();
    queue.queue.update(|state| {state["recovery"]=json!({"status":"ready",
        "policy_identity":parent_policy});state["owner_generation"]=grant["generation"].clone();Ok(())}).unwrap();
    assert!(queue.enqueue_for_active_policy(&json!({"id":"wrong","prompt":"wrong"}),
        &"b".repeat(64)).is_err());
    assert!(queue.result("wrong").is_err());
    let denied=queue.enqueue_for_active_policy_checked(
        &json!({"id":"revoked","prompt":"revoked"}),&parent_policy,
        &QueuePublicationGuard {check:&||crate::bail!("coordinator grant revoked"),fence:None});
    assert!(denied.unwrap_err().to_string().contains("coordinator grant revoked"));
    assert!(queue.result("revoked").is_err());
    let calls=std::cell::Cell::new(0);
    let denied=queue.enqueue_for_active_policy_checked(
        &json!({"id":"revoked-late","prompt":"revoked"}),&parent_policy,
        &QueuePublicationGuard {check:&||{calls.set(calls.get()+1);if calls.get()==2 {
            crate::bail!("coordinator grant revoked before publication");
        }Ok(())},fence:None});
    assert!(denied.unwrap_err().to_string().contains("before publication"));
    assert_eq!(calls.get(),2);
    assert!(queue.result("revoked-late").is_err());
    let fence=LeaseFence::new(&queue.queue.root,&workspace,"node",1,
        grant["token"].as_str().unwrap(),None);
    let competing=std::fs::OpenOptions::new().read(true).write(true)
        .open(queue.queue.root.join(format!(".hrns/lease-{workspace}.lock"))).unwrap();
    let calls=std::cell::Cell::new(0);
    queue.enqueue_for_active_policy_checked(
        &json!({"id":"fenced","prompt":"fenced"}),&parent_policy,
        &QueuePublicationGuard {check:&||{calls.set(calls.get()+1);
            if calls.get()>1 {assert!(matches!(competing.try_lock(),
                Err(std::fs::TryLockError::WouldBlock)));}
            Ok(())},fence:Some(&fence)}).unwrap();
    assert!(calls.get()>=3);
    assert_eq!(queue.result("fenced").unwrap()["status"],"queued");
    assert!(queue.result("fenced").unwrap().get("not_before").is_none());
    let deadline=Instant::now()+Duration::from_millis(300);
    loop {
        match competing.try_lock() {
            Ok(()) => break,
            Err(std::fs::TryLockError::WouldBlock) if Instant::now()<deadline =>
                std::thread::sleep(Duration::from_millis(2)),
            Err(error) => panic!("coordinator lock not released after publication: {error}"),
        }
    }
    drop(competing);
    let prompt = "Review src/example.rs and @other.png";
    queue.enqueue_after_for_active_policy(&json!({"id":"delayed","prompt":prompt}),
        &parent_policy, &QueuePublicationGuard {check:&||Ok(()),fence:Some(&fence)}, Some(3)).unwrap();
    queue.enqueue_for_policy(&json!({"id":"operator","prompt":prompt}), &parent_policy).unwrap();
    let state = queue.load().unwrap();
    let jobs = state["jobs"].as_array().unwrap();
    for (id, origin) in [("delayed", "agent"), ("operator", "user")] {
        let entry = jobs.iter().find(|job| job["id"] == id).unwrap();
        assert_eq!(entry["prompt"], prompt);
        assert_eq!(entry["prompt_origin"], origin);
    }
    let delayed=queue.result("delayed").unwrap();
    assert_eq!(delayed["not_before"].as_u64().unwrap(), delayed["enqueued_at"].as_u64().unwrap() + 3);

    let pipeline=json!({"id":"p","output_prefix":"runs","steps":[
        {"id":"one","objective":"Produce out.txt","preset":"minimum","outputs":["out.txt"]}]});
    fs::write(root.join("pipeline.json"),serde_json::to_vec(&pipeline).unwrap()).unwrap();
    let sha=format!("{:x}",Sha256::digest(fs::read(root.join("pipeline.json")).unwrap()));
    let (code,_)=crate::web_pipeline::enqueue_owned_for_policy(&confined,
        &json!({"path":"pipeline.json","sha256":sha,"id":"pipeline"}),
        &args,&config,&queue,(&owner,&parent_policy),None).unwrap();
    assert_eq!(code,200);
    assert_eq!(queue.result("pipeline").unwrap()["parent_policy"],parent_policy);
    let builder=json!({"objective":"Make an emit tool","rounds":1,
        "output_prefix":"training","cases":[{"objective":"Emit out.txt",
        "outputs":[{"path":"out.txt","expected":"ok"}]}]});
    fs::write(root.join("builder.json"),serde_json::to_vec(&builder).unwrap()).unwrap();
    crate::harness_queue::enqueue_owned_for_policy(&confined,"builder.json","builder",
        &args,&config,&queue,(&owner,&parent_policy,None)).unwrap();
    assert_eq!(queue.result("builder").unwrap()["parent_policy"],parent_policy);
    crate::repair_queue::enqueue_owned(&confined,&json!({
        "pipeline_specification":"pipeline.json","repair_specification":"builder.json",
        "step":"one","plan_specification":"repaired.json","id":"repaired",
        "output_prefix":"repaired-runs"}),"repair",&args,&config,&queue,
        (&owner,&parent_policy,None)).unwrap();
    assert_eq!(queue.result("repair").unwrap()["parent_policy"],parent_policy);
    coordinator.release(&workspace,"node",1,grant["token"].as_str().unwrap()).unwrap();
    assert!(queue.enqueue_for_active_policy_checked(
        &json!({"id":"fenced-stale","prompt":"stale"}),&parent_policy,
        &QueuePublicationGuard {check:&||Ok(()),fence:Some(&fence)}).is_err());
    assert!(queue.result("fenced-stale").is_err());
}
#[test]
fn repair_followup_origin_requires_matching_recorded_plan_and_snapshot() {
    let directory=crate::supervisor::scoped::Directory::new().unwrap();
    let root=directory.0.join("workspace");
    fs::create_dir(&root).unwrap();
    let queue=WebQueue::open(&directory.0.join("queue"),&root,None).unwrap();
    let original=br#"{"id":"repaired","output_prefix":"runs","steps":[]}"#;
    fs::write(root.join("repaired.json"),original).unwrap();
    fs::create_dir(root.join("pipeline-jobs")).unwrap();
    fs::write(root.join("pipeline-jobs/follow.json"),original).unwrap();
    fs::create_dir_all(root.join("runs/failed/one")).unwrap();
    fs::write(root.join("runs/failed/one/plugin-1.lua"),b"return 1").unwrap();
    let plugin_sha=format!("{:x}",Sha256::digest(b"return 1"));
    for (path,kind) in [("runs/failed/report.json","native_pipeline_v1"),
        ("training/accepted/report.json","native_harness_training_v1")] {
        let report=root.join(path);
        fs::create_dir_all(report.parent().unwrap()).unwrap();
        let mut body=json!({"kind":kind,"run":path.trim_end_matches("/report.json")});
        if kind=="native_pipeline_v1" {
            body["stopped_at"]=json!("one");
            body["steps"]=json!([{"id":"one","plugins":[{
                "source_snapshot":"runs/failed/one/plugin-1.lua","sha256":plugin_sha}]}]);
        }
        fs::write(report,body.to_string()).unwrap();
    }
    let sha=format!("{:x}",Sha256::digest(original));
    let pipeline_sha=format!("{:x}",Sha256::digest(fs::read(root.join("runs/failed/report.json")).unwrap()));
    let harness_sha=format!("{:x}",Sha256::digest(fs::read(root.join("training/accepted/report.json")).unwrap()));
    queue.queue.update(|state| {
        state["jobs"].as_array_mut().unwrap().push(json!({"id":"source","status":"returned","prompt":"repair",
            "repair_chain_outcome":"plan_ready","repair_effects_reason":"stopped_image",
            "pipeline_intents":["runs/failed/report.json"],
            "pipeline_reports":["runs/failed/report.json"],
            "repair_plans":[{"path":"repaired.json","sha256":sha,
                "pipeline_report":"runs/failed/report.json",
                "pipeline_report_sha256":pipeline_sha,
                "harness_report":"training/accepted/report.json",
                "harness_report_sha256":harness_sha}]}));
        Ok(())
    }).unwrap();
    let status=queue.status().unwrap();
    assert_eq!(status["jobs"][0]["repair_effects_reason"],"stopped_image");
    let mut follow=json!({"id":"follow","prompt":"run recorded repair",
        "pipeline_start":{"path":"pipeline-jobs/follow.json","sha256":sha},
        "repair_origin":{"job":"source","path":"repaired.json","sha256":sha}});
    for (status,outcome) in [("running","plan_ready"),("unknown","plan_ready"),
        ("returned","completed"),("failed","plan_ready")] {
        queue.queue.update(|state| {
            let source=&mut state["jobs"].as_array_mut().unwrap()[0];
            source["status"]=json!(status);
            source["repair_chain_outcome"]=json!(outcome);
            Ok(())
        }).unwrap();
        assert!(queue.enqueue(&follow).is_err(),"{status}/{outcome} must not submit a suffix");
    }
    queue.queue.update(|state| {
        let source=&mut state["jobs"].as_array_mut().unwrap()[0];
        source["status"]=json!("returned");
        source["repair_chain_outcome"]=json!("plan_ready");
        Ok(())
    }).unwrap();
    let source=queue.result("source").unwrap();
    let mut legacy=source.clone();
    legacy["repair_plans"][0].as_object_mut().unwrap().remove("pipeline_report_sha256");
    legacy["repair_plans"][0].as_object_mut().unwrap().remove("harness_report_sha256");
    assert!(repair_suffix_may_have_started_with_reports(&legacy,&root));
    for missing in ["pipeline_intents","pipeline_reports"] {
        let mut incomplete=source.clone();
        incomplete.as_object_mut().unwrap().remove(missing);
        assert!(repair_suffix_may_have_started(&incomplete),"missing {missing} must remain unknown");
    }
    let mut extra=source.clone();
    extra["pipeline_intents"].as_array_mut().unwrap().push(json!("runs/possible-suffix/report.json"));
    assert!(repair_suffix_may_have_started(&extra));
    let mut extra_report=source.clone();
    extra_report["pipeline_reports"].as_array_mut().unwrap().push(json!("runs/possible-suffix/report.json"));
    assert!(repair_suffix_may_have_started(&extra_report));
    let mut duplicate_report=source.clone();
    duplicate_report["pipeline_reports"].as_array_mut().unwrap().push(json!("runs/failed/report.json"));
    assert!(repair_suffix_may_have_started(&duplicate_report));
    assert!(!repair_suffix_may_have_started(&source));
    fs::remove_file(root.join("training/accepted/report.json")).unwrap();
    assert!(queue.enqueue(&follow).is_err());
    assert!(queue.result("source").unwrap()["repair_suffix_may_have_started"]==true);
    fs::write(root.join("training/accepted/report.json"),json!({"kind":"native_harness_training_v1",
        "run":"training/accepted"}).to_string()).unwrap();
    fs::write(root.join("runs/failed/report.json"),"{}").unwrap();
    assert!(queue.enqueue(&follow).is_err());
    fs::write(root.join("runs/failed/report.json"),json!({"kind":"native_pipeline_v1",
        "run":"runs/failed","stopped_at":"one",
        "steps":[{"id":"one","plugins":[{
            "source_snapshot":"runs/failed/one/plugin-1.lua","sha256":plugin_sha}]}]}).to_string()).unwrap();
    assert_eq!(queue.enqueue(&follow).unwrap()["status"],"queued");
    let queued=queue.queue.load().unwrap();
    let pinned=queued["jobs"].as_array().unwrap().iter()
        .find(|job|job["id"]=="follow").unwrap();
    verify_repair_origin(&root,&queue.queue,&queued,pinned).unwrap();
    fs::write(root.join("runs/failed/one/plugin-1.lua"),b"return 2").unwrap();
    assert!(verify_repair_origin(&root,&queue.queue,&queued,pinned).is_err());
    fs::write(root.join("runs/failed/one/plugin-1.lua"),b"return 1").unwrap();
    verify_repair_origin(&root,&queue.queue,&queued,pinned).unwrap();
    fs::write(root.join("runs/failed/report.json"),json!({"kind":"native_pipeline_v1",
        "run":"runs/failed","changed":"valid but unrecorded"}).to_string()).unwrap();
    assert!(verify_repair_origin(&root,&queue.queue,&queue.queue.load().unwrap(),pinned).is_err());
    fs::write(root.join("runs/failed/report.json"),json!({"kind":"native_pipeline_v1",
        "run":"runs/failed","stopped_at":"one",
        "steps":[{"id":"one","plugins":[{
            "source_snapshot":"runs/failed/one/plugin-1.lua","sha256":plugin_sha}]}]}).to_string()).unwrap();
    fs::write(root.join("repaired.json"),b"{}").unwrap();
    assert!(verify_repair_origin(&root,&queue.queue,&queue.queue.load().unwrap(),pinned).is_err());
    fs::write(root.join("repaired.json"),original).unwrap();
    verify_repair_origin(&root,&queue.queue,&queue.queue.load().unwrap(),pinned).unwrap();
    let source=queue.result("source").unwrap();
    assert_eq!(source["repair_followups"][0]["id"],"follow");
    assert_eq!(queue.result("follow").unwrap()["repair_origin"]["job"],"source");
    let mut duplicate=follow.clone();
    duplicate["id"]=json!("follow-again");
    assert!(queue.enqueue(&duplicate).unwrap_err().downcast_ref::<RepairFollowupConflict>().is_some());
    let prior=queue.result("follow").unwrap();
    queue.queue.archive(&prior).unwrap();
    queue.queue.update(|state| {
        state["jobs"].as_array_mut().unwrap().retain(|job|job["id"]!="follow");
        state["recent_archives"]=json!([]);
        Ok(())
    }).unwrap();
    assert_eq!(queue.result("source").unwrap()["repair_followups"][0]["id"],"follow");
    assert!(queue.enqueue(&duplicate).unwrap_err().downcast_ref::<RepairFollowupConflict>().is_some());
    follow["id"]=json!("forged");
    fs::write(root.join("pipeline-jobs/follow.json"),b"{}").unwrap();
    assert!(queue.enqueue(&follow).is_err());
    fs::write(root.join("pipeline-jobs/follow.json"),original).unwrap();
    follow["repair_origin"]["sha256"]=json!("0".repeat(64));
    assert!(queue.enqueue(&follow).is_err());
    follow["repair_origin"]["sha256"]=json!(sha);
    queue.queue.update(|state| {
        let source=state["jobs"].as_array_mut().unwrap().iter_mut()
            .find(|job|job["id"]=="source").unwrap();
        source["pipeline_intents"]=json!(["runs/failed/report.json",
            "runs-repair/attempted/report.json"]);
        Ok(())
    }).unwrap();
    assert!(queue.enqueue(&follow).is_err());
    queue.queue.update(|state| {
        let source=state["jobs"].as_array_mut().unwrap().iter_mut()
            .find(|job|job["id"]=="source").unwrap();
        source["repair_suffix_report"]=json!("runs/repaired/report.json");
        Ok(())
    }).unwrap();
    assert!(queue.enqueue(&follow).is_err());
}
#[test]
fn web_queues_only_the_source_jobs_recorded_repair() {
    let directory=crate::supervisor::scoped::Directory::new().unwrap();
    let root=directory.0.join("workspace");
    fs::create_dir(&root).unwrap();
    let queue=WebQueue::open(&directory.0.join("queue"),&root,None).unwrap();
    let spec=json!({"id":"repaired","output_prefix":"runs","steps":[
        {"id":"one","objective":"Produce out.txt","preset":"minimum","outputs":["out.txt"]}]});
    let bytes=serde_json::to_vec(&spec).unwrap();
    fs::write(root.join("repaired.json"),&bytes).unwrap();
    for (path,kind) in [("runs/failed/report.json","native_pipeline_v1"),
        ("training/accepted/report.json","native_harness_training_v1")] {
        let report=root.join(path);
        fs::create_dir_all(report.parent().unwrap()).unwrap();
        let mut body=json!({"kind":kind,"run":path.trim_end_matches("/report.json")});
        if kind=="native_pipeline_v1" {
            body["stopped_at"]=json!("one");
            body["steps"]=json!([{"id":"one","plugins":[]}]);
        }
        fs::write(report,body.to_string()).unwrap();
    }
    let sha=format!("{:x}",Sha256::digest(&bytes));
    let pipeline_sha=format!("{:x}",Sha256::digest(fs::read(root.join("runs/failed/report.json")).unwrap()));
    let harness_sha=format!("{:x}",Sha256::digest(fs::read(root.join("training/accepted/report.json")).unwrap()));
    queue.queue.update(|state| {
        state["jobs"].as_array_mut().unwrap().push(json!({"id":"source","status":"returned","prompt":"repair",
            "repair_chain_outcome":"plan_ready",
            "pipeline_intents":["runs/failed/report.json"],
            "pipeline_reports":["runs/failed/report.json"],
            "repair_plans":[{"path":"repaired.json","sha256":sha,
                "pipeline_report":"runs/failed/report.json",
                "pipeline_report_sha256":pipeline_sha,
                "harness_report":"training/accepted/report.json",
                "harness_report_sha256":harness_sha}]}));
        Ok(())
    }).unwrap();
    let mut args=Args::parse_from(std::iter::empty()).unwrap().unwrap();
    args.root=root.clone();args.preset="full".into();
    let config=Config::load(&args).unwrap();
    let confined=crate::confined::Confined::open(&root).unwrap();
    let body=json!({"path":"repaired.json","sha256":sha,"id":"web-follow","repair_job":"source"});
    let (code,result)=crate::web_pipeline::enqueue(&confined,&body,&args,&config,&queue).unwrap();
    assert_eq!(code,200,"{result}");
    assert_eq!(queue.result("web-follow").unwrap()["repair_origin"]["job"],"source");
    assert_eq!(queue.result("source").unwrap()["repair_followups"][0]["id"],"web-follow");
    let repeated=json!({"path":"repaired.json","sha256":sha,
        "id":"web-follow-again","repair_job":"source"});
    let (code,_)=crate::web_pipeline::enqueue(&confined,&repeated,&args,&config,&queue).unwrap();
    assert_eq!(code,409);
    let other=json!({"id":"other","output_prefix":"runs","steps":[
        {"id":"one","objective":"Other","preset":"minimum","outputs":["out.txt"]}]});
    let other_bytes=serde_json::to_vec(&other).unwrap();
    fs::write(root.join("other.json"),&other_bytes).unwrap();
    let forged=json!({"path":"other.json","sha256":format!("{:x}",Sha256::digest(&other_bytes)),
        "id":"forged-follow","repair_job":"source"});
    let (code,_)=crate::web_pipeline::enqueue(&confined,&forged,&args,&config,&queue).unwrap();
    assert_eq!(code,409);
    assert!(!root.join("pipeline-jobs/forged-follow.json").exists());
}
#[test]
fn typed_pipeline_start_requires_one_confined_hash_pinned_action() {
    let hash="a".repeat(64);
    let valid=json!({"id":"typed","prompt":"run saved pipeline",
        "pipeline_start":{"path":"pipeline-jobs/typed.json","sha256":hash}});
    assert!(validate_job(&valid).is_ok());
    let mut pinned=valid.clone();
    pinned["pipeline_start"]["bindings"]=json!({"source.txt":{"bytes":7,"sha256":hash}});
    assert!(validate_job(&pinned).is_ok());
    for bad in [
        json!({"../outside":{"bytes":7,"sha256":hash}}),
        json!({"source.txt":{"bytes":7,"sha256":"A".repeat(64)}}),
        json!({"source.txt":{"bytes":-1,"sha256":hash}}),
        json!({"source.txt":{"bytes":4*1024*1024+1,"sha256":hash}}),
        json!({"source.txt":{"bytes":7,"sha256":hash,"extra":true}}),
    ] {
        pinned["pipeline_start"]["bindings"]=bad;
        assert!(validate_job(&pinned).is_err(),"{pinned}");
    }
    for bad in [
        json!({"path":"../outside.json","sha256":hash}),
        json!({"path":".hrns/private.json","sha256":hash}),
        json!({"path":"pipeline-jobs/link.json","sha256":"A".repeat(64)}),
        json!({"path":"pipeline-jobs/typed.json","sha256":"bad"}),
        json!({"path":"pipeline-jobs/typed.json","sha256":hash,"extra":true}),
    ] {
        let mut input=valid.clone();input["pipeline_start"]=bad;
        assert!(validate_job(&input).is_err(),"{input}");
    }
    let mut conflict=valid;
    conflict["pipeline_resume"]=json!("runs/old/report.json");
    assert!(validate_job(&conflict).is_err());
}
#[test]
fn typed_harness_start_is_hash_pinned_and_exclusive() {
    let hash="b".repeat(64);
    let valid=json!({"id":"builder","prompt":"build saved harness",
        "harness_start":{"path":"harness-jobs/builder.json","sha256":hash}});
    assert!(validate_job(&valid).is_ok());
    let mut pinned=valid.clone();
    pinned["harness_start"]["bindings"]=json!({"case.txt":{"bytes":4,"sha256":hash}});
    assert!(validate_job(&pinned).is_ok());
    pinned["harness_start"]["bindings"]=json!({"../escape":{"bytes":4,"sha256":hash}});
    assert!(validate_job(&pinned).is_err());
    for path in ["../outside.json",".hrns/private.json","pipeline-jobs/builder.json"] {
        let mut input=valid.clone();input["harness_start"]["path"]=json!(path);
        assert!(validate_job(&input).is_err(),"{input}");
    }
    let mut conflict=valid;
    conflict["pipeline_start"]=json!({"path":"pipeline-jobs/other.json","sha256":hash});
    assert!(validate_job(&conflict).is_err());
}
#[test]
fn typed_repair_chain_requires_pinned_sources_and_one_action() {
    let hash="c".repeat(64);
    let mut job=json!({"id":"repair","prompt":"run saved repair chain",
        "repair_start":{"path":"repair-jobs/repair.json","sha256":hash,
            "bindings":{"pipeline.json":{"bytes":4,"sha256":hash}}}});
    assert!(validate_job(&job).is_ok());
    job["pipeline_start"]=json!({"path":"pipeline-jobs/p.json","sha256":hash});
    assert!(validate_job(&job).is_err());
    job.as_object_mut().unwrap().remove("pipeline_start");
    job["repair_start"]["path"]=json!("harness-jobs/repair.json");
    assert!(validate_job(&job).is_err());
    job["repair_start"]["path"]=json!("repair-jobs/repair.json");
    job["repair_start"]["bindings"]=json!({"../escape":{"bytes":4,"sha256":hash}});
    assert!(validate_job(&job).is_err());
    job["repair_start"]["bindings"]=json!({"pipeline.json":{"bytes":4,"sha256":hash}});
    job["repair_start"].as_object_mut().unwrap().remove("bindings");
    assert!(validate_job(&job).is_err());
}
/// A TUI names its model; Web and a manually started daemon may leave it empty and
/// then run the default. Both are one parent policy (a Web-queued job stayed queued
/// under a TUI-started parent until 2026-11-25).
#[test]
fn queue_policy_identity_is_the_same_for_an_unnamed_and_a_named_default_model() {
    let mut args = Args::parse_from(std::iter::empty()).unwrap().unwrap();
    // A fixture keeps the lookup away from this machine's saved connection.
    args.fixture = Some("fixture.json".into());
    let unnamed = Config::default();
    assert!(unnamed.model.is_empty());
    let mut named = unnamed.clone();
    named.model = crate::config::DEFAULT_MODEL.into();
    assert_eq!(policy_identity(&args, &unnamed).unwrap(), policy_identity(&args, &named).unwrap());
    let mut other = unnamed.clone();
    other.model = "another-model".into();
    assert_ne!(policy_identity(&args, &unnamed).unwrap(), policy_identity(&args, &other).unwrap());
}

#[test]
fn queue_policy_identity_changes_with_operator_authority_and_plugins() {
    let mut args = Args::parse_from(std::iter::empty()).unwrap().unwrap();
    let config = Config::default();
    let original = policy_identity(&args, &config).unwrap();
    assert_eq!(original, policy_identity(&args, &config).unwrap());
    args.allow_exec = false;
    assert_ne!(original, policy_identity(&args, &config).unwrap());
    args.allow_exec = true;
    args.live_plugin = Some("repair.lua".into());
    assert_ne!(original, policy_identity(&args, &config).unwrap());
    args.live_plugin = None;
    let mut changed = config.clone();
    changed.max_requests += 1;
    assert_ne!(original, policy_identity(&args, &changed).unwrap());
    changed=config.clone();
    changed.daemon_max_tokens=500_000;
    assert_ne!(original, policy_identity(&args, &changed).unwrap());
    changed=config.clone();changed.parent_deployments=json!({"worker":"/parent/generations/one"});
    let granted=policy_identity(&args,&changed).unwrap();assert_ne!(original,granted);
    changed.parent_deployments=json!({"worker":"/parent/generations/two"});
    assert_ne!(granted,policy_identity(&args,&changed).unwrap());
    changed.parent_deployments=json!({"worker":{"generation":"/parent/g1",
        "client":{"root":"/parent/c1","config":"/parent/c1.json","sha256":"a".repeat(64)},
        "authority":{"root":"/parent/service","registry":"/parent/registry.json",
            "blueprint":{"path":"/parent/blueprint.json","sha256":"a".repeat(64)}}}});
    let pinned=policy_identity(&args,&changed).unwrap();
    changed.parent_deployments["worker"]["authority"]["blueprint"]["sha256"]=json!("b".repeat(64));
    assert_ne!(pinned,policy_identity(&args,&changed).unwrap());
}
#[test]
fn queue_policy_identity_tracks_daemon_policy_contents() {
    let directory=crate::supervisor::scoped::Directory::new().unwrap();
    let path=directory.0.join("policy.lua");
    std::fs::write(&path,"return 'first'").unwrap();
    let mut args=Args::parse_from(std::iter::empty()).unwrap().unwrap();
    args.daemon_policy=Some(path.clone());
    let first=policy_identity(&args,&Config::default()).unwrap();
    std::fs::write(&path,"return 'other'").unwrap();
    assert_ne!(first,policy_identity(&args,&Config::default()).unwrap());
    std::fs::remove_file(&path).unwrap();
    assert!(policy_identity(&args,&Config::default()).is_err());
}
#[test]
fn queue_policy_identity_resolves_flow_parent_alias() {
    let directory=crate::supervisor::scoped::Directory::new().unwrap();
    let real=directory.0.join("real");
    std::fs::create_dir(&real).unwrap();
    let alias=directory.0.join("alias");
    std::os::unix::fs::symlink(&real,&alias).unwrap();
    let mut args=Args::parse_from(std::iter::empty()).unwrap().unwrap();
    let config=Config::default();
    args.flow=Some(alias.join("flow.json"));
    let from_alias=policy_identity(&args,&config).unwrap();
    args.flow=Some(real.join("flow.json"));
    assert_eq!(from_alias,policy_identity(&args,&config).unwrap());
    args.flow=Some(real.join("other.json"));
    assert_ne!(from_alias,policy_identity(&args,&config).unwrap());
}
#[test]
fn worker_may_enqueue_during_matching_parent_workspace_wait_only() {
    let starting=json!({"owner_active":true,"recovery":null});
    assert!(!parent_submission_ready(&starting,"same",false).unwrap());
    let mut status=json!({"owner_active":true,"recovery":{
        "status":"waiting","reason":"workspace in use","policy_identity":"same"}});
    assert!(!parent_submission_ready(&status,"same",false).unwrap());
    assert!(parent_submission_ready(&status,"same",true).unwrap());
    assert!(parent_submission_ready(&status,"other",true).is_err());
    status["recovery"]["reason"]=json!("different reason");
    assert!(!parent_submission_ready(&status,"same",true).unwrap());
    status["recovery"]["status"]=json!("blocked");
    assert!(parent_submission_ready(&status,"same",true).is_err());
    status["recovery"]["status"]=json!("ready");
    assert!(parent_submission_ready(&status,"same",false).unwrap());
}
#[test]
fn cancelling_queued_job_is_durable_and_never_claims_a_request_grant() {
    let directory=crate::supervisor::scoped::Directory::new().unwrap();
    let queue=Queue::open(&directory.0.join("queue")).unwrap();
    queue.update(|state|queue.enqueue(state,&json!({"id":"future","prompt":"do work","not_before":253402300799u64}))).unwrap();
    assert_eq!(queue.update(|state|queue.cancel(state,"future")).unwrap()["status"],"cancelled");
    assert_eq!(queue.update(|state|queue.cancel(state,"future")).unwrap()["status"],"cancelled");
    let saved=queue.load().unwrap();
    assert_eq!(saved["jobs"][0]["status"],"cancelled");
    assert!(saved["jobs"][0]["ended_at"].is_u64());
    assert!(saved.get("request_budget").is_none());
    assert!(policy(include_str!("../../lua/daemon.lua"),&json!({"now":now(),"jobs":saved["jobs"],"policy_state":{}})).unwrap().job.is_none());
    assert!(queue.update(|state|queue.cancel(state,"missing")).is_err());
    queue.update(|state|queue.enqueue(state,&json!({"id":"active","prompt":"do work"}))).unwrap();
    queue.update(|state|{state["jobs"][1]["status"]=json!("running");Ok(())}).unwrap();
    assert!(queue.update(|state|queue.cancel(state,"active")).is_err());
    assert_eq!(queue.load().unwrap()["jobs"][1]["status"],"running");
    assert!(queue.load().unwrap()["jobs"][1]["cancel_requested_at"].is_null());
}

#[test]
fn native_settlement_returns_only_unused_grants_once_in_completion_commit() {
    let directory=crate::supervisor::scoped::Directory::new().unwrap();
    let queue=Queue::open(&directory.0.join("queue")).unwrap();
    let config=Config{max_requests:4,daemon_max_requests:14,elastic:json!({"decision":{"max_calls":3}}),..Config::default()};
    let decision=Decision{job:Some("one".into()),delay:1,enqueue:Some(json!({"id":"one","prompt":"bounded"})),archive:vec![],state:None};
    apply_decision(&queue,&directory.0,&decision,&config).unwrap();
    let before=queue.load().unwrap();
    let epoch=before["jobs"][0]["owner_epoch"].as_str().unwrap();
    assert!(queue.update(|s|settle_requests(s,"one",epoch,(5,0),14)).is_err());
    assert_eq!(queue.load().unwrap(),before);
    assert!(queue.update(|s|settle_requests(s,"one",&"0".repeat(64),(1,1),14)).is_err());
    assert_eq!(queue.load().unwrap(),before);
    queue.update(|s| {
        settle_requests(s,"one",epoch,(1,1),14)?;
        s["jobs"][0]["status"]=json!("returned");Ok(())
    }).unwrap();
    let settled=queue.load().unwrap();
    assert_eq!(settled["request_budget"]["granted"],7);
    assert_eq!(settled["request_budget"]["reserved"],2);
    assert_eq!(settled["request_budget"]["refunded"],5);
    assert_eq!(settled["request_budget"]["settled_calls"],2);
    assert!(queue.update(|s|settle_requests(s,"one",epoch,(0,0),14)).is_err());
    assert_eq!(queue.load().unwrap(),settled);
    queue.update(|s|{s["jobs"][0]["status"]=json!("unknown");Ok(())}).unwrap();
    assert!(queue.update(|s|settle_requests(s,"one",epoch,(0,0),14)).is_err());
}

#[test]
fn token_grants_refund_only_measured_returns_and_keep_unknown_obligations() {
    let directory=crate::supervisor::scoped::Directory::new().unwrap();
    let queue=Queue::open(&directory.0.join("queue")).unwrap();
    let config=Config{max_total_tokens:100,daemon_max_tokens:250,..Config::default()};
    let decision=|id:&str| Decision{job:Some(id.into()),delay:1,
        enqueue:Some(json!({"id":id,"prompt":"bounded"})),archive:vec![],state:None};
    let first=apply_decision(&queue,&directory.0,&decision("one"),&config).unwrap().unwrap();
    assert_eq!(first["token_grant"],100);
    let epoch=first["owner_epoch"].as_str().unwrap();
    queue.update(|state| {
        settle_tokens(state,"one",epoch,Some(&json!({"tokens":40,"estimated":false,
            "usage_complete":true})),250,true)?;
        state["jobs"][0]["status"]=json!("returned");Ok(())
    }).unwrap();
    let after=queue.load().unwrap();
    assert_eq!(after["token_budget"]["reserved"],40);
    assert_eq!(after["token_budget"]["refunded"],60);
    assert_eq!(after["token_budget"]["settled_tokens"],40);
    assert!(queue.update(|state|settle_tokens(state,"one",epoch,None,250,true)).is_err());
    let second=apply_decision(&queue,&directory.0,&decision("two"),&config).unwrap().unwrap();
    let epoch=second["owner_epoch"].as_str().unwrap();
    queue.update(|state| {
        settle_tokens(state,"two",epoch,Some(&json!({"tokens":7,"estimated":true,
            "usage_complete":true})),250,false)?;
        state["jobs"][1]["status"]=json!("unknown");Ok(())
    }).unwrap();
    assert_eq!(queue.load().unwrap()["token_budget"]["reserved"],140);
    assert!(apply_decision(&queue,&directory.0,&decision("three"),&config).unwrap().is_some());
    assert!(apply_decision(&queue,&directory.0,&decision("four"),&config).unwrap().is_none());
    let saved=queue.load().unwrap();
    assert_eq!(saved["token_budget"]["reserved"],240);
    assert_eq!(saved["token_budget"]["status"],"exhausted");
    assert_eq!(saved["request_budget"]["reserved"],config.max_requests*3);
    assert!(apply_decision(&queue,&directory.0,&decision("four"),
        &Config{daemon_max_tokens:300,..config.clone()}).is_err());
}

#[test]
fn token_settlement_records_terminal_overshoot_without_inventing_refund() {
    let directory=crate::supervisor::scoped::Directory::new().unwrap();
    let queue=Queue::open(&directory.0.join("queue")).unwrap();
    let config=Config{max_total_tokens:100,daemon_max_tokens:150,..Config::default()};
    let decision=Decision{job:Some("one".into()),delay:1,
        enqueue:Some(json!({"id":"one","prompt":"bounded"})),archive:vec![],state:None};
    let job=apply_decision(&queue,&directory.0,&decision,&config).unwrap().unwrap();
    let epoch=job["owner_epoch"].as_str().unwrap();
    queue.update(|state|settle_tokens(state,"one",epoch,Some(&json!({"tokens":165,
        "estimated":false,"usage_complete":true})),150,true)).unwrap();
    let saved=queue.load().unwrap();
    assert_eq!(saved["token_budget"]["granted"],165);
    assert_eq!(saved["token_budget"]["reserved"],165);
    assert_eq!(saved["token_budget"]["overshoot"],65);
    assert_eq!(saved["token_budget"]["refunded"],0);
    assert!(token_budget(&saved,150).is_ok());
}

#[test]
fn accounting_overflow_survives_completion_reload_and_blocks_new_claims() {
    let directory=crate::supervisor::scoped::Directory::new().unwrap();
    let path=directory.0.join("queue");let queue=Queue::open(&path).unwrap();
    let config=Config{max_total_tokens:100,..Config::default()};
    let decision=|id:&str|Decision{job:Some(id.into()),delay:1,
        enqueue:Some(json!({"id":id,"prompt":"bounded"})),archive:vec![],state:None};
    let first=apply_decision(&queue,&path,&decision("one"),&config).unwrap().unwrap();
    queue.update(|state| {
        settle_tokens(state,"one",first["owner_epoch"].as_str().unwrap(),Some(&json!({
            "tokens":1,"estimated":false,"usage_complete":true})),0,true)?;
        record_queue_usage(state,"one",Some(&json!({"requests":1,"tokens":1,
            "unaccounted_requests":0,"estimated":false,"usage_complete":true})))?;
        state["jobs"][0]["status"]=json!("returned");Ok(())
    }).unwrap();
    let second=apply_decision(&queue,&path,&decision("two"),&config).unwrap().unwrap();
    queue.update(|state| {
        let usage=json!({"requests":1,"tokens":u64::MAX,"unaccounted_requests":0,
            "estimated":true,"usage_complete":false});
        accounting_step(state,"token_settlement",|state|settle_tokens(state,"two",
            second["owner_epoch"].as_str().unwrap(),Some(&usage),0,false))?;
        accounting_step(state,"usage_totals",|state|record_queue_usage(state,"two",Some(&usage)))?;
        state["jobs"][1]["status"]=json!("failed");Ok(())
    }).unwrap();
    let saved=queue.load().unwrap();
    assert_eq!(saved["accounting_fault"]["scope"],"token_settlement");
    assert_eq!(saved["token_budget"]["reserved"],101);
    assert_eq!(saved["token_budget"]["status"],"accounting_blocked");
    assert_eq!(saved["usage_totals"]["tokens"],1);
    assert_eq!(saved["usage_totals"]["historical_unknown"],true);
    assert!(saved["jobs"][1].get("token_settlement").is_none());
    drop(queue);let queue=Queue::open(&path).unwrap();
    assert!(apply_decision(&queue,&path,&decision("three"),&config).unwrap().is_none());
    assert_eq!(queue.load().unwrap()["accounting_fault"],saved["accounting_fault"]);
    // A malformed fault cannot be interpreted as an absent fault.
    assert!(queue.update(|state|{state["accounting_fault"]=Value::Null;Ok(())}).is_err());
}

#[test]
fn reservation_and_usage_counter_overflow_latch_without_wrapping() {
    let directory=crate::supervisor::scoped::Directory::new().unwrap();
    let path=directory.0.join("queue");let queue=Queue::open(&path).unwrap();
    queue.update(|state| {
        let mut budget=token_budget(state,0)?;
        budget["reserved"]=json!(u64::MAX);budget["granted"]=json!(u64::MAX);
        state["token_budget"]=budget;Ok(())
    }).unwrap();
    let decision=Decision{job:Some("blocked".into()),delay:1,
        enqueue:Some(json!({"id":"blocked","prompt":"bounded"})),archive:vec![],state:None};
    assert!(apply_decision(&queue,&path,&decision,&Config::default()).unwrap().is_none());
    let saved=queue.load().unwrap();
    assert_eq!(saved["accounting_fault"]["scope"],"token_reservation");
    assert_eq!(saved["token_budget"]["reserved"],u64::MAX);
    assert!(saved["jobs"].as_array().unwrap().is_empty());
    let mut usage_state=json!({"jobs":[]});
    let usage=json!({"requests":0,"tokens":u64::MAX,"unaccounted_requests":0,
        "estimated":false,"usage_complete":true});
    record_queue_usage(&mut usage_state,"one",Some(&usage)).unwrap();
    accounting_step(&mut usage_state,"usage_totals",|state|record_queue_usage(state,"two",Some(&usage))).unwrap();
    assert_eq!(usage_state["accounting_fault"]["scope"],"usage_totals");
    assert_eq!(usage_state["usage_totals"]["recorded_jobs"],1);
    assert_eq!(usage_state["usage_totals"]["tokens"],u64::MAX);
    let error=accounting_step(&mut usage_state,"usage_totals",|_|Err(crate::err!("invalid worker usage")));
    assert!(error.is_err());
}

#[test]
fn uncertain_native_usage_extends_obligation_without_measured_refund() {
    let directory=crate::supervisor::scoped::Directory::new().unwrap();
    let queue=Queue::open(&directory.0.join("queue")).unwrap();
    let config=Config{max_total_tokens:100,daemon_max_tokens:150,..Config::default()};
    let decision=Decision{job:Some("uncertain".into()),delay:1,
        enqueue:Some(json!({"id":"uncertain","prompt":"bounded"})),archive:vec![],state:None};
    let job=apply_decision(&queue,&directory.0,&decision,&config).unwrap().unwrap();
    let epoch=job["owner_epoch"].as_str().unwrap();
    queue.update(|state|settle_tokens(state,"uncertain",epoch,Some(&json!({
        "tokens":165,"estimated":true,"usage_complete":false})),150,true)).unwrap();
    let saved=queue.load().unwrap();
    assert_eq!(saved["token_budget"]["reserved"],165);
    assert_eq!(saved["token_budget"]["granted"],165);
    assert_eq!(saved["token_budget"]["overshoot"],65);
    assert_eq!(saved["token_budget"]["refunded"],0);
    assert_eq!(saved["token_budget"]["settled_tokens"],0);
    assert!(saved["jobs"][0]["token_settlement"]["measured_tokens"].is_null());
    assert_eq!(saved["jobs"][0]["token_settlement"]["accounted_tokens"],165);
    assert!(queue.update(|state|settle_tokens(state,"uncertain",epoch,None,150,true)).is_err());
}

#[test]
fn failed_job_keeps_grant_and_records_measured_overshoot() {
    let directory=crate::supervisor::scoped::Directory::new().unwrap();
    let queue=Queue::open(&directory.0.join("queue")).unwrap();
    let config=Config{max_total_tokens:100,daemon_max_tokens:250,..Config::default()};
    let decision=|id:&str| Decision{job:Some(id.into()),delay:1,
        enqueue:Some(json!({"id":id,"prompt":"bounded"})),archive:vec![],state:None};
    let first=apply_decision(&queue,&directory.0,&decision("failed"),&config).unwrap().unwrap();
    let epoch=first["owner_epoch"].as_str().unwrap();
    queue.update(|state| {
        settle_tokens(state,"failed",epoch,Some(&json!({"tokens":165,
            "estimated":false,"usage_complete":true})),250,false)?;
        state["jobs"][0]["status"]=json!("failed");Ok(())
    }).unwrap();
    let saved=queue.load().unwrap();
    assert_eq!(saved["token_budget"]["reserved"],165);
    assert_eq!(saved["token_budget"]["overshoot"],65);
    assert_eq!(saved["token_budget"]["refunded"],0);
    assert_eq!(saved["jobs"][0]["token_settlement"]["refund_allowed"],false);
    assert!(apply_decision(&queue,&directory.0,&decision("next"),&config).unwrap().is_none());
    assert_eq!(queue.load().unwrap()["jobs"].as_array().unwrap().len(),1);

    let second=Config{daemon_max_tokens:300,..config};
    assert!(apply_decision(&queue,&directory.0,&decision("next"),&second).is_err(),
        "a queue ceiling cannot be raised to make the failed grant fit");
}

#[test]
fn historical_or_corrupt_token_ledger_cannot_acquire_a_false_ceiling() {
    let old=json!({"jobs":[{"status":"unknown"}],"archived_jobs":0});
    assert!(token_budget(&old,100).is_err());
    let ledger=token_budget(&old,0).unwrap();
    assert!(token_budget(&json!({"jobs":[],"token_budget":ledger}),100).is_err());
    let mut corrupt=json!({"jobs":[],"token_budget":{"version":1,"limit":200,
        "reserved":100,"granted":100,"refunded":0,"settled_tokens":0,
        "overshoot":0,"legacy_unreserved":false}});
    corrupt["token_budget"]["refunded"]=json!(1);
    assert!(token_budget(&corrupt,200).is_err());
    corrupt["token_budget"]["refunded"]=json!(0);
    corrupt["token_budget"]["settled_tokens"]=json!(101);
    assert!(token_budget(&corrupt,200).is_err());
}

#[test]
fn claim_epoch_rejects_stale_run_intent_with_same_pid_and_session() {
    let directory=crate::supervisor::scoped::Directory::new().unwrap();
    let queue_path=directory.0.join("queue");
    let queue=Queue::open(&queue_path).unwrap();
    let decision=Decision{job:Some("one".into()),delay:1,enqueue:Some(json!({"id":"one","prompt":"work"})),archive:vec![],state:None};
    let claim=apply_decision(&queue,&queue_path,&decision,&Config::default()).unwrap().unwrap();
    let epoch=claim["owner_epoch"].as_str().unwrap();
    assert!(valid_owner_epoch(epoch));
    let session=claim["session"].as_str().unwrap();
    let report=format!("runs/test-{session}-one/report.json");
    queue.update(|state|{state["root"]=json!(directory.0);Ok(())}).unwrap();
    let before=queue.load().unwrap();
    assert!(record_pipeline_intent(&queue_path,&directory.0,"one",session,&"0".repeat(64),&report,None).is_err());
    assert_eq!(queue.load().unwrap(),before);
    record_pipeline_intent(&queue_path,&directory.0,"one",session,epoch,&report,None).unwrap();
    assert_eq!(queue.load().unwrap()["jobs"][0]["pipeline_intents"][0],report);
}

#[test]
fn new_owner_generation_fences_old_job_intents_and_settlement() {
    let directory=crate::supervisor::scoped::Directory::new().unwrap();
    let queue_path=directory.0.join("queue");
    let queue=Queue::open(&queue_path).unwrap();
    queue.update(|state| {state["root"]=json!(directory.0);
        state["owner_generation"]=json!(1);Ok(())}).unwrap();
    let decision=Decision{job:Some("one".into()),delay:1,
        enqueue:Some(json!({"id":"one","prompt":"work"})),archive:vec![],state:None};
    let claim=apply_decision(&queue,&queue_path,&decision,&Config::default()).unwrap().unwrap();
    assert_eq!(claim["owner_generation"],1);
    assert!(ensure_claim_live(&queue_path, &claim).is_ok());
    let dispatch_claim=std::cell::RefCell::new(Some((queue_path.clone(),claim.clone(),None)));
    assert!(crate::runtime::check_dispatch_claim(&dispatch_claim).is_ok());
    let epoch=claim["owner_epoch"].as_str().unwrap();
    let session=claim["session"].as_str().unwrap();
    let report=format!("runs/test-{session}-one/report.json");
    queue.update(|state|{state["owner_generation"]=json!(2);Ok(())}).unwrap();
    assert!(ensure_claim_live(&queue_path, &claim).is_err());
    assert!(crate::runtime::check_dispatch_claim(&dispatch_claim).is_err());
    let before=queue.load().unwrap();
    assert!(record_pipeline_intent(&queue_path,&directory.0,"one",session,epoch,&report,None).is_err());
    assert!(queue.update(|state|settle_requests(state,"one",epoch,(0,0),0)).is_err());
    assert_eq!(queue.load().unwrap(),before);
}

#[test]
fn parent_policy_identity_binds_private_code_adoption_without_model_disclosure() {
    let args=Args::parse_from(std::iter::empty()).unwrap().unwrap();
    let mut config=Config::default();let original=policy_identity(&args,&config).unwrap();
    config.deployment_client=json!({"root":"/parent/client","config":"/parent/client.json"});
    let bound=policy_identity(&args,&config).unwrap();assert_ne!(bound,original);
    assert!(config.to_json().get("deployment_client").is_none());
    config.deployment_client["config"]=json!("/parent/other.json");
    assert_ne!(policy_identity(&args,&config).unwrap(),bound);
    config.deployment_client=Value::Null;
    config.plugin_bindings=json!([]);assert_ne!(policy_identity(&args,&config).unwrap(),original);
}

#[test]
fn queued_initializer_is_fenced_before_and_during_plugin_loading() {
    for mode in ["live", "released", "during", "unbound-control"] {
        // Only the control mode runs a command, which needs the native task boundary.
        if mode=="unbound-control" && skip_without_task_boundary() {continue;}
        let directory=crate::supervisor::scoped::Directory::new().unwrap();
        let root=directory.0.join("workspace");fs::create_dir(&root).unwrap();
        let root=root.canonicalize().unwrap();
        let queue_path=directory.0.join("queue");let queue=Queue::open(&queue_path).unwrap();
        queue.update(|state| {state["root"]=json!(root);state["owner_generation"]=json!(1);Ok(())}).unwrap();
        let decision=Decision{job:Some("one".into()),delay:1,
            enqueue:Some(json!({"id":"one","prompt":"work"})),archive:vec![],state:None};
        let claim=apply_decision(&queue,&queue_path,&decision,&Config::default()).unwrap().unwrap();
        let coordinator=Coordinator::open(&queue_path).unwrap();
        let grant=coordinator.acquire_with_floor("workspace","node",OWNER_LEASE_MS,0).unwrap();
        let token=grant["token"].as_str().unwrap().to_owned();
        let fence=LeaseFence::new(&queue_path,"workspace","node",1,&token,None);
        let mut args=Args::parse_from(std::iter::empty()).unwrap().unwrap();
        args.root=root.clone();args.preset="full".into();args.allow_exec=true;
        args.session=claim["session"].as_str().unwrap().to_owned();
        let fixture=directory.0.join("fixture.json");fs::write(&fixture,"[]").unwrap();args.fixture=Some(fixture);
        let plugin=directory.0.join("initializer.lua");args.plugin=vec![plugin.clone()];
        let mut source=String::new();
        if mode!="unbound-control" {
            source.push_str("assert(type(host.record_pipeline_intent)=='function');\n");
        }
        source.push_str("host.write('entered.txt','yes');\n");
        let revoker=if matches!(mode,"during"|"unbound-control") {
            source.push_str("while not pcall(host.read,'continue.txt') do end\n");
            if mode=="during" {
                source.push_str("local w,e=pcall(host.write,'late.txt','bad');assert(not w and tostring(e):find('coordinator lease no longer belongs',1,true));\nlocal x,e=pcall(host.exec,{'/bin/sh','-c','echo bad > late-exec.txt'},1);assert(not x and tostring(e):find('coordinator lease no longer belongs',1,true));\n");
            } else {
                source.push_str("host.write('late.txt','control');local r=host.exec({'/bin/sh','-c','echo control > late-exec.txt'},1);assert(r.exit_code==0,r.stderr);\n");
            }
            let marker=root.join("entered.txt");let proceed=root.join("continue.txt");
            Some(std::thread::spawn(move || {
                let deadline=Instant::now()+Duration::from_secs(5);
                while !marker.exists() {
                    assert!(Instant::now()<deadline,"initializer did not start: {mode}");
                    std::thread::sleep(Duration::from_millis(1));
                }
                coordinator.release("workspace","node",1,&token).unwrap();
                fs::write(proceed,"released").unwrap();
            }))
        } else {
            if mode=="released" {coordinator.release("workspace","node",1,&token).unwrap();}
            None
        };
        fs::write(plugin,source).unwrap();
        let lock=Confined::open(&root).unwrap().try_workspace_lock().unwrap().unwrap();
        let result=if mode=="unbound-control" {
            Runtime::new_with_workspace_lock(&args,Config::default(),&JOB_CANCELLED,lock)
        } else {Runtime::new_queued(&args,Config::default(),&JOB_CANCELLED,lock,(&queue_path,&claim,Some(fence)),Default::default())};
        if let Some(revoker)=revoker {revoker.join().unwrap();}
        assert_eq!(result.is_ok(),matches!(mode,"live"|"unbound-control"),"{mode}: {:?}",result.as_ref().err());
        if matches!(mode,"released"|"during") {
            assert!(result.as_ref().err().unwrap().to_string().contains("coordinator lease no longer belongs"),
                "{mode}: {:?}",result.as_ref().err());
        }
        assert_eq!(root.join("entered.txt").exists(),mode!="released","{mode}");
        for path in ["late.txt","late-exec.txt"] {
            assert_eq!(root.join(path).exists(),mode=="unbound-control","{mode}: {path}");
        }
        if mode=="during" {assert!(ensure_claim_live(&queue_path,&claim).is_ok(),"only the real lease changed");}
    }
}

#[test]
fn queued_runtime_rejects_native_effects_after_generation_change() {
    let directory=crate::supervisor::scoped::Directory::new().unwrap();
    let root=directory.0.join("workspace");fs::create_dir(&root).unwrap();
    let queue_path=directory.0.join("queue");
    let queue=Queue::open(&queue_path).unwrap();
    queue.update(|state| {state["root"]=json!(root);
        state["owner_generation"]=json!(1);Ok(())}).unwrap();
    let decision=Decision{job:Some("one".into()),delay:1,
        enqueue:Some(json!({"id":"one","prompt":"work"})),archive:vec![],state:None};
    let claim=apply_decision(&queue,&queue_path,&decision,&Config::default()).unwrap().unwrap();
    let mut args=Args::parse_from(std::iter::empty()).unwrap().unwrap();
    args.root=root.clone();args.preset="full".into();args.allow_exec=true;
    args.session=claim["session"].as_str().unwrap().to_owned();
    let lock=crate::confined::Confined::open(&root).unwrap().try_workspace_lock().unwrap().unwrap();
    let config=Config{parent_deployments:json!({"worker":directory.0.canonicalize().unwrap().join("generation")}),..Config::default()};
    let runtime=crate::runtime::Runtime::new_with_workspace_lock(&args,config,
        &JOB_CANCELLED,lock).unwrap();
    runtime.bind_pipeline_job(&queue_path,&root,&claim,None).unwrap();
    runtime.test_host_call("assert(host.parent_deployment_status('worker').outcome=='unknown')").unwrap();
    runtime.test_host_call("host.write('allowed.txt','ok')").unwrap();
    assert_eq!(fs::read_to_string(root.join("allowed.txt")).unwrap(),"ok");
    queue.update(|state| {state["jobs"][0]["cancel_requested_at"]=json!(now());Ok(())}).unwrap();
    assert!(runtime.test_host_call("host.parent_deployment_status('worker')").is_err());
    assert!(runtime.test_host_call("host.write('cancelled.txt','bad')").is_err());
    assert!(!root.join("cancelled.txt").exists());
    queue.update(|state| {state["jobs"][0].as_object_mut().unwrap().remove("cancel_requested_at");Ok(())}).unwrap();
    queue.update(|state| {state["owner_generation"]=json!(2);Ok(())}).unwrap();
    assert!(runtime.test_host_call("host.parent_deployment_status('worker')").is_err());
    assert!(runtime.test_host_call("host.write('denied.txt','bad')").is_err());
    assert!(runtime.test_host_call("host.exec({'touch','denied-exec.txt'},1)").is_err());
    assert!(!root.join("denied.txt").exists());
    assert!(!root.join("denied-exec.txt").exists());
}

#[test]
fn queued_exec_return_after_generation_loss_stays_unconfirmed() {
    if skip_without_task_boundary() {return;}
    let directory=crate::supervisor::scoped::Directory::new().unwrap();
    let root=directory.0.join("workspace");fs::create_dir(&root).unwrap();
    let queue_path=directory.0.join("queue");
    let queue=Queue::open(&queue_path).unwrap();
    queue.update(|state| {state["root"]=json!(root);
        state["owner_generation"]=json!(1);Ok(())}).unwrap();
    let decision=Decision{job:Some("one".into()),delay:1,
        enqueue:Some(json!({"id":"one","prompt":"work"})),archive:vec![],state:None};
    let claim=apply_decision(&queue,&queue_path,&decision,&Config::default()).unwrap().unwrap();
    let mut args=Args::parse_from(std::iter::empty()).unwrap().unwrap();
    args.root=root.clone();args.preset="full".into();args.allow_exec=true;
    args.session=claim["session"].as_str().unwrap().to_owned();
    let lock=Confined::open(&root).unwrap().try_workspace_lock().unwrap().unwrap();
    let runtime=Runtime::new_with_workspace_lock(&args,Config::default(),&JOB_CANCELLED,lock).unwrap();
    runtime.bind_pipeline_job(&queue_path,&root,&claim,None).unwrap();
    let marker=root.join("command-started");
    let revoker=std::thread::spawn(move || {
        for _ in 0..200 {
            if marker.exists() {
                queue.update(|state| {state["owner_generation"]=json!(2);Ok(())}).unwrap();
                return;
            }
            std::thread::sleep(Duration::from_millis(10));
        }
        panic!("command did not start");
    });
    let returned=runtime.test_host_call(
        "host.exec({'/bin/sh','-c','touch command-started; sleep 0.2; echo completed'},2)");
    revoker.join().unwrap();
    assert!(root.join("command-started").exists());
    assert!(returned.is_err(),"stale owner must not confirm the command result");
}

#[test]
fn queued_runtime_rejects_native_effects_after_coordinator_release() {
    let directory=crate::supervisor::scoped::Directory::new().unwrap();
    let root=directory.0.join("workspace");fs::create_dir(&root).unwrap();
    let root=root.canonicalize().unwrap();
    let queue_path=directory.0.join("queue");
    let queue=Queue::open(&queue_path).unwrap();
    queue.update(|state| {state["root"]=json!(root);
        state["owner_generation"]=json!(1);Ok(())}).unwrap();
    let decision=Decision{job:Some("one".into()),delay:1,
        enqueue:Some(json!({"id":"one","prompt":"work"})),archive:vec![],state:None};
    let claim=apply_decision(&queue,&queue_path,&decision,&Config::default()).unwrap().unwrap();
    let coordinator=Coordinator::open(&queue_path).unwrap();
    let grant=coordinator.acquire_with_floor("workspace", "node", OWNER_LEASE_MS, 0).unwrap();
    let token=grant["token"].as_str().unwrap();
    let lost=Arc::new(AtomicBool::new(false));
    let fence=LeaseFence::new(&queue_path,"workspace","node",1,token,Some(lost.clone()));
    let mut args=Args::parse_from(std::iter::empty()).unwrap().unwrap();
    args.root=root.clone();args.preset="full".into();args.allow_exec=true;
    args.session=claim["session"].as_str().unwrap().to_owned();
    args.tui_queue_worker=Some(queue_path.clone());
    args.tui_queue_policy=Some("a".repeat(64));
    let lock=Confined::open(&root).unwrap().try_workspace_lock().unwrap().unwrap();
    let config=Config{parent_deployments:json!({"worker":directory.0.canonicalize().unwrap().join("generation")}),..Config::default()};
    let runtime=Runtime::new_with_workspace_lock(&args,config,&JOB_CANCELLED,lock).unwrap();
    runtime.bind_pipeline_job(&queue_path,&root,&claim,Some(fence)).unwrap();
    runtime.test_host_call("assert(host.parent_deployment_status('worker').outcome=='unknown')").unwrap();
    runtime.test_host_call("host.write('allowed.txt','ok')").unwrap();
    runtime.test_host_call("host.create_new('created.txt','ok')").unwrap();
    assert_eq!(fs::read_to_string(root.join("created.txt")).unwrap(),"ok");
    lost.store(true,Ordering::Relaxed);
    assert!(runtime.test_host_call("host.write('renewal-lost.txt','bad')").is_err());
    assert!(!root.join("renewal-lost.txt").exists());
    lost.store(false,Ordering::Relaxed);
    coordinator.release("workspace","node",1,token).unwrap();
    assert!(ensure_claim_live(&queue_path,&claim).is_ok());
    assert!(runtime.test_host_call("host.write('denied.txt','bad')").is_err());
    assert!(runtime.test_host_call("host.create_new('denied-create.txt','bad')").is_err());
    assert!(runtime.test_host_call("host.exec({'touch','denied-exec.txt'},1)").is_err());
    for source in ["host.parent_deployment_status('worker')", "host.save('stale',{})", "host.event('stale',{})",
        "host.complete({})", "host.decide({})",
        "host.queue_job('stale work','stale-job',{})",
        "host.queue_pipeline('missing.json','stale-pipeline')",
        "host.queue_repaired_pipeline('missing','stale-repair')",
        "host.queue_repair_chain({},'stale-chain')",
        "host.queue_harness('missing.json','stale-harness')"] {
        let error=runtime.test_host_call(source).unwrap_err();
        assert!(error.to_string().contains("coordinator lease no longer belongs"), "{source}: {error}");
    }
    assert!(!root.join("denied.txt").exists());
    assert!(!root.join("denied-create.txt").exists());
    assert!(!root.join("denied-exec.txt").exists());
}

#[test]
fn old_grants_are_upgraded_without_inventing_historical_refunds() {
    let state=json!({"jobs":[{"status":"returned","response":"claimed zero use"}],"request_budget":
        {"version":1,"limit":20,"reserved":8,"legacy_unreserved":false}});
    let budget=request_budget(&state,20).unwrap();
    assert_eq!(budget["version"],2);assert_eq!(budget["reserved"],8);
    assert_eq!(budget["granted"],8);assert_eq!(budget["refunded"],0);assert_eq!(budget["settled_calls"],0);
    let mut corrupt=json!({"jobs":[],"request_budget":budget});
    corrupt["request_budget"]["refunded"]=json!(1);
    assert!(request_budget(&corrupt,20).is_err());
    corrupt["request_budget"]["refunded"]=json!(0);corrupt["request_budget"]["settled_calls"]=json!(9);
    assert!(request_budget(&corrupt,20).is_err());
}

#[test]
fn request_reservations_survive_owner_loss_and_archival_without_refunds() {
    let directory = crate::supervisor::scoped::Directory::new().unwrap();
    let queue = Queue::open(&directory.0.join("queue")).unwrap();
    let config = Config {max_requests:2,daemon_max_requests:6,
        elastic:json!({"decision":{"max_calls":1}}),..Config::default()};
    let decision = |id:&str| Decision {job:Some(id.into()),delay:1,
        enqueue:Some(json!({"id":id,"prompt":"bounded work"})),archive:vec![],state:None};
    assert!(apply_decision(&queue,&directory.0,&decision("one"),&config).unwrap().is_some());
    queue.update(|s|{s["jobs"][0]["status"]=json!("unknown");Ok(())}).unwrap();
    let mut second=decision("two");second.archive=vec!["one".into()];
    assert!(apply_decision(&queue,&directory.0,&second,&config).unwrap().is_some());
    assert_eq!(queue.load().unwrap()["request_budget"]["reserved"],6);
    assert!(apply_decision(&queue,&directory.0,&decision("three"),&config).unwrap().is_none());
    let before=queue.load().unwrap();
    assert_eq!(before["request_budget"]["status"],"exhausted");
    assert_eq!(before["jobs"].as_array().unwrap().len(),1);
    assert_eq!(before["jobs"][0]["request_grant"],json!({"main":2,"decision":1}));
    let reopened=Queue::open(&directory.0.join("queue")).unwrap();
    let increased=Config {daemon_max_requests:7,..config.clone()};
    assert!(apply_decision(&reopened,&directory.0,&decision("three"),&increased).is_err());
    let disabled=Config {daemon_max_requests:0,..config};
    assert!(apply_decision(&reopened,&directory.0,&decision("three"),&disabled).is_err());
    assert_eq!(queue.load().unwrap(),before);
}

#[test]
fn historical_queue_cannot_claim_a_retroactive_request_ceiling() {
    let state=json!({"jobs":[{"status":"unknown"}],"archived_jobs":0});
    assert!(request_budget(&state,10).is_err());
    let ledger=request_budget(&state,0).unwrap();
    let state=json!({"jobs":[],"request_budget":ledger});
    assert!(request_budget(&state,10).is_err());
    assert!(request_budget(&json!({"jobs":[],"archived_jobs":1}),10).is_err());
}

#[test]
fn default_pipeline_recovery_chain_is_bounded_and_never_retries_returned_jobs() {
    let source = include_str!("../../lua/daemon.lua");
    let mut snapshot = json!({"now":0,"jobs":[{"id":"source","status":"unknown","pipeline_reports":["runs/a/report.json"]}],"policy_state":{}});
    for attempt in 1..=8 {
        let decision = policy(source, &snapshot).unwrap();
        let mut next = decision.enqueue.unwrap();
        assert_eq!(next["pipeline_resume"], "runs/a/report.json");
        let state = decision.state.unwrap();
        assert_eq!(state["pipeline_recovery"]["jobs"][next["id"].as_str().unwrap()]["attempt"], attempt);
        snapshot["policy_state"] = state;
        // Only loss of an actively owned worker produces unknown. A returned
        // blocked assessment must not schedule another invocation.
        next["status"] = json!("returned");
        next["pipeline_outcome"] = json!("blocked");
        snapshot["jobs"].as_array_mut().unwrap().push(next);
        assert!(policy(source, &snapshot).unwrap().enqueue.is_none());
        let last = snapshot["jobs"].as_array_mut().unwrap().last_mut().unwrap();
        last["status"] = json!("unknown");
    }
    assert!(policy(source, &snapshot).unwrap().enqueue.is_none());
    // Archiving old chain entries must not reset its remaining attempt count.
    let last = snapshot["jobs"].as_array().unwrap().last().unwrap().clone();
    snapshot["jobs"] = json!([last]);
    assert!(policy(source, &snapshot).unwrap().enqueue.is_none());
}

#[test]
fn pipeline_intent_recovers_report_written_before_queue_record() {
    let directory=crate::supervisor::scoped::Directory::new().unwrap();
    let workspace=Confined::open(&directory.0).unwrap();
    let path="runs/task-main-1/report.json";
    let mut job=json!({"id":"job","status":"running","pipeline_intents":[path]});
    reconcile_intents(&mut job,&workspace,"pipeline_intents","pipeline_reports","native_pipeline_v1").unwrap();
    assert!(job.get("pipeline_reports").is_none());
    fs::create_dir_all(directory.0.join("runs/task-main-1")).unwrap();
    fs::write(directory.0.join(path),json!({"kind":"native_pipeline_v1","run":"runs/task-main-1","status":"running"}).to_string()).unwrap();
    reconcile_intents(&mut job,&workspace,"pipeline_intents","pipeline_reports","native_pipeline_v1").unwrap();
    reconcile_intents(&mut job,&workspace,"pipeline_intents","pipeline_reports","native_pipeline_v1").unwrap();
    assert_eq!(job["pipeline_reports"],json!([path]));
    fs::write(directory.0.join(path),json!({"kind":"other","run":"runs/task-main-1"}).to_string()).unwrap();
    assert!(reconcile_intents(&mut job,&workspace,"pipeline_intents","pipeline_reports","native_pipeline_v1").is_err());
}

#[test]
fn harness_intent_recovers_report_written_before_queue_record() {
    let directory=crate::supervisor::scoped::Directory::new().unwrap();
    let workspace=Confined::open(&directory.0).unwrap();
    let path="runs/main-1/report.json";
    let mut job=json!({"id":"job","status":"running","harness_intents":[path]});
    reconcile_intents(&mut job,&workspace,"harness_intents","harness_reports","native_harness_training_v1").unwrap();
    assert!(job.get("harness_reports").is_none());
    fs::create_dir_all(directory.0.join("runs/main-1")).unwrap();
    fs::write(directory.0.join(path),json!({"kind":"native_harness_training_v1","run":"runs/main-1","status":"running"}).to_string()).unwrap();
    reconcile_intents(&mut job,&workspace,"harness_intents","harness_reports","native_harness_training_v1").unwrap();
    assert_eq!(job["harness_reports"],json!([path]));
    fs::write(directory.0.join(path),json!({"kind":"native_pipeline_v1","run":"runs/main-1"}).to_string()).unwrap();
    assert!(reconcile_intents(&mut job,&workspace,"harness_intents","harness_reports","native_harness_training_v1").is_err());
}

#[test]
fn historical_boolean_recovery_markers_keep_their_original_one_attempt_bound() {
    let snapshot = json!({"now":0,"jobs":[{"id":"old","status":"unknown","pipeline_resume":"runs/a/report.json","pipeline_reports":["runs/a/report.json"]}],
        "policy_state":{"pipeline_recovery":{"sequence":1,"seen":{},"jobs":{"old":true}}}});
    assert!(policy(include_str!("../../lua/daemon.lua"), &snapshot).unwrap().enqueue.is_none());
}

#[test]
fn archive_before_queue_commit_can_be_reconciled_without_double_counting() {
    let directory = crate::supervisor::scoped::Directory::new().unwrap();
    let queue = Queue::open(&directory.0.join("queue")).unwrap();
    let old =
        json!({"id":"old","prompt":"prior task","status":"unknown","automatic_replay":false});
    queue
        .update(|state| {
            state["jobs"] = json!([old]);
            Ok(())
        })
        .unwrap();
    // Durable archive, then a simulated crash before the queue/state commit.
    queue.archive(&old).unwrap();
    let decision = Decision {
        job: Some("new".into()),
        delay: 1,
        enqueue: Some(json!({"id":"new","prompt":"Inspect the unknown prior effect"})),
        archive: vec!["old".into()],
        state: Some(json!({"sequence":2})),
    };
    let job = apply_decision(&queue, &directory.0, &decision, &Config::default())
        .unwrap()
        .unwrap();
    assert_eq!(job["status"], "running");
    assert_eq!(queue.archived("old").unwrap(), Some(old.clone()));
    let state = queue.load().unwrap();
    assert_eq!(state["jobs"].as_array().unwrap().len(), 1);
    assert_eq!(state["archived_jobs"], 1);
    assert_eq!(state["recent_archives"][0]["id"], "old");
    assert!(state["recent_archives"][0].get("prompt").is_none());
    assert_eq!(state["policy_state"]["sequence"], 2);
    assert!(apply_decision(&queue, &directory.0, &decision, &Config::default()).is_err());
    assert_eq!(queue.load().unwrap(), state);
    assert!(
        queue
            .update(|s| queue.enqueue(s, &json!({"id":"old","prompt":"Do not replay"})))
            .is_err()
    );
}

#[test]
fn queue_usage_totals_survive_archival_and_flag_unknown_history() {
    let directory=crate::supervisor::scoped::Directory::new().unwrap();
    let queue=Queue::open(&directory.0.join("queue")).unwrap();
    queue.update(|state| {
        state["jobs"]=json!([{"id":"old","prompt":"prior task","status":"returned"},
            {"id":"current","prompt":"current task","status":"running"}]);
        let usage=json!({"requests":3,"tokens":42,"unaccounted_requests":1,
            "estimated":true,"usage_complete":false});
        record_queue_usage(state,"current",Some(&usage))?;
        Ok(())
    }).unwrap();
    let before=queue.load().unwrap();
    assert_eq!(before["usage_totals"]["tokens"],42);
    assert_eq!(before["usage_totals"]["historical_unknown"],true);
    assert_eq!(before["usage_totals"]["incomplete_jobs"],1);
    queue.update(|state| {
        state["archived_jobs"]=json!(1);
        state["jobs"]=json!([{"id":"current","prompt":"current task","status":"returned"}]);
        Ok(())
    }).unwrap();
    assert_eq!(queue.load().unwrap()["usage_totals"],before["usage_totals"]);
}

#[test]
fn recent_archive_index_is_bounded_and_keeps_newest_first() {
    let directory = crate::supervisor::scoped::Directory::new().unwrap();
    let path = directory.0.join("queue");
    let queue = Queue::open(&path).unwrap();
    queue.update(|state| {
        state["jobs"] = json!((0..65).map(|number| json!({
            "id":format!("job-{number}"),"prompt":"private task", "status":"returned"
        })).collect::<Vec<_>>());
        Ok(())
    }).unwrap();
    for start in (0..65).step_by(8) {
        let decision = Decision { job:None, delay:1, enqueue:None,
            archive:(start..(start+8).min(65)).map(|number|format!("job-{number}")).collect(),
            state:None };
        apply_decision(&queue, &path, &decision, &Config::default()).unwrap();
    }
    let state = queue.load().unwrap();
    let recent = state["recent_archives"].as_array().unwrap();
    assert_eq!(state["archived_jobs"], 65);
    assert_eq!(recent.len(), RECENT_ARCHIVES);
    assert_eq!(recent[0]["id"], "job-64");
    assert_eq!(recent[63]["id"], "job-1");
    assert!(recent.iter().all(|entry| entry.get("prompt").is_none()));
    assert_eq!(queue.archived("job-0").unwrap().unwrap()["status"], "returned");
}

#[test]
fn recent_archive_index_rejects_private_prompt_fields() {
    let directory = crate::supervisor::scoped::Directory::new().unwrap();
    let queue = Queue::open(&directory.0.join("queue")).unwrap();
    queue.update(|state| {
        state["recent_archives"] = json!([{"id":"old","status":"returned","prompt":"secret"}]);
        Ok(())
    }).unwrap();
    assert!(queue.load().is_err());
}

#[test]
fn invalid_decision_has_no_archive_state_or_claim_side_effects() {
    let directory = crate::supervisor::scoped::Directory::new().unwrap();
    let queue = Queue::open(&directory.0.join("queue")).unwrap();
    queue
        .update(|state| {
            state["jobs"] = json!([
        {"id":"old","prompt":"done","status":"returned"},
        {"id":"future","prompt":"wait","status":"queued","not_before":253402300799u64}]);
            Ok(())
        })
        .unwrap();
    let before = queue.load().unwrap();
    let decision = Decision {
        job: Some("future".into()),
        delay: 1,
        enqueue: None,
        archive: vec!["old".into()],
        state: Some(json!({"advanced":true})),
    };
    assert!(apply_decision(&queue, &directory.0, &decision, &Config::default()).is_err());
    assert_eq!(queue.load().unwrap(), before);
    assert!(queue.archived("old").unwrap().is_none());
    // Fits the policy-state byte ceiling, but the persisted strict decoder
    // would reject this collection. Refuse before publishing any archive.
    let decision=Decision{job:None,delay:1,enqueue:None,archive:vec!["old".into()],
        state:Some(json!({"wide":vec![0;4097]}))};
    let error=apply_decision(&queue,&directory.0,&decision,&Config::default()).unwrap_err();
    assert!(error.to_string().contains("array exceeds bound"),"{error}");
    assert_eq!(queue.load().unwrap(),before);
    assert!(queue.archived("old").unwrap().is_none());
}

#[test]
fn oversized_later_archive_does_not_publish_earlier_archive() {
    let directory = crate::supervisor::scoped::Directory::new().unwrap();
    let queue = Queue::open(&directory.0.join("queue")).unwrap();
    queue.update(|state| {
        state["jobs"] = json!([
            {"id":"first","prompt":"done","status":"returned"},
            {"id":"large","prompt":"done","status":"returned","result":"x".repeat(70000)}
        ]);
        Ok(())
    }).unwrap();
    let before = queue.load().unwrap();
    let decision = Decision { job: None, delay: 1, enqueue: None,
        archive: vec!["first".into(), "large".into()], state: None };
    assert!(apply_decision(&queue, &directory.0, &decision, &Config::default()).is_err());
    assert_eq!(queue.load().unwrap(), before);
    assert!(queue.archived("first").unwrap().is_none());
    assert!(queue.archived("large").unwrap().is_none());
}

#[test]
fn archive_aggregate_inode_limit_refuses_new_receipt_without_queue_change() {
    let directory = crate::supervisor::scoped::Directory::new().unwrap();
    let queue = Queue::open(&directory.0.join("queue")).unwrap();
    queue.update(|state| {
        state["jobs"] = json!([{"id":"next","prompt":"done","status":"returned"}]);
        Ok(())
    }).unwrap();
    for index in 0..ARCHIVE_MAX_RECORDS {
        fs::write(queue.root.join(".hrns").join(format!("archive-{index:04}.record")), b"x").unwrap();
    }
    assert_eq!(queue.dir.private_named_usage("archive-", ".record", usize::MAX, u64::MAX).unwrap().0,
        ARCHIVE_MAX_RECORDS);
    let before = queue.load().unwrap();
    let decision = Decision { job: None, delay: 1, enqueue: None,
        archive: vec!["next".into()], state: None };
    assert!(apply_decision(&queue, &directory.0, &decision, &Config::default()).is_err());
    assert_eq!(queue.load().unwrap(), before);
    assert!(queue.archived("next").unwrap().is_none());
    fs::remove_file(queue.root.join(".hrns/archive-0000.record")).unwrap();
    let job = before["jobs"][0].clone();
    let name = format!("archive-{:x}.record", Sha256::digest(b"next"));
    queue.dir.write_private(&name, &serde_json::to_vec(&job).unwrap()).unwrap();
    queue.archive(&job).unwrap(); // Idempotent crash reconciliation at the limit.
}

#[test]
fn archive_aggregate_byte_limit_refuses_batch_before_first_receipt() {
    let directory = crate::supervisor::scoped::Directory::new().unwrap();
    let queue = Queue::open(&directory.0.join("queue")).unwrap();
    queue.update(|state| {
        state["jobs"] = json!([
            {"id":"first","prompt":"done","status":"returned"},
            {"id":"second","prompt":"done","status":"returned"}
        ]);
        Ok(())
    }).unwrap();
    let filler = File::create(queue.root.join(".hrns/archive-filler.record")).unwrap();
    filler.set_len(ARCHIVE_MAX_BYTES - 100).unwrap();
    let before = queue.load().unwrap();
    let decision = Decision { job: None, delay: 1, enqueue: None,
        archive: vec!["first".into(), "second".into()], state: None };
    assert!(apply_decision(&queue, &directory.0, &decision, &Config::default()).is_err());
    assert_eq!(queue.load().unwrap(), before);
    assert!(queue.archived("first").unwrap().is_none());
    assert!(queue.archived("second").unwrap().is_none());
}

#[test]
fn turn_provenance_queued_prompts_only_read_typed_paths() {
    let directory = crate::supervisor::scoped::Directory::new().unwrap();
    let root = &directory.0;
    fs::create_dir(root.join("src")).unwrap();
    fs::write(root.join("src/example.rs"), "const PREVIEW_FIXTURE: usize = 1;\n").unwrap();
    let fixture = root.join("fixture.json");
    fs::write(&fixture, json!([
        {"role":"assistant","tool_calls":[{"id":"inspect","type":"function",
            "function":{"name":"inspect_project","arguments":"{}"}}]},
        {"role":"assistant","content":"Done."}
    ]).to_string()).unwrap();
    let prompt = "Look at src/example.rs and @other.png";
    for (session, origin, typed) in [("user", json!("user"), true),
        ("agent", json!("agent"), false), ("legacy", Value::Null, false)] {
        let mut args = Args::parse_from(std::iter::empty()).unwrap().unwrap();
        args.root = root.clone();
        args.preset = "full".into();
        args.session = session.into();
        args.fixture = Some(fixture.clone());
        args.extensions = Some(vec!["standard".into()]);
        let runtime = Runtime::new(&args, Config::load(&args).unwrap(), &JOB_CANCELLED).unwrap();
        run_queued_prompt(&runtime, &json!({"prompt":prompt,"prompt_origin":origin})).unwrap();
        drop(runtime);
        let state = crate::storage::Storage::load_snapshot(root, session).unwrap().unwrap();
        let user = &state["messages"][1];
        assert_eq!(crate::turn_input::message_user_text(user), if typed { prompt } else { "" });
        let user_images = crate::prompt_images::user_image_paths(&state);
        assert_eq!(user_images[1].contains(&"other.png".to_owned()), typed);
        let journal = crate::interactive::views::journal_tail(root, session).unwrap().unwrap();
        let user = journal.iter().find(|event| event["type"] == "user").unwrap();
        assert_eq!(user["original_input"].as_str(), typed.then_some(prompt));
        let result = journal.iter().find(|event| event["type"] == "tool_end").unwrap();
        assert_eq!(result["result"].as_str().unwrap().contains("PREVIEW_FIXTURE"), typed);
    }
}
