use std::{collections::BTreeMap,fs,io::Write,path::Path};
type R<T> = Result<T,String>;
#[derive(Clone)] struct Book {items:BTreeMap<String,(u64,u64)>,seen:BTreeMap<String,String>,lines:Vec<String>}
impl Book {
 fn new()->Self{Self{items:BTreeMap::new(),seen:BTreeMap::new(),lines:Vec::new()}}
 fn bytes(&self)->String{format!("stock-v1\n{}",self.lines.iter().map(|s|format!("{s}\n")).collect::<String>())}
 fn apply(&mut self,line:&str)->R<()> {
  let fields:Vec<_>=line.split(',').map(|s|s.trim_matches([' ','\t'])).collect();if fields.len()!=4{return Err("fields".into())}
  let (id,action,sku,n)=(fields[0],fields[1],fields[2],fields[3]);
  if id.is_empty()||id.len()>24||!id.bytes().all(|b|b.is_ascii_alphanumeric()||b==b'_'||b==b'-'){return Err("id".into())}
  if sku.is_empty()||sku.len()>16||!sku.as_bytes()[0].is_ascii_lowercase()||!sku.bytes().all(|b|b.is_ascii_lowercase()||b.is_ascii_digit()||b==b'-'){return Err("sku".into())}
  if n.is_empty()||!n.bytes().all(|b|b.is_ascii_digit()){return Err("quantity".into())}
  let n=n.parse::<u64>().map_err(|_|"quantity")?;if n>1_000_000||(n==0&&action!="COUNT"){return Err("quantity".into())}
  if !["RECEIVE","RESERVE","SHIP","RELEASE","COUNT"].contains(&action){return Err("action".into())}
  let canonical=format!("{id},{action},{sku},{n}");
  if let Some(old)=self.seen.get(id){return if old==&canonical{Ok(())}else{Err("conflicting id".into())}}
  let (mut total,mut reserved)=self.items.get(sku).copied().unwrap_or((0,0));
  match action {
   "RECEIVE"=>{total=total.checked_add(n).ok_or("overflow")?;if total>1_000_000_000{return Err("overflow".into())}},
   "RESERVE"=>{if n>total-reserved{return Err("unavailable".into())}reserved+=n;},
   "SHIP"=>{if n>reserved{return Err("unreserved".into())}reserved-=n;total-=n;},
   "RELEASE"=>{if n>reserved{return Err("unreserved".into())}reserved-=n;},
   "COUNT"=>{if n<reserved{return Err("below reserved".into())}total=n;},_=>unreachable!()
  }
  self.items.insert(sku.into(),(total,reserved));self.seen.insert(id.into(),canonical.clone());self.lines.push(canonical);Ok(())
 }
}
fn read(path:&Path)->R<Option<String>>{match fs::read_to_string(path){Ok(s) if s.len()<=1_048_576=>Ok(Some(s)),Ok(_)=>Err("oversize".into()),Err(e) if e.kind()==std::io::ErrorKind::NotFound=>Ok(None),Err(e)=>Err(e.to_string())}}
fn load(raw:Option<&str>)->R<Book>{let mut book=Book::new();if let Some(raw)=raw{let rest=raw.strip_prefix("stock-v1\n").ok_or("header")?;for line in rest.lines(){book.apply(line)?}if book.bytes()!=raw{return Err("noncanonical journal".into())}}Ok(book)}
fn replace(path:&Path,raw:&str)->R<()> {
 if let Some(parent)=path.parent().filter(|p|!p.as_os_str().is_empty()){fs::create_dir_all(parent).map_err(|e|e.to_string())?}
 let temp=path.with_file_name(format!(".stockctl-{}-tmp",std::process::id()));
 let mut file=fs::OpenOptions::new().write(true).create_new(true).open(&temp).map_err(|e|e.to_string())?;
 let result=(||{file.write_all(raw.as_bytes())?;file.sync_all()?;fs::rename(&temp,path)})();
 if result.is_err(){let _=fs::remove_file(&temp);}result.map_err(|e:std::io::Error|e.to_string())
}
fn run(args:&[String])->R<String>{
 if args.len()<2{return Err("arguments".into())}let state=Path::new(&args[1]);
 if args.len()==3 && ["snapshot","restore"].contains(&args[0].as_str()) && args[1]==args[2]{return Err("distinct paths".into())}
 match (args[0].as_str(),args.len()) {
  ("apply",3)=>{let raw=read(state)?;let mut book=load(raw.as_deref())?;let batch=fs::read_to_string(&args[2]).map_err(|e|e.to_string())?;
   if batch.ends_with('\r'){return Err("bare CR".into())}
   for line in batch.lines(){if line.trim_matches([' ','\t']).is_empty(){continue}book.apply(line)?}
   let next=book.bytes();if next.len()>1_048_576{return Err("oversize".into())}replace(state,&next)?;Ok("OK\n".into())},
  ("report",2)=>{let raw=read(state)?;let book=load(raw.as_deref())?;Ok(book.items.iter().map(|(sku,(t,r))|format!("{sku},{t},{r},{}\n",t-r)).collect())},
  ("snapshot",3)=>{let raw=read(state)?;let book=load(raw.as_deref())?;replace(Path::new(&args[2]),&book.bytes())?;Ok("OK\n".into())},
  ("restore",3)=>{let raw=read(Path::new(&args[2]))?.ok_or("missing backup")?;let _=load(Some(&raw))?;replace(state,&raw)?;Ok("OK\n".into())},
  _=>Err("arguments".into())
 }
}
fn main(){match run(&std::env::args().skip(1).collect::<Vec<_>>()){Ok(out)=>print!("{out}"),Err(e)=>{eprintln!("{e}");std::process::exit(1)}}}
