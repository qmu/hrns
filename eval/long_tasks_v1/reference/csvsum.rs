fn field(chars: &mut std::iter::Peekable<std::str::Chars<'_>>) -> Option<String> {
    let mut out = String::new();
    if chars.next_if_eq(&'"').is_some() {
        loop {
            match chars.next()? {
                '"' if chars.next_if_eq(&'"').is_none() => break,
                c => out.push(c),
            }
        }
    } else {
        while let Some(c) = chars.next_if(|&c| !matches!(c, ',' | '\n' | '"')) {
            out.push(c);
        }
    }
    Some(out)
}

fn sum(input: &str) -> Option<i64> {
    let (index, csv) = input.split_once('\n')?;
    if csv.is_empty() || !index.bytes().all(|b| b.is_ascii_digit()) {
        return None;
    }
    let index: u16 = index.parse().ok()?;
    let mut chars = csv.chars().peekable();
    let (mut total, mut column) = (0i64, 0);
    loop {
        let value = field(&mut chars)?;
        if column == usize::from(index) {
            total = total.checked_add(i64::from(super::signed(&value)?))?;
        }
        match chars.next() {
            Some(',') => column += 1,
            end @ (Some('\n') | None) => {
                if column < usize::from(index) {
                    return None;
                }
                if end.is_none() || chars.peek().is_none() {
                    return Some(total);
                }
                column = 0;
            }
            _ => return None,
        }
    }
}

pub(super) fn run(input: &str) -> String {
    sum(input).map_or_else(|| "ERR".into(), |n| n.to_string())
}
