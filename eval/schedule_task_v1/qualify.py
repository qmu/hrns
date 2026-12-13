"""Reuse bounded read-only Rust executor; expected values stay in parent."""
import argparse,hashlib,json,os,shutil,sys
from pathlib import Path
BASE=Path(__file__).resolve().parent;ROOT=BASE.parents[1]
sys.path[:0]=[str(BASE.parent),str(BASE.parent/'legacy_control')]
if __package__:
 from .oracle import cases,oracle,encode
else:
 from oracle import cases,oracle,encode
from hard_grader import RUST_COMPILE
from executor import execute
IMAGE='sha256:4baa7371a7cc96377b378ebcb40df3b7806a512eddd81d5d19cf098f5b762fb0'
DOCKER='/usr/local/bin/docker'
def write(p,v):p.write_text(json.dumps(v,indent=2)+'\n')
def encoded_input(jobs,capacity):
 return str(capacity)+'|'+ ';'.join(j['id'].encode().hex()+','+str(j['cost'])+','+str(len(j['deps']))+','+':'.join(d.encode().hex() for d in j['deps']) for j in jobs)
def driver():
 return r'''#[path="/workspace/src/lib.rs"] mod subject;
fn decode(s:&str)->String{
 String::from_utf8(s.as_bytes().chunks_exact(2).map(|pair|u8::from_str_radix(std::str::from_utf8(pair).unwrap(),16).unwrap()).collect()).unwrap()
}
fn render(waves:Vec<Vec<String>>)->String{
 let mut bytes=Vec::new();bytes.extend_from_slice(&(waves.len() as u64).to_le_bytes());
 for wave in waves{bytes.extend_from_slice(&(wave.len() as u64).to_le_bytes());for id in wave{bytes.extend_from_slice(&(id.len() as u64).to_le_bytes());bytes.extend_from_slice(id.as_bytes());}}
 let mut text=String::from("OK:");for b in bytes{text.push_str(&format!("{:02x}",b));}text
}
fn api_traits<T:Clone+std::fmt::Debug>(){}
fn api_fields(job:&subject::Job){let _:u32=job.cost;}
fn main(){
 api_traits::<subject::Job>();
 let entry:fn(&[subject::Job],u32)->Result<Vec<Vec<String>>,String>=subject::schedule;
 for input in std::env::args().skip(1){
  let (capacity,rest)=input.split_once('|').unwrap();let capacity=capacity.parse().unwrap();
  let jobs:Vec<subject::Job>=if rest.is_empty(){vec![]}else{rest.split(';').map(|row|{
   let f:Vec<_>=row.splitn(4,',').collect();let count:usize=f[2].parse().unwrap();
   let deps:Vec<_>=if count==0{vec![]}else{f[3].split(':').map(decode).collect()};assert_eq!(deps.len(),count);
   subject::Job{id:decode(f[0]),cost:f[1].parse().unwrap(),deps}
  }).collect()};
  let before:Vec<_>=jobs.iter().map(|j|(j.id.clone(),j.cost,j.deps.clone())).collect();
  let result=std::panic::catch_unwind(std::panic::AssertUnwindSafe(||entry(&jobs,capacity)));
  let after:Vec<_>=jobs.iter().map(|j|(j.id.clone(),j.cost,j.deps.clone())).collect();
  if before!=after{println!("MUTATED");continue;}
  println!("{}",match result{Ok(Ok(w))=>render(w),Ok(Err(_))=>"ERR".into(),Err(_)=>"PANIC".into()});
 }
}
'''
PREFIX='''test ! -L /workspace/Cargo.toml && test ! -L /workspace/tests && test ! -L /workspace/tests/public.rs || exit 66
/bin/busybox sha256sum /workspace/Cargo.toml /workspace/tests/public.rs || exit 66
'''
def grade(root,out):
 out.mkdir();request=dict(image=IMAGE,argv=['/bin/busybox','sh','-c',PREFIX+RUST_COMPILE,'schedule-grade',driver(),*[encoded_input(j,c) for _,j,c in cases()]],memory_mib=256,wall=20,output_limit=65536,workspace_read_only=True,build_mib=32)
 write(out/'request.json',request)
 receipt=execute(DOCKER,IMAGE,root,request['argv'],uid=os.getuid() or 65532,gid=os.getgid() or 65532,memory=256,wall=20,output_limit=65536,workspace_read_only=True,build_mib=32);write(out/'receipt.json',receipt)
 lines=receipt.get('stdout','').splitlines();expected_hashes=[hashlib.sha256((BASE/'seed'/n).read_bytes()).hexdigest()+'  /workspace/'+n for n in ['Cargo.toml','tests/public.rs']]
 protected=lines[:2]==expected_hashes
 measured=receipt.get('cleanup_confirmed') is True and not receipt.get('timed_out') and not receipt.get('truncated') and type(receipt.get('exit_code')) is int and receipt['exit_code'] not in [125,126,127]
 expected=[encode(oracle(j,c)) for _,j,c in cases()];actual=lines[2:]
 records=[dict(name=n,passed=(i<len(actual) and actual[i]==expected[i])) for i,(n,_,_) in enumerate(cases())]
 functional=measured and receipt['exit_code']==0 and actual==expected
 result=dict(measured=measured,functional_accepted=functional,accepted=functional and protected,protected_inputs=protected,cases=len(expected),passed=sum(r['passed'] for r in records),actual_count=len(actual),records=records,cleanup_confirmed=receipt.get('cleanup_confirmed'))
 write(out/'grade.json',result);return result

