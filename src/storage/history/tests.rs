use super::*;
use std::{fs, path::PathBuf, sync::atomic::AtomicU64};
use std::os::unix::fs::symlink;

static CANCEL: AtomicBool = AtomicBool::new(false);
struct Tree(PathBuf);
impl Tree {
    fn new() -> Self {
        static NEXT: AtomicU64 = AtomicU64::new(0);
        let path = std::env::temp_dir().join(format!("hrns-history-{}-{}", std::process::id(), NEXT.fetch_add(1, Ordering::Relaxed)));
        fs::create_dir(&path).unwrap();
        Self(path)
    }
}
impl Drop for Tree {
    fn drop(&mut self) { let _ = fs::remove_dir_all(&self.0); }
}

#[test]
fn multi_megabyte_source_roundtrips_after_restart_with_session_isolation() {
    let tree = Tree::new();
    let text = "雪\n\"\\\u{1}".repeat(310_000);
    assert!(text.len() > 2 * 1024 * 1024);
    let store = Storage::open(&tree.0).unwrap();
    let receipt = store.save_history("main", &text, &CANCEL).unwrap();
    let id = receipt["id"].as_str().unwrap().to_owned();
    assert_eq!(store.save_history("main", &text, &CANCEL).unwrap(), receipt);
    drop(store);
    let store = super::super::tests::reopen(&tree.0);
    assert!(store.read_history("other", &id, 0, 16, &CANCEL).is_err());
    let mut recovered = String::new();
    let mut offset = 0;
    loop {
        let page = store.read_history("main", &id, offset, PAGE_LIMIT, &CANCEL).unwrap();
        assert_eq!(page["sha256_verified"], true);
        recovered.push_str(page["content"].as_str().unwrap());
        let next = page["next_byte_offset"].as_u64().unwrap();
        assert!(next > offset);
        offset = next;
        if page["eof"] == true { break; }
    }
    assert_eq!(recovered, text);
    assert!(store.read_history("main", &id, 1, 4, &CANCEL).is_err());
    assert_eq!(store.read_history("main", &id, offset, 4, &CANCEL).unwrap()["content"], "");
    assert!(store.read_history("main", &id, offset+1, 4, &CANCEL).is_err());
}

#[test]
fn identical_prefixes_are_distinct_and_corrupt_sources_are_never_replaced_or_returned() {
    let tree = Tree::new(); let store = Storage::open(&tree.0).unwrap();
    let prefix = "same".repeat(100);
    let one = store.save_history("main", &(prefix.clone()+"one"), &CANCEL).unwrap();
    let two = store.save_history("main", &(prefix.clone()+"two"), &CANCEL).unwrap();
    assert_ne!(one["id"], two["id"]);
    let id = one["id"].as_str().unwrap();
    let path = tree.0.join(".hrns").join(name("main", id).unwrap());
    fs::write(&path, "damaged").unwrap();
    assert!(store.read_history("main", id, 0, 16, &CANCEL).unwrap_err().to_string().contains("digest mismatch"));
    assert!(store.save_history("main", &(prefix+"one"), &CANCEL).is_err());
    assert_eq!(fs::read_to_string(path).unwrap(), "damaged");
    assert!(store.read_history("main", "../secret", 0, 16, &CANCEL).is_err());
}

