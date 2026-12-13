mod base64;
mod csvsum;
mod days;
mod ini;
mod intervals;
mod justify;
mod rle;
mod roman;
mod semver;
mod spiral;

pub(crate) fn signed(text: &str) -> Option<i32> {
    let digits = text.strip_prefix('-').unwrap_or(text);
    if !digits.bytes().all(|b| b.is_ascii_digit()) {
        return None;
    }
    text.parse().ok()
}

fn unescape(payload: &str) -> Option<String> {
    let mut out = String::new();
    let mut chars = payload.chars();
    while let Some(c) = chars.next() {
        out.push(match c {
            '\\' => match chars.next()? {
                '\\' => '\\',
                'n' => '\n',
                'r' => '\r',
                't' => '\t',
                _ => return None,
            },
            c => c,
        });
    }
    Some(out)
}

pub fn run(input: &str) -> String {
    let Some((op, payload)) = input.split_once(' ') else {
        return "ERR".into();
    };
    let Some(payload) = unescape(payload) else {
        return "ERR".into();
    };
    match op {
        "roman" => roman::run(&payload),
        "rle" => rle::run(&payload),
        "ini" => ini::run(&payload),
        "intervals" => intervals::run(&payload),
        "spiral" => spiral::run(&payload),
        "base64" => base64::run(&payload),
        "csvsum" => csvsum::run(&payload),
        "semver" => semver::run(&payload),
        "justify" => justify::run(&payload),
        "days" => days::run(&payload),
        _ => "ERR".into(),
    }
}
