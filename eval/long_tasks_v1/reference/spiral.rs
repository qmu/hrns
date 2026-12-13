fn traverse(input: &str) -> Option<String> {
    let rows: Vec<Vec<i32>> = input
        .split(';')
        .map(|row| row.split(',').map(super::signed).collect())
        .collect::<Option<_>>()?;
    let (mut bottom, mut right) = (rows.len(), rows[0].len());
    if rows.iter().any(|row| row.len() != right) {
        return None;
    }
    let (mut top, mut left) = (0, 0);
    let mut out = Vec::new();
    while top < bottom && left < right {
        out.extend(rows[top][left..right].iter().map(i32::to_string));
        top += 1;
        right -= 1;
        out.extend(rows[top..bottom].iter().map(|row| row[right].to_string()));
        if top < bottom && left < right {
            bottom -= 1;
            out.extend(rows[bottom][left..right].iter().rev().map(i32::to_string));
            out.extend(
                rows[top..bottom]
                    .iter()
                    .rev()
                    .map(|row| row[left].to_string()),
            );
        }
        left += 1;
    }
    Some(out.join(","))
}

pub(super) fn run(input: &str) -> String {
    traverse(input).unwrap_or_else(|| "ERR".into())
}