#[test]
fn source_quota_cancellation_and_ephemeral_storage_fail_before_publication() {
    let tree = Tree::new(); let store = Storage::open(&tree.0).unwrap();
    assert!(store.save_history("main", &"x".repeat(SEGMENT_LIMIT+1), &CANCEL).is_err());
    assert!(store.save_history("main", "cancelled", &AtomicBool::new(true)).is_err());
    for i in 0..SEGMENT_COUNT {
        store.dir.as_ref().unwrap().write_private(&format!("recall-filler-{i}.txt"), b"").unwrap();
    }
    assert!(store.save_history("main", "new", &CANCEL).unwrap_err().to_string().contains("quota"));
    assert!(!tree.0.join(".hrns").join(name("main", &format!("{:x}", Sha256::digest(b"new"))).unwrap()).exists());
    let large = Tree::new(); let large_store = Storage::open(&large.0).unwrap();
    for i in 0..16 {
        let dir = large_store.dir.as_ref().unwrap();
        let leaf = format!("recall-large-{i}.txt");
        dir.write_private(&leaf, b"").unwrap();
        dir.private_file(&leaf, libc::O_WRONLY).unwrap().set_len(SEGMENT_LIMIT as u64).unwrap();
    }
    assert!(large_store.save_history("main", "new", &CANCEL).unwrap_err().to_string().contains("quota"));
    let ephemeral = Tree::new();
    let store = Storage::ephemeral(&ephemeral.0, "main", None).unwrap();
    assert!(store.save_history("main", "not durable", &CANCEL).is_err());
    assert_eq!(fs::read_dir(&ephemeral.0).unwrap().count(), 0);
}

#[test]
fn unsafe_sources_do_not_expose_external_files() {
    let tree = Tree::new(); let outside = Tree::new(); let store = Storage::open(&tree.0).unwrap();
    let text = "external-private-data";
    let id = format!("{:x}", Sha256::digest(text.as_bytes()));
    let path = tree.0.join(".hrns").join(name("main", &id).unwrap());
    let secret = outside.0.join("secret"); fs::write(&secret, text).unwrap();
    symlink(&secret, &path).unwrap();
    assert!(store.read_history("main", &id, 0, 64, &CANCEL).is_err());
    assert!(store.save_history("main", text, &CANCEL).is_err());
    fs::remove_file(&path).unwrap(); fs::hard_link(&secret, &path).unwrap();
    assert!(store.read_history("main", &id, 0, 64, &CANCEL).is_err());
    assert_eq!(fs::read_to_string(secret).unwrap(), text);
}

fn source(store: &Storage, messages: Value) -> String {
    store.save_history("main", &messages.to_string(), &CANCEL).unwrap()["id"].as_str().unwrap().to_owned()
}
fn publish(store: &Storage, node: &Value, summaries: &[&str]) {
    let mut messages = vec![serde_json::json!({"role":"system","content":"system"})];
    messages.extend(summaries.iter().map(|s|serde_json::json!({"role":"user","content":s})));
    store.save("main", &serde_json::json!({"messages":messages,"history_roots":node["roots"]})).unwrap();
}

