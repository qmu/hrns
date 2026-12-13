use std::{fs,path::PathBuf,process::{Command,Output},sync::atomic::{AtomicUsize,Ordering}};
static NEXT:AtomicUsize=AtomicUsize::new(0);
struct Work(PathBuf);
impl Work {
 fn new()->Self{let p=std::env::temp_dir().join(format!("stockctl-public-{}-{}",std::process::id(),NEXT.fetch_add(1,Ordering::Relaxed)));fs::create_dir(&p).unwrap();Self(p)}
 fn run(&self,args:&[&str])->Output{Command::new(env!("CARGO_BIN_EXE_stockctl")).args(args).current_dir(&self.0).output().unwrap()}
 fn batch(&self,text:&str)->Output{fs::write(self.0.join("batch.csv"),text).unwrap();self.run(&["apply","state.log","batch.csv"])}
}
impl Drop for Work{fn drop(&mut self){let _=fs::remove_dir_all(&self.0);}}
#[test] fn reserves_and_reports_sorted(){let w=Work::new();let r=w.batch("a,RECEIVE,beta,7\nb,RECEIVE,alpha,10\nc,RESERVE,alpha,3\n");assert!(r.status.success());assert_eq!(r.stdout,b"OK\n");let r=w.run(&["report","state.log"]);assert!(r.status.success());assert_eq!(r.stdout,b"alpha,10,3,7\nbeta,7,0,7\n");}
#[test] fn normalized_idempotent_replay(){let w=Work::new();assert!(w.batch("a,RECEIVE,alpha,0002\na, RECEIVE ,alpha,2\n").status.success());assert_eq!(fs::read(w.0.join("state.log")).unwrap(),b"stock-v1\na,RECEIVE,alpha,2\n");}
#[test] fn late_bad_operation_rolls_back_everything(){let w=Work::new();assert!(w.batch("a,RECEIVE,alpha,10\nb,RESERVE,alpha,3\n").status.success());let before=fs::read(w.0.join("state.log")).unwrap();let r=w.batch("c,RECEIVE,beta,4\nd,RESERVE,alpha,8\n");assert!(!r.status.success());assert!(r.stdout.is_empty());assert_eq!(fs::read(w.0.join("state.log")).unwrap(),before);}
