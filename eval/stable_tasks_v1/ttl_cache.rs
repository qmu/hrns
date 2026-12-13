use std::collections::BTreeMap;
fn number(s:&str)->Option<u64> {
    if s.is_empty() || !s.bytes().all(|b|b.is_ascii_digit()) || (s.len()>1 && s.starts_with('0')) {return None;}
    s.parse().ok()
}
fn key(s:&str)->bool {
    (1..=8).contains(&s.len()) && s.as_bytes()[0].is_ascii_lowercase()
        && s.bytes().all(|b|b.is_ascii_lowercase() || b.is_ascii_digit() || b==b'_')
}
pub fn run(input:&str)->String {
    if input.is_empty(){return String::new();}
    let mut entries:BTreeMap<&str,(u64,&str)>=BTreeMap::new();let mut last=0;let mut out=Vec::new();
    for line in input.strip_suffix('\n').unwrap_or(input).split('\n') {
        let words:Vec<_>=line.split(' ').collect();
        if words.len()<3 {return "ERR".into();}
        let op=words[0];
        if !matches!(op,"P"|"G"|"D") || words.len()!=if op=="P" {5}else{3} {return "ERR".into();}
        let Some(now)=number(words[1]) else{return "ERR".into();};
        if now < last || !key(words[2]) {return "ERR".into();} last=now;
        let name=words[2];
        if op=="P" {
            let Some(ttl)=number(words[3]) else{return "ERR".into();};
            let Some(expiry)=now.checked_add(ttl) else{return "ERR".into();};
            let value=words[4];
            if !(1..=16).contains(&value.len()) || !value.bytes().all(|b|b.is_ascii_alphanumeric() || b==b'_' || b==b'-') {return "ERR".into();}
            entries.insert(name,(expiry,value));
        } else if op=="G" {
            let value=entries.get(name).filter(|(expiry,_)|now < *expiry).map(|(_,value)|*value).unwrap_or("MISS");
            out.push(value);
        } else {
            let live=entries.remove(name).filter(|(expiry,_)|now < *expiry).is_some();
            out.push(if live {"HIT"} else {"MISS"});
        }
    }
    out.join("\n")
}
