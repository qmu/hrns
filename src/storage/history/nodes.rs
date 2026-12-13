//! Content-addressed summary nodes. Active roots live in the atomic session snapshot.
use super::*;
use std::collections::{BTreeMap, BTreeSet};

const NODE_LIMIT: usize = 64 * 1024;
const NODE_BYTES: usize = 8 * 1024 * 1024;
const SUMMARY_LIMIT: usize = 16 * 1024;

fn node_name(session: &str, id: &str) -> Result<String> {
    Ok(name(session, id)?.replace(".txt", ".node.json"))
}

fn ids(value: &Value) -> Result<Vec<String>> {
    let array = value.as_array().context("invalid history node references")?;
    if array.len() > SEGMENT_COUNT { bail!("history node reference count exceeds bound"); }
    let mut seen = BTreeSet::new();
    array.iter().map(|v| {
        let id = v.as_str().context("invalid history node id")?;
        name("main", id)?;
        if !seen.insert(id) { bail!("duplicate history node reference"); }
        Ok(id.to_owned())
    }).collect()
}

#[derive(Clone)]
struct Node { source: String, summary: String, children: Vec<String>, depth: u64 }

fn load_node(dir: &crate::confined::Confined, session: &str, id: &str) -> Result<Node> {
    let mut bytes = Vec::new();
    dir.private_file(&node_name(session,id)?,libc::O_RDONLY)?
        .take(NODE_LIMIT as u64 + 1).read_to_end(&mut bytes)?;
    if bytes.len() > NODE_LIMIT || format!("{:x}",Sha256::digest(&bytes)) != id {
        bail!("history node digest mismatch or size exceeds bound");
    }
    let value = crate::json_bounds::parse(&bytes)?;
    let source = value["source"].as_str().context("invalid history source")?.to_owned();
    let summary = value["summary"].as_str().context("invalid history summary")?.to_owned();
    let children = ids(&value["children"])?;
    let depth = value["depth"].as_u64().context("invalid history depth")?;
    if value["version"] != 1 || summary.len() > SUMMARY_LIMIT || !(1..=128).contains(&depth) {
        bail!("invalid history node schema");
    }
    // Availability is not a source-content verification; history_read verifies source bytes.
    let size = dir.private_file(&name(session,&source)?,libc::O_RDONLY)?.metadata()?.len();
    if size > SEGMENT_LIMIT as u64 { bail!("history source exceeds bound"); }
    Ok(Node { source, summary, children, depth })
}

struct Graph { nodes: BTreeMap<String,Node>, order: Vec<(String,Option<String>)> }
fn graph(dir: &crate::confined::Confined, session: &str, roots: &[String], cancelled: &AtomicBool) -> Result<Graph> {
    let mut nodes = BTreeMap::new(); let mut order = Vec::new();
    let mut pending: Vec<_> = roots.iter().rev().map(|id|(id.clone(),None)).collect();
    while let Some((id,parent)) = pending.pop() {
        check(cancelled)?;
        if nodes.contains_key(&id) { continue; }
        if nodes.len() >= SEGMENT_COUNT { bail!("history graph exceeds 128 nodes"); }
        let node = load_node(dir,session,&id)?;
        pending.extend(node.children.iter().rev().map(|child|(child.clone(),Some(id.clone()))));
        order.push((id.clone(),parent)); nodes.insert(id,node);
    }
    for node in nodes.values() {
        let depth = node.children.iter().map(|child|nodes[child].depth).max().unwrap_or(0);
        if node.depth != depth + 1 { bail!("history graph depth mismatch or cycle"); }
    }
    Ok(Graph { nodes, order })
}

