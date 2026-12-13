#[derive(Clone,Debug,PartialEq,Eq)]
pub enum Command { Begin(String),Commit(String),Abort(String),Put(String,i64),Add(String,i64),Delete(String),Rename(String,String),Get(String),Dump }
fn key(s:&str)->bool { !s.is_empty() && s.len()<=16 && s.as_bytes()[0].is_ascii_lowercase() && s.bytes().all(|b|b.is_ascii_lowercase()||b.is_ascii_digit()||b==b'_') }
fn number(s:&str)->Result<i64,()> { let n=s.parse::<i64>().map_err(|_|())?; if n.to_string()!=s { return Err(()); } Ok(n) }
pub fn parse(input:&str)->Result<Vec<Command>,()> {
    let mut out=Vec::new();
    for segment in input.split_inclusive('\n') {
        let line=if let Some(line)=segment.strip_suffix('\n') {line.strip_suffix('\r').unwrap_or(line)} else {segment};
        if line.contains('\r') {return Err(());}
        if line.is_empty() {continue;}
        let parts:Vec<_>=line.split(' ').collect();
        let cmd=match parts.as_slice() {
            ["BEGIN",id] if key(id)=>Command::Begin(id.to_string()),
            ["COMMIT",id] if key(id)=>Command::Commit(id.to_string()),
            ["ABORT",id] if key(id)=>Command::Abort(id.to_string()),
            ["PUT",k,n] if key(k)=>Command::Put(k.to_string(),number(n)?),
            ["ADD",k,n] if key(k)=>Command::Add(k.to_string(),number(n)?),
            ["DEL",k] if key(k)=>Command::Delete(k.to_string()),
            ["RENAME",a,b] if key(a)&&key(b)=>Command::Rename(a.to_string(),b.to_string()),
            ["GET",k] if key(k)=>Command::Get(k.to_string()),
            ["DUMP"]=>Command::Dump,
            _=>return Err(()),
        };
        out.push(cmd);
    }
    Ok(out)
}