#[test]
fn summary_graph_survives_reopen_and_pages_to_original_sources_without_role_promotion() {
    let tree = Tree::new(); let store = Storage::open(&tree.0).unwrap();
    let a = source(&store,serde_json::json!([{"role":"user","content":"Original constraint 雪"}]));
    let one = store.commit_history("main",&a,"Earlier failed check.",&serde_json::json!([]),&CANCEL).unwrap();
    let b = source(&store,serde_json::json!([{"role":"user","content":"Earlier failed check."},{"role":"user","content":"Next task"}]));
    let summary = "雪\n\"\\\u{1}".repeat(100);
    let two = store.commit_history("main",&b,&summary,&one["roots"],&CANCEL).unwrap();
    assert_eq!(two["depth"],2);
    publish(&store,&two,&[&summary]);
    let orphan_source = source(&store,serde_json::json!([{"role":"user","content":"Uncommitted work"}]));
    let orphan = store.commit_history("main",&orphan_source,"Not published.",&serde_json::json!([]),&CANCEL).unwrap();
    assert!(store.map_history("main",Some(orphan["id"].as_str().unwrap()),0,512,&CANCEL).is_err());
    drop(store);
    let store = super::super::tests::reopen(&tree.0);
    let mut rows = Vec::new(); let mut offset=0;
    loop {
        let page = store.map_history("main",None,offset,512,&CANCEL).unwrap();
        assert!(serde_json::to_vec(&page).unwrap().len()<=512);
        assert_eq!(page["historical_data"],true);
        rows.extend(page["nodes"].as_array().unwrap().clone());
        let next=page["next_offset"].as_u64().unwrap() as usize;
        assert!(page["eof"]==true || next>offset); offset=next;
        if page["eof"]==true {break;}
    }
    assert_eq!(rows.len(),2);
    assert_eq!(rows[0]["id"],two["id"]); assert_eq!(rows[1]["id"],one["id"]);
    assert_eq!(rows[1]["parent_id"],two["id"]);
    let mut restored=String::new();let mut byte_offset=0;
    loop {
        let page=store.read_history_summary("main",two["id"].as_str().unwrap(),byte_offset,16,&CANCEL).unwrap();
        assert_eq!(page["kind"],"summary");assert_eq!(page["historical_data"],true);
        restored.push_str(page["content"].as_str().unwrap());byte_offset=page["next_byte_offset"].as_u64().unwrap();
        if page["eof"]==true {break;}
    }
    assert_eq!(restored,summary);
    assert!(store.read_history_summary("main",two["id"].as_str().unwrap(),1,16,&CANCEL).is_err());
    assert!(store.read_history_summary("other",two["id"].as_str().unwrap(),0,16,&CANCEL).is_err());
    assert!(store.read_history_summary("main",orphan["id"].as_str().unwrap(),0,16,&CANCEL).is_err());
    let page = store.read_history("main",rows[1]["source"].as_str().unwrap(),0,PAGE_LIMIT,&CANCEL).unwrap();
    let original: Value = serde_json::from_str(page["content"].as_str().unwrap()).unwrap();
    assert_eq!(original[0]["content"],"Original constraint 雪");
    assert_eq!(original[0]["role"],"user");
    assert_eq!(store.map_history("main",Some(one["id"].as_str().unwrap()),0,512,&CANCEL).unwrap()["total_nodes"],1);
    assert_eq!(store.map_history("other",None,0,512,&CANCEL).unwrap()["total_nodes"],0);
    assert!(store.map_history("other",Some(one["id"].as_str().unwrap()),0,512,&CANCEL).is_err());
}

#[test]
fn forest_keeps_unconsumed_roots_and_textual_ids_do_not_create_edges() {
    let tree=Tree::new();let store=Storage::open(&tree.0).unwrap();
    let a=source(&store,serde_json::json!([{"role":"user","content":"First task"}]));
    let one=store.commit_history("main",&a,"First summary",&serde_json::json!([]),&CANCEL).unwrap();
    let b=source(&store,serde_json::json!([{"role":"assistant","content":"First summary"},{"role":"user","content":one["id"]}]));
    let two=store.commit_history("main",&b,"Second summary",&one["roots"],&CANCEL).unwrap();
    assert_eq!(two["depth"],1);assert_eq!(two["roots"].as_array().unwrap().len(),2);
    publish(&store,&two,&["Second summary","First summary"]);
    assert_eq!(store.map_history("main",None,0,4096,&CANCEL).unwrap()["total_nodes"],2);
    let c=source(&store,serde_json::json!([{"role":"user","content":"First summary"}]));
    let three=store.commit_history("main",&c,"Third summary",&two["roots"],&CANCEL).unwrap();
    assert_eq!(three["depth"],2);assert_eq!(three["roots"].as_array().unwrap().len(),2);
    publish(&store,&three,&["Third summary","Second summary"]);
    assert_eq!(store.map_history("main",None,0,4096,&CANCEL).unwrap()["total_nodes"],3);
}

