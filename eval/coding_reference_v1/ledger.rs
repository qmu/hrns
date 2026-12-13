use std::collections::BTreeMap;
pub fn run(input: &str) -> String {
    let mut seen=BTreeMap::new();let mut balances=BTreeMap::<&str,i64>::new();
    for line in input.split('\n') {
        let line=line.trim_matches([' ','\t','\r']);if line.is_empty(){continue;}
        let p:Vec<_>=line.split([' ','\t']).filter(|s|!s.is_empty()).collect();
        if p.len()!=3{return "ERR".into();}
        let (id,account,raw)=(p[0],p[1],p[2]);
        if id.is_empty() || id.len()>16 || !id.bytes().all(|b|b.is_ascii_alphanumeric() || b==b'_' || b==b'-')
            || account.is_empty() || account.len()>16 || !account.as_bytes()[0].is_ascii_lowercase()
            || !account.bytes().all(|b|b.is_ascii_lowercase() || b.is_ascii_digit() || b==b'_') {return "ERR".into();}
        let digits=raw.strip_prefix(['+','-']).unwrap_or(raw);
        if digits.is_empty() || !digits.bytes().all(|b|b.is_ascii_digit()) {return "ERR".into();}
        let Ok(delta)=raw.parse::<i64>() else{return "ERR".into()};
        if let Some(previous)=seen.get(id) {if previous!=&(account,delta){return "ERR".into()};continue;}
        seen.insert(id,(account,delta));
        let value=balances.entry(account).or_insert(0);
        let Some(total)=value.checked_add(delta) else{return "ERR".into()};*value=total;
    }
    balances.iter().map(|(a,b)|format!("{a}={b}")).collect::<Vec<_>>().join(";")
}
