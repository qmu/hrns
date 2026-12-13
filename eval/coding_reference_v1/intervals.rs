pub fn run(input: &str) -> String {
    let parse = |s: &str| -> Option<i64> {
        let s=s.trim_matches([' ', '\t']);
        let digits=s.strip_prefix(['+','-']).unwrap_or(s);
        if digits.is_empty() || !digits.bytes().all(|b| b.is_ascii_digit()) { return None; }
        s.parse().ok()
    };
    let mut ranges=Vec::new();
    for line in input.split('\n') {
        let line=line.trim_matches([' ', '\t', '\r']); if line.is_empty(){continue;}
        let Some((a,b))=line.split_once(',') else{return "ERR".into()};
        let (Some(a),Some(b))=(parse(a),parse(b)) else{return "ERR".into()};
        if a>b{return "ERR".into()}; if a<b {ranges.push((a,b));}
    }
    ranges.sort_unstable();let mut merged: Vec<(i64,i64)>=Vec::new();
    for (a,b) in ranges {
        if let Some(last)=merged.last_mut() {if a<=last.1 {last.1=last.1.max(b);continue;}}
        merged.push((a,b));
    }
    merged.iter().map(|(a,b)|format!("{a},{b}")).collect::<Vec<_>>().join(";")
}