#[test]
fn missing_or_corrupt_nodes_and_unbound_roots_are_never_shown_as_valid() {
    let tree=Tree::new();let store=Storage::open(&tree.0).unwrap();
    let a=source(&store,serde_json::json!([{"role":"user","content":"First task"}]));
    let one=store.commit_history("main",&a,"First summary",&serde_json::json!([]),&CANCEL).unwrap();
    let b=source(&store,serde_json::json!([{"role":"user","content":"First summary"}]));
    let two=store.commit_history("main",&b,"Second summary",&one["roots"],&CANCEL).unwrap();
    publish(&store,&two,&["Wrong active summary"]);
    assert!(store.map_history("main",None,0,512,&CANCEL).unwrap_err().to_string().contains("active conversation"));
    publish(&store,&two,&["Second summary"]);
    let path=tree.0.join(".hrns").join(name("main",one["id"].as_str().unwrap()).unwrap().replace(".txt",".node.json"));
    let original=fs::read(&path).unwrap();fs::write(&path,b"changed").unwrap();
    assert!(store.map_history("main",None,0,4096,&CANCEL).is_err());
    assert!(store.commit_history("main",&a,"First summary",&serde_json::json!([]),&CANCEL).is_err());
    assert_eq!(fs::read(&path).unwrap(),b"changed");
    fs::remove_file(&path).unwrap();assert!(store.map_history("main",None,0,4096,&CANCEL).is_err());
    store.dir.as_ref().unwrap().write_private(path.file_name().unwrap().to_str().unwrap(),&original).unwrap();
    assert_eq!(store.map_history("main",None,0,4096,&CANCEL).unwrap()["total_nodes"],2);
    let invalid=serde_json::json!({"version":1,"source":a,"summary":"Bad depth","children":[one["id"]],"depth":1});
    let bytes=serde_json::to_vec(&invalid).unwrap();let bad_id=format!("{:x}",Sha256::digest(&bytes));
    store.dir.as_ref().unwrap().write_private(&name("main",&bad_id).unwrap().replace(".txt",".node.json"),&bytes).unwrap();
    publish(&store,&serde_json::json!({"roots":[bad_id]}),&["Bad depth"]);
    assert!(store.map_history("main",None,0,4096,&CANCEL).unwrap_err().to_string().contains("depth mismatch"));
}

#[test]
fn metadata_quota_and_source_corruption_preserve_the_published_roots() {
    let tree=Tree::new();let store=Storage::open(&tree.0).unwrap();
    let a=source(&store,serde_json::json!([{"role":"user","content":"First task"}]));
    let one=store.commit_history("main",&a,"First summary",&serde_json::json!([]),&CANCEL).unwrap();
    publish(&store,&one,&["First summary"]);let before=store.load("main").unwrap();
    let b=source(&store,serde_json::json!([{"role":"user","content":"First summary"}]));
    let path=tree.0.join(".hrns").join(name("main",&b).unwrap());
    fs::write(path,b"corrupt source").unwrap();
    assert!(store.commit_history("main",&b,"Second summary",&one["roots"],&CANCEL).is_err());
    assert_eq!(store.load("main").unwrap(),before);
    let dir=store.dir.as_ref().unwrap();
    dir.write_private("recall-large.node.json",b"").unwrap();
    dir.private_file("recall-large.node.json",libc::O_WRONLY).unwrap().set_len(8*1024*1024).unwrap();
    assert!(store.commit_history("main",&a,"Second summary",&serde_json::json!([]),&CANCEL).unwrap_err().to_string().contains("quota"));
    fs::remove_file(tree.0.join(".hrns/recall-large.node.json")).unwrap();
    for i in 0..127 {store.dir.as_ref().unwrap().write_private(&format!("recall-filler-{i}.node.json"),b"").unwrap();}
    assert!(store.commit_history("main",&a,"Second summary",&serde_json::json!([]),&CANCEL).unwrap_err().to_string().contains("quota"));
    assert_eq!(store.load("main").unwrap(),before);
    assert!(store.commit_history("main",&a,"First summary",&serde_json::json!([one["id"],one["id"]]),&CANCEL).is_err());
}