impl Storage {
    pub fn commit_history(&self, session: &str, source: &str, summary: &str, roots: &Value,
                          cancelled: &AtomicBool) -> Result<Value> {
        check(cancelled)?;
        if summary.len() > SUMMARY_LIMIT { bail!("history summary exceeds 16 KiB"); }
        let roots = ids(roots)?;
        let dir = self.dir.as_ref().context("history unavailable in ephemeral storage")?;
        let prior = graph(dir,session,&roots,cancelled)?;
        // A child must actually occur as an exact summary in the new source; text IDs alone
        // do not create edges. All roles remain historical data, never new authority.
        let mut bytes = Vec::new();
        dir.private_file(&name(session,source)?,libc::O_RDONLY)?
            .take(SEGMENT_LIMIT as u64 + 1).read_to_end(&mut bytes)?;
        check(cancelled)?;
        if bytes.len() > SEGMENT_LIMIT || format!("{:x}",Sha256::digest(&bytes)) != source {
            bail!("history source digest mismatch");
        }
        let messages = crate::json_bounds::parse(&bytes)?;
        let messages = messages.as_array().context("history source is not a message array")?;
        let mut children = Vec::new(); let mut retained = Vec::new();
        for root in roots {
            let node = &prior.nodes[&root];
            if messages.iter().any(|m|m["role"]=="user" && m["content"].as_str()==Some(&node.summary)) {
                children.push(root);
            } else { retained.push(root); }
        }
        let depth = children.iter().map(|id|prior.nodes[id].depth).max().unwrap_or(0)+1;
        if depth > 128 { bail!("history graph depth exceeds bound"); }
        let record = serde_json::json!({"version":1,"source":source,"summary":summary,"children":children,"depth":depth});
        let data = serde_json::to_vec(&record)?;
        if data.len() > NODE_LIMIT { bail!("history node exceeds 64 KiB"); }
        let id = format!("{:x}",Sha256::digest(&data));
        let filename = node_name(session,&id)?;
        match dir.private_file(&filename,libc::O_RDONLY) {
            Ok(_) => { graph(dir,session,std::slice::from_ref(&id),cancelled)?; }
            Err(e) if e.kind()==std::io::ErrorKind::NotFound => {
                let mut count = 1; let mut bytes = data.len();
                for entry in dir.names(4096)? {
                    check(cancelled)?;
                    let leaf = entry.to_string_lossy();
                    if leaf.starts_with("recall-") && leaf.ends_with(".node.json") {
                        count += 1;
                        bytes = bytes.checked_add(dir.private_file(&leaf,libc::O_RDONLY)?.metadata()?.len() as usize)
                            .context("history node quota overflow")?;
                    }
                }
                if count > SEGMENT_COUNT || bytes > NODE_BYTES { bail!("history node workspace quota (128 / 8 MiB)"); }
                check(cancelled)?;
                dir.write_private(&filename,&data)?;
            }
            Err(e) => return Err(e.into()),
        }
        let mut roots = vec![id.clone()]; roots.append(&mut retained);
        if roots.len() > SEGMENT_COUNT { bail!("history root count exceeds bound"); }
        Ok(serde_json::json!({"id":id,"source":source,"depth":depth,"roots":roots}))
    }

    pub fn map_history(&self, session: &str, node: Option<&str>, offset: usize, limit: usize,
                       cancelled: &AtomicBool) -> Result<Value> {
        let dir = self.dir.as_ref().context("history unavailable in ephemeral storage")?;
        map(dir,session,&self.load(session)?.unwrap_or(Value::Null),node,offset,limit,cancelled)
    }

