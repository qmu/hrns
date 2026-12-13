use std::collections::{BTreeMap,BTreeSet};
#[derive(Clone,Debug)]
pub struct Job {pub id:String,pub cost:u32,pub deps:Vec<String>}
fn id_ok(id:&str)->bool {
    let b=id.as_bytes();!b.is_empty()&&b.len()<=16&&b[0].is_ascii_alphabetic()
        &&b.iter().all(|c|c.is_ascii_alphanumeric()||*c==b'_'||*c==b'-')
}
pub fn schedule(jobs:&[Job],capacity:u32)->Result<Vec<Vec<String>>,String>{
    if capacity==0||jobs.len()>128{return Err("bounds".into())}
    let mut by_id=BTreeMap::new();
    for job in jobs {
        if !id_ok(&job.id)||job.cost==0||job.cost>capacity||by_id.insert(job.id.as_str(),job).is_some(){return Err("job".into())}
    }
    for job in jobs {
        if job.deps.iter().any(|d|!id_ok(d)||d==&job.id||!by_id.contains_key(d.as_str())){return Err("dependency".into())}
    }
    let mut done=BTreeSet::new();let mut waves=Vec::new();
    while done.len()<jobs.len(){
        let ready:Vec<_>=by_id.iter().filter(|(id,j)|!done.contains(**id)&&j.deps.iter().all(|d|done.contains(d.as_str()))).map(|(_,j)|*j).collect();
        if ready.is_empty(){return Err("cycle".into())}
        let mut left=capacity;let mut wave=Vec::new();
        for job in ready {
            if job.cost<=left {left-=job.cost;wave.push(job.id.clone());}
        }
        if wave.is_empty(){return Err("no progress".into())}
        for id in &wave {done.insert(id.clone());}
        waves.push(wave);
    }
    Ok(waves)
}