#[test]
fn literal_search_crosses_buffers_and_preserves_verified_byte_pagination() {
    let tree=Tree::new();let store=Storage::open(&tree.0).unwrap();
    let text="x".repeat(16382)+"雪aaab tail 雪aaab終";
    let receipt=store.save_history("main",&text,&CANCEL).unwrap();let id=receipt["id"].as_str().unwrap();
    let page=store.search_history("main",id,0,8,"雪aaab",&CANCEL).unwrap();
    assert_eq!(page["byte_offset"],16382);assert_eq!(page["content"],"雪aaab ");
    assert_eq!(page["match_found"],true);assert_eq!(page["sha256_verified"],true);
    let next=page["next_byte_offset"].as_u64().unwrap();
    let tail=store.read_history("main",id,next,64,&CANCEL).unwrap();
    assert_eq!(tail["content"],"tail 雪aaab終");
    let second=store.search_history("main",id,next,64,"雪aaab",&CANCEL).unwrap();
    assert_eq!(second["content"],"雪aaab終");assert_eq!(second["eof"],true);
    let absent=store.search_history("main",id,0,64,"not present",&CANCEL).unwrap();
    assert_eq!(absent["content"],"");assert_eq!(absent["match_found"],false);
    assert_eq!(absent["byte_offset"],text.len());assert_eq!(absent["eof"],true);
    assert!(store.search_history("other",id,0,64,"雪",&CANCEL).is_err());
    assert!(store.search_history("main",id,16383,64,"tail",&CANCEL).is_err());
    assert!(store.search_history("main",id,0,64,"",&CANCEL).is_err());
    assert!(store.search_history("main",id,0,64,&"雪".repeat(86),&CANCEL).is_err());
    // A previously found prefix cannot hide later corruption.
    let path=tree.0.join(".hrns").join(name("main",id).unwrap());
    let mut damaged=text.into_bytes();*damaged.last_mut().unwrap()=b'x';fs::write(path,damaged).unwrap();
    assert!(store.search_history("main",id,0,64,"雪aaab",&CANCEL).unwrap_err().to_string().contains("digest mismatch"));
}

#[test]
fn search_handles_overlapping_prefixes_and_small_unicode_pages_without_losing_bytes() {
    let tree=Tree::new();let store=Storage::open(&tree.0).unwrap();
    let text="a".repeat(16384)+"ab雪雪 done";
    let receipt=store.save_history("main",&text,&CANCEL).unwrap();let id=receipt["id"].as_str().unwrap();
    let page=store.search_history("main",id,0,4,"aaab雪雪",&CANCEL).unwrap();
    assert_eq!(page["byte_offset"],16382);assert_eq!(page["content"],"aaab");
    let tail=store.read_history("main",id,page["next_byte_offset"].as_u64().unwrap(),64,&CANCEL).unwrap();
    assert_eq!(tail["content"],"雪雪 done");
    assert!(store.search_history("main",id,0,64,"aaab",&AtomicBool::new(true)).is_err());
}

fn search_chain(store:&Storage,count:usize)->(Value,String) {
    let original=source(store,serde_json::json!([{"role":"tool","content":"雪-ORIGINAL-CONSTRAINT is historical data"}]));
    let mut node=store.commit_history("main",&original,"summary 0",&serde_json::json!([]),&CANCEL).unwrap();
    for i in 1..count {
        let text=format!("summary {}",i-1);
        let id=source(store,serde_json::json!([{"role":"user","content":text}]));
        node=store.commit_history("main",&id,&format!("summary {i}"),&node["roots"],&CANCEL).unwrap();
    }
    publish(store,&node,&[&format!("summary {}",count-1)]);
    (node,original)
}