    /// Search at most four active source nodes, verifying each source before
    /// releasing a match. Pagination bounds work; summaries are never searched.
    /// `page` is the match offset and the result allocation in bytes.
    pub fn search_history_tree(&self, session: &str, node: Option<&str>, page: (usize, usize),
                               query: &str, generation: Option<&str>,
                               cancelled: &AtomicBool) -> Result<Value> {
        let (offset, limit) = page;
        if !(4096..=65536).contains(&limit) {bail!("invalid history search allocation");}
        if query.is_empty() || query.len()>256 {bail!("history query must be 1–256 UTF-8 bytes");}
        if offset>0 && generation.is_none() {bail!("history search continuation requires generation");}
        let dir=self.dir.as_ref().context("history unavailable in ephemeral storage")?;
        let state=self.load(session)?.unwrap_or(Value::Null);
        let active=active_graph(dir,session,&state,cancelled)?;
        let expected=format!("{:x}",Sha256::digest(serde_json::to_vec(&serde_json::json!([
            state.get("history_roots").cloned().unwrap_or(serde_json::json!([])),node,query]))?));
        if generation.is_some_and(|given|given!=expected) {bail!("history search generation changed; restart at offset 0");}
        let view=match node {
            Some(id)=>{
                if !active.nodes.contains_key(id) {bail!("history node is not reachable from active roots");}
                graph(dir,session,&[id.to_owned()],cancelled)?
            },None=>active,
        };
        if offset>view.order.len() {bail!("history search offset exceeds node count");}
        // JSON escaping can expand content sixfold; reserve per-page identities.
        let page_limit=((limit.saturating_sub(512)/4).saturating_sub(512)/6).clamp(4,256);
        let mut matches=Vec::new();let mut next=offset;
        for (id,_) in view.order.iter().skip(offset).take(4) {
            check(cancelled)?;
            let page=super::read_page(dir,session,&view.nodes[id].source,0,page_limit,Some(query.as_bytes()),cancelled)?;
            next+=1;
            if page["match_found"]==true {matches.push(serde_json::json!({"node":id,"source_page":page}));}
        }
        let result=serde_json::json!({"matches":matches,"generation":expected,"next_offset":next,
            "eof":next==view.order.len(),"nodes_scanned":next-offset,"total_nodes":view.order.len(),
            "historical_data":true,"scope":"first literal match per scanned original source; not current verification"});
        if serde_json::to_vec(&result)?.len()>limit {bail!("history search response exceeds allocation");}
        check(cancelled)?;
        Ok(result)
    }

    pub fn read_history_summary(&self, session: &str, id: &str, offset: u64, limit: usize,
                                cancelled: &AtomicBool) -> Result<Value> {
        let dir=self.dir.as_ref().context("history unavailable in ephemeral storage")?;
        summary_page(dir,session,&self.load(session)?.unwrap_or(Value::Null),id,offset,limit,cancelled)
    }

    #[cfg(feature="full")]
    pub fn history_summary_snapshot(root: &Path, session: &str, id: &str, offset: u64) -> Result<Value> {
        let state=Self::load_snapshot(root,session)?.unwrap_or(Value::Null);
        let dir=crate::confined::Confined::private_state_existing(root)?;
        summary_page(&dir,session,&state,id,offset,6144,&AtomicBool::new(false))
    }

    #[cfg(feature="full")]
    pub fn history_source_snapshot(root: &Path, session: &str, source: &str, offset: u64, query: Option<&str>) -> Result<Value> {
        if query.is_some_and(|q|q.is_empty() || q.len()>256) { bail!("history query must be 1–256 UTF-8 bytes"); }
        let state = Self::load_snapshot(root,session)?.unwrap_or(Value::Null);
        let dir = crate::confined::Confined::private_state_existing(root)?;
        let signal = AtomicBool::new(false);
        let active = active_graph(&dir,session,&state,&signal)?;
        if !active.nodes.values().any(|node|node.source==source) {
            bail!("history source is not reachable from active roots");
        }
        super::read_page(&dir,session,source,offset,6144,query.map(str::as_bytes),&signal)
    }

    #[cfg(feature="full")]
    pub fn history_map_snapshot(root: &Path, session: &str, node: Option<&str>, offset: usize) -> Result<Value> {
        let state = Self::load_snapshot(root,session)?.unwrap_or(Value::Null);
        let dir = crate::confined::Confined::private_state_existing(root)?;
        map(&dir,session,&state,node,offset,4096,&AtomicBool::new(false))
    }
}

