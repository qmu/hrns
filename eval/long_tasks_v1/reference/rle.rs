fn escaped(c: char) -> bool {
    c.is_ascii_digit() || matches!(c, ':' | '\\')
}

fn convert(input: &str) -> Option<String> {
    let (mode, text) = input.split_once(' ')?;
    let mut chars = text.chars().peekable();
    let mut out = String::new();
    match mode {
        "enc" if text.chars().count() <= 4096 => {
            while let Some(c) = chars.next() {
                let mut count = 1;
                while chars.next_if_eq(&c).is_some() {
                    count += 1;
                }
                out.push_str(&format!("{count}:"));
                if escaped(c) {
                    out.push('\\');
                }
                out.push(c);
            }
        }
        "dec" => {
            let mut length = 0;
            while chars.peek().is_some() {
                let first = chars.next()?.to_digit(10)? as usize;
                if first == 0 {
                    return None;
                }
                let mut count = first;
                while let Some(c) = chars.next_if(char::is_ascii_digit) {
                    count = count * 10 + c.to_digit(10)? as usize;
                    if count > 4096 {
                        return None;
                    }
                }
                if chars.next()? != ':' || length + count > 4096 {
                    return None;
                }
                length += count;
                let c = match chars.next()? {
                    '\\' => {
                        let c = chars.next()?;
                        if !escaped(c) {
                            return None;
                        }
                        c
                    }
                    c if !escaped(c) => c,
                    _ => return None,
                };
                out.extend(std::iter::repeat_n(c, count));
            }
        }
        _ => return None,
    }
    Some(out)
}

pub(super) fn run(input: &str) -> String {
    convert(input).unwrap_or_else(|| "ERR".into())
}