#[test]
fn tree_search_pages_past_empty_results_to_nested_original_after_restart() {
    let tree=Tree::new();let store=Storage::open(&tree.0).unwrap();
    let (_,original)=search_chain(&store,6);drop(store);
    let store=super::super::tests::reopen(&tree.0);
    let before=store.load("main").unwrap();
    let first=store.search_history_tree("main",None,(0,4096),"雪-ORIGINAL-CONSTRAINT",None,&CANCEL).unwrap();
    assert_eq!(first["nodes_scanned"],4);assert_eq!(first["matches"],serde_json::json!([]));assert_eq!(first["eof"],false);
    let last=store.search_history_tree("main",None,(4,4096),"雪-ORIGINAL-CONSTRAINT",first["generation"].as_str(),&CANCEL).unwrap();
    assert_eq!(last["nodes_scanned"],2);assert_eq!(last["eof"],true);
    let page=&last["matches"][0]["source_page"];
    assert_eq!(page["id"],original);assert_eq!(page["sha256_verified"],true);
    assert!(page["content"].as_str().unwrap().starts_with("雪-ORIGINAL-CONSTRAINT"));
    let full=store.read_history("main",&original,0,65536,&CANCEL).unwrap();
    let start=page["byte_offset"].as_u64().unwrap() as usize;let end=page["next_byte_offset"].as_u64().unwrap() as usize;
    assert_eq!(page["content"],&full["content"].as_str().unwrap()[start..end]);
    assert!(serde_json::to_vec(&last).unwrap().len()<=4096);assert_eq!(store.load("main").unwrap(),before);
}

#[test]
fn tree_search_continuation_binds_query_subtree_and_current_roots() {
    let tree=Tree::new();let store=Storage::open(&tree.0).unwrap();let (node,_)=search_chain(&store,6);
    let first=store.search_history_tree("main",None,(0,4096),"absent",None,&CANCEL).unwrap();
    let generation=first["generation"].as_str();
    assert!(store.search_history_tree("main",None,(4,4096),"absent",None,&CANCEL).is_err());
    assert!(store.search_history_tree("main",None,(4,4096),"changed",generation,&CANCEL).is_err());
    assert!(store.search_history_tree("main",node["id"].as_str(),(4,4096),"absent",generation,&CANCEL).is_err());
    store.save("main",&serde_json::json!({"messages":[],"history_roots":[]})).unwrap();
    assert!(store.search_history_tree("main",None,(4,4096),"absent",generation,&CANCEL).is_err());
}

#[test]
fn tree_search_does_not_search_summaries_or_orphans_or_other_sessions() {
    let tree=Tree::new();let store=Storage::open(&tree.0).unwrap();let (node,_)=search_chain(&store,1);
    // The active summary contains this string; its original source does not.
    let page=store.search_history_tree("main",None,(0,4096),"summary 0",None,&CANCEL).unwrap();
    assert_eq!(page["matches"],serde_json::json!([]));
    let orphan_source=source(&store,serde_json::json!([{"role":"user","content":"secret orphan"}]));
    let orphan=store.commit_history("main",&orphan_source,"orphan",&serde_json::json!([]),&CANCEL).unwrap();
    assert!(store.search_history_tree("main",orphan["id"].as_str(),(0,4096),"secret",None,&CANCEL).is_err());
    assert!(store.search_history_tree("other",node["id"].as_str(),(0,4096),"雪",None,&CANCEL).is_err());
    assert_eq!(store.search_history_tree("other",None,(0,4096),"雪",None,&CANCEL).unwrap()["total_nodes"],0);
}

#[test]
fn tree_search_rejects_corrupt_sources_cancellation_and_invalid_bounds() {
    let tree=Tree::new();let store=Storage::open(&tree.0).unwrap();let (_,original)=search_chain(&store,2);
    for (limit,query,offset) in [(4095,"snow",0),(4096,"",0),(4096,"snow",3)] {
        assert!(store.search_history_tree("main",None,(offset,limit),query,None,&CANCEL).is_err());
    }
    assert!(store.search_history_tree("main",None,(0,4096),&"x".repeat(257),None,&CANCEL).is_err());
    let cancel=AtomicBool::new(true);
    assert!(store.search_history_tree("main",None,(0,4096),"雪",None,&cancel).is_err());
    let path=tree.0.join(".hrns").join(name("main",&original).unwrap());fs::write(&path,"corrupt").unwrap();
    assert!(store.search_history_tree("main",None,(0,4096),"absent",None,&CANCEL).unwrap_err().to_string().contains("digest mismatch"));
    assert_eq!(fs::read_to_string(path).unwrap(),"corrupt");
}
