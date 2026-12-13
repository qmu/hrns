use std::collections::HashMap;

fn canon(v: &str, low: u64, high: u64) -> Option<u64> {
    if v.is_empty() || !v.bytes().all(|b| b.is_ascii_digit()) || (v.len() > 1 && v.starts_with('0')) { return None; }
    let n: u64 = v.parse().ok()?;
    (low..=high).contains(&n).then_some(n)
}

fn process(input: &str) -> Option<Vec<String>> {
    let mut lots: HashMap<String, Vec<(i128, i128)>> = HashMap::new();
    let mut gain: HashMap<String, i128> = HashMap::new();
    let (mut out, mut last) = (Vec::new(), 0u64);
    for line in input.strip_suffix('\n').unwrap_or(input).split('\n') {
        let w: Vec<&str> = line.split(' ').collect();
        let need = match w[0] { "B" | "S" => 5, "X" => 4, "R" => 3, "T" => 2, _ => return None };
        if w.len() != need { return None; }
        let day = canon(w[1], 0, u32::MAX as u64)?;
        if day < last { return None; }
        last = day;
        if w[0] == "T" { out.push(format!("total={}", gain.values().sum::<i128>())); continue; }
        let sku = w[2];
        if !(1..=4).contains(&sku.len()) || !sku.bytes().all(|b| b.is_ascii_uppercase()) { return None; }
        let held = lots.entry(sku.to_owned()).or_default();
        match w[0] {
            "B" => held.push((canon(w[3], 1, 1_000_000)? as i128, canon(w[4], 0, 10_000_000)? as i128)),
            "S" => {
                let (mut qty, price) = (canon(w[3], 1, 1_000_000)? as i128, canon(w[4], 0, 10_000_000)? as i128);
                if qty > held.iter().map(|l| l.0).sum() { out.push("REJECT".into()); continue; }
                let g = gain.entry(sku.to_owned()).or_default();
                while qty > 0 {
                    let take = qty.min(held[0].0);
                    *g += (price - held[0].1) * take;
                    held[0].0 -= take; qty -= take;
                    if held[0].0 == 0 { held.remove(0); }
                }
            }
            "X" => {
                if w[3].len() != 1 || !(b'2'..=b'9').contains(&w[3].as_bytes()[0]) { return None; }
                let n = (w[3].as_bytes()[0] - b'0') as i128;
                if held.iter().any(|&(q, c)| c % n != 0 || q * n > 1_000_000_000_000) { out.push("REJECT".into()); continue; }
                for lot in held.iter_mut() { *lot = (lot.0 * n, lot.1 / n); }
            }
            _ => out.push(format!("{sku} held={} basis={} realized={}", held.iter().map(|l| l.0).sum::<i128>(),
                                  held.iter().map(|l| l.0 * l.1).sum::<i128>(), gain.get(sku).copied().unwrap_or(0))),
        }
    }
    Some(out)
}

pub fn run(input: &str) -> String {
    if input.is_empty() { return String::new(); }
    process(input).map_or("ERR".to_owned(), |o| o.join("\n"))
}
