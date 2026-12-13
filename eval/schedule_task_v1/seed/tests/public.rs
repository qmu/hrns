use job_waves::{Job,schedule};
fn job(id:&str,cost:u32,deps:&[&str])->Job {
    Job{id:id.into(),cost,deps:deps.iter().map(|s|s.to_string()).collect()}
}
#[test] fn dependencies_wait_for_prior_wave(){
    assert_eq!(schedule(&[job("b",1,&["a"]),job("c",1,&[]),job("a",1,&[])],2).unwrap(),vec![vec!["a","c"],vec!["b"]]);
}
#[test] fn capacity_separates_jobs(){
    assert_eq!(schedule(&[job("b",2,&[]),job("a",2,&[])],3).unwrap(),vec![vec!["a"],vec!["b"]]);
}
#[test] fn unknown_dependency_is_rejected(){
    assert!(schedule(&[job("a",1,&["missing"])],1).is_err());
}