def grade_submission(name,root,record,image,docker):
 if name!='job-waves' or image!=IMAGE or Path(docker).resolve()!=Path(DOCKER).resolve():raise ValueError('task/isolated grading profile changed')
 return grade(root,record)

def variants(reference):
 return {'reference':reference,'seed':(BASE/'seed/src/lib.rs').read_text(),
 'stop-at-nonfitting':reference.replace('if job.cost<=left {left-=job.cost;wave.push(job.id.clone());}','if job.cost>left {break;} left-=job.cost;wave.push(job.id.clone());'),
 'reverse-ready':reference.replace('let ready:Vec<_>=','let mut ready:Vec<_>=').replace('if ready.is_empty()','ready.reverse();if ready.is_empty()'),
 'ignore-dependencies':reference.replace('j.deps.iter().all(|d|done.contains(d.as_str()))','true'),
 'duplicate-deps-rejected':reference.replace('if job.deps.iter().any','if job.deps.iter().collect::<BTreeSet<_>>().len()!=job.deps.len()||job.deps.iter().any'),
 'partial-cycle-success':reference.replace('if ready.is_empty(){return Err("cycle".into())}','if ready.is_empty(){return Ok(waves)}'),
 'wrapping-pack':reference.replace('let mut left=capacity;','let mut used=0u32;').replace('if job.cost<=left {left-=job.cost;','if used.wrapping_add(job.cost)<=capacity {used=used.wrapping_add(job.cost);'),
 'empty-zero-capacity-accepted':reference.replace('capacity==0||jobs.len()>128','jobs.len()>128')}

def run(out):
 out.mkdir(parents=True);write(out/'cases.json',[dict(name=n,jobs=j,capacity=c,expected=oracle(j,c)) for n,j,c in cases()]);rows=[]
 reference=(BASE/'reference.rs').read_text()
 for name,source in variants(reference).items():
  assert name=='reference' or source!=reference
  d=out/name;d.mkdir();root=d/'subject';shutil.copytree(BASE/'seed',root);(root/'src/lib.rs').write_text(source)
  result=grade(root,d/'grade');rows.append(dict(variant=name,expected=name=='reference',**result));write(out/'result.json',dict(rows=rows,external_model_requests=0))
  if not result['measured']:raise RuntimeError('unqualified execution; preserve and stop')
 public=out/'public';public.mkdir();root=out/'reference/subject';argv=['/bin/busybox','sh','-c','CARGO_TARGET_DIR=/build/target CARGO_HOME=/build/cargo CARGO_PROFILE_TEST_DEBUG=0 CARGO_INCREMENTAL=0 cargo test --offline --locked']
 receipt=execute(DOCKER,IMAGE,root,argv,uid=os.getuid() or 65532,gid=os.getgid() or 65532,memory=256,wall=20,output_limit=65536,workspace_read_only=True,build_mib=32);write(public/'receipt.json',receipt)
 qualified=all(r['accepted']==r['expected'] for r in rows) and receipt.get('exit_code')==0 and receipt.get('cleanup_confirmed') and not receipt.get('timed_out') and not receipt.get('truncated')
 result=dict(qualified=qualified,rows=rows,public_reference_passed=receipt.get('exit_code')==0,external_model_requests=0);write(out/'result.json',result);return result
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True);a=p.parse_args();r=run(a.out.resolve());print(json.dumps(dict(qualified=r['qualified'],variants=len(r['rows']),cases=len(cases()),external_model_requests=0)));raise SystemExit(not r['qualified'])
