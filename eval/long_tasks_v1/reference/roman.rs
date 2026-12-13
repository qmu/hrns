const SYMBOLS: [(u32, &str); 13] = [
    (1000, "M"),
    (900, "CM"),
    (500, "D"),
    (400, "CD"),
    (100, "C"),
    (90, "XC"),
    (50, "L"),
    (40, "XL"),
    (10, "X"),
    (9, "IX"),
    (5, "V"),
    (4, "IV"),
    (1, "I"),
];

fn encode(mut n: u32) -> Option<String> {
    if !(1..=3999).contains(&n) {
        return None;
    }
    let mut out = String::new();
    for (value, symbol) in SYMBOLS {
        while n >= value {
            out.push_str(symbol);
            n -= value;
        }
    }
    Some(out)
}

fn convert(input: &str) -> Option<String> {
    let (mode, text) = input.split_once(' ')?;
    match mode {
        "enc" if text.bytes().all(|b| b.is_ascii_digit()) => encode(text.parse().ok()?),
        "dec" => {
            let mut rest = text;
            let mut n = 0;
            while !rest.is_empty() {
                let (value, symbol) = SYMBOLS.iter().find(|(_, s)| rest.starts_with(s))?;
                n += value;
                if n > 3999 {
                    return None;
                }
                rest = &rest[symbol.len()..];
            }
            (encode(n)? == text).then(|| n.to_string())
        }
        _ => None,
    }
}

pub(super) fn run(input: &str) -> String {
    convert(input).unwrap_or_else(|| "ERR".into())
}