fn summary_page(dir: &crate::confined::Confined, session: &str, state: &Value, id: &str,
                offset: u64, limit: usize, cancelled: &AtomicBool) -> Result<Value> {
    if !(4..=PAGE_LIMIT).contains(&limit) {bail!("invalid history summary allocation");}
    let active=active_graph(dir,session,state,cancelled)?;
    let node=active.nodes.get(id).context("history summary is not reachable from active roots")?;
    if offset>node.summary.len() as u64 {bail!("history summary offset exceeds bound");}
    let start=offset as usize;
    if !node.summary.is_char_boundary(start) {bail!("history summary offset is not a UTF-8 boundary");}
    let mut end=(start+limit).min(node.summary.len());
    while !node.summary.is_char_boundary(end) {end-=1;}
    Ok(serde_json::json!({"id":id,"kind":"summary","byte_offset":offset,
        "next_byte_offset":end,"stored_bytes":node.summary.len(),"eof":end==node.summary.len(),
        "sha256_verified":true,"historical_data":true,"content":&node.summary[start..end]}))
}

fn active_graph(dir: &crate::confined::Confined, session: &str, state: &Value, cancelled: &AtomicBool) -> Result<Graph> {
    let roots = state.get("history_roots").map(ids).transpose()?.unwrap_or_default();
    let active = graph(dir,session,&roots,cancelled)?;
    for root in &roots {
        if !state["messages"].as_array().is_some_and(|messages| messages.iter().any(|m|
            m["role"]=="user" && m["content"].as_str()==Some(&active.nodes[root].summary))) {
            bail!("history root does not match active conversation");
        }
    }
    Ok(active)
}

fn map(dir: &crate::confined::Confined, session: &str, state: &Value, selected: Option<&str>,
       offset: usize, limit: usize, cancelled: &AtomicBool) -> Result<Value> {
    if !(512..=65536).contains(&limit) { bail!("invalid history map allocation"); }
    let active = active_graph(dir,session,state,cancelled)?;
    let generation = match selected {
        Some(id) => id.to_owned(),
        None => format!("{:x}",Sha256::digest(serde_json::to_vec(&state.get("history_roots").cloned().unwrap_or(serde_json::json!([])))?)),
    };
    let view = match selected {
        Some(id) => {
            if !active.nodes.contains_key(id) { bail!("history node is not reachable from active roots"); }
            graph(dir,session,&[id.to_owned()],cancelled)?
        }
        None => active,
    };
    if offset > view.order.len() { bail!("history map offset exceeds node count"); }
    let mut result = serde_json::json!({"nodes":[],"total_nodes":view.order.len(),"next_offset":offset,
        "eof":offset==view.order.len(),"historical_data":true,"generation":generation});
    for (index,(id,parent)) in view.order.iter().enumerate().skip(offset).take(16) {
        check(cancelled)?;
        let node = &view.nodes[id];
        let mut excerpt: String = node.summary.chars().take(256).collect();
        loop {
            let row = serde_json::json!({"id":id,"parent_id":parent,"source":node.source,"depth":node.depth,
                "children":node.children.len(),"summary_excerpt":excerpt,"summary_truncated":excerpt.len()<node.summary.len()});
            let rows = result["nodes"].as_array_mut().unwrap(); rows.push(row);
            result["next_offset"] = serde_json::json!(index+1);
            result["eof"] = serde_json::json!(index+1==view.order.len());
            if serde_json::to_vec(&result)?.len() <= limit { break; }
            result["nodes"].as_array_mut().unwrap().pop();
            result["next_offset"] = serde_json::json!(index);
            result["eof"] = Value::Bool(false);
            if !result["nodes"].as_array().unwrap().is_empty() { return Ok(result); }
            if excerpt.is_empty() { bail!("history map allocation cannot hold node identity"); }
            excerpt = excerpt.chars().take(excerpt.chars().count()/2).collect();
        }
    }
    Ok(result)
}
