use std::collections::{BTreeMap, BTreeSet};

pub fn run(input: &str) -> String {
    let valid = |name: &str| !name.is_empty() && name.len() <= 8
        && name.bytes().next().is_some_and(|b| b.is_ascii_lowercase())
        && name.bytes().all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b == b'_');
    let mut jobs = BTreeMap::<String, BTreeSet<String>>::new();
    for line in input.split('\n') {
        let line = line.trim_matches([' ', '\t', '\r']);
        if line.is_empty() { continue; }
        let parts: Vec<_> = line.split(':').collect();
        if parts.len() != 2 { return "ERR".into(); }
        let name = parts[0].trim_matches([' ', '\t']);
        let raw = parts[1].trim_matches([' ', '\t']);
        if !valid(name) { return "ERR".into(); }
        let mut deps = BTreeSet::new();
        if !raw.is_empty() {
            for part in raw.split(',') {
                let dep = part.trim_matches([' ', '\t']);
                if !valid(dep) { return "ERR".into(); }
                deps.insert(dep.to_owned());
            }
        }
        if jobs.insert(name.to_owned(), deps).is_some() { return "ERR".into(); }
    }
    if jobs.values().flatten().any(|dep| !jobs.contains_key(dep)) { return "ERR".into(); }
    let mut done = BTreeSet::new();
    let mut rounds = Vec::new();
    while !jobs.is_empty() {
        let ready: Vec<_> = jobs.iter().filter(|(_, deps)| deps.iter().all(|d| done.contains(d)))
            .map(|(name, _)| name.clone()).collect();
        if ready.is_empty() { return "ERR".into(); }
        rounds.push(ready.join(","));
        for name in ready { jobs.remove(&name); done.insert(name); }
    }
    rounds.join(";")
}
