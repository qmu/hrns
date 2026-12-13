fn number(s: &str, width: usize) -> Option<i32> {
    (s.len() == width && s.bytes().all(|b| b.is_ascii_digit())).then_some(())?;
    s.parse().ok()
}

fn ordinal(date: &str) -> Option<i32> {
    let (year, tail) = date.split_once('-')?;
    let (month, day) = tail.split_once('-')?;
    let (y, m, d) = (number(year, 4)?, number(month, 2)?, number(day, 2)?);
    if y == 0 || !(1..=12).contains(&m) {
        return None;
    }
    let leap = y % 4 == 0 && (y % 100 != 0 || y % 400 == 0);
    let months = [
        31,
        if leap { 29 } else { 28 },
        31,
        30,
        31,
        30,
        31,
        31,
        30,
        31,
        30,
        31,
    ];
    let month = (m - 1) as usize;
    if !(1..=months[month]).contains(&d) {
        return None;
    }
    let prior = y - 1;
    Some(
        365 * prior + prior / 4 - prior / 100
            + prior / 400
            + months[..month].iter().sum::<i32>()
            + d,
    )
}

fn difference(input: &str) -> Option<i32> {
    let (a, b) = input.split_once(' ')?;
    Some(ordinal(b)? - ordinal(a)?)
}

pub(super) fn run(input: &str) -> String {
    difference(input).map_or_else(|| "ERR".into(), |n| n.to_string())
}
