fn merge(input: &str) -> Option<String> {
    if input.is_empty() {
        return Some(String::new());
    }
    let mut intervals = Vec::new();
    for token in input.split(',') {
        let (a, b) = token.split_once(':')?;
        let (a, b) = (super::signed(a)?, super::signed(b)?);
        if a > b {
            return None;
        }
        intervals.push((a, b));
    }
    intervals.sort_unstable();
    let mut merged: Vec<(i32, i32)> = Vec::new();
    for (a, b) in intervals {
        if let Some(last) = merged
            .last_mut()
            .filter(|last| a <= last.1.saturating_add(1))
        {
            last.1 = last.1.max(b);
        } else {
            merged.push((a, b));
        }
    }
    Some(
        merged
            .iter()
            .map(|(a, b)| format!("{a}:{b}"))
            .collect::<Vec<_>>()
            .join(","),
    )
}

pub(super) fn run(input: &str) -> String {
    merge(input).unwrap_or_else(|| "ERR".into())
}
